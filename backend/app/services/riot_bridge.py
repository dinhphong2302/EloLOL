"""
riot_bridge.py

Optional Riot Account-v1 identity resolver with strict sliding-window rate limiting
(20 req/s, 100 req/2m) and persistent SQLite caching in `player_identities` (TTL 7 days).
Also provides a 24h-cached Data Dragon version fetcher.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Deque, Dict, Optional

import requests

from app.config import (
    CACHE_DB_PATH,
    DDRAGON_FALLBACK_VERSION,
    IDENTITY_TTL_SECONDS,
    RIOT_API_KEY,
)
from app.db import get_cache_readonly_conn, get_cache_rw_conn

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


class RiotRateLimiter:
    """Thread-safe dual sliding-window rate limiter (20 req/1s, 100 req/120s)."""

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
        self._lock = threading.Lock()

    def acquire(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._short_ts and (now - self._short_ts[0]) >= self.short_window_sec:
                    self._short_ts.popleft()
                while self._long_ts and (now - self._long_ts[0]) >= self.long_window_sec:
                    self._long_ts.popleft()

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
                sleep_for = max(wait_short, wait_long)
                if sleep_for <= 0.0:
                    ts = time.monotonic()
                    self._short_ts.append(ts)
                    self._long_ts.append(ts)
                    return
            time.sleep(sleep_for + 0.02)


class RiotAPIBridge:
    def __init__(self, api_key: str = RIOT_API_KEY) -> None:
        self.api_key = api_key
        self._limiter = RiotRateLimiter()
        self._ddragon_version: Optional[str] = None
        self._ddragon_fetched_at: float = 0.0

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    def get_ddragon_version(self) -> str:
        """Fetch latest Data Dragon version (cached 24h), with offline fallback."""
        now = time.time()
        if self._ddragon_version and (now - self._ddragon_fetched_at) < 86400:
            return self._ddragon_version
        try:
            resp = requests.get(
                "https://ddragon.leagueoflegends.com/api/versions.json",
                timeout=3.0,
            )
            if resp.status_code == 200:
                versions = resp.json()
                if isinstance(versions, list) and versions:
                    self._ddragon_version = str(versions[0])
                    self._ddragon_fetched_at = now
                    return self._ddragon_version
        except Exception:
            pass
        return self._ddragon_version or DDRAGON_FALLBACK_VERSION

    def get_cached_identity(self, puuid: str) -> Optional[Dict[str, Any]]:
        if not CACHE_DB_PATH.exists():
            return None
        with get_cache_readonly_conn() as conn:
            row = conn.execute(
                "SELECT puuid, region, game_name, tag_line, profile_icon_id, resolved_at "
                "FROM player_identities WHERE puuid = ?",
                (puuid,),
            ).fetchone()
            return dict(row) if row else None

    def resolve_identity(
        self,
        puuid: str,
        region: str = "vn2",
        force_refresh: bool = False,
    ) -> Dict[str, Any]:
        """
        Resolve `puuid` -> `gameName#tagLine` via Riot Account-v1 and cache in `player_identities`.
        """
        now_ts = int(time.time())
        cached = self.get_cached_identity(puuid)
        if cached and not force_refresh:
            if (now_ts - int(cached["resolved_at"])) < IDENTITY_TTL_SECONDS:
                return {**cached, "cached": True}

        if not self.api_key:
            raise RuntimeError("RIOT_API_KEY is not configured in backend environment.")

        routing = PLATFORM_TO_ACCOUNT_ROUTING.get(region.lower(), "asia")
        url = f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/by-puuid/{puuid}"

        self._limiter.acquire()
        resp = requests.get(
            url,
            headers={"X-Riot-Token": self.api_key},
            timeout=8.0,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Riot Account-v1 returned HTTP {resp.status_code}: {resp.text[:200]}")

        data = resp.json()
        game_name = data.get("gameName")
        tag_line = data.get("tagLine")

        with get_cache_rw_conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO player_identities
                    (puuid, region, game_name, tag_line, profile_icon_id, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (puuid, region.lower(), game_name, tag_line, None, now_ts),
            )

        return {
            "puuid": puuid,
            "region": region.lower(),
            "game_name": game_name,
            "tag_line": tag_line,
            "profile_icon_id": None,
            "resolved_at": now_ts,
            "cached": False,
        }

    def resolve_by_riot_id(
        self,
        game_name: str,
        tag_line: str,
    ) -> Dict[str, Any]:
        """
        Resolve `gameName#tagLine` -> `puuid` via Riot Account-v1 (tries asia then americas).
        """
        if not self.api_key:
            raise RuntimeError("RIOT_API_KEY is not configured in backend environment.")

        from urllib.parse import quote

        gn_enc = quote(game_name.strip(), safe="")
        tl_enc = quote(tag_line.strip(), safe="")
        last_status = None
        last_text = ""

        for routing in ("asia", "americas"):
            url = f"https://{routing}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{gn_enc}/{tl_enc}"
            self._limiter.acquire()
            resp = requests.get(
                url,
                headers={"X-Riot-Token": self.api_key},
                timeout=8.0,
            )
            last_status = resp.status_code
            last_text = resp.text[:200]
            if resp.status_code == 200:
                data = resp.json()
                return {
                    "puuid": str(data["puuid"]),
                    "game_name": data.get("gameName", game_name),
                    "tag_line": data.get("tagLine", tag_line),
                    "routing": routing,
                }
            if resp.status_code in (401, 403):
                raise RuntimeError(
                    f"Riot API key unauthorized/expired (HTTP {resp.status_code}). Update RIOT_API_KEY in .env."
                )

        raise RuntimeError(f"Riot Account-v1 returned HTTP {last_status}: {last_text}")


riot_bridge = RiotAPIBridge()
