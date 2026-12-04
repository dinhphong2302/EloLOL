"""
rank_service.py

Official League of Legends Rank Tier & Emblem service for OP.GG VIP.
- Supports all 10 official Riot LoL tiers (IRON -> CHALLENGER).
- Serves locally bundled official Riot ranked crests via `/api/v1/assets/ranks/{tier}`
  and `/api/v1/assets/ranks/mini/{tier}` (100% offline-capable, zero broken CDN links).
- Optionally syncs real Solo/Duo rank (tier, division, LP) via Riot League-v4
  (`/lol/league/v4/entries/by-puuid/{puuid}`) with persistent SQLite caching in
  `player_ranks_cache` inside `opgg_vip_cache.db` (TTL 1h, never touching `lol_challenger_elo.db`).
- Strict offline fallback: if RIOT_API_KEY is missing/expired (401/403), rate-limited (429),
  or network fails, returns deterministic rank derived from MMR Z-score & ladder rank.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import APP_DIR, CACHE_DB_PATH
from app.db import get_cache_readonly_conn, get_cache_rw_conn
from app.schemas.player import RankInfo
from app.services.riot_client import RiotAPIError, riot_client

logger = logging.getLogger("opgg_vip.rank_service")

RANKS_STATIC_DIR: Path = APP_DIR / "static" / "ranks"
RANKS_MINI_STATIC_DIR: Path = RANKS_STATIC_DIR / "mini"

RANK_CACHE_TTL_SECONDS: int = 3600  # 1 hour

VALID_TIERS = (
    "CHALLENGER",
    "GRANDMASTER",
    "MASTER",
    "DIAMOND",
    "EMERALD",
    "PLATINUM",
    "GOLD",
    "SILVER",
    "BRONZE",
    "IRON",
)

RANK_METADATA: Dict[str, Dict[str, str]] = {
    "CHALLENGER": {
        "label": "Thách Đấu",
        "short_label": "TĐ",
        "color": "#F4C874",
        "bg": "#3B3426",
        "border": "#7A6338",
    },
    "GRANDMASTER": {
        "label": "Đại Cao Thủ",
        "short_label": "ĐCT",
        "color": "#E84057",
        "bg": "#3D262B",
        "border": "#7A3542",
    },
    "MASTER": {
        "label": "Cao Thủ",
        "short_label": "CT",
        "color": "#B87BFF",
        "bg": "#332840",
        "border": "#674A8A",
    },
    "DIAMOND": {
        "label": "Kim Cương",
        "short_label": "KC",
        "color": "#576BCE",
        "bg": "#252B42",
        "border": "#425299",
    },
    "EMERALD": {
        "label": "Lục Bảo",
        "short_label": "LB",
        "color": "#00BBA3",
        "bg": "#1D3532",
        "border": "#2C665E",
    },
    "PLATINUM": {
        "label": "Bạch Kim",
        "short_label": "BK",
        "color": "#3AA6B9",
        "bg": "#1E3238",
        "border": "#2F5E6B",
    },
    "GOLD": {
        "label": "Vàng",
        "short_label": "V",
        "color": "#CD8837",
        "bg": "#362B1F",
        "border": "#6E5230",
    },
    "SILVER": {
        "label": "Bạc",
        "short_label": "B",
        "color": "#80989D",
        "bg": "#283033",
        "border": "#4F5E63",
    },
    "BRONZE": {
        "label": "Đồng",
        "short_label": "Đ",
        "color": "#8C513A",
        "bg": "#32241E",
        "border": "#633D2E",
    },
    "IRON": {
        "label": "Sắt",
        "short_label": "S",
        "color": "#6E6A68",
        "bg": "#2A2828",
        "border": "#4F4C4A",
    },
}

APEX_TIERS = {"CHALLENGER", "GRANDMASTER", "MASTER"}


def _normalize_tier(raw_tier: Optional[str]) -> str:
    up = (raw_tier or "MASTER").strip().upper()
    return up if up in RANK_METADATA else "MASTER"


def build_rank_info(
    tier: str,
    lp: int,
    division: Optional[str] = None,
    source: str = "estimated",
) -> RankInfo:
    t = _normalize_tier(tier)
    meta = RANK_METADATA[t]
    t_lower = t.lower()
    div_clean = None if t in APEX_TIERS else (division or "I")
    return RankInfo(
        tier=t,
        division=div_clean,
        label=meta["label"],
        short_label=meta["short_label"],
        lp=max(0, int(lp)),
        emblem_url=f"/api/v1/assets/ranks/{t_lower}",
        mini_emblem_url=f"/api/v1/assets/ranks/mini/{t_lower}",
        color=meta["color"],
        bg=meta["bg"],
        border=meta["border"],
        source=source,
    )


def estimate_rank_from_mmr(mmr_sigma: float, leaderboard_rank: Optional[int] = None) -> RankInfo:
    """Deterministic High-Elo Master–Challenger rank estimation from MMR Z-score & rank."""
    est_lp = max(0, int(round(120.0 + float(mmr_sigma) * 220.0)))
    if (leaderboard_rank is not None and 0 < leaderboard_rank <= 50) or mmr_sigma >= 2.8:
        return build_rank_info("CHALLENGER", max(650, est_lp), source="estimated")
    if (leaderboard_rank is not None and 0 < leaderboard_rank <= 250) or mmr_sigma >= 1.6:
        return build_rank_info("GRANDMASTER", max(320, est_lp), source="estimated")
    return build_rank_info("MASTER", est_lp, source="estimated")


def _ensure_rank_cache_table() -> None:
    if not CACHE_DB_PATH.exists():
        return
    with get_cache_rw_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS player_ranks_cache (
                puuid        TEXT PRIMARY KEY,
                region       TEXT NOT NULL,
                tier         TEXT NOT NULL,
                division     TEXT,
                lp           INTEGER NOT NULL,
                updated_at   INTEGER NOT NULL
            )
            """
        )


