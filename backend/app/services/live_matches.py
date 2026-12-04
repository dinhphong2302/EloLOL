"""
live_matches.py

Riot Match-v5 recent 20-match fetcher with persistent SQLite caching in `opgg_vip_cache.db`.
Guarantees:
  - Never modifies `lol_challenger_elo.db` (strictly read-only raw DB).
  - Never exposes `RIOT_API_KEY`.
  - Enforces rate limiting via `riot_client._get_json`.
  - 100% offline-safe fallback: if RIOT_API_KEY is missing/expired, rate-limited, or network
    fails, gracefully falls back to cached/local matches (never HTTP 500).
"""

from __future__ import annotations

import json
import logging
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from scipy.special import expit

from app.config import CACHE_DB_PATH, PROJECT_ROOT
from app.db import get_cache_readonly_conn, get_cache_rw_conn
from app.schemas.match import (
    LaneComparisonItem,
    MatchAttribution,
    MatchDetailResponse,
    MatchParticipantDetail,
    WaterfallStep,
)
from app.schemas.player import PlayerMatchItem
from app.services.model_service import model_service
from app.services.riot_client import RiotAPIError, riot_client
from app.services.scoring import (
    compute_match_tags,
    format_player_alias,
    grade_sido,
    normalize_ddragon_champion_key,
)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ARCHETYPE_TO_ROLE, ROLES, get_archetype  # noqa: E402

logger = logging.getLogger("opgg_vip.live_matches")

