"""
test_model_and_optimizer.py

Unit tests verifying:
  1. ModelService snapshots load properly and match expected parameter invariants (mean(gamma_c) == 1.0).
  2. RoleSwapOptimizer (5! = 120 permutations) ALWAYS returns an assignment with total
     autofill penalty >= (less negative than or equal to) the input assignment across real & synthetic lobbies.
  3. Scoring & DDragon normalization edge cases.
"""

from __future__ import annotations

import math
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.config import CACHE_DB_PATH
from app.services.model_service import ModelService
from app.services.optimizer import RoleSwapOptimizer
from app.services.scoring import (
    compute_match_tags,
    compute_vip_score,
    normalize_ddragon_champion_key,
)


@pytest.fixture(scope="module")
def svc() -> ModelService:
    s = ModelService(CACHE_DB_PATH)
    count = s.load()
    assert count == 12  # 3 regions (pooled, vn2, na1) x 2 granularities x 2 modes
    return s


def test_model_snapshot_invariants(svc: ModelService) -> None:
    for region in ("pooled", "vn2", "na1"):
        for gran in ("8x5", "5x5"):
            for af_only in (True, False):
                snap = svc.get_snapshot(region=region, granularity=gran, autofill_only=af_only)
                gamma_vals = list(snap.gamma.values())
                assert len(gamma_vals) == 5
                assert math.isclose(float(np.mean(gamma_vals)), 1.0, abs_tol=1e-6)
                assert snap.alpha >= 0.0
                # Native role penalty must be 0.0
                _, _, pen = snap.compute_player_penalty(
                    assigned_role="MIDDLE",
                    main_archetype="MID_CARRY",
                    main_role="MIDDLE",
                    role_status="PRIMARY",
                )
                assert pen == 0.0


def test_predict_lobby_math(svc: ModelService) -> None:
    blue = [
        {"base_mmr": 3.0, "main_archetype": "TOP_FIGHTER", "assigned_role": "TOP", "role_status": "PRIMARY"},
        {"base_mmr": 2.4, "main_archetype": "MID_CARRY", "assigned_role": "JUNGLE", "role_status": "AUTOFILL"},
        {"base_mmr": 2.9, "main_archetype": "MID_ROAM", "assigned_role": "MIDDLE", "role_status": "PRIMARY"},
        {"base_mmr": 2.7, "main_archetype": "BOTTOM", "assigned_role": "BOTTOM", "role_status": "PRIMARY"},
        {"base_mmr": 2.2, "main_archetype": "UTILITY", "assigned_role": "UTILITY", "role_status": "PRIMARY"},
    ]
    red = [
        {"base_mmr": 2.8, "main_archetype": "TOP_TANK", "assigned_role": "TOP", "role_status": "PRIMARY"},
        {"base_mmr": 2.8, "main_archetype": "JUNGLE_CONTROL", "assigned_role": "JUNGLE", "role_status": "PRIMARY"},
        {"base_mmr": 2.8, "main_archetype": "MID_CARRY", "assigned_role": "MIDDLE", "role_status": "PRIMARY"},
        {"base_mmr": 2.8, "main_archetype": "BOTTOM", "assigned_role": "BOTTOM", "role_status": "PRIMARY"},
        {"base_mmr": 2.8, "main_archetype": "UTILITY", "assigned_role": "UTILITY", "role_status": "PRIMARY"},
    ]

    res = svc.predict_lobby(blue, red, region="pooled", granularity="8x5", autofill_only=True)
    assert 0.0 < res["blue_win_prob_cosine"] < 1.0
    assert math.isclose(res["blue_win_prob_cosine"] + res["red_win_prob_cosine"], 1.0, abs_tol=1e-4)
    assert res["attribution"]["blue_autofill_logit"] < 0.0
    assert res["attribution"]["red_autofill_logit"] == 0.0
    assert len(res["player_impacts"]) == 10


