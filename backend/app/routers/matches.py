"""
matches.py

Routes:
  - GET /api/v1/matches/featured  (registered BEFORE /matches/{match_id})
  - GET /api/v1/matches/{match_id}
"""

from __future__ import annotations

import sys
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from scipy.special import expit

from app.config import PROJECT_ROOT
from app.db import get_cache_readonly_conn
from app.schemas.match import (
    FeaturedMatchesResponse,
    FeaturedMatchItem,
    LaneComparisonItem,
    MatchAttribution,
    MatchDetailResponse,
    MatchParticipantDetail,
    WaterfallStep,
)
from app.services.live_matches import (
    PLATFORM_TO_MATCH_ROUTING,
    build_match_detail_from_riot,
    fetch_and_cache_single_live_match,
    get_cached_live_match_payload,
)
from app.services.model_service import model_service
from app.services.scoring import (
    compute_match_tags,
    format_player_alias,
    grade_sido,
    normalize_ddragon_champion_key,
)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ROLES  # noqa: E402

router = APIRouter(tags=["Matches"])

ROLE_ORDER: Dict[str, int] = {r: idx for idx, r in enumerate(ROLES)}


@router.get("/matches/featured", response_model=FeaturedMatchesResponse)
def get_featured_matches(
    type: str = Query(default="autofill", description="upset | autofill | sido"),
    region: str = Query(default="all", description="all | pooled | vn2 | na1"),
    limit: int = Query(default=10, ge=1, le=50),
) -> FeaturedMatchesResponse:
    feat_type = (type or "autofill").strip().lower()
    reg_norm = (region or "all").strip().lower()
    is_all = reg_norm in ("all", "pooled")

    where_sql = "" if is_all else "WHERE ms.region = ?"
    params: List[object] = [] if is_all else [reg_norm]

    with get_cache_readonly_conn() as conn:
        if feat_type == "upset":
            sql = f"""
                SELECT
                    ms.*,
                    CASE WHEN ms.blue_win = 1 THEN ms.blue_win_prob_cosine
                         ELSE (1.0 - ms.blue_win_prob_cosine) END AS highlight_metric
                FROM match_summaries ms
                {where_sql}
                ORDER BY ms.is_upset DESC, highlight_metric ASC, ms.game_creation DESC
                LIMIT ?
            """
            label = "Winner Pre-Game Win Prob"
        elif feat_type == "sido":
            sql = f"""
                SELECT
                    ms.*,
                    COALESCE(sido_agg.max_sido, 0.0) AS highlight_metric
                FROM match_summaries ms
                JOIN (
                    SELECT match_id, MAX(sido_score) AS max_sido
                    FROM mat_match_participants_enriched
                    GROUP BY match_id
                ) sido_agg ON sido_agg.match_id = ms.match_id
                {where_sql}
                ORDER BY highlight_metric DESC, ms.game_creation DESC
                LIMIT ?
            """
            label = "Peak Match SIDO Score"
        else:
            feat_type = "autofill"
            sql = f"""
                SELECT
                    ms.*,
                    (ms.blue_autofill_count + ms.red_autofill_count) AS highlight_metric
                FROM match_summaries ms
                {where_sql}
                ORDER BY highlight_metric DESC, ABS(ms.net_autofill_logit) DESC, ms.game_creation DESC
                LIMIT ?
            """
            label = "Total Strict Autofill Players"

        rows = conn.execute(sql, [*params, limit]).fetchall()

    items = [
        FeaturedMatchItem(
            match_id=str(r["match_id"]),
            region=str(r["region"]),
            game_creation=int(r["game_creation"]),
            game_duration_minutes=round(float(r["game_duration_minutes"]), 2),
            blue_win=int(r["blue_win"]),
            blue_avg_mmr=round(float(r["blue_avg_mmr"]), 3),
            red_avg_mmr=round(float(r["red_avg_mmr"]), 3),
            mmr_diff=round(float(r["mmr_diff"]), 3),
            blue_autofill_count=int(r["blue_autofill_count"]),
            red_autofill_count=int(r["red_autofill_count"]),
            total_autofill_count=int(r["blue_autofill_count"]) + int(r["red_autofill_count"]),
            blue_win_prob_base=round(float(r["blue_win_prob_base"]), 4),
            blue_win_prob_cosine=round(float(r["blue_win_prob_cosine"]), 4),
            net_autofill_logit=round(float(r["net_autofill_logit"]), 4),
            is_upset=int(r["is_upset"]),
            highlight_metric=round(float(r["highlight_metric"]), 4),
            highlight_label=label,
        )
        for r in rows
    ]

    return FeaturedMatchesResponse(
        type=feat_type,
        region="all" if is_all else reg_norm,
        items=items,
    )