# Riot Match-v5 regional routing (note: VN2/SEA uses `sea`, unlike Account-v1 which uses `asia`)
PLATFORM_TO_MATCH_ROUTING: Dict[str, str] = {
    "vn2": "sea",
    "sg2": "sea",
    "tw2": "sea",
    "oc1": "sea",
    "ph2": "sea",
    "th2": "sea",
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

ROLE_ORDER: Dict[str, int] = {r: idx for idx, r in enumerate(ROLES)}
SYNC_TTL_SECONDS: int = 600  # 10 minutes cache for a player's 20-match ID list
MAX_LIVE_MATCHES_FETCH: int = 20
LIVE_FETCH_MIN_INTERVAL_SEC: float = 0.06  # <= 16 req/s (under Riot 20 req/s limit)


def _match_routing_for_region(region: str) -> str:
    return PLATFORM_TO_MATCH_ROUTING.get((region or "vn2").strip().lower(), "sea")


def _region_from_match_id(match_id: str, default_region: str = "vn2") -> str:
    if "_" in match_id:
        prefix = match_id.split("_", 1)[0].strip().lower()
        if prefix in PLATFORM_TO_MATCH_ROUTING:
            return prefix
    return (default_region or "vn2").strip().lower()


def _normalize_position(raw_pos: Optional[str]) -> str:
    pos = (raw_pos or "").strip().upper()
    if pos in ROLES:
        return pos
    if pos == "MID":
        return "MIDDLE"
    if pos in ("ADC", "BOT"):
        return "BOTTOM"
    if pos in ("SUP", "SUPPORT"):
        return "UTILITY"
    return "MIDDLE"


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _ensure_live_cache_tables() -> None:
    if not CACHE_DB_PATH.exists():
        return
    with get_cache_rw_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS live_match_history_sync (
                puuid           TEXT PRIMARY KEY,
                region          TEXT NOT NULL,
                match_ids_json  TEXT NOT NULL,
                synced_at       INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS live_matches_cache (
                match_id        TEXT PRIMARY KEY,
                region          TEXT NOT NULL,
                game_creation   INTEGER NOT NULL,
                payload_json    TEXT NOT NULL,
                fetched_at      INTEGER NOT NULL
            )
            """
        )


def _cache_participant_identities(participants: List[Dict[str, Any]], region: str) -> None:
    """Persist any Riot IDs found inside a Match-v5 payload into `player_identities`."""
    now_ts = int(time.time())
    rows_to_insert: List[Tuple[str, str, str, str, Optional[int], int]] = []
    for p in participants:
        puuid = str(p.get("puuid") or "").strip()
        gn = str(p.get("riotIdGameName") or "").strip()
        tl = str(p.get("riotIdTagline") or "").strip()
        icon_id = p.get("profileIcon")
        if puuid and gn and tl:
            rows_to_insert.append(
                (puuid, region.lower(), gn, tl, int(icon_id) if icon_id is not None else None, now_ts)
            )
    if not rows_to_insert:
        return
    try:
        with get_cache_rw_conn() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO player_identities
                    (puuid, region, game_name, tag_line, profile_icon_id, resolved_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                rows_to_insert,
            )
    except Exception as exc:
        logger.debug("Non-fatal error caching participant identities: %s", exc)


def get_cached_live_match_payload(match_id: str) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Read a cached Match-v5 payload by `match_id` from `live_matches_cache`."""
    if not CACHE_DB_PATH.exists():
        return None
    try:
        with get_cache_readonly_conn() as conn:
            row = conn.execute(
                "SELECT region, payload_json FROM live_matches_cache WHERE match_id = ?",
                (match_id,),
            ).fetchone()
            if row is None:
                return None
            return str(row["region"]), json.loads(row["payload_json"])
    except Exception:
        return None


def fetch_and_cache_single_live_match(
    match_id: str,
    region: Optional[str] = None,
) -> Optional[Tuple[str, Dict[str, Any]]]:
    """Fetch a single Match-v5 payload if not cached, with safe offline fallback."""
    cached = get_cached_live_match_payload(match_id)
    if cached is not None:
        return cached
    if not riot_client.has_api_key:
        return None

    _ensure_live_cache_tables()
    reg = _region_from_match_id(match_id, default_region=region or "vn2")
    routing = _match_routing_for_region(reg)
    url = f"https://{routing}.api.riotgames.com/lol/match/v5/matches/{match_id}"
    try:
        payload = riot_client._get_json(url, min_interval_sec=LIVE_FETCH_MIN_INTERVAL_SEC)
    except RiotAPIError as exc:
        logger.warning("Failed to fetch Match-v5 %s: %s", match_id, exc)
        return None

    info = payload.get("info") or {}
    game_creation = int(info.get("gameCreation") or 0)
    now_ts = int(time.time())
    try:
        with get_cache_rw_conn() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO live_matches_cache
                    (match_id, region, game_creation, payload_json, fetched_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (match_id, reg, game_creation, json.dumps(payload), now_ts),
            )
    except Exception as exc:
        logger.warning("Failed to cache live match %s: %s", match_id, exc)

    _cache_participant_identities(info.get("participants") or [], reg)
    return reg, payload


def sync_recent_live_matches(
    puuid: str,
    region: str,
    count: int = MAX_LIVE_MATCHES_FETCH,
    local_match_ids: Optional[Set[str]] = None,
) -> List[Tuple[str, str, Dict[str, Any]]]:
    """
    Return up to `count` recent live Match-v5 payloads for `puuid` that are NOT in `local_match_ids`.
    Uses `live_match_history_sync` (10m TTL) and `live_matches_cache` (permanent).
    Falls back cleanly to cached matches if Riot API is unavailable.
    """
    if not CACHE_DB_PATH.exists():
        return []

    _ensure_live_cache_tables()
    existing_local = local_match_ids or set()
    cap = max(1, min(int(count), MAX_LIVE_MATCHES_FETCH))
    reg = (region or "vn2").strip().lower()
    now_ts = int(time.time())

    match_ids: List[str] = []
    needs_id_sync = True

    with get_cache_readonly_conn() as conn:
        sync_row = conn.execute(
            "SELECT match_ids_json, synced_at FROM live_match_history_sync WHERE puuid = ?",
            (puuid,),
        ).fetchone()
        if sync_row is not None:
            try:
                match_ids = json.loads(sync_row["match_ids_json"]) or []
            except Exception:
                match_ids = []
            if (now_ts - int(sync_row["synced_at"])) < SYNC_TTL_SECONDS and len(match_ids) >= cap:
                needs_id_sync = False

    if needs_id_sync and riot_client.has_api_key:
        routing = _match_routing_for_region(reg)
        ids_url = (
            f"https://{routing}.api.riotgames.com/lol/match/v5/matches/by-puuid/"
            f"{puuid}/ids?queue=420&count={cap}"
        )
        try:
            fetched_ids = riot_client._get_json(ids_url, min_interval_sec=0.0)
            if isinstance(fetched_ids, list):
                if len(fetched_ids) < cap:
                    # Fallback to all queues if player has fewer than `cap` Ranked Solo games
                    all_url = (
                        f"https://{routing}.api.riotgames.com/lol/match/v5/matches/by-puuid/"
                        f"{puuid}/ids?count={cap}"
                    )
                    try:
                        all_ids = riot_client._get_json(all_url, min_interval_sec=LIVE_FETCH_MIN_INTERVAL_SEC)
                        if isinstance(all_ids, list) and len(all_ids) > len(fetched_ids):
                            fetched_ids = all_ids
                    except RiotAPIError:
                        pass
                match_ids = [str(mid) for mid in fetched_ids[:cap]]
                with get_cache_rw_conn() as conn:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO live_match_history_sync
                            (puuid, region, match_ids_json, synced_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (puuid, reg, json.dumps(match_ids), now_ts),
                    )
        except RiotAPIError as exc:
            logger.warning("Riot Match-v5 ID sync failed for %s (using cache fallback): %s", puuid[:8], exc)

    if not match_ids:
        return []

    target_ids = [mid for mid in match_ids if mid not in existing_local]
    if not target_ids:
        return []

    # Load already-cached payloads in one query
    cached_map: Dict[str, Tuple[str, Dict[str, Any]]] = {}
    placeholders = ",".join("?" for _ in target_ids)
    with get_cache_readonly_conn() as conn:
        rows = conn.execute(
            f"SELECT match_id, region, payload_json FROM live_matches_cache WHERE match_id IN ({placeholders})",
            target_ids,
        ).fetchall()
        for r in rows:
            try:
                cached_map[str(r["match_id"])] = (str(r["region"]), json.loads(r["payload_json"]))
            except Exception:
                continue

    # Fetch missing match payloads from Riot Match-v5 (if API key available)
    if riot_client.has_api_key:
        for mid in target_ids:
            if mid in cached_map:
                continue
            fetched = fetch_and_cache_single_live_match(mid, region=reg)
            if fetched is not None:
                cached_map[mid] = fetched

    results: List[Tuple[str, str, Dict[str, Any]]] = []
    for mid in target_ids:
        if mid in cached_map:
            m_reg, payload = cached_map[mid]
            results.append((mid, m_reg, payload))
    return results


def _compute_live_participant_metrics(
    p: Dict[str, Any],
    duration_min: float,
    team_kills: int,
    team_damage: int,
    main_role: str,
    main_archetype: str,
    role_ratios: Dict[str, float],
    model_region: str,
) -> Dict[str, Any]:
    """Compute standardized metrics + 8x5 autofill penalty from a Riot Match-v5 participant dict."""
    dur = max(duration_min, 1.0)
    kills = int(p.get("kills") or 0)
    deaths = int(p.get("deaths") or 0)
    assists = int(p.get("assists") or 0)
    kda = (kills + assists) / max(1, deaths)
    dpm_deaths = deaths / dur

    challenges = p.get("challenges") or {}
    gpm = float(challenges.get("goldPerMinute") or (float(p.get("goldEarned") or 0) / dur))
    dmg_total = float(p.get("totalDamageDealtToChampions") or 0.0)
    dpm = float(challenges.get("damagePerMinute") or (dmg_total / dur))
    team_dmg_pct = float(
        challenges.get("teamDamagePercentage")
        or (dmg_total / max(1.0, float(team_damage)))
    )
    vspm = float(challenges.get("visionScorePerMinute") or (float(p.get("visionScore") or 0) / dur))
    kp = float(
        challenges.get("killParticipation")
        or ((kills + assists) / max(1, team_kills))
    )
    cs10 = float(challenges.get("laneMinionsFirst10Minutes") or 0.0)
    solo_kills = float(challenges.get("soloKills") or 0.0)

    team_pos = _normalize_position(p.get("teamPosition") or p.get("individualPosition"))
    champ_name = str(p.get("championName") or "Unknown")
    archetype = get_archetype(team_pos, champ_name)

    # Role status relative to player's main role & historical role ratios
    ratio_for_role = float(role_ratios.get(team_pos, 0.0))
    if team_pos == main_role:
        role_status = "PRIMARY"
    elif ratio_for_role >= 0.15:
        role_status = "SECONDARY"
    else:
        role_status = "AUTOFILL"
    is_autofill = 1 if role_status == "AUTOFILL" else 0

    snap = model_service.get_snapshot(region=model_region, granularity="8x5", autofill_only=True)
    cos_sim, _, af_penalty = snap.compute_player_penalty(
        assigned_role=team_pos,
        main_archetype=main_archetype,
        main_role=main_role,
        role_status=role_status,
    )

    # Lightweight proxy SIDO & VIP score (since Match-v5 summary has no timeline frames)
    z_v = _clamp((vspm - 1.1) / 0.55, -2.5, 2.5)
    z_t = _clamp((kp - 0.52) / 0.16, -2.5, 2.5)
    z_e = _clamp((team_dmg_pct - 0.20) / 0.08, -2.5, 2.5)
    z_r = _clamp((kda - 3.0) / 2.2 - (dpm_deaths - 0.18) * 3.0, -2.5, 2.5)
    sido_score = 0.25 * (z_v + z_t + z_e + z_r)

    win = 1 if p.get("win") else 0
    raw_vip = 52.0 + sido_score * 16.0 + (6.0 if win else -4.0) + _clamp((kda - 2.5) * 2.5, -10.0, 15.0)
    vip_score = _clamp(raw_vip, 15.0, 99.0)

    return {
        "team_position": team_pos,
        "champion_name": champ_name,
        "ddragon_key": normalize_ddragon_champion_key(champ_name),
        "archetype": archetype,
        "win": win,
        "kda": round(kda, 2),
        "deaths_per_minute": round(dpm_deaths, 3),
        "gold_per_minute": round(gpm, 1),
        "damage_per_minute": round(dpm, 1),
        "team_damage_percentage": round(team_dmg_pct, 4),
        "vision_score_per_minute": round(vspm, 2),
        "kill_participation": round(kp, 4),
        "lane_minions_first_10_min": round(cs10, 1),
        "solo_kills": round(solo_kills, 1),
        "z_v": round(z_v, 3),
        "z_t": round(z_t, 3),
        "z_e": round(z_e, 3),
        "z_r": round(z_r, 3),
        "sido_score": round(sido_score, 3),
        "vip_score": round(vip_score, 1),
        "role_status": role_status,
        "is_autofill": is_autofill,
        "cosine_sim_8x5": round(float(cos_sim), 4),
        "autofill_logit_penalty": round(float(af_penalty), 4),
    }


def _parse_role_ratios(role_dist_json: Optional[str]) -> Dict[str, float]:
    if not role_dist_json:
        return {}
    try:
        raw = json.loads(role_dist_json)
        out: Dict[str, float] = {}
        for k, v in raw.items():
            if isinstance(v, dict):
                out[k] = float(v.get("share", 0.0))
            elif isinstance(v, (int, float)):
                out[k] = float(v)
        return out
    except Exception:
        return {}


def build_player_match_item_from_riot(
    match_id: str,
    region: str,
    payload: Dict[str, Any],
    puuid: str,
    player_profile: Dict[str, Any],
) -> Optional[PlayerMatchItem]:
    """Convert a Riot Match-v5 payload into a `PlayerMatchItem` for `puuid`."""
    info = payload.get("info") or {}
    participants = info.get("participants") or []
    target_p = next((p for p in participants if str(p.get("puuid")) == puuid), None)
    if target_p is None:
        return None

    team_id = int(target_p.get("teamId") or 100)
    duration_sec = float(info.get("gameDuration") or 1500.0)
    # Handle older Riot timestamps where gameDuration might be in ms
    if duration_sec > 10000:
        duration_sec = duration_sec / 1000.0
    duration_min = max(duration_sec / 60.0, 1.0)
    game_creation = int(info.get("gameCreation") or 0)

    teammates = [p for p in participants if int(p.get("teamId") or 0) == team_id]
    team_kills = sum(int(x.get("kills") or 0) for x in teammates)
    team_damage = sum(int(x.get("totalDamageDealtToChampions") or 0) for x in teammates)

    main_role = str(player_profile.get("current_main_role") or "MIDDLE")
    main_arch = str(player_profile.get("current_main_archetype") or "MID_CARRY")
    base_mmr = float(player_profile.get("latest_base_mmr") or 0.0)
    role_ratios = _parse_role_ratios(player_profile.get("role_distribution_json"))
    model_region = region if region in ("vn2", "na1") else "pooled"

    m = _compute_live_participant_metrics(
        p=target_p,
        duration_min=duration_min,
        team_kills=team_kills,
        team_damage=team_damage,
        main_role=main_role,
        main_archetype=main_arch,
        role_ratios=role_ratios,
        model_region=model_region,
    )

    team_prob = float(expit(m["autofill_logit_penalty"]))
    tags = compute_match_tags(
        z_v_pre_obj=m["z_v"],
        z_t_roam=m["z_t"],
        z_e_engage=m["z_e"],
        z_r_deficit=m["z_r"],
        team_position=m["team_position"],
        role_status=m["role_status"],
        win=m["win"],
        sido_score=m["sido_score"],
        team_pre_game_win_prob=team_prob,
    )

    return PlayerMatchItem(
        match_id=match_id,
        region=region,
        game_creation=game_creation,
        game_duration_minutes=round(duration_min, 2),
        team_id=team_id,
        win=m["win"],
        team_position=m["team_position"],
        champion_name=m["champion_name"],
        ddragon_key=m["ddragon_key"],
        archetype=m["archetype"],
        base_mmr=round(base_mmr, 3),
        kda=m["kda"],
        deaths_per_minute=m["deaths_per_minute"],
        gold_per_minute=m["gold_per_minute"],
        damage_per_minute=m["damage_per_minute"],
        team_damage_percentage=m["team_damage_percentage"],
        vision_score_per_minute=m["vision_score_per_minute"],
        kill_participation=m["kill_participation"],
        lane_minions_first_10_min=m["lane_minions_first_10_min"],
        solo_kills=m["solo_kills"],
        sido_score=m["sido_score"],
        sido_grade=grade_sido(m["sido_score"]),
        vip_score=m["vip_score"],
        badge=None,
        main_role=main_role,
        main_archetype=main_arch,
        role_status=m["role_status"],
        is_autofill=m["is_autofill"],
        cosine_sim_8x5=m["cosine_sim_8x5"],
        autofill_logit_penalty=m["autofill_logit_penalty"],
        team_pre_game_win_prob=round(team_prob, 4),
        is_upset=0,
        tags=tags,
    )


def build_match_detail_from_riot(
    match_id: str,
    region: str,
    payload: Dict[str, Any],
) -> MatchDetailResponse:
    """Convert a cached Riot Match-v5 payload into a complete `MatchDetailResponse`."""
    info = payload.get("info") or {}
    participants = info.get("participants") or []
    duration_sec = float(info.get("gameDuration") or 1500.0)
    if duration_sec > 10000:
        duration_sec = duration_sec / 1000.0
    duration_min = max(duration_sec / 60.0, 1.0)
    game_creation = int(info.get("gameCreation") or 0)

    # Enrich participants with local `player_profiles_agg` if present in our Challenger DB
    puuids = [str(p.get("puuid") or "") for p in participants if p.get("puuid")]
    db_profiles: Dict[str, Dict[str, Any]] = {}
    if puuids and CACHE_DB_PATH.exists():
        placeholders = ",".join("?" for _ in puuids)
        with get_cache_readonly_conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM player_profiles_agg WHERE puuid IN ({placeholders})",
                puuids,
            ).fetchall()
            for r in rows:
                db_profiles[str(r["puuid"])] = dict(r)

    team_kills = {
        100: sum(int(p.get("kills") or 0) for p in participants if int(p.get("teamId") or 0) == 100),
        200: sum(int(p.get("kills") or 0) for p in participants if int(p.get("teamId") or 0) == 200),
    }
    team_dmg = {
        100: sum(int(p.get("totalDamageDealtToChampions") or 0) for p in participants if int(p.get("teamId") or 0) == 100),
        200: sum(int(p.get("totalDamageDealtToChampions") or 0) for p in participants if int(p.get("teamId") or 0) == 200),
    }

    model_region = region if region in ("vn2", "na1") else "pooled"
    snap = model_service.get_snapshot(region=model_region, granularity="8x5", autofill_only=True)

    blue_team: List[MatchParticipantDetail] = []
    red_team: List[MatchParticipantDetail] = []
    blue_by_role: Dict[str, MatchParticipantDetail] = {}
    red_by_role: Dict[str, MatchParticipantDetail] = {}

    for p in participants:
        tid = int(p.get("teamId") or 100)
        p_puuid = str(p.get("puuid") or "")
        prof = db_profiles.get(p_puuid) or {}
        pos = _normalize_position(p.get("teamPosition") or p.get("individualPosition"))
        champ = str(p.get("championName") or "Unknown")
        arch = get_archetype(pos, champ)

        main_role = str(prof.get("current_main_role") or pos)
        main_arch = str(prof.get("current_main_archetype") or arch)
        base_mmr = float(prof.get("latest_base_mmr") or 0.0)
        past_games = int(prof.get("total_games") or 0)
        role_ratios = _parse_role_ratios(prof.get("role_distribution_json"))

        m = _compute_live_participant_metrics(
            p=p,
            duration_min=duration_min,
            team_kills=team_kills.get(tid, 1),
            team_damage=team_dmg.get(tid, 1),
            main_role=main_role,
            main_archetype=main_arch,
            role_ratios=role_ratios,
            model_region=model_region,
        )

        gn = p.get("riotIdGameName")
        tl = p.get("riotIdTagline")
        display_name = format_player_alias(p_puuid, region, gn, tl)

        detail = MatchParticipantDetail(
            puuid=p_puuid,
            display_name=display_name,
            team_id=tid,
            win=m["win"],
            team_position=m["team_position"],
            champion_name=m["champion_name"],
            ddragon_key=m["ddragon_key"],
            archetype=m["archetype"],
            base_mmr=round(base_mmr, 3),
            kda=m["kda"],
            deaths_per_minute=m["deaths_per_minute"],
            gold_per_minute=m["gold_per_minute"],
            damage_per_minute=m["damage_per_minute"],
            team_damage_percentage=m["team_damage_percentage"],
            vision_score_per_minute=m["vision_score_per_minute"],
            kill_participation=m["kill_participation"],
            lane_minions_first_10_min=m["lane_minions_first_10_min"],
            solo_kills=m["solo_kills"],
            s1_laning_trade=m["z_r"],
            s2_macro_objective=m["z_e"],
            s3_roaming_tempo=m["z_t"],
            s4_vision_engage=m["z_v"],
            s5_teamfight_survival=m["z_r"],
            v_pre_obj=m["vision_score_per_minute"],
            t_roam=m["kill_participation"],
            e_engage=m["team_damage_percentage"],
            r_deficit=m["kda"],
            z_v_pre_obj=m["z_v"],
            z_t_roam=m["z_t"],
            z_e_engage=m["z_e"],
            z_r_deficit=m["z_r"],
            sido_score=m["sido_score"],
            sido_grade=grade_sido(m["sido_score"]),
            vip_score=m["vip_score"],
            badge=None,
            main_role=main_role,
            main_archetype=main_arch,
            past_games_count=past_games,
            past_role_ratio=role_ratios.get(m["team_position"]),
            role_status=m["role_status"],
            is_autofill=m["is_autofill"],
            cosine_sim_8x5=m["cosine_sim_8x5"],
            autofill_logit_penalty=m["autofill_logit_penalty"],
            tags=[],
        )
        if tid == 100:
            blue_team.append(detail)
            blue_by_role[m["team_position"]] = detail
        else:
            red_team.append(detail)
            red_by_role[m["team_position"]] = detail

    blue_team.sort(key=lambda x: ROLE_ORDER.get(x.team_position, 99))
    red_team.sort(key=lambda x: ROLE_ORDER.get(x.team_position, 99))

    blue_win = 1 if (blue_team and blue_team[0].win == 1) else 0
    win_team = blue_team if blue_win == 1 else red_team
    lose_team = red_team if blue_win == 1 else blue_team

    mvp_puuid: Optional[str] = None
    ace_puuid: Optional[str] = None
    if win_team:
        mvp = max(win_team, key=lambda x: x.vip_score)
        mvp.badge = "MVP"
        mvp_puuid = mvp.puuid
    if lose_team:
        ace = max(lose_team, key=lambda x: x.vip_score)
        ace.badge = "ACE"
        ace_puuid = ace.puuid

    blue_avg_mmr = sum(x.base_mmr for x in blue_team) / max(1, len(blue_team))
    red_avg_mmr = sum(x.base_mmr for x in red_team) / max(1, len(red_team))
    mmr_diff = blue_avg_mmr - red_avg_mmr

    b_blue_logit = float(snap.b_blue)
    mmr_diff_logit = float(snap.w_mmr) * mmr_diff
    blue_af_logit = sum(x.autofill_logit_penalty for x in blue_team)
    red_af_logit = sum(x.autofill_logit_penalty for x in red_team)
    net_af_logit = blue_af_logit - red_af_logit
    base_logit = b_blue_logit + mmr_diff_logit
    total_logit = base_logit + net_af_logit

    blue_prob_base = float(expit(base_logit))
    blue_prob_cosine = float(expit(total_logit))
    is_upset = 1 if ((blue_win == 1 and blue_prob_cosine < 0.45) or (blue_win == 0 and blue_prob_cosine > 0.55)) else 0

    c1 = b_blue_logit
    c2 = c1 + mmr_diff_logit
    c3 = c2 + blue_af_logit
    c4 = c3 - red_af_logit
    waterfall = [
        WaterfallStep(
            label="Blue Side Prior",
            logit_delta=round(b_blue_logit, 4),
            cumulative_logit=round(c1, 4),
            cumulative_blue_prob=round(float(expit(c1)), 4),
        ),
        WaterfallStep(
            label="Team MMR Diff",
            logit_delta=round(mmr_diff_logit, 4),
            cumulative_logit=round(c2, 4),
            cumulative_blue_prob=round(float(expit(c2)), 4),
        ),
        WaterfallStep(
            label="Blue Autofill Penalty",
            logit_delta=round(blue_af_logit, 4),
            cumulative_logit=round(c3, 4),
            cumulative_blue_prob=round(float(expit(c3)), 4),
        ),
        WaterfallStep(
            label="Red Autofill Penalty",
            logit_delta=round(-red_af_logit, 4),
            cumulative_logit=round(c4, 4),
            cumulative_blue_prob=round(float(expit(c4)), 4),
        ),
    ]

    lane_diffs: List[LaneComparisonItem] = []
    for role in ROLES:
        bp = blue_by_role.get(role)
        rp = red_by_role.get(role)
        lane_diffs.append(
            LaneComparisonItem(
                role=role,
                blue_puuid=bp.puuid if bp else None,
                red_puuid=rp.puuid if rp else None,
                blue_champion=bp.champion_name if bp else None,
                red_champion=rp.champion_name if rp else None,
                sido_diff=round((bp.sido_score if bp else 0.0) - (rp.sido_score if rp else 0.0), 3),
                z_v_pre_obj_diff=round((bp.z_v_pre_obj if bp else 0.0) - (rp.z_v_pre_obj if rp else 0.0), 3),
                z_t_roam_diff=round((bp.z_t_roam if bp else 0.0) - (rp.z_t_roam if rp else 0.0), 3),
                z_e_engage_diff=round((bp.z_e_engage if bp else 0.0) - (rp.z_e_engage if rp else 0.0), 3),
                z_r_deficit_diff=round((bp.z_r_deficit if bp else 0.0) - (rp.z_r_deficit if rp else 0.0), 3),
                s1_diff=round((bp.s1_laning_trade if bp else 0.0) - (rp.s1_laning_trade if rp else 0.0), 3),
                s2_diff=round((bp.s2_macro_objective if bp else 0.0) - (rp.s2_macro_objective if rp else 0.0), 3),
                s3_diff=round((bp.s3_roaming_tempo if bp else 0.0) - (rp.s3_roaming_tempo if rp else 0.0), 3),
                s4_diff=round((bp.s4_vision_engage if bp else 0.0) - (rp.s4_vision_engage if rp else 0.0), 3),
                s5_diff=round((bp.s5_teamfight_survival if bp else 0.0) - (rp.s5_teamfight_survival if rp else 0.0), 3),
                vip_score_diff=round((bp.vip_score if bp else 0.0) - (rp.vip_score if rp else 0.0), 1),
            )
        )

    return MatchDetailResponse(
        match_id=match_id,
        region=region,
        game_creation=game_creation,
        game_duration_minutes=round(duration_min, 2),
        blue_win=blue_win,
        blue_avg_mmr=round(blue_avg_mmr, 3),
        red_avg_mmr=round(red_avg_mmr, 3),
        mmr_diff=round(mmr_diff, 3),
        blue_autofill_count=sum(x.is_autofill for x in blue_team),
        red_autofill_count=sum(x.is_autofill for x in red_team),
        is_upset=is_upset,
        mvp_puuid=mvp_puuid,
        ace_puuid=ace_puuid,
        attribution=MatchAttribution(
            b_blue_logit=round(b_blue_logit, 4),
            mmr_diff_logit=round(mmr_diff_logit, 4),
            blue_autofill_logit=round(blue_af_logit, 4),
            red_autofill_logit=round(red_af_logit, 4),
            net_autofill_logit=round(net_af_logit, 4),
            total_logit=round(total_logit, 4),
            blue_win_prob_base=round(blue_prob_base, 4),
            blue_win_prob_cosine=round(blue_prob_cosine, 4),
            red_win_prob_cosine=round(1.0 - blue_prob_cosine, 4),
            waterfall=waterfall,
        ),
        blue_team=blue_team,
        red_team=red_team,
        lane_diffs=lane_diffs,
    )
