"""
riot_client.py

Data & Riot API client for OP.GG VIP v2:
  1. Reads RIOT_API_KEY from `.env` (via app.config / dotenv).
  2. Resolves PUUID -> `gameName#tagLine` via Riot Account-v1 and persists to
     `player_identities` in `opgg_vip_cache.db` (never touching `lol_challenger_elo.db`).
  3. Enforces mandatory safety limits for batch resolution:
     - Hard cap: MAX_BATCH_PUUIDS = 20 per run (never scans all 5,017 matches).
     - Minimum spacing: MIN_REQUEST_INTERVAL_SEC = 1.2s between live Riot API calls,
       plus sliding-window rate limiting (20 req/1s, 100 req/120s).
  4. Integrates Riot Spectator-v5 (`/lol/spectator/v5/active-games/by-summoner/{puuid}`)
     for Draft Simulator Live Game lookup.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple
from urllib.parse import quote

import requests
from dotenv import load_dotenv

from app.config import (
    CACHE_DB_PATH,
    IDENTITY_TTL_SECONDS,
    PROJECT_ROOT,
    RIOT_API_KEY as CONFIG_RIOT_API_KEY,
)
from app.db import get_cache_readonly_conn, get_cache_rw_conn

logger = logging.getLogger("opgg_vip.riot_client")

# Mandatory safety limits to protect the Riot Development API Key
MAX_BATCH_PUUIDS: int = 20
MIN_REQUEST_INTERVAL_SEC: float = 1.2

PLATFORM_TO_ACCOUNT_ROUTING: Dict[str, str] = {
    "vn2": "asia",
    "sg2": "asia",
    "tw2": "asia",
    "oc1": "asia",
    "kr": "asia",
    "jp1": "asia",
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "euw1": "europe",
    "eun1": "europe",
    "tr1": "europe",
    "ru": "europe",
}

VALID_PLATFORMS = set(PLATFORM_TO_ACCOUNT_ROUTING.keys())


class RiotAPIError(RuntimeError):
    """Base error raised when a Riot API call fails."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class RiotAuthError(RiotAPIError):
    """Raised when RIOT_API_KEY is missing, invalid, or expired (HTTP 401/403)."""


class RiotNotFoundError(RiotAPIError):
    """Raised when the requested Riot account or active game does not exist (HTTP 404)."""


class RiotRateLimitError(RiotAPIError):
    """Raised when Riot API returns HTTP 429."""


class SafeRateLimiter:
    """
    Thread-safe rate limiter enforcing:
      - Minimum spacing between consecutive requests (`min_interval_sec >= 1.2s` by default for batch)
      - Short window: max 20 req / 1.05s
      - Long window: max 100 req / 121.0s
    """

    def __init__(
        self,
        short_limit: int = 20,
        short_window_sec: float = 1.05,
        long_limit: int = 100,
        long_window_sec: float = 121.0,
    ) -> None:
        self.short_limit = short_limit
        self.short_window_sec = short_window_sec
        self.long_limit = long_limit
        self.long_window_sec = long_window_sec
        self._short_ts: Deque[float] = deque()
        self._long_ts: Deque[float] = deque()
        self._last_request_ts: float = 0.0
        self._lock = threading.Lock()

    def acquire(self, min_interval_sec: float = 0.0) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._short_ts and (now - self._short_ts[0]) >= self.short_window_sec:
                    self._short_ts.popleft()
                while self._long_ts and (now - self._long_ts[0]) >= self.long_window_sec:
                    self._long_ts.popleft()

                wait_interval = (
                    (self._last_request_ts + min_interval_sec) - now
                    if (min_interval_sec > 0.0 and self._last_request_ts > 0.0)
                    else 0.0
                )
                wait_short = (
                    self.short_window_sec - (now - self._short_ts[0])
                    if len(self._short_ts) >= self.short_limit
                    else 0.0
                )
                wait_long = (
                    self.long_window_sec - (now - self._long_ts[0])
                    if len(self._long_ts) >= self.long_limit
                    else 0.0
                )
                sleep_for = max(wait_interval, wait_short, wait_long)
                if sleep_for <= 0.0:
                    ts = time.monotonic()
                    self._short_ts.append(ts)
                    self._long_ts.append(ts)
                    self._last_request_ts = ts
                    return
            time.sleep(sleep_for + 0.02)