@router.get("/matches/{match_id}", response_model=MatchDetailResponse)
def get_match_detail(match_id: str) -> MatchDetailResponse:
    with get_cache_readonly_conn() as conn:
        ms = conn.execute(
            "SELECT * FROM match_summaries WHERE match_id = ?", (match_id,)
        ).fetchone()
        if ms is None:
            cached_live = get_cached_live_match_payload(match_id)
            if cached_live is None and "_" in match_id:
                prefix = match_id.split("_", 1)[0].strip().lower()
                if prefix in PLATFORM_TO_MATCH_ROUTING:
                    cached_live = fetch_and_cache_single_live_match(match_id, region=prefix)
            if cached_live is not None:
                live_reg, live_payload = cached_live
                return build_match_detail_from_riot(match_id, live_reg, live_payload)
            raise HTTPException(status_code=404, detail=f"Match '{match_id}' not found.")

        p_rows = conn.execute(
            """
            SELECT m.*, i.game_name, i.tag_line
            FROM mat_match_participants_enriched m
            LEFT JOIN player_identities i ON i.puuid = m.puuid
            WHERE m.match_id = ?
            ORDER BY m.team_id ASC
            """,
            (match_id,),
        ).fetchall()

    blue_prob_cosine = float(ms["blue_win_prob_cosine"])
    blue_team: List[MatchParticipantDetail] = []
    red_team: List[MatchParticipantDetail] = []
    blue_by_role: Dict[str, MatchParticipantDetail] = {}
    red_by_role: Dict[str, MatchParticipantDetail] = {}

    for r in p_rows:
        tid = int(r["team_id"])
        team_prob = blue_prob_cosine if tid == 100 else (1.0 - blue_prob_cosine)
        tags = compute_match_tags(
            z_v_pre_obj=float(r["z_v_pre_obj"] or 0.0),
            z_t_roam=float(r["z_t_roam"] or 0.0),
            z_e_engage=float(r["z_e_engage"] or 0.0),
            z_r_deficit=float(r["z_r_deficit"] or 0.0),
            team_position=str(r["team_position"]),
            role_status=r["role_status"],
            win=int(r["win"]),
            sido_score=float(r["sido_score"] or 0.0),
            team_pre_game_win_prob=team_prob,
        )
        detail = MatchParticipantDetail(
            puuid=str(r["puuid"]),
            display_name=format_player_alias(r["puuid"], r["region"], r["game_name"], r["tag_line"]),
            team_id=tid,
            win=int(r["win"]),
            team_position=str(r["team_position"]),
            champion_name=str(r["champion_name"]),
            ddragon_key=normalize_ddragon_champion_key(str(r["champion_name"])),
            archetype=str(r["archetype"]),
            base_mmr=round(float(r["base_mmr"]), 3),
            kda=round(float(r["kda"] or 0.0), 2),
            deaths_per_minute=round(float(r["deaths_per_minute"] or 0.0), 3),
            gold_per_minute=round(float(r["gold_per_minute"] or 0.0), 1),
            damage_per_minute=round(float(r["damage_per_minute"] or 0.0), 1),
            team_damage_percentage=round(float(r["team_damage_percentage"] or 0.0), 4),
            vision_score_per_minute=round(float(r["vision_score_per_minute"] or 0.0), 2),
            kill_participation=round(float(r["kill_participation"] or 0.0), 4),
            lane_minions_first_10_min=round(float(r["lane_minions_first_10_min"] or 0.0), 1),
            solo_kills=round(float(r["solo_kills"] or 0.0), 1),
            s1_laning_trade=round(float(r["s1_laning_trade"] or 0.0), 3),
            s2_macro_objective=round(float(r["s2_macro_objective"] or 0.0), 3),
            s3_roaming_tempo=round(float(r["s3_roaming_tempo"] or 0.0), 3),
            s4_vision_engage=round(float(r["s4_vision_engage"] or 0.0), 3),
            s5_teamfight_survival=round(float(r["s5_teamfight_survival"] or 0.0), 3),
            v_pre_obj=round(float(r["v_pre_obj"] or 0.0), 3),
            t_roam=round(float(r["t_roam"] or 0.0), 3),
            e_engage=round(float(r["e_engage"] or 0.0), 3),
            r_deficit=round(float(r["r_deficit"] or 0.0), 3),
            z_v_pre_obj=round(float(r["z_v_pre_obj"] or 0.0), 3),
            z_t_roam=round(float(r["z_t_roam"] or 0.0), 3),
            z_e_engage=round(float(r["z_e_engage"] or 0.0), 3),
            z_r_deficit=round(float(r["z_r_deficit"] or 0.0), 3),
            sido_score=round(float(r["sido_score"] or 0.0), 3),
            sido_grade=grade_sido(float(r["sido_score"] or 0.0)),
            vip_score=round(float(r["vip_score"] or 50.0), 1),
            badge=r["badge"],
            main_role=r["main_role"],
            main_archetype=r["main_archetype"],
            past_games_count=int(r["past_games_count"] or 0),
            past_role_ratio=round(float(r["past_role_ratio"]), 4)
            if r["past_role_ratio"] is not None
            else None,
            role_status=r["role_status"],
            is_autofill=int(r["is_autofill"] or 0),
            cosine_sim_8x5=round(float(r["cosine_sim_8x5"]), 4)
            if r["cosine_sim_8x5"] is not None
            else None,
            autofill_logit_penalty=round(float(r["autofill_logit_penalty"] or 0.0), 4),
            tags=tags,
        )
        if tid == 100:
            blue_team.append(detail)
            blue_by_role[detail.team_position] = detail
        else:
            red_team.append(detail)
            red_by_role[detail.team_position] = detail

    blue_team.sort(key=lambda p: ROLE_ORDER.get(p.team_position, 99))
    red_team.sort(key=lambda p: ROLE_ORDER.get(p.team_position, 99))

    # Build Logit Attribution Waterfall using pooled 8x5 strict snapshot
    snap = model_service.get_snapshot(region="pooled", granularity="8x5", autofill_only=True)
    b_blue = snap.b_blue
    mmr_logit = snap.w_mmr * float(ms["mmr_diff"])
    blue_af_logit = sum(p.autofill_logit_penalty for p in blue_team)
    red_af_logit = sum(p.autofill_logit_penalty for p in red_team)
    # Red autofill penalty hurts Red, which helps Blue (-red_af_logit >= 0)
    red_af_for_blue = -red_af_logit
    net_af = blue_af_logit - red_af_logit
    total_logit = b_blue + mmr_logit + net_af

    cum1 = b_blue
    cum2 = cum1 + mmr_logit
    cum3 = cum2 + blue_af_logit
    cum4 = cum3 + red_af_for_blue

    waterfall = [
        WaterfallStep(
            label="Blue Side Bias",
            logit_delta=round(b_blue, 4),
            cumulative_logit=round(cum1, 4),
            cumulative_blue_prob=round(float(expit(cum1)), 4),
        ),
        WaterfallStep(
            label="MMR Difference",
            logit_delta=round(mmr_logit, 4),
            cumulative_logit=round(cum2, 4),
            cumulative_blue_prob=round(float(expit(cum2)), 4),
        ),
        WaterfallStep(
            label="Blue Autofill Penalty",
            logit_delta=round(blue_af_logit, 4),
            cumulative_logit=round(cum3, 4),
            cumulative_blue_prob=round(float(expit(cum3)), 4),
        ),
        WaterfallStep(
            label="Red Autofill Penalty",
            logit_delta=round(red_af_for_blue, 4),
            cumulative_logit=round(cum4, 4),
            cumulative_blue_prob=round(float(expit(cum4)), 4),
        ),
    ]

    # Lane-by-lane SIDO & 5-axis diff (Blue - Red)
    lane_diffs: List[LaneComparisonItem] = []
    for role in ROLES:
        bp = blue_by_role.get(role)
        rp = red_by_role.get(role)
        if bp and rp:
            lane_diffs.append(
                LaneComparisonItem(
                    role=role,
                    blue_puuid=bp.puuid,
                    red_puuid=rp.puuid,
                    blue_champion=bp.champion_name,
                    red_champion=rp.champion_name,
                    sido_diff=round(bp.sido_score - rp.sido_score, 3),
                    z_v_pre_obj_diff=round(bp.z_v_pre_obj - rp.z_v_pre_obj, 3),
                    z_t_roam_diff=round(bp.z_t_roam - rp.z_t_roam, 3),
                    z_e_engage_diff=round(bp.z_e_engage - rp.z_e_engage, 3),
                    z_r_deficit_diff=round(bp.z_r_deficit - rp.z_r_deficit, 3),
                    s1_diff=round(bp.s1_laning_trade - rp.s1_laning_trade, 3),
                    s2_diff=round(bp.s2_macro_objective - rp.s2_macro_objective, 3),
                    s3_diff=round(bp.s3_roaming_tempo - rp.s3_roaming_tempo, 3),
                    s4_diff=round(bp.s4_vision_engage - rp.s4_vision_engage, 3),
                    s5_diff=round(bp.s5_teamfight_survival - rp.s5_teamfight_survival, 3),
                    vip_score_diff=round(bp.vip_score - rp.vip_score, 1),
                )
            )

    return MatchDetailResponse(
        match_id=str(ms["match_id"]),
        region=str(ms["region"]),
        game_creation=int(ms["game_creation"]),
        game_duration_minutes=round(float(ms["game_duration_minutes"]), 2),
        blue_win=int(ms["blue_win"]),
        blue_avg_mmr=round(float(ms["blue_avg_mmr"]), 3),
        red_avg_mmr=round(float(ms["red_avg_mmr"]), 3),
        mmr_diff=round(float(ms["mmr_diff"]), 3),
        blue_autofill_count=int(ms["blue_autofill_count"]),
        red_autofill_count=int(ms["red_autofill_count"]),
        is_upset=int(ms["is_upset"]),
        mvp_puuid=ms["mvp_puuid"],
        ace_puuid=ms["ace_puuid"],
        attribution=MatchAttribution(
            b_blue_logit=round(b_blue, 4),
            mmr_diff_logit=round(mmr_logit, 4),
            blue_autofill_logit=round(blue_af_logit, 4),
            red_autofill_logit=round(red_af_logit, 4),
            net_autofill_logit=round(net_af, 4),
            total_logit=round(total_logit, 4),
            blue_win_prob_base=round(float(ms["blue_win_prob_base"]), 4),
            blue_win_prob_cosine=round(blue_prob_cosine, 4),
            red_win_prob_cosine=round(1.0 - blue_prob_cosine, 4),
            waterfall=waterfall,
        ),
        blue_team=blue_team,
        red_team=red_team,
        lane_diffs=lane_diffs,
    )
