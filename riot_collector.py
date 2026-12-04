"""
riot_collector.py

Collects Ranked Solo/Duo matches (Master, Grandmaster, Challenger) from the
Riot Games API (league-v4, summoner-v4, match-v5 + timeline) with strict
rate-limiting and resume support, ingesting directly into SQLite compatible
with `feature_extraction.sql` and `autofill_cosine_model.py`.
"""

from __future__ import annotations

import argparse
import logging
import math
import os
import sqlite3
import sys
import time
from collections import deque
from pathlib import Path
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

import requests
from dotenv import load_dotenv
from tqdm import tqdm

from autofill_cosine_model import ingest_match_to_db, init_sqlite_db, migrate_sqlite_db

# =============================================================================
# Cluster & Database Configuration
# Automatic platform -> regional routing mapping for multi-region collection.
# =============================================================================
PLATFORM_TO_ROUTING: Dict[str, str] = {
    "vn2": "sea",
    "sg2": "sea",
    "tw2": "sea",
    "oc1": "sea",
    "na1": "americas",
    "br1": "americas",
    "la1": "americas",
    "la2": "americas",
    "euw1": "europe",
    "eun1": "europe",
    "tr1": "europe",
    "ru": "europe",
    "kr": "asia",
    "jp1": "asia",
}

DEFAULT_REGION: str = "vn2"

BASE_DIR: Path = Path(__file__).resolve().parent
DEFAULT_DB_PATH: Path = BASE_DIR / "lol_challenger_elo.db"
SQL_SCHEMA_PATH: Path = BASE_DIR / "feature_extraction.sql"

MIN_GAME_DURATION_SEC: int = 900  # Skip remakes / matches shorter than 15 minutes
RANKED_SOLO_QUEUE_ID: int = 420

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("riot_collector")


