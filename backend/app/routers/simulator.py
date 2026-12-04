"""
simulator.py

Routes:
  - POST /api/v1/simulator/predict
  - POST /api/v1/simulator/optimize-roles
  - GET  /api/v1/simulator/random-match  (convenience endpoint for "Load Random Real Match")
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Query

from app.config import PROJECT_ROOT
from app.db import get_cache_readonly_conn
from app.schemas.simulator import (
    RoleSwapOptimizeRequest,
    RoleSwapOptimizeResponse,
    SimulatorPredictRequest,
    SimulatorPredictResponse,
)
from app.services.model_service import model_service
from app.services.optimizer import RoleSwapOptimizer
from app.services.scoring import format_player_alias

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ROLES  # noqa: E402

router = APIRouter(prefix="/simulator", tags=["Live Lobby Simulator"])

_optimizer = RoleSwapOptimizer(model_service)
ROLE_ORDER = {r: i for i, r in enumerate(ROLES)}


def _enrich_players_from_db(players: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    If any player includes a `puuid` present in `player_profiles_agg`, backfill
    missing `past_role_ratios` or `main_archetype` from the cache DB.
    """
    puuids = [p["puuid"] for p in players if p.get("puuid")]
    if not puuids:
        return players

    placeholders = ",".join(["?"] * len(puuids))
    with get_cache_readonly_conn() as conn:
        rows = conn.execute(
            f"""
            SELECT puuid, current_main_role, current_main_archetype, latest_base_mmr, role_distribution_json
            FROM player_profiles_agg
            WHERE puuid IN ({placeholders})
            """,
            puuids,
        ).fetchall()

    lookup = {str(r["puuid"]): r for r in rows}
    enriched: List[Dict[str, Any]] = []
    for p in players:
        item = dict(p)
        pid = item.get("puuid")
        if pid and pid in lookup:
            r = lookup[pid]
            if not item.get("main_archetype"):
                item["main_archetype"] = str(r["current_main_archetype"])
            if not item.get("main_role"):
                item["main_role"] = str(r["current_main_role"])
            if not item.get("past_role_ratios") and r["role_distribution_json"]:
                dist = json.loads(r["role_distribution_json"])
                item["past_role_ratios"] = {
                    role: float(info.get("share", 0.0)) for role, info in dist.items()
                }
        enriched.append(item)
    return enriched


@router.post("/predict", response_model=SimulatorPredictResponse)
def predict_lobby(payload: SimulatorPredictRequest) -> SimulatorPredictResponse:
    blue_dicts = _enrich_players_from_db([p.model_dump() for p in payload.blue])
    red_dicts = _enrich_players_from_db([p.model_dump() for p in payload.red])

    result = model_service.predict_lobby(
        blue_players=blue_dicts,
        red_players=red_dicts,
        region=payload.region,
        granularity=payload.granularity,
        autofill_only=payload.autofill_only,
    )
    return SimulatorPredictResponse(**result)


@router.post("/optimize-roles", response_model=RoleSwapOptimizeResponse)
def optimize_roles(payload: RoleSwapOptimizeRequest) -> RoleSwapOptimizeResponse:
    team_dicts = _enrich_players_from_db([p.model_dump() for p in payload.team_players])

    result = _optimizer.optimize_team_roles(
        team_players=team_dicts,
        region=payload.region,
        granularity=payload.granularity,
        autofill_only=payload.autofill_only,
        base_logit=payload.base_logit,
        top_k=payload.top_k,
    )
    return RoleSwapOptimizeResponse(**result)


@router.get("/random-match")
def get_random_simulator_match(
    min_autofills: int = Query(default=2, ge=0, le=10),
    region: str = Query(default="all", description="all | pooled | vn2 | na1"),
) -> Dict[str, Any]:
    """
    Return a real high-autofill match formatted directly for the Live Lobby Simulator.
    """
    reg_norm = (region or "all").strip().lower()
    is_all = reg_norm in ("all", "pooled")

    with get_cache_readonly_conn() as conn:
        if is_all:
            ms = conn.execute(
                """
                SELECT match_id, region, blue_win
                FROM match_summaries
                WHERE (blue_autofill_count + red_autofill_count) >= ?
                ORDER BY RANDOM()
                LIMIT 1
                """,
                (min_autofills,),
            ).fetchone()
        else:
            ms = conn.execute(
                """
                SELECT match_id, region, blue_win
                FROM match_summaries
                WHERE region = ? AND (blue_autofill_count + red_autofill_count) >= ?
                ORDER BY RANDOM()
                LIMIT 1
                """,
                (reg_norm, min_autofills),
            ).fetchone()

        if ms is None:
            raise HTTPException(status_code=404, detail="No matching match found for simulator.")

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

    blue: List[Dict[str, Any]] = []
    red: List[Dict[str, Any]] = []
    for r in rows:
        dist = json.loads(r["role_distribution_json"]) if r["role_distribution_json"] else {}
        slot = {
            "puuid": str(r["puuid"]),
            "name": format_player_alias(r["puuid"], r["region"], r["game_name"], r["tag_line"]),
            "base_mmr": round(float(r["base_mmr"]), 3),
            "main_archetype": str(r["main_archetype"] or r["current_main_archetype"] or "MID_CARRY"),
            "main_role": str(r["main_role"] or r["current_main_role"] or r["team_position"]),
            "assigned_role": str(r["team_position"]),
            "role_status": str(r["role_status"] or "PRIMARY"),
            "past_role_ratios": {k: float(v.get("share", 0.0)) for k, v in dist.items()},
        }
        if int(r["team_id"]) == 100:
            blue.append(slot)
        else:
            red.append(slot)

    blue.sort(key=lambda x: ROLE_ORDER.get(x["assigned_role"], 99))
    red.sort(key=lambda x: ROLE_ORDER.get(x["assigned_role"], 99))

    return {
        "match_id": str(ms["match_id"]),
        "region": str(ms["region"]),
        "actual_blue_win": int(ms["blue_win"]),
        "blue": blue,
        "red": red,
    }