def get_cached_ranks_bulk(puuids: List[str]) -> Dict[str, RankInfo]:
    """Read cached real Riot League-v4 ranks for a list of PUUIDs in one query."""
    if not puuids or not CACHE_DB_PATH.exists():
        return {}
    try:
        placeholders = ",".join("?" for _ in puuids)
        with get_cache_readonly_conn() as conn:
            rows = conn.execute(
                f"SELECT puuid, tier, division, lp FROM player_ranks_cache WHERE puuid IN ({placeholders})",
                puuids,
            ).fetchall()
        return {
            str(r["puuid"]): build_rank_info(
                tier=str(r["tier"]),
                lp=int(r["lp"]),
                division=r["division"],
                source="riot_live",
            )
            for r in rows
        }
    except Exception:
        return {}


def get_player_rank_info(
    puuid: str,
    region: str,
    mmr_sigma: float,
    leaderboard_rank: Optional[int] = None,
    allow_live_riot: bool = True,
) -> RankInfo:
    """
    Return official RankInfo for a player:
      1. Use fresh `player_ranks_cache` if available (< 1h TTL).
      2. If `allow_live_riot=True` and `riot_client.has_api_key`, query Riot League-v4
         (`/lol/league/v4/entries/by-puuid/{puuid}`) and persist to `player_ranks_cache`.
      3. On missing/expired key (401/403), 429, or network error, fall back to cached rank
         or MMR-derived High-Elo estimation (never raises HTTP 500).
    """
    now_ts = int(time.time())
    cached_row: Optional[Dict[str, Any]] = None

    if CACHE_DB_PATH.exists():
        try:
            with get_cache_readonly_conn() as conn:
                row = conn.execute(
                    "SELECT tier, division, lp, updated_at FROM player_ranks_cache WHERE puuid = ?",
                    (puuid,),
                ).fetchone()
                if row is not None:
                    cached_row = dict(row)
        except Exception:
            cached_row = None

    if cached_row and (now_ts - int(cached_row["updated_at"])) < RANK_CACHE_TTL_SECONDS:
        return build_rank_info(
            tier=str(cached_row["tier"]),
            lp=int(cached_row["lp"]),
            division=cached_row.get("division"),
            source="riot_live",
        )

    if allow_live_riot and riot_client.has_api_key:
        plat = (region or "vn2").strip().lower()
        url = f"https://{plat}.api.riotgames.com/lol/league/v4/entries/by-puuid/{puuid}"
        try:
            entries = riot_client._get_json(url, min_interval_sec=0.05)
            if isinstance(entries, list):
                solo = next(
                    (e for e in entries if str(e.get("queueType") or "") == "RANKED_SOLO_5x5"),
                    None,
                )
                if solo and solo.get("tier"):
                    tier = _normalize_tier(str(solo.get("tier")))
                    div = str(solo.get("rank") or "") or None
                    lp = int(solo.get("leaguePoints") or 0)
                    _ensure_rank_cache_table()
                    with get_cache_rw_conn() as conn:
                        conn.execute(
                            """
                            INSERT OR REPLACE INTO player_ranks_cache
                                (puuid, region, tier, division, lp, updated_at)
                            VALUES (?, ?, ?, ?, ?, ?)
                            """,
                            (puuid, plat, tier, div, lp, now_ts),
                        )
                    return build_rank_info(tier=tier, lp=lp, division=div, source="riot_live")
        except RiotAPIError as exc:
            logger.debug("Riot League-v4 fallback for %s: %s", puuid[:8], exc)
        except Exception as exc:
            logger.debug("Unexpected League-v4 fallback for %s: %s", puuid[:8], exc)

    if cached_row:
        return build_rank_info(
            tier=str(cached_row["tier"]),
            lp=int(cached_row["lp"]),
            division=cached_row.get("division"),
            source="riot_cached",
        )

    return estimate_rank_from_mmr(mmr_sigma=mmr_sigma, leaderboard_rank=leaderboard_rank)