# =============================================================================
# 1. Sliding-Window Rate Limiter (Riot Dev Key: 20 req/1s & 100 req/120s)
# =============================================================================
class RiotRateLimiter:
    """
    Enforces Riot Development API key limits using dual sliding windows:
      - Short window : 20 requests per 1.05 seconds
      - Long window  : 100 requests per 121.0 seconds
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

    def acquire(self) -> None:
        while True:
            now = time.monotonic()

            while self._short_ts and (now - self._short_ts[0]) >= self.short_window_sec:
                self._short_ts.popleft()
            while self._long_ts and (now - self._long_ts[0]) >= self.long_window_sec:
                self._long_ts.popleft()

            wait_short = 0.0
            if len(self._short_ts) >= self.short_limit:
                wait_short = self.short_window_sec - (now - self._short_ts[0])

            wait_long = 0.0
            if len(self._long_ts) >= self.long_limit:
                wait_long = self.long_window_sec - (now - self._long_ts[0])

            sleep_for = max(wait_short, wait_long)
            if sleep_for > 0:
                time.sleep(sleep_for + 0.02)
            else:
                ts = time.monotonic()
                self._short_ts.append(ts)
                self._long_ts.append(ts)
                return


def riot_get(
    url: str,
    session: requests.Session,
    api_key: str,
    limiter: RiotRateLimiter,
    params: Optional[Dict[str, Any]] = None,
    max_retries: int = 5,
    timeout: float = 15.0,
) -> Optional[Any]:
    """
    Perform a rate-limited GET request to the Riot API.
      - Handles HTTP 429 using `Retry-After` header.
      - Handles network errors and HTTP 5xx with exponential backoff.
      - Returns None on HTTP 404 (resource not found).
    """
    headers = {"X-Riot-Token": api_key}

    for attempt in range(max_retries):
        limiter.acquire()
        try:
            resp = session.get(url, headers=headers, params=params, timeout=timeout)
        except requests.RequestException as exc:
            backoff = min(2.0 ** attempt, 30.0)
            logger.warning("Network error (%s). Retrying in %.1fs...", exc, backoff)
            time.sleep(backoff)
            continue

        if resp.status_code == 200:
            return resp.json()

        if resp.status_code == 429:
            retry_after = float(resp.headers.get("Retry-After", "5"))
            logger.warning("HTTP 429 Too Many Requests. Sleeping %.1fs...", retry_after + 0.5)
            time.sleep(retry_after + 0.5)
            continue

        if resp.status_code == 404:
            return None

        if resp.status_code in (401, 403):
            raise RuntimeError(
                f"Riot API authentication failed (HTTP {resp.status_code}). "
                "Please check or regenerate RIOT_API_KEY in your .env file."
            )

        if 500 <= resp.status_code < 600:
            backoff = min(2.0 ** attempt, 30.0)
            logger.warning(
                "HTTP %d from Riot API (%s). Retrying in %.1fs...",
                resp.status_code,
                url,
                backoff,
            )
            time.sleep(backoff)
            continue

        logger.warning("Unexpected HTTP %d for %s: %s", resp.status_code, url, resp.text[:200])
        return None

    logger.error("Exhausted %d retries for URL: %s", max_retries, url)
    return None


# =============================================================================
# 2. SQLite Initialization (Resume-Safe)
# =============================================================================
def ensure_database(db_path: Path) -> sqlite3.Connection:
    """
    Open SQLite database and execute `feature_extraction.sql` only if
    `match_participants` table does not yet exist (preserving data on resume).
    """
    conn = sqlite3.connect(str(db_path))
    conn.create_function(
        "SQRT",
        1,
        lambda x: math.sqrt(max(0.0, float(x))) if x is not None else None,
    )

    cur = conn.cursor()
    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='match_participants'"
    )
    table_exists = cur.fetchone() is not None

    cur.execute(
        "SELECT name FROM sqlite_master WHERE type='view' AND name='vw_player_skill_vectors'"
    )
    view_exists = cur.fetchone() is not None

    if not table_exists:
        logger.info("Initializing database schema from %s...", SQL_SCHEMA_PATH.name)
        init_sqlite_db(conn, SQL_SCHEMA_PATH)
    else:
        migrate_sqlite_db(conn, SQL_SCHEMA_PATH)

    return conn


def get_existing_match_ids(
    conn: sqlite3.Connection,
    region: Optional[str] = None,
) -> Set[str]:
    cur = conn.cursor()
    if region is None:
        cur.execute("SELECT DISTINCT match_id FROM match_participants")
    else:
        cur.execute(
            "SELECT DISTINCT match_id FROM match_participants WHERE LOWER(COALESCE(region, 'vn2')) = ?",
            (region.lower(),),
        )
    return {row[0] for row in cur.fetchall()}


# =============================================================================
# 3. Collection Pipeline: Steps A (league-v4), B (match IDs), C (details+timeline)
# =============================================================================
def fetch_high_elo_players(
    platform: str,
    players_limit: int,
    session: requests.Session,
    api_key: str,
    limiter: RiotRateLimiter,
) -> Tuple[List[str], Dict[str, float]]:
    """
    Step A: Fetch Challenger, Grandmaster, and Master Ranked Solo/Duo entries.
    Resolves missing PUUIDs via summoner-v4 if needed and estimates base_mmr
    from LP (2400.0 + leaguePoints).
    """
    endpoints = [
        ("CHALLENGER", f"https://{platform}.api.riotgames.com/lol/league/v4/challengerleagues/by-queue/RANKED_SOLO_5x5"),
        ("GRANDMASTER", f"https://{platform}.api.riotgames.com/lol/league/v4/grandmasterleagues/by-queue/RANKED_SOLO_5x5"),
        ("MASTER", f"https://{platform}.api.riotgames.com/lol/league/v4/masterleagues/by-queue/RANKED_SOLO_5x5"),
    ]

    puuids: List[str] = []
    seen_puuids: Set[str] = set()
    raw_lp_map: Dict[str, float] = {}

    # Always query all 3 tiers (only 3 API calls total) to build a complete
    # Challenger + Grandmaster + Master LP lookup table.
    for tier_name, url in endpoints:
        logger.info("Step A: Fetching %s league entries (%s)...", tier_name, platform)
        data = riot_get(url, session, api_key, limiter)
        if not data or "entries" not in data:
            logger.warning("No entries returned for %s.", tier_name)
            continue

        entries = sorted(
            data["entries"],
            key=lambda e: int(e.get("leaguePoints", 0)),
            reverse=True,
        )

        for entry in entries:
            puuid = entry.get("puuid")
            lp = float(entry.get("leaguePoints", 0.0))

            if puuid:
                raw_lp_map[puuid] = lp

            if len(puuids) >= players_limit:
                continue

            if not puuid:
                summoner_id = entry.get("summonerId")
                if not summoner_id:
                    continue
                sum_url = f"https://{platform}.api.riotgames.com/lol/summoner/v4/summoners/{summoner_id}"
                sum_data = riot_get(sum_url, session, api_key, limiter)
                if not sum_data or "puuid" not in sum_data:
                    continue
                puuid = sum_data["puuid"]
                raw_lp_map[puuid] = lp

            if puuid in seen_puuids:
                continue

            seen_puuids.add(puuid)
            puuids.append(puuid)

    # Z-score standardize LP across all Master/GM/Challenger players so
    # unknown players cleanly default to 0.0 (mean Master+ rating).
    mmr_lookup: Dict[str, float] = {}
    if raw_lp_map:
        lp_values = list(raw_lp_map.values())
        mean_lp = sum(lp_values) / len(lp_values)
        var_lp = sum((v - mean_lp) ** 2 for v in lp_values) / len(lp_values)
        std_lp = math.sqrt(var_lp) if var_lp > 1e-9 else 1.0
        mmr_lookup = {pid: (lp - mean_lp) / std_lp for pid, lp in raw_lp_map.items()}
        logger.info(
            "Step A complete: %d seed PUUIDs selected | %d total Master+ PUUIDs indexed "
            "into Z-score mmr_lookup (mean LP=%.1f, std LP=%.1f).",
            len(puuids),
            len(mmr_lookup),
            mean_lp,
            std_lp,
        )
    else:
        logger.info("Step A complete: Collected %d unique high-elo PUUIDs.", len(puuids))

    return puuids, mmr_lookup


def collect_new_match_ids(
    region: str,
    puuids: List[str],
    existing_match_ids: Set[str],
    needed_matches: int,
    matches_per_player: int,
    session: requests.Session,
    api_key: str,
    limiter: RiotRateLimiter,
) -> List[str]:
    """
    Step B: For each PUUID, fetch recent Ranked Solo/Duo match IDs (queue=420)
    and immediately filter out match IDs already stored in SQLite.
    """
    new_match_ids: List[str] = []
    queued_set: Set[str] = set()

    logger.info(
        "Step B: Scanning match histories for up to %d players (need ~%d new matches)...",
        len(puuids),
        needed_matches,
    )
    for puuid in tqdm(puuids, desc="Step B: Fetching match IDs", unit="player"):
        if len(new_match_ids) >= needed_matches:
            break

        url = f"https://{region}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids"
        params = {
            "queue": RANKED_SOLO_QUEUE_ID,
            "type": "ranked",
            "start": 0,
            "count": matches_per_player,
        }
        ids = riot_get(url, session, api_key, limiter, params=params)
        if not ids or not isinstance(ids, list):
            continue

        for mid in ids:
            if mid in existing_match_ids or mid in queued_set:
                continue
            queued_set.add(mid)
            new_match_ids.append(mid)
            if len(new_match_ids) >= needed_matches:
                break

    logger.info("Step B complete: Queued %d new unique match IDs.", len(new_match_ids))
    return new_match_ids


def fetch_and_ingest_matches(
    routing_region: str,
    platform_region: str,
    match_ids: List[str],
    conn: sqlite3.Connection,
    base_mmr_map: Dict[str, float],
    session: requests.Session,
    api_key: str,
    limiter: RiotRateLimiter,
) -> Dict[str, int]:
    """
    Step C: Download match-v5 details and timeline JSON for each new match ID,
    skip remakes / short games (< 900s), and ingest into SQLite via
    `ingest_match_to_db` with the corresponding `region` tag.
    """
    stats = {"saved": 0, "skipped_short": 0, "skipped_error": 0}

    logger.info(
        "Step C [%s/%s]: Downloading details & timelines for %d matches...",
        platform_region,
        routing_region,
        len(match_ids),
    )
    pbar = tqdm(match_ids, desc=f"Step C [{platform_region}]: Ingesting", unit="match")

    for mid in pbar:
        detail_url = f"https://{routing_region}.api.riotgames.com/lol/match/v5/matches/{mid}"
        match_json = riot_get(detail_url, session, api_key, limiter)
        if not match_json or "info" not in match_json:
            stats["skipped_error"] += 1
            pbar.set_postfix(stats)
            continue

        info = match_json["info"]
        duration = float(info.get("gameDuration", 0))
        participants = info.get("participants", [])
        if duration < MIN_GAME_DURATION_SEC or len(participants) != 10:
            stats["skipped_short"] += 1
            pbar.set_postfix(stats)
            continue

        timeline_url = f"https://{routing_region}.api.riotgames.com/lol/match/v5/matches/{mid}/timeline"
        timeline_json = riot_get(timeline_url, session, api_key, limiter)

        # Fallback to 0.0 (mean Master+ Z-score for this region) if outside Master+
        match_mmr_map = {
            str(p.get("puuid", "")): base_mmr_map.get(str(p.get("puuid", "")), 0.0)
            for p in participants
        }

        try:
            ingest_match_to_db(
                conn=conn,
                match_json=match_json,
                timeline_json=timeline_json,
                base_mmr_map=match_mmr_map,
                region=platform_region,
            )
            stats["saved"] += 1
        except Exception as exc:
            logger.error("Failed to ingest match %s: %s", mid, exc)
            stats["skipped_error"] += 1

        pbar.set_postfix(stats)

    return stats


# =============================================================================
# 4. CLI Entrypoint
# =============================================================================
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Collect Master/Grandmaster/Challenger Ranked Solo/Duo matches "
            "from Riot API across multiple regions (vn2, na1, euw1, kr, ...) "
            "into SQLite for the Autofill Cosine Elo model."
        )
    )
    parser.add_argument(
        "--region",
        type=str,
        default=DEFAULT_REGION,
        help=(
            f"Server/platform code to collect (default: '{DEFAULT_REGION}'; "
            "supported: vn2, na1, euw1, kr, jp1, eun1, br1, oc1, sg2, tw2). "
            "Automatically maps to Riot regional routing (vn2->sea, na1->americas, euw1->europe)."
        ),
    )
    parser.add_argument(
        "--routing",
        type=str,
        default=None,
        help="Optional explicit override for Riot regional routing (sea, americas, europe, asia).",
    )
    parser.add_argument(
        "--target-matches",
        type=int,
        default=1000,
        help="Target total number of unique matches FOR THIS REGION in SQLite (default: 1000).",
    )
    parser.add_argument(
        "--players-limit",
        type=int,
        default=200,
        help="Maximum number of high-elo players to pull from league-v4 (default: 200).",
    )
    parser.add_argument(
        "--matches-per-player",
        type=int,
        default=20,
        help="Recent Ranked Solo/Duo match IDs fetched per player (default: 20, max: 100).",
    )
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB_PATH,
        help=f"Path to SQLite database file (default: {DEFAULT_DB_PATH.name}).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    platform_region = args.region.strip().lower()
    if args.routing:
        routing_region = args.routing.strip().lower()
    elif platform_region in PLATFORM_TO_ROUTING:
        routing_region = PLATFORM_TO_ROUTING[platform_region]
    else:
        logger.error(
            "Unknown --region '%s'. Supported regions: %s (or pass --routing explicitly).",
            platform_region,
            ", ".join(sorted(PLATFORM_TO_ROUTING.keys())),
        )
        sys.exit(1)

    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("RIOT_API_KEY", "").strip()
    if not api_key or api_key == "RGAPI-your-key-here":
        logger.error(
            "RIOT_API_KEY is missing or still set to the placeholder. "
            "Copy .env.example to .env and insert your valid Riot API key."
        )
        sys.exit(1)

    conn = ensure_database(args.db)
    try:
        region_existing_ids = get_existing_match_ids(conn, region=platform_region)
        all_existing_ids = get_existing_match_ids(conn, region=None)
        already_have_region = len(region_existing_ids)
        logger.info(
            "Region '%s' (routing='%s') | DB '%s': %d matches in '%s' (%d total across all regions). "
            "Target for '%s': %d matches.",
            platform_region,
            routing_region,
            args.db.name,
            already_have_region,
            platform_region,
            len(all_existing_ids),
            platform_region,
            args.target_matches,
        )

        if already_have_region >= args.target_matches:
            logger.info("Target match count for region '%s' already reached. Nothing to collect.", platform_region)
            return

        needed_raw = args.target_matches - already_have_region
        queue_cap = int(math.ceil(needed_raw * 1.15))

        limiter = RiotRateLimiter()
        with requests.Session() as session:
            puuids, base_mmr_map = fetch_high_elo_players(
                platform=platform_region,
                players_limit=args.players_limit,
                session=session,
                api_key=api_key,
                limiter=limiter,
            )
            if not puuids:
                logger.error("No players retrieved from league-v4 (%s). Exiting.", platform_region)
                return

            new_match_ids = collect_new_match_ids(
                region=routing_region,
                puuids=puuids,
                existing_match_ids=all_existing_ids,
                needed_matches=queue_cap,
                matches_per_player=args.matches_per_player,
                session=session,
                api_key=api_key,
                limiter=limiter,
            )
            if not new_match_ids:
                logger.info("No new match IDs found beyond those already in SQLite.")
                return

            stats = fetch_and_ingest_matches(
                routing_region=routing_region,
                platform_region=platform_region,
                match_ids=new_match_ids,
                conn=conn,
                base_mmr_map=base_mmr_map,
                session=session,
                api_key=api_key,
                limiter=limiter,
            )

        total_region_now = len(get_existing_match_ids(conn, region=platform_region))
        total_all_now = len(get_existing_match_ids(conn, region=None))
        logger.info(
            "Collection finished [%s]! Saved: %d | Skipped (<15m/remake): %d | "
            "Skipped (errors): %d | Total in '%s': %d | Total all regions: %d",
            platform_region,
            stats["saved"],
            stats["skipped_short"],
            stats["skipped_error"],
            platform_region,
            total_region_now,
            total_all_now,
        )
    except KeyboardInterrupt:
        total_region_now = len(get_existing_match_ids(conn, region=platform_region))
        logger.warning(
            "Interrupted by user. Progress safely saved (%d matches in '%s'). "
            "Re-run the script to resume.",
            total_region_now,
            platform_region,
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
