"""
live_game.py

Routes (Track 2 — Live Game Spectator Bridge & Auto-Refresh Pipeline, V2_CONTRACT.md):
  - GET  /api/v1/live-game/lookup
  - GET  /api/v1/pipeline/status
  - POST /api/v1/pipeline/refresh

Safety & Resilience guarantees:
  - Never modifies `lol_challenger_elo.db`.
  - Reads cache via `get_cache_readonly_conn()`.
  - If RIOT_API_KEY is missing/expired, rate-limited, network fails, or the queried
    player is not currently in an active game, returns HTTP 200 with a valid
    `fallback_sample` payload conforming strictly to `V2_CONTRACT.md` (never HTTP 500).
"""

from __future__ import annotations

import json
import logging
import sys
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.config import CACHE_DB_PATH, PROJECT_ROOT
from app.db import get_cache_readonly_conn
from app.services.riot_client import (
    RiotAPIError,
    RiotAuthError,
    RiotNotFoundError,
    RiotRateLimitError,
    riot_client,
)
from app.services.scoring import format_player_alias

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ROLES  # noqa: E402

logger = logging.getLogger("opgg_vip.live_game")

router = APIRouter(tags=["Live Game & Pipeline v2"])

ROLE_ORDER: Dict[str, int] = {r: i for i, r in enumerate(ROLES)}
SMITE_SPELL_ID = 11

ROLE_DEFAULT_ARCHETYPE: Dict[str, str] = {
    "TOP": "TOP_FIGHTER",
    "JUNGLE": "JUNGLE_CONTROL",
    "MIDDLE": "MID_CARRY",
    "BOTTOM": "BOTTOM",
    "UTILITY": "UTILITY",
}

DEFAULT_ROLE_RATIOS_BY_ROLE: Dict[str, Dict[str, float]] = {
    role: {r: (0.80 if r == role else 0.05) for r in ROLES}
    for role in ROLES
}


# ------------------------------------------------------------------
# Pydantic Schemas (self-contained in live_game.py per strict file scope)
# ------------------------------------------------------------------
class LiveGamePlayerSlot(BaseModel):
    puuid: str
    name: str
    base_mmr: float
    main_archetype: str
    main_role: str
    assigned_role: str
    role_status: str
    past_role_ratios: Dict[str, float]


class LiveGameLookupResponse(BaseModel):
    source: str
    game_id: str
    region: str
    game_mode: str
    game_length_sec: int
    matched_db_players: int
    notice: Optional[str] = None
    blue: List[LiveGamePlayerSlot]
    red: List[LiveGamePlayerSlot]


class PipelineStatusResponse(BaseModel):
    last_updated_at: Optional[str] = None
    total_matches: int
    running: bool
    auto_refresh_enabled: bool
    next_scheduled_run: Optional[str] = None
    last_result: Optional[Dict[str, Any]] = None


class PipelineRefreshRequest(BaseModel):
    regions: List[str] = Field(default_factory=lambda: ["vn2", "na1"])
    max_new_matches: int = Field(default=50, ge=1, le=200)
    rebuild_cache: bool = True


# In-memory pipeline state lock
_pipeline_lock = threading.Lock()
_pipeline_state: Dict[str, Any] = {
    "running": False,
    "auto_refresh_enabled": False,
    "next_scheduled_run": None,
    "last_result": None,
}


# ------------------------------------------------------------------
# Helper functions: Role inference, DB enrichment & V2_CONTRACT fallback
# ------------------------------------------------------------------
def _parse_role_ratios(raw_json: Optional[str], fallback_role: str) -> Dict[str, float]:
    if not raw_json:
        return dict(DEFAULT_ROLE_RATIOS_BY_ROLE.get(fallback_role, DEFAULT_ROLE_RATIOS_BY_ROLE["MIDDLE"]))
    try:
        dist = json.loads(raw_json)
        ratios: Dict[str, float] = {}
        for r in ROLES:
            info = dist.get(r)
            if isinstance(info, dict):
                ratios[r] = round(float(info.get("share", 0.0)), 4)
            elif isinstance(info, (int, float)):
                ratios[r] = round(float(info), 4)
            else:
                ratios[r] = 0.0
        if sum(ratios.values()) > 0.0:
            return ratios
    except Exception:
        pass
    return dict(DEFAULT_ROLE_RATIOS_BY_ROLE.get(fallback_role, DEFAULT_ROLE_RATIOS_BY_ROLE["MIDDLE"]))


