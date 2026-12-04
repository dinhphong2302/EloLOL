"""
players.py

Routes:
  - GET /api/v1/leaderboard
  - GET /api/v1/players/{puuid}
  - GET /api/v1/players/{puuid}/matches
"""

from __future__ import annotations

import json
import math
import sys
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from scipy.special import expit

from app.config import PROJECT_ROOT
from app.db import get_cache_readonly_conn
from app.schemas.player import (
    AutofillRiskEntry,
    LeaderboardEntry,
    LeaderboardResponse,
    PlayerMatchesResponse,
    PlayerMatchItem,
    PlayerProfileResponse,
    RoleDistributionItem,
    RoleMasteryStats,
    SidoBreakdown,
    SkillRadar5Axis,
    TopChampionItem,
)
from app.services.live_matches import (
    build_player_match_item_from_riot,
    sync_recent_live_matches,
)
from app.services.model_service import model_service
from app.services.rank_service import (
    estimate_rank_from_mmr,
    get_cached_ranks_bulk,
    get_player_rank_info,
)
from app.services.scoring import (
    compute_match_tags,
    format_player_alias,
    grade_sido,
    normalize_ddragon_champion_key,
)

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ARCHETYPE_TO_ROLE, ROLES  # noqa: E402

router = APIRouter(tags=["Leaderboard & Players"])

SORT_BY_SQL: Dict[str, str] = {
    "mmr": "p.latest_base_mmr DESC, p.avg_sido_score DESC",
    "latest_base_mmr": "p.latest_base_mmr DESC, p.avg_sido_score DESC",
    "sido": "p.avg_sido_score DESC, p.latest_base_mmr DESC",
    "avg_sido_score": "p.avg_sido_score DESC, p.latest_base_mmr DESC",
    "vip": "p.avg_vip_score DESC, p.latest_base_mmr DESC",
    "avg_vip_score": "p.avg_vip_score DESC, p.latest_base_mmr DESC",
    "winrate": "p.winrate DESC, p.total_games DESC",
    "games": "p.total_games DESC, p.latest_base_mmr DESC",
    "autofill_winrate": (
        "CASE WHEN p.autofill_games > 0 THEN CAST(p.autofill_wins AS REAL) / p.autofill_games ELSE -1.0 END DESC, "
        "p.autofill_games DESC"
    ),
}


@router.get("/leaderboard", response_model=LeaderboardResponse)
def get_leaderboard(
    region: str = Query(default="all", description="all | pooled | vn2 | na1"),
    role: Optional[str] = Query(default=None, description="TOP | JUNGLE | MIDDLE | BOTTOM | UTILITY"),
    archetype: Optional[str] = Query(default=None, description="One of 8 archetypes"),
    sort_by: str = Query(default="mmr", description="mmr | sido | vip | winrate | autofill_winrate | games"),
    min_games: int = Query(default=5, ge=1, le=200),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
) -> LeaderboardResponse:
    reg_norm = (region or "all").strip().lower()
    where_clauses: List[str] = ["p.total_games >= ?"]
    params: List[Any] = [min_games]

    if reg_norm not in ("all", "pooled"):
        where_clauses.append("p.region = ?")
        params.append(reg_norm)

    if role and role.upper() != "ALL":
        where_clauses.append("p.current_main_role = ?")
        params.append(role.strip().upper())

    if archetype and archetype.upper() != "ALL":
        where_clauses.append("p.current_main_archetype = ?")
        params.append(archetype.strip().upper())

    order_sql = SORT_BY_SQL.get(sort_by.strip().lower(), SORT_BY_SQL["mmr"])
    where_sql = " AND ".join(where_clauses)
    offset = (page - 1) * limit

    with get_cache_readonly_conn() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) AS cnt FROM player_profiles_agg p WHERE {where_sql}",
                params,
            ).fetchone()["cnt"]
        )
        rows = conn.execute(
            f"""
            SELECT
                p.*,
                i.game_name,
                i.tag_line
            FROM player_profiles_agg p
            LEFT JOIN player_identities i ON i.puuid = p.puuid
            WHERE {where_sql}
            ORDER BY {order_sql}
            LIMIT ? OFFSET ?
            """,
            [*params, limit, offset],
        ).fetchall()

    cached_ranks = get_cached_ranks_bulk([str(r["puuid"]) for r in rows])
    items: List[LeaderboardEntry] = []
    for idx, r in enumerate(rows, start=offset + 1):
        af_g = int(r["autofill_games"] or 0)
        af_w = int(r["autofill_wins"] or 0)
        top_champs = [TopChampionItem(**c) for c in json.loads(r["top_champions_json"] or "[]")[:3]]
        tags = json.loads(r["tags_json"] or "[]")
        tot_g = int(r["total_games"])
        wins = int(r["wins"])
        puuid_str = str(r["puuid"])
        mmr_val = float(r["latest_base_mmr"])
        rank_info = cached_ranks.get(puuid_str) or estimate_rank_from_mmr(mmr_val, leaderboard_rank=idx)

        items.append(
            LeaderboardEntry(
                rank=idx,
                puuid=puuid_str,
                display_name=format_player_alias(r["puuid"], r["region"], r["game_name"], r["tag_line"]),
                region=str(r["region"]),
                current_main_role=str(r["current_main_role"]),
                current_main_archetype=str(r["current_main_archetype"]),
                latest_base_mmr=round(mmr_val, 3),
                total_games=tot_g,
                wins=wins,
                losses=tot_g - wins,
                winrate=round(float(r["winrate"]), 4),
                avg_sido_score=round(float(r["avg_sido_score"]), 3),
                sido_grade=grade_sido(float(r["avg_sido_score"])),
                sido_percentile=round(float(r["sido_percentile"]), 1),
                avg_vip_score=round(float(r["avg_vip_score"]), 1),
                autofill_games=af_g,
                autofill_wins=af_w,
                autofill_winrate=round(af_w / af_g, 4) if af_g > 0 else None,
                top_champions=top_champs,
                tags=tags,
                rank_info=rank_info,
            )
        )

    total_pages = max(1, math.ceil(total / limit))
    return LeaderboardResponse(
        region="all" if reg_norm in ("all", "pooled") else reg_norm,
        page=page,
        limit=limit,
        total=total,
        total_pages=total_pages,
        items=items,
    )