def test_role_swap_optimizer_strictly_improves_swapped_team(svc: ModelService) -> None:
    optimizer = RoleSwapOptimizer(svc)
    # Two players swapped out of their native roles -> optimizer should swap them back to 0.0 penalty
    team = [
        {"name": "P1", "base_mmr": 2.5, "main_archetype": "TOP_FIGHTER", "assigned_role": "TOP", "role_status": "PRIMARY"},
        {"name": "P2", "base_mmr": 2.5, "main_archetype": "MID_CARRY", "assigned_role": "JUNGLE", "role_status": "AUTOFILL"},
        {"name": "P3", "base_mmr": 2.5, "main_archetype": "JUNGLE_CONTROL", "assigned_role": "MIDDLE", "role_status": "AUTOFILL"},
        {"name": "P4", "base_mmr": 2.5, "main_archetype": "BOTTOM", "assigned_role": "BOTTOM", "role_status": "PRIMARY"},
        {"name": "P5", "base_mmr": 2.5, "main_archetype": "UTILITY", "assigned_role": "UTILITY", "role_status": "PRIMARY"},
    ]
    res = optimizer.optimize_team_roles(team, region="pooled", granularity="8x5", autofill_only=True)
    assert res["current_total_logit_penalty"] < 0.0
    assert res["best_total_logit_penalty"] == 0.0
    assert res["max_win_prob_gain_pct"] > 0.0
    assert res["suggestions"][0]["players_moved"] == 2


def test_role_swap_optimizer_never_worsens_on_real_matches(svc: ModelService) -> None:
    """SPEC.md Phase 4 verification: optimal penalty <= original penalty in 100% of cases."""
    optimizer = RoleSwapOptimizer(svc)
    conn = sqlite3.connect(f"file:{CACHE_DB_PATH.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        mids = [
            r["match_id"]
            for r in conn.execute(
                "SELECT match_id FROM match_summaries WHERE blue_autofill_count >= 1 LIMIT 20"
            ).fetchall()
        ]
        for mid in mids:
            rows = conn.execute(
                """
                SELECT puuid, base_mmr, main_archetype, main_role, team_position, role_status
                FROM mat_match_participants_enriched
                WHERE match_id = ? AND team_id = 100
                """,
                (mid,),
            ).fetchall()
            if len(rows) != 5:
                continue
            team = [
                {
                    "puuid": r["puuid"],
                    "base_mmr": r["base_mmr"],
                    "main_archetype": r["main_archetype"] or "MID_CARRY",
                    "main_role": r["main_role"] or r["team_position"],
                    "assigned_role": r["team_position"],
                    "role_status": r["role_status"] or "PRIMARY",
                }
                for r in rows
            ]
            res = optimizer.optimize_team_roles(team)
            # Penalties are negative; higher (closer to 0) is better
            assert res["best_total_logit_penalty"] >= res["current_total_logit_penalty"] - 1e-6
    finally:
        conn.close()


def test_scoring_and_ddragon_helpers() -> None:
    assert normalize_ddragon_champion_key("FiddleSticks") == "Fiddlesticks"
    assert normalize_ddragon_champion_key("Wukong") == "MonkeyKing"
    assert normalize_ddragon_champion_key("K'Sante") == "KSante"
    assert normalize_ddragon_champion_key("Cho'Gath") == "Chogath"

    score = compute_vip_score(1.2, [0.5, 0.5, 0.5, 0.5, 0.5], [1, 1, 1, 1, 1], win=1)
    assert 0.0 <= score <= 100.0

    tags = compute_match_tags(
        z_v_pre_obj=2.0,
        z_t_roam=1.8,
        z_e_engage=0.0,
        z_r_deficit=0.0,
        team_position="MIDDLE",
        role_status="AUTOFILL",
        win=1,
        sido_score=0.9,
        team_pre_game_win_prob=0.38,
    )
    assert "Pre-Obj Vision God" in tags
    assert "Tempo Catalyst" in tags
    assert "Autofill Survivor" in tags
    assert "Giant Slayer" in tags