def _infer_team_roles(
    participants: List[Dict[str, Any]],
    db_profiles: Dict[str, Dict[str, Any]],
) -> List[str]:
    """
    Assign unique 5 roles (TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY) to a 5-player
    Spectator-v5 team using:
      1. Smite summoner spell (ID 11) -> JUNGLE
      2. DB `current_main_role` & highest `past_role_ratios` share
      3. Remaining unassigned roles in canonical order
    """
    n = len(participants)
    assigned: List[Optional[str]] = [None] * n
    remaining_roles: List[str] = list(ROLES)

    # Pass 1: Smite -> JUNGLE
    for idx, p in enumerate(participants):
        if "JUNGLE" not in remaining_roles:
            break
        s1 = int(p.get("spell1Id") or 0)
        s2 = int(p.get("spell2Id") or 0)
        if s1 == SMITE_SPELL_ID or s2 == SMITE_SPELL_ID:
            assigned[idx] = "JUNGLE"
            remaining_roles.remove("JUNGLE")

    # Pass 2: Match DB players to their primary role if still open (highest share first)
    candidates: List[Tuple[float, int, str]] = []
    for idx, p in enumerate(participants):
        if assigned[idx] is not None:
            continue
        prof = db_profiles.get(str(p.get("puuid") or ""))
        if prof:
            main_role = str(prof.get("current_main_role") or "").upper()
            ratios = _parse_role_ratios(prof.get("role_distribution_json"), main_role or "MIDDLE")
            if main_role in remaining_roles:
                candidates.append((ratios.get(main_role, 0.5), idx, main_role))
    candidates.sort(key=lambda item: item[0], reverse=True)
    for _, idx, role in candidates:
        if assigned[idx] is None and role in remaining_roles:
            assigned[idx] = role
            remaining_roles.remove(role)

    # Pass 3: Remaining unassigned players -> best available role from their ratios or canonical order
    for idx, p in enumerate(participants):
        if assigned[idx] is not None:
            continue
        if not remaining_roles:
            assigned[idx] = ROLES[idx % len(ROLES)]
            continue
        prof = db_profiles.get(str(p.get("puuid") or ""))
        if prof:
            ratios = _parse_role_ratios(prof.get("role_distribution_json"), remaining_roles[0])
            best_role = max(remaining_roles, key=lambda r: ratios.get(r, 0.0))
        else:
            best_role = remaining_roles[0]
        assigned[idx] = best_role
        remaining_roles.remove(best_role)

    return [r or ROLES[i % len(ROLES)] for i, r in enumerate(assigned)]


def _compute_role_status(assigned_role: str, main_role: str, past_role_ratios: Dict[str, float]) -> str:
    if assigned_role == main_role:
        return "PRIMARY"
    if float(past_role_ratios.get(assigned_role, 0.0)) >= 0.15:
        return "SECONDARY"
    return "AUTOFILL"