@router.get("/players/{puuid}", response_model=PlayerProfileResponse)
def get_player_profile(
    puuid: str,
    region: Optional[str] = Query(default=None, description="Model region context: pooled | vn2 | na1"),
) -> PlayerProfileResponse:
    with get_cache_readonly_conn() as conn:
        row = conn.execute(
            """
            SELECT p.*, i.game_name, i.tag_line
            FROM player_profiles_agg p
            LEFT JOIN player_identities i ON i.puuid = p.puuid
            WHERE p.puuid = ?
            """,
            (puuid,),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Player '{puuid}' not found.")

        # Compute global MMR rank in player's region
        rank_row = conn.execute(
            """
            SELECT COUNT(*) + 1 AS rnk
            FROM player_profiles_agg
            WHERE region = ? AND latest_base_mmr > ?
            """,
            (row["region"], row["latest_base_mmr"]),
        ).fetchone()

        # Fetch mean Z-scores for SIDO breakdown & archetype benchmark 5-axis radar
        z_row = conn.execute(
            """
            SELECT
                AVG(z_v_pre_obj) AS avg_zv,
                AVG(z_t_roam) AS avg_zt,
                AVG(z_e_engage) AS avg_ze,
                AVG(z_r_deficit) AS avg_zr
            FROM mat_match_participants_enriched
            WHERE puuid = ?
            """,
            (puuid,),
        ).fetchone()

        arch_bench = conn.execute(
            """
            SELECT
                AVG(s1_laning_trade) AS s1,
                AVG(s2_macro_objective) AS s2,
                AVG(s3_roaming_tempo) AS s3,
                AVG(s4_vision_engage) AS s4,
                AVG(s5_teamfight_survival) AS s5
            FROM mat_match_participants_enriched
            WHERE archetype = ?
            """,
            (row["current_main_archetype"],),
        ).fetchone()

    # Build Autofill Risk Matrix across all 5 target roles using ModelService (8x5 strict)
    model_region = (region or row["region"] or "pooled").lower()
    snap = model_service.get_snapshot(region=model_region, granularity="8x5", autofill_only=True)
    main_arch = str(row["current_main_archetype"])
    native_role = ARCHETYPE_TO_ROLE.get(main_arch, str(row["current_main_role"]))
    w_mmr = snap.w_mmr if abs(snap.w_mmr) > 1e-9 else 1e-9

    risk_matrix: List[AutofillRiskEntry] = []
    for target_role in ROLES:
        is_native = target_role == native_role
        cos_s, g_c, pen = snap.compute_player_penalty(
            assigned_role=target_role,
            main_archetype=main_arch,
            main_role=native_role,
            role_status="PRIMARY" if is_native else "AUTOFILL",
        )
        # Winrate delta relative to a 50/50 match
        wr_delta_pct = (float(expit(pen)) - 0.5) * 100.0
        eq_sigma = pen / w_mmr if abs(pen) > 1e-12 else 0.0
        risk_matrix.append(
            AutofillRiskEntry(
                target_role=target_role,
                is_native_role=is_native,
                cosine_similarity=round(cos_s, 4),
                gamma_c=round(g_c, 4),
                logit_penalty=round(pen, 4),
                expected_winrate_delta_pct=round(wr_delta_pct, 2),
                equivalent_mmr_sigma=round(eq_sigma, 3),
            )
        )

    tot_g = int(row["total_games"])
    wins = int(row["wins"])
    pri_g, pri_w = int(row["primary_games"]), int(row["primary_wins"])
    sec_g, sec_w = int(row["secondary_games"]), int(row["secondary_wins"])
    af_g, af_w = int(row["autofill_games"]), int(row["autofill_wins"])

    role_dist_raw = json.loads(row["role_distribution_json"] or "{}")
    role_dist = {k: RoleDistributionItem(**v) for k, v in role_dist_raw.items()}
    top_champs = [TopChampionItem(**c) for c in json.loads(row["top_champions_json"] or "[]")]
    tags = json.loads(row["tags_json"] or "[]")

    return PlayerProfileResponse(
        puuid=str(row["puuid"]),
        display_name=format_player_alias(row["puuid"], row["region"], row["game_name"], row["tag_line"]),
        game_name=row["game_name"],
        tag_line=row["tag_line"],
        region=str(row["region"]),
        leaderboard_rank=int(rank_row["rnk"]),
        total_games=tot_g,
        wins=wins,
        losses=tot_g - wins,
        winrate=round(float(row["winrate"]), 4),
        latest_base_mmr=round(float(row["latest_base_mmr"]), 3),
        latest_game_creation=int(row["latest_game_creation"]),
        current_main_role=str(row["current_main_role"]),
        current_main_archetype=main_arch,
        avg_vip_score=round(float(row["avg_vip_score"]), 1),
        tags=tags,
        skill_radar_player=SkillRadar5Axis(
            s1_laning_trade=round(float(row["avg_s1"]), 3),
            s2_macro_objective=round(float(row["avg_s2"]), 3),
            s3_roaming_tempo=round(float(row["avg_s3"]), 3),
            s4_vision_engage=round(float(row["avg_s4"]), 3),
            s5_teamfight_survival=round(float(row["avg_s5"]), 3),
        ),
        skill_radar_archetype_avg=SkillRadar5Axis(
            s1_laning_trade=round(float(arch_bench["s1"] or 0.0), 3),
            s2_macro_objective=round(float(arch_bench["s2"] or 0.0), 3),
            s3_roaming_tempo=round(float(arch_bench["s3"] or 0.0), 3),
            s4_vision_engage=round(float(arch_bench["s4"] or 0.0), 3),
            s5_teamfight_survival=round(float(arch_bench["s5"] or 0.0), 3),
        ),
        sido_breakdown=SidoBreakdown(
            avg_sido_score=round(float(row["avg_sido_score"]), 3),
            sido_grade=grade_sido(float(row["avg_sido_score"])),
            sido_percentile=round(float(row["sido_percentile"]), 1),
            avg_v_pre_obj=round(float(row["avg_v_pre_obj"]), 3),
            avg_t_roam=round(float(row["avg_t_roam"]), 3),
            avg_e_engage=round(float(row["avg_e_engage"]), 3),
            avg_r_deficit=round(float(row["avg_r_deficit"]), 3),
            avg_z_v_pre_obj=round(float(z_row["avg_zv"] or 0.0), 3),
            avg_z_t_roam=round(float(z_row["avg_zt"] or 0.0), 3),
            avg_z_e_engage=round(float(z_row["avg_ze"] or 0.0), 3),
            avg_z_r_deficit=round(float(z_row["avg_zr"] or 0.0), 3),
        ),
        role_mastery=RoleMasteryStats(
            primary_games=pri_g,
            primary_wins=pri_w,
            primary_winrate=round(pri_w / pri_g, 4) if pri_g > 0 else None,
            secondary_games=sec_g,
            secondary_wins=sec_w,
            secondary_winrate=round(sec_w / sec_g, 4) if sec_g > 0 else None,
            autofill_games=af_g,
            autofill_wins=af_w,
            autofill_winrate=round(af_w / af_g, 4) if af_g > 0 else None,
        ),
        role_distribution=role_dist,
        autofill_risk_matrix=risk_matrix,
        top_champions=top_champs,
        rank_info=get_player_rank_info(
            puuid=str(row["puuid"]),
            region=str(row["region"]),
            mmr_sigma=float(row["latest_base_mmr"]),
            leaderboard_rank=int(rank_row["rnk"]),
            allow_live_riot=True,
        ),
    )


@router.get("/players/{puuid}/matches", response_model=PlayerMatchesResponse)
def get_player_matches(
    puuid: str,
    role: Optional[str] = Query(default=None, description="TOP | JUNGLE | MIDDLE | BOTTOM | UTILITY"),
    role_status: Optional[str] = Query(default=None, description="PRIMARY | SECONDARY | AUTOFILL"),
    champion: Optional[str] = Query(default=None, description="Filter by champion_name"),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=100),
    include_live: bool = Query(default=True, description="Merge up to 20 most recent matches from Riot Match-v5 cache"),
) -> PlayerMatchesResponse:
    role_norm = role.strip().upper() if role and role.strip().upper() != "ALL" else None
    status_norm = role_status.strip().upper() if role_status and role_status.strip().upper() != "ALL" else None
    champ_norm = champion.strip().lower() if champion and champion.strip() else None

    with get_cache_readonly_conn() as conn:
        prof_row = conn.execute(
            "SELECT * FROM player_profiles_agg WHERE puuid = ?", (puuid,)
        ).fetchone()
        if prof_row is None:
            raise HTTPException(status_code=404, detail=f"Player '{puuid}' not found.")
        player_profile = dict(prof_row)

        local_rows = conn.execute(
            """
            SELECT
                m.*,
                s.blue_win_prob_cosine,
                s.is_upset
            FROM mat_match_participants_enriched m
            LEFT JOIN match_summaries s ON s.match_id = m.match_id
            WHERE m.puuid = ?
            ORDER BY m.game_creation DESC
            """,
            (puuid,),
        ).fetchall()

    local_match_ids = {str(r["match_id"]) for r in local_rows}
    merged_items: List[PlayerMatchItem] = []

    for r in local_rows:
        blue_prob = float(r["blue_win_prob_cosine"] if r["blue_win_prob_cosine"] is not None else 0.5)
        team_prob = blue_prob if int(r["team_id"]) == 100 else (1.0 - blue_prob)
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
        merged_items.append(
            PlayerMatchItem(
                match_id=str(r["match_id"]),
                region=str(r["region"]),
                game_creation=int(r["game_creation"]),
                game_duration_minutes=round(float(r["game_duration_minutes"]), 2),
                team_id=int(r["team_id"]),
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
                sido_score=round(float(r["sido_score"] or 0.0), 3),
                sido_grade=grade_sido(float(r["sido_score"] or 0.0)),
                vip_score=round(float(r["vip_score"] or 50.0), 1),
                badge=r["badge"],
                main_role=r["main_role"],
                main_archetype=r["main_archetype"],
                role_status=r["role_status"],
                is_autofill=int(r["is_autofill"] or 0),
                cosine_sim_8x5=round(float(r["cosine_sim_8x5"]), 4)
                if r["cosine_sim_8x5"] is not None
                else None,
                autofill_logit_penalty=round(float(r["autofill_logit_penalty"] or 0.0), 4),
                team_pre_game_win_prob=round(team_prob, 4),
                is_upset=int(r["is_upset"] or 0),
                tags=tags,
            )
        )

    if include_live:
        live_payloads = sync_recent_live_matches(
            puuid=puuid,
            region=str(player_profile.get("region") or "vn2"),
            count=max(20, min(limit, 20)),
            local_match_ids=local_match_ids,
        )
        for mid, m_reg, payload in live_payloads:
            if mid in local_match_ids:
                continue
            item = build_player_match_item_from_riot(
                match_id=mid,
                region=m_reg,
                payload=payload,
                puuid=puuid,
                player_profile=player_profile,
            )
            if item is not None:
                merged_items.append(item)

    # Apply filters consistently across local + live matches
    filtered: List[PlayerMatchItem] = []
    for item in merged_items:
        if role_norm and item.team_position.upper() != role_norm:
            continue
        if status_norm and (item.role_status or "").upper() != status_norm:
            continue
        if champ_norm and item.champion_name.lower() != champ_norm:
            continue
        filtered.append(item)

    filtered.sort(key=lambda x: x.game_creation, reverse=True)
    total = len(filtered)
    offset = (page - 1) * limit
    page_items = filtered[offset : offset + limit]

    total_pages = max(1, math.ceil(total / limit))
    return PlayerMatchesResponse(
        puuid=puuid,
        page=page,
        limit=limit,
        total=total,
        total_pages=total_pages,
        items=page_items,
    )