def load_riot_api_key() -> str:
    """Load RIOT_API_KEY from `.env` (or existing environment), never logging the secret."""
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)
    return (os.getenv("RIOT_API_KEY") or CONFIG_RIOT_API_KEY or "").strip()


class RiotClient:
    """Riot Account-v1 + Spectator-v5 client with SQLite identity caching and safety limits."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout_sec: float = 8.0,
    ) -> None:
        self._api_key_override = api_key
        self.timeout_sec = timeout_sec
        self._limiter = SafeRateLimiter()
        self._session = requests.Session()

    @property
    def api_key(self) -> str:
        if self._api_key_override is not None:
            return self._api_key_override.strip()
        return load_riot_api_key()

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    def _require_key(self) -> str:
        key = self.api_key
        if not key:
            raise RiotAuthError(
                "RIOT_API_KEY is not configured in .env.",
                status_code=401,
            )
        return key

    def _get_json(self, url: str, min_interval_sec: float = 0.0) -> Dict[str, Any]:
        key = self._require_key()
        self._limiter.acquire(min_interval_sec=min_interval_sec)
        try:
            resp = self._session.get(
                url,
                headers={"X-Riot-Token": key},
                timeout=self.timeout_sec,
            )
        except requests.RequestException as exc:
            raise RiotAPIError(f"Network error calling Riot API: {exc}") from exc

        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (401, 403):
            raise RiotAuthError(
                f"RIOT_API_KEY expired or unauthorized (HTTP {resp.status_code}).",
                status_code=resp.status_code,
            )
        if resp.status_code == 404:
            raise RiotNotFoundError(
                f"Riot resource not found (HTTP 404).",
                status_code=404,
            )
        if resp.status_code == 429:
            retry_after = resp.headers.get("Retry-After", "unknown")
            raise RiotRateLimitError(
                f"Riot API rate limit exceeded (HTTP 429, Retry-After={retry_after}).",
                status_code=429,
            )
        raise RiotAPIError(
            f"Riot API returned HTTP {resp.status_code}: {resp.text[:200]}",
            status_code=resp.status_code,
        )

    # ------------------------------------------------------------------
    # Cache helpers (`player_identities` table in `opgg_vip_cache.db`)
    # ------------------------------------------------------------------
    def _ensure_identities_table(self) -> None:
        with get_cache_rw_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS player_identities (
                    puuid            TEXT PRIMARY KEY,
                    region           TEXT NOT NULL,
                    game_name        TEXT,
                    tag_line         TEXT,
                    profile_icon_id  INTEGER,
                    resolved_at      INTEGER NOT NULL
                )
                """
            )

    def get_cached_identity(self, puuid: str) -> Optional[Dict[str, Any]]:
        if not CACHE_DB_PATH.exists():
            return None
        with get_cache_readonly_conn() as conn:
            row = conn.execute(
                """
                SELECT puuid, region, game_name, tag_line, profile_icon_id, resolved_at
                FROM player_identities
                WHERE puuid = ?
                """,
                (puuid,),
            ).fetchone()
            return dict(row) if row else None

    def save_identity(
        self,
        puuid: str,
        region: str,
        game_name: Optional[str],
        tag_line: Optional[str],
        profile_icon_id: Optional[int] = None,
        resolved_at: Optional[int] = None,
    ) -> Dict[str, Any]:
        ts = int(resolved_at or time.time())
        reg = (region or "vn2").strip().lower()
        self._ensure_identities_table()
        with get_cache_rw_conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO player_identities
                    (puuid, region, game_name, tag_line, profile_icon_id, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (puuid, reg, game_name, tag_line, profile_icon_id, ts),
            )
        return {
            "puuid": puuid,
            "region": reg,
            "game_name": game_name,
            "tag_line": tag_line,
            "riot_id": f"{game_name}#{tag_line}" if game_name and tag_line else (game_name or puuid[:12]),
            "profile_icon_id": profile_icon_id,
            "resolved_at": ts,
        }

    # ------------------------------------------------------------------
    # Riot Account-v1: PUUID <-> gameName#tagLine
    # ------------------------------------------------------------------
    def resolve_puuid_to_riot_id(
        self,
        puuid: str,
        region: str = "vn2",
        force_refresh: bool = False,
        min_interval_sec: float = 0.0,
    ) -> Dict[str, Any]:
        """
        Resolve `puuid` -> `gameName#tagLine` via Riot Account-v1 and persist
        to `player_identities` in `opgg_vip_cache.db`.
        """
        now_ts = int(time.time())
        cached = self.get_cached_identity(puuid)
        if cached and not force_refresh:
            if (now_ts - int(cached["resolved_at"])) < IDENTITY_TTL_SECONDS and cached.get("game_name"):
                gn = cached.get("game_name")
                tl = cached.get("tag_line")
                return {
                    **cached,
                    "riot_id": f"{gn}#{tl}" if gn and tl else (gn or puuid[:12]),
                    "cached": True,
                }

        reg = (region or "vn2").strip().lower()
        routing = PLATFORM_TO_ACCOUNT_ROUTING.get(reg, "asia")
        url = f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/by-puuid/{quote(puuid.strip(), safe='')}"

        data = self._get_json(url, min_interval_sec=min_interval_sec)
        game_name = data.get("gameName")
        tag_line = data.get("tagLine")

        saved = self.save_identity(
            puuid=puuid,
            region=reg,
            game_name=game_name,
            tag_line=tag_line,
            profile_icon_id=None,
            resolved_at=now_ts,
        )
        return {**saved, "cached": False}

    def resolve_riot_id_to_puuid(
        self,
        game_name: str,
        tag_line: str,
        region: str = "vn2",
    ) -> Dict[str, Any]:
        """
        Resolve `gameName#tagLine` -> `puuid` via Riot Account-v1 and cache in `player_identities`.
        """
        reg = (region or "vn2").strip().lower()
        preferred_routing = PLATFORM_TO_ACCOUNT_ROUTING.get(reg, "asia")
        routings: List[str] = [preferred_routing]
        for fallback_r in ("asia", "americas", "europe"):
            if fallback_r not in routings:
                routings.append(fallback_r)

        gn_enc = quote(game_name.strip(), safe="")
        tl_enc = quote(tag_line.strip(), safe="")
        last_err: Optional[Exception] = None

        for routing in routings:
            url = f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{gn_enc}/{tl_enc}"
            try:
                data = self._get_json(url)
                puuid = str(data["puuid"])
                gn = data.get("gameName", game_name.strip())
                tl = data.get("tagLine", tag_line.strip())
                saved = self.save_identity(
                    puuid=puuid,
                    region=reg,
                    game_name=gn,
                    tag_line=tl,
                )
                return {**saved, "routing": routing}
            except RiotNotFoundError as exc:
                last_err = exc
                continue

        if last_err is not None:
            raise last_err
        raise RiotNotFoundError(f"Riot ID '{game_name}#{tag_line}' not found.", status_code=404)

    def resolve_sample_puuids(
        self,
        puuids: Optional[List[Tuple[str, str]]] = None,
        region: str = "all",
        limit: int = MAX_BATCH_PUUIDS,
        min_interval_sec: float = MIN_REQUEST_INTERVAL_SEC,
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """
        Safely resolve a small sample of PUUIDs to real `gameName#tagLine` and store
        them in `player_identities` inside `opgg_vip_cache.db`.

        MANDATORY SAFETY LIMITS:
          - `limit` is strictly clamped to [1, MAX_BATCH_PUUIDS] (max 20 PUUIDs).
          - `min_interval_sec` is strictly clamped to >= 1.2 seconds per Riot request.
          - Stops immediately on HTTP 401/403 (expired key) or HTTP 429 (rate limit).
        """
        safe_limit = max(1, min(int(limit), MAX_BATCH_PUUIDS))
        safe_interval = max(float(min_interval_sec), MIN_REQUEST_INTERVAL_SEC)

        targets: List[Tuple[str, str]]
        if puuids is not None:
            targets = [(str(p), str(r).lower()) for p, r in puuids[:safe_limit]]
        else:
            targets = self._select_sample_puuids_from_cache(region=region, limit=safe_limit, force_refresh=force_refresh)

        resolved: List[Dict[str, Any]] = []
        errors: List[Dict[str, Any]] = []
        api_calls = 0
        cached_hits = 0

        for puuid, reg in targets:
            try:
                item = self.resolve_puuid_to_riot_id(
                    puuid=puuid,
                    region=reg,
                    force_refresh=force_refresh,
                    min_interval_sec=safe_interval,
                )
                if item.get("cached"):
                    cached_hits += 1
                else:
                    api_calls += 1
                resolved.append(item)
            except (RiotAuthError, RiotRateLimitError) as exc:
                errors.append({"puuid": puuid, "region": reg, "error": str(exc), "status_code": exc.status_code})
                logger.warning("Stopping batch resolution early due to Riot API status %s: %s", exc.status_code, exc)
                break
            except RiotAPIError as exc:
                errors.append({"puuid": puuid, "region": reg, "error": str(exc), "status_code": exc.status_code})

        return {
            "requested_limit": limit,
            "enforced_limit": safe_limit,
            "enforced_min_interval_sec": safe_interval,
            "processed": len(resolved) + len(errors),
            "succeeded": len(resolved),
            "failed": len(errors),
            "api_calls": api_calls,
            "cached_hits": cached_hits,
            "resolved": resolved,
            "errors": errors,
        }

    def _select_sample_puuids_from_cache(
        self,
        region: str = "all",
        limit: int = MAX_BATCH_PUUIDS,
        force_refresh: bool = False,
    ) -> List[Tuple[str, str]]:
        """Read at most `limit` (<= 20) top-MMR players from `opgg_vip_cache.db`."""
        safe_limit = max(1, min(int(limit), MAX_BATCH_PUUIDS))
        reg_norm = (region or "all").strip().lower()
        is_all = reg_norm in ("all", "pooled")

        with get_cache_readonly_conn() as conn:
            if force_refresh:
                if is_all:
                    rows = conn.execute(
                        """
                        SELECT puuid, region
                        FROM player_profiles_agg
                        ORDER BY latest_base_mmr DESC
                        LIMIT ?
                        """,
                        (safe_limit,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT puuid, region
                        FROM player_profiles_agg
                        WHERE region = ?
                        ORDER BY latest_base_mmr DESC
                        LIMIT ?
                        """,
                        (reg_norm, safe_limit),
                    ).fetchall()
            else:
                if is_all:
                    rows = conn.execute(
                        """
                        SELECT p.puuid, p.region
                        FROM player_profiles_agg p
                        LEFT JOIN player_identities i ON i.puuid = p.puuid
                        WHERE i.puuid IS NULL OR i.game_name IS NULL
                        ORDER BY p.latest_base_mmr DESC
                        LIMIT ?
                        """,
                        (safe_limit,),
                    ).fetchall()
                else:
                    rows = conn.execute(
                        """
                        SELECT p.puuid, p.region
                        FROM player_profiles_agg p
                        LEFT JOIN player_identities i ON i.puuid = p.puuid
                        WHERE p.region = ? AND (i.puuid IS NULL OR i.game_name IS NULL)
                        ORDER BY p.latest_base_mmr DESC
                        LIMIT ?
                        """,
                        (reg_norm, safe_limit),
                    ).fetchall()

        return [(str(r["puuid"]), str(r["region"]).lower()) for r in rows]

    # ------------------------------------------------------------------
    # Riot Spectator-v5: Active Live Game by PUUID
    # ------------------------------------------------------------------
    def get_active_game_by_puuid(self, puuid: str, region: str = "vn2") -> Dict[str, Any]:
        """
        Fetch active live game from Riot Spectator-v5:
          GET https://{platform}.api.riotgames.com/lol/spectator/v5/active-games/by-summoner/{encryptedPUUID}
        """
        platform = (region or "vn2").strip().lower()
        if platform not in VALID_PLATFORMS:
            platform = "vn2"
        url = (
            f"https://{platform}.api.riotgames.com"
            f"/lol/spectator/v5/active-games/by-summoner/{quote(puuid.strip(), safe='')}"
        )
        return self._get_json(url)

    def lookup_live_game(self, query: str, region: str = "vn2") -> Tuple[str, Dict[str, Any]]:
        """
        Accept either `gameName#tagLine` or a raw `puuid`, resolve PUUID if needed,
        and return `(puuid, spectator_v5_payload)`.
        """
        q = (query or "").strip()
        if not q:
            raise RiotNotFoundError("Query must not be empty.", status_code=404)

        reg = (region or "vn2").strip().lower()
        if "#" in q:
            game_name, tag_line = q.split("#", 1)
            acct = self.resolve_riot_id_to_puuid(game_name=game_name, tag_line=tag_line, region=reg)
            puuid = str(acct["puuid"])
        else:
            puuid = q

        game_data = self.get_active_game_by_puuid(puuid=puuid, region=reg)
        return puuid, game_data


riot_client = RiotClient()