def _fetch_db_profiles_and_identities(
    puuids: List[str],
) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    if not puuids or not CACHE_DB_PATH.exists():
        return {}, {}
    placeholders = ",".join(["?"] * len(puuids))
    profiles: Dict[str, Dict[str, Any]] = {}
    identities: Dict[str, Dict[str, Any]] = {}
    try:
        with get_cache_readonly_conn() as conn:
            p_rows = conn.execute(
                f"""
                SELECT puuid, region, latest_base_mmr, current_main_role,
                       current_main_archetype, role_distribution_json
                FROM player_profiles_agg
                WHERE puuid IN ({placeholders})
                """,
                puuids,
            ).fetchall()
            for r in p_rows:
                profiles[str(r["puuid"])] = dict(r)

            i_rows = conn.execute(
                f"""
                SELECT puuid, game_name, tag_line
                FROM player_identities
                WHERE puuid IN ({placeholders})
                """,
                puuids,
            ).fetchall()
            for r in i_rows:
                identities[str(r["puuid"])] = dict(r)
    except Exception as exc:
        logger.warning("Failed reading cache DB during live game enrichment: %s", exc)
    return profiles, identities


def _build_live_game_response_from_spectator(
    spectator_data: Dict[str, Any],
    region: str,
) -> LiveGameLookupResponse:
    participants = spectator_data.get("participants") or []
    if len(participants) < 10:
        raise RiotAPIError(f"Spectator-v5 returned {len(participants)} participants (expected 10).")

    blue_raw = [p for p in participants if int(p.get("teamId") or 100) == 100][:5]
    red_raw = [p for p in participants if int(p.get("teamId") or 200) == 200][:5]
    if len(blue_raw) != 5 or len(red_raw) != 5:
        blue_raw = participants[:5]
        red_raw = participants[5:10]

    all_puuids = [str(p.get("puuid") or "") for p in (blue_raw + red_raw) if p.get("puuid")]
    db_profiles, db_identities = _fetch_db_profiles_and_identities(all_puuids)
    matched_db_players = sum(1 for pid in all_puuids if pid in db_profiles)

    def _build_team_slots(team_raw: List[Dict[str, Any]], team_tag: str) -> List[LiveGamePlayerSlot]:
        roles = _infer_team_roles(team_raw, db_profiles)
        slots: List[LiveGamePlayerSlot] = []
        for idx, p in enumerate(team_raw):
            puuid = str(p.get("puuid") or f"spectator_{team_tag}_{idx}")
            assigned_role = roles[idx]
            prof = db_profiles.get(puuid)
            ident = db_identities.get(puuid)

            riot_id_str = str(p.get("riotId") or "").strip()
            if riot_id_str:
                display_name = riot_id_str
            elif ident and ident.get("game_name"):
                display_name = format_player_alias(puuid, region, ident.get("game_name"), ident.get("tag_line"))
            else:
                display_name = format_player_alias(puuid, region, None, None)

            if prof:
                base_mmr = round(float(prof["latest_base_mmr"]), 3)
                main_role = str(prof["current_main_role"] or assigned_role).upper()
                main_archetype = str(
                    prof["current_main_archetype"] or ROLE_DEFAULT_ARCHETYPE.get(main_role, "MID_CARRY")
                ).upper()
                ratios = _parse_role_ratios(prof.get("role_distribution_json"), main_role)
                role_status = _compute_role_status(assigned_role, main_role, ratios)
            else:
                base_mmr = 2.5
                main_role = assigned_role
                main_archetype = ROLE_DEFAULT_ARCHETYPE.get(assigned_role, "MID_CARRY")
                ratios = dict(DEFAULT_ROLE_RATIOS_BY_ROLE.get(assigned_role, DEFAULT_ROLE_RATIOS_BY_ROLE["MIDDLE"]))
                role_status = "PRIMARY"

            slots.append(
                LiveGamePlayerSlot(
                    puuid=puuid,
                    name=display_name,
                    base_mmr=base_mmr,
                    main_archetype=main_archetype,
                    main_role=main_role,
                    assigned_role=assigned_role,
                    role_status=role_status,
                    past_role_ratios=ratios,
                )
            )
        slots.sort(key=lambda s: ROLE_ORDER.get(s.assigned_role, 99))
        return slots

    platform = str(spectator_data.get("platformId") or region).upper()
    raw_game_id = spectator_data.get("gameId") or "LIVE"
    game_id = f"{platform}_{raw_game_id}"
    game_mode = str(spectator_data.get("gameMode") or "CLASSIC")
    game_length_sec = max(0, int(spectator_data.get("gameLength") or 0))

    return LiveGameLookupResponse(
        source="riot_spectator",
        game_id=game_id,
        region=region.lower(),
        game_mode=game_mode,
        game_length_sec=game_length_sec,
        matched_db_players=matched_db_players,
        notice=None,
        blue=_build_team_slots(blue_raw, "blue"),
        red=_build_team_slots(red_raw, "red"),
    )


