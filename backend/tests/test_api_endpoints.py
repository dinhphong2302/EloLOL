"""
test_api_endpoints.py

Contract & latency tests for all OP.GG VIP FastAPI endpoints on real materialized data.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    with TestClient(app) as c:
        yield c


def test_health(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["cache_db_exists"] is True
    assert body["model_snapshots_loaded"] is True


def test_overview_and_search(client: TestClient) -> None:
    r = client.get("/api/v1/overview?region=all")
    assert r.status_code == 200
    data = r.json()
    assert data["total_matches"] == 5017
    assert data["total_players"] == 4876
    assert data["total_participant_rows"] == 50170
    assert len(data["regions"]) >= 2

    r_vn = client.get("/api/v1/overview?region=vn2")
    assert r_vn.status_code == 200
    assert r_vn.json()["total_matches"] == 2206

    r_search = client.get("/api/v1/search?q=Ahri&limit=5")
    assert r_search.status_code == 200
    assert any(c["champion_name"] == "Ahri" for c in r_search.json()["champions"])


def test_leaderboard_and_player_profile_and_matches(client: TestClient) -> None:
    t0 = time.perf_counter()
    r = client.get("/api/v1/leaderboard?region=all&sort_by=mmr&min_games=5&page=1&limit=10")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert r.status_code == 200
    lb = r.json()
    assert len(lb["items"]) == 10
    assert lb["total"] >= 2000
    assert elapsed_ms < 250.0  # generous upper bound in test runner

    puuid = lb["items"][0]["puuid"]

    r_prof = client.get(f"/api/v1/players/{puuid}")
    assert r_prof.status_code == 200
    prof = r_prof.json()
    assert prof["puuid"] == puuid
    assert len(prof["autofill_risk_matrix"]) == 5
    assert "s1_laning_trade" in prof["skill_radar_player"]

    r_matches = client.get(f"/api/v1/players/{puuid}/matches?page=1&limit=10")
    assert r_matches.status_code == 200
    mdata = r_matches.json()
    assert len(mdata["items"]) >= 1
    assert mdata["total"] >= 5

    # 404 check
    assert client.get("/api/v1/players/nonexistent_puuid_xyz").status_code == 404


def test_featured_and_match_detail(client: TestClient) -> None:
    for feat_type in ("autofill", "upset", "sido"):
        r = client.get(f"/api/v1/matches/featured?type={feat_type}&region=all&limit=5")
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 5

    match_id = client.get("/api/v1/matches/featured?type=autofill&limit=1").json()["items"][0]["match_id"]
    r_det = client.get(f"/api/v1/matches/{match_id}")
    assert r_det.status_code == 200
    det = r_det.json()
    assert det["match_id"] == match_id
    assert len(det["blue_team"]) == 5
    assert len(det["red_team"]) == 5
    assert len(det["attribution"]["waterfall"]) == 4
    assert len(det["lane_diffs"]) == 5

    assert client.get("/api/v1/matches/INVALID_MATCH_999").status_code == 404


def test_simulator_endpoints(client: TestClient) -> None:
    r_rand = client.get("/api/v1/simulator/random-match?min_autofills=1")
    assert r_rand.status_code == 200
    rm = r_rand.json()
    assert len(rm["blue"]) == 5
    assert len(rm["red"]) == 5

    r_pred = client.post(
        "/api/v1/simulator/predict",
        json={
            "region": "pooled",
            "granularity": "8x5",
            "autofill_only": True,
            "blue": rm["blue"],
            "red": rm["red"],
        },
    )
    assert r_pred.status_code == 200
    pred = r_pred.json()
    assert 0.0 < pred["blue_win_prob_cosine"] < 1.0
    assert len(pred["player_impacts"]) == 10

    r_opt = client.post(
        "/api/v1/simulator/optimize-roles",
        json={
            "region": "pooled",
            "granularity": "8x5",
            "autofill_only": True,
            "team_players": rm["blue"],
        },
    )
    assert r_opt.status_code == 200
    opt = r_opt.json()
    assert len(opt["suggestions"]) == 3
    assert opt["best_total_logit_penalty"] >= opt["current_total_logit_penalty"] - 1e-6


def test_champions_and_model_lab(client: TestClient) -> None:
    r_ch = client.get("/api/v1/champions?region=all&min_games=10")
    assert r_ch.status_code == 200
    ch = r_ch.json()
    assert ch["total_champions"] >= 100
    assert len(ch["archetype_dna"]) == 8

    r_ch_af = client.get("/api/v1/champions?autofill_only=true&min_games=5")
    assert r_ch_af.status_code == 200
    assert r_ch_af.json()["autofill_only"] is True

    r_mat = client.get("/api/v1/model/matrices?region=pooled&granularity=8x5&autofill_only=true")
    assert r_mat.status_code == 200
    mat = r_mat.json()
    assert len(mat["rows"]) == 8
    assert len(mat["cols"]) == 5
    assert len(mat["cosine_matrix"]) == 8
    assert len(mat["penalty_matrix"]) == 8

    r_abl = client.get("/api/v1/model/ablation?region=pooled&granularity=8x5")
    assert r_abl.status_code == 200
    abl = r_abl.json()
    assert len(abl["cv_ablation"]) == 7
    assert len(abl["cross_region_transfer"]) == 4  # VN2->NA1 & NA1->VN2 x (All Off-Role, AUTOFILL)


def test_v2_live_game_and_pareto_endpoints(client: TestClient) -> None:
    # 1. Live Game lookup with empty query -> safe V2_CONTRACT fallback (HTTP 200, never 500)
    r_live = client.get("/api/v1/live-game/lookup?region=vn2&query=")
    assert r_live.status_code == 200
    live = r_live.json()
    assert live["source"] == "fallback_sample"
    assert len(live["blue"]) == 5
    assert len(live["red"]) == 5
    assert all("name" in p and "assigned_role" in p for p in live["blue"] + live["red"])

    # 2. Pipeline status
    r_pipe = client.get("/api/v1/pipeline/status")
    assert r_pipe.status_code == 200
    pipe = r_pipe.json()
    assert pipe["total_matches"] == 5017
    assert pipe["running"] is False

    # 3. Pareto Frontier API
    r_pareto = client.get("/api/v1/model/pareto?region=all")
    assert r_pareto.status_code == 200
    pareto = r_pareto.json()
    assert len(pareto["scenarios"]) == 2
    assert {s["region"] for s in pareto["scenarios"]} == {"VN2", "NA1"}
    assert "vn2_fairness_gain_pct" in pareto["summary_metrics"]


def test_player_matches_20_and_live_fallback(client: TestClient) -> None:
    from app.services.live_matches import (
        build_match_detail_from_riot,
        build_player_match_item_from_riot,
    )

    # 1. Offline mode (include_live=false) returns up to 20 local matches cleanly
    lb = client.get("/api/v1/leaderboard?region=all&sort_by=mmr&min_games=20&page=1&limit=1").json()
    puuid = lb["items"][0]["puuid"]
    r_local = client.get(f"/api/v1/players/{puuid}/matches?page=1&limit=20&include_live=false")
    assert r_local.status_code == 200
    body = r_local.json()
    assert body["limit"] == 20
    assert len(body["items"]) == 20

    # 2. Synthetic Riot Match-v5 payload conversion (unit test for live match item + 10-player detail)
    roles = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
    champs = ["Aatrox", "LeeSin", "Ahri", "Jinx", "Thresh"]
    participants = []
    for team_id in (100, 200):
        for i, role in enumerate(roles):
            participants.append(
                {
                    "puuid": puuid if (team_id == 100 and i == 2) else f"p_{team_id}_{i}",
                    "riotIdGameName": "Jordi" if (team_id == 100 and i == 2) else f"Player{team_id}{i}",
                    "riotIdTagline": "2302" if (team_id == 100 and i == 2) else "VN2",
                    "teamId": team_id,
                    "win": team_id == 100,
                    "teamPosition": role,
                    "championName": champs[i],
                    "kills": 6,
                    "deaths": 2,
                    "assists": 8,
                    "goldEarned": 12500,
                    "totalDamageDealtToChampions": 24000,
                    "visionScore": 28,
                }
            )
    payload = {
        "info": {
            "gameCreation": 1796000000000,
            "gameDuration": 1680,
            "participants": participants,
        }
    }
    item = build_player_match_item_from_riot(
        match_id="VN2_9999999999",
        region="vn2",
        payload=payload,
        puuid=puuid,
        player_profile={
            "current_main_role": "MIDDLE",
            "current_main_archetype": "MID_ROAM",
            "latest_base_mmr": 1.2,
            "role_distribution_json": "{}",
        },
    )
    assert item is not None
    assert item.match_id == "VN2_9999999999"
    assert item.champion_name == "Ahri"
    assert item.win == 1

    detail = build_match_detail_from_riot("VN2_9999999999", "vn2", payload)
    assert len(detail.blue_team) == 5
    assert len(detail.red_team) == 5
    assert len(detail.lane_diffs) == 5
    assert detail.mvp_puuid is not None
    assert detail.ace_puuid is not None


def test_official_rank_emblems_and_rank_info(client: TestClient) -> None:
    # 1. Official Riot LoL ranked emblem PNG & mini SVG assets (100% offline-capable)
    for tier in ("challenger", "grandmaster", "master", "diamond", "emerald", "iron"):
        r_png = client.get(f"/api/v1/assets/ranks/{tier}")
        assert r_png.status_code == 200
        assert r_png.headers["content-type"] == "image/png"
        assert len(r_png.content) > 10000

        r_svg = client.get(f"/api/v1/assets/ranks/mini/{tier}")
        assert r_svg.status_code == 200
        assert "image/svg+xml" in r_svg.headers["content-type"]
        assert b"<svg" in r_svg.content

    assert client.get("/api/v1/assets/ranks/nonexistent_tier").status_code == 404

    # 2. Leaderboard & Player Profile return `rank_info` with official emblem URLs
    lb = client.get("/api/v1/leaderboard?region=all&sort_by=mmr&min_games=5&page=1&limit=3").json()
    top_player = lb["items"][0]
    assert top_player["rank_info"] is not None
    assert top_player["rank_info"]["tier"] == "CHALLENGER"
    assert top_player["rank_info"]["emblem_url"] == "/api/v1/assets/ranks/challenger"
    assert top_player["rank_info"]["mini_emblem_url"] == "/api/v1/assets/ranks/mini/challenger"

    prof = client.get(f"/api/v1/players/{top_player['puuid']}").json()
    assert prof["rank_info"] is not None
    assert prof["rank_info"]["emblem_url"].startswith("/api/v1/assets/ranks/")