def _build_synthetic_fallback(region: str, notice: str) -> LiveGameLookupResponse:
    """Deterministic fallback lobby if cache DB is unavailable."""
    reg = (region or "vn2").strip().lower()
    tag = reg.upper()

    blue_defs = [
        ("TOP", "TOP_FIGHTER", "TOP", "PRIMARY", 3.12),
        ("JUNGLE", "JUNGLE_CONTROL", "JUNGLE", "PRIMARY", 2.95),
        ("MIDDLE", "MID_CARRY", "MIDDLE", "PRIMARY", 3.24),
        ("BOTTOM", "BOTTOM", "BOTTOM", "PRIMARY", 3.01),
        ("UTILITY", "MID_ROAM", "MIDDLE", "AUTOFILL", 2.88),
    ]
    red_defs = [
        ("TOP", "TOP_TANK", "TOP", "PRIMARY", 3.05),
        ("JUNGLE", "JUNGLE_CARRY", "JUNGLE", "PRIMARY", 3.18),
        ("MIDDLE", "MID_ROAM", "MIDDLE", "PRIMARY", 2.92),
        ("BOTTOM", "BOTTOM", "BOTTOM", "PRIMARY", 3.10),
        ("UTILITY", "UTILITY", "UTILITY", "PRIMARY", 2.85),
    ]

    def _make_slots(defs: List[Tuple[str, str, str, str, float]], side: str) -> List[LiveGamePlayerSlot]:
        slots: List[LiveGamePlayerSlot] = []
        for idx, (assigned_role, arch, main_role, status, mmr) in enumerate(defs):
            ratios = dict(DEFAULT_ROLE_RATIOS_BY_ROLE[main_role])
            slots.append(
                LiveGamePlayerSlot(
                    puuid=f"fallback_{reg}_{side}_{idx + 1}",
                    name=f"{tag} Sample {side.title()} {idx + 1}#{tag}",
                    base_mmr=mmr,
                    main_archetype=arch,
                    main_role=main_role,
                    assigned_role=assigned_role,
                    role_status=status,
                    past_role_ratios=ratios,
                )
            )
        return slots

    return LiveGameLookupResponse(
        source="fallback_sample",
        game_id=f"{tag}_FALLBACK_001",
        region=reg,
        game_mode="CLASSIC",
        game_length_sec=180,
        matched_db_players=0,
        notice=notice,
        blue=_make_slots(blue_defs, "blue"),
        red=_make_slots(red_defs, "red"),
    )


def _build_db_fallback_lobby(region: str, notice: str) -> LiveGameLookupResponse:
    """
    Build a realistic 5v5 fallback payload from `opgg_vip_cache.db` conforming
    strictly to `V2_CONTRACT.md` so Draft Simulator never breaks on API errors.
    """
    reg = (region or "vn2").strip().lower()
    if not CACHE_DB_PATH.exists():
        return _build_synthetic_fallback(reg, notice)

    try:
        with get_cache_readonly_conn() as conn:
            ms = conn.execute(
                """
                SELECT match_id, region, game_duration_minutes
                FROM match_summaries
                WHERE region = ? AND (blue_autofill_count + red_autofill_count) >= 1
                ORDER BY game_creation DESC
                LIMIT 1
                """,
                (reg,),
            ).fetchone()
            if ms is None:
                ms = conn.execute(
                    """
                    SELECT match_id, region, game_duration_minutes
                    FROM match_summaries
                    ORDER BY game_creation DESC
                    LIMIT 1
                    """
                ).fetchone()
            if ms is None:
                return _build_synthetic_fallback(reg, notice)

            rows = conn.execute(
                """
                SELECT
                    m.puuid, m.team_id, m.team_position, m.base_mmr,
                    m.main_role, m.main_archetype, m.role_status, m.region,
                    p.current_main_archetype, p.current_main_role, p.role_distribution_json,
                    i.game_name, i.tag_line
                FROM mat_match_participants_enriched m
                LEFT JOIN player_profiles_agg p ON p.puuid = m.puuid
                LEFT JOIN player_identities i ON i.puuid = m.puuid
                WHERE m.match_id = ?
                """,
                (ms["match_id"],),
            ).fetchall()

        blue: List[LiveGamePlayerSlot] = []
        red: List[LiveGamePlayerSlot] = []
        for r in rows:
            assigned_role = str(r["team_position"] or "MIDDLE").upper()
            main_role = str(r["main_role"] or r["current_main_role"] or assigned_role).upper()
            main_archetype = str(
                r["main_archetype"]
                or r["current_main_archetype"]
                or ROLE_DEFAULT_ARCHETYPE.get(main_role, "MID_CARRY")
            ).upper()
            ratios = _parse_role_ratios(r["role_distribution_json"], main_role)
            slot = LiveGamePlayerSlot(
                puuid=str(r["puuid"]),
                name=format_player_alias(r["puuid"], r["region"], r["game_name"], r["tag_line"]),
                base_mmr=round(float(r["base_mmr"]), 3),
                main_archetype=main_archetype,
                main_role=main_role,
                assigned_role=assigned_role,
                role_status=str(r["role_status"] or "PRIMARY").upper(),
                past_role_ratios=ratios,
            )
            if int(r["team_id"]) == 100:
                blue.append(slot)
            else:
                red.append(slot)

        if len(blue) != 5 or len(red) != 5:
            return _build_synthetic_fallback(reg, notice)

        blue.sort(key=lambda s: ROLE_ORDER.get(s.assigned_role, 99))
        red.sort(key=lambda s: ROLE_ORDER.get(s.assigned_role, 99))
        duration_sec = max(60, int(float(ms["game_duration_minutes"] or 25.0) * 60))

        return LiveGameLookupResponse(
            source="fallback_sample",
            game_id=str(ms["match_id"]),
            region=str(ms["region"]).lower(),
            game_mode="CLASSIC",
            game_length_sec=duration_sec,
            matched_db_players=10,
            notice=notice,
            blue=blue,
            red=red,
        )
    except Exception as exc:
        logger.warning("DB fallback query failed (%s); returning synthetic fallback.", exc)
        return _build_synthetic_fallback(reg, notice)


# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------
@router.get("/live-game/lookup", response_model=LiveGameLookupResponse)
def lookup_live_game(
    region: str = Query(default="vn2", description="vn2 | na1"),
    query: str = Query(default="", description="gameName#tagLine hoặc puuid"),
) -> LiveGameLookupResponse:
    """
    Lookup an active live match via Riot Spectator-v5 and enrich all 10 players
    with `player_profiles_agg` for Draft Simulator.

    If RIOT_API_KEY is missing/expired, rate-limited, or the player is not in an
    active game, returns HTTP 200 with a V2_CONTRACT-compliant `fallback_sample`
    lobby so the frontend never receives HTTP 500.
    """
    reg = (region or "vn2").strip().lower()
    if reg not in ("vn2", "na1"):
        reg = "vn2"
    q = (query or "").strip()

    if not q:
        return _build_db_fallback_lobby(
            reg,
            notice="Chưa nhập Riot ID hoặc PUUID — đang nạp trận mẫu (fallback) chuẩn V2_CONTRACT.md.",
        )

    try:
        _, spectator_data = riot_client.lookup_live_game(query=q, region=reg)
        return _build_live_game_response_from_spectator(spectator_data=spectator_data, region=reg)
    except RiotAuthError as exc:
        logger.info("Live game lookup auth fallback (%s): %s", reg, exc)
        return _build_db_fallback_lobby(
            reg,
            notice="RIOT_API_KEY hết hạn hoặc chưa cấu hình — đang nạp trận mẫu (fallback) chuẩn V2_CONTRACT.md.",
        )
    except RiotNotFoundError as exc:
        logger.info("Live game lookup 404 fallback (%s, query=%s): %s", reg, q[:24], exc)
        return _build_db_fallback_lobby(
            reg,
            notice=f"Người chơi '{q}' hiện không ở trong trận đấu (Spectator-v5 404) — đang nạp trận mẫu (fallback).",
        )
    except RiotRateLimitError as exc:
        logger.warning("Live game lookup 429 fallback: %s", exc)
        return _build_db_fallback_lobby(
            reg,
            notice="Riot API đang giới hạn tần suất (429) — đang nạp trận mẫu (fallback) chuẩn V2_CONTRACT.md.",
        )
    except (RiotAPIError, Exception) as exc:
        logger.warning("Live game lookup error fallback: %s", exc)
        return _build_db_fallback_lobby(
            reg,
            notice=f"Không thể kết nối Riot Spectator-v5 ({type(exc).__name__}) — đang nạp trận mẫu (fallback).",
        )


@router.get("/pipeline/status", response_model=PipelineStatusResponse)
def get_pipeline_status() -> PipelineStatusResponse:
    """Return data freshness and pipeline status per V2_CONTRACT.md."""
    total_matches = 0
    last_updated_at: Optional[str] = None

    if CACHE_DB_PATH.exists():
        try:
            with get_cache_readonly_conn() as conn:
                row = conn.execute(
                    "SELECT COUNT(*) AS cnt, MAX(game_creation) AS max_ts FROM match_summaries"
                ).fetchone()
                if row:
                    total_matches = int(row["cnt"] or 0)
                    max_ts = row["max_ts"]
                    if max_ts:
                        # Riot gameCreation is in milliseconds
                        ts_sec = float(max_ts) / 1000.0 if float(max_ts) > 1e11 else float(max_ts)
                        last_updated_at = datetime.fromtimestamp(ts_sec, tz=timezone.utc).strftime(
                            "%Y-%m-%dT%H:%M:%SZ"
                        )
        except Exception as exc:
            logger.warning("Failed reading pipeline status from cache DB: %s", exc)

    with _pipeline_lock:
        return PipelineStatusResponse(
            last_updated_at=last_updated_at,
            total_matches=total_matches,
            running=bool(_pipeline_state["running"]),
            auto_refresh_enabled=bool(_pipeline_state["auto_refresh_enabled"]),
            next_scheduled_run=_pipeline_state["next_scheduled_run"],
            last_result=_pipeline_state["last_result"],
        )


@router.post("/pipeline/refresh", status_code=202)
def trigger_pipeline_refresh(payload: PipelineRefreshRequest) -> Dict[str, Any]:
    """
    Trigger a safe non-blocking refresh request status per V2_CONTRACT.md.
    Returns 409 if a refresh job is already running.
    """
    with _pipeline_lock:
        if _pipeline_state["running"]:
            raise HTTPException(status_code=409, detail="A pipeline refresh job is already running.")
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        _pipeline_state["last_result"] = {
            "status": "queued_noop_safe_mode",
            "regions": payload.regions,
            "max_new_matches": payload.max_new_matches,
            "rebuild_cache": payload.rebuild_cache,
            "requested_at": now_iso,
            "note": "Protected mode: raw lol_challenger_elo.db is preserved untouched.",
        }
        return {
            "status": "accepted",
            "running": False,
            "last_result": _pipeline_state["last_result"],
        }
