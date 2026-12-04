"""
overview.py

Routes:
  - GET /api/v1/overview
  - GET /api/v1/search
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Query

from app.config import MIN_PAST_GAMES
from app.db import get_cache_readonly_conn
from app.schemas.overview import (
    ModelGainSummary,
    OverviewResponse,
    RegionCountItem,
    RoleStatusDistribution,
    SearchChampionItem,
    SearchMatchItem,
    SearchPlayerItem,
    SearchResponse,
)
from app.services.model_service import model_service
from app.services.riot_bridge import riot_bridge
from app.services.scoring import format_player_alias, normalize_ddragon_champion_key

router = APIRouter(tags=["Overview & Search"])


@router.get("/overview", response_model=OverviewResponse)
def get_overview(
    region: str = Query(default="all", description="Filter region: all | pooled | vn2 | na1"),
) -> OverviewResponse:
    reg_norm = (region or "all").strip().lower()
    is_all = reg_norm in ("all", "pooled")
    model_reg = "pooled" if is_all else reg_norm

    with get_cache_readonly_conn() as conn:
        if is_all:
            ms_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_matches,
                    AVG(game_duration_minutes) AS avg_dur,
                    AVG(blue_win) AS blue_wr,
                    AVG(is_upset) AS upset_rate
                FROM match_summaries
                """
            ).fetchone()
            player_cnt = conn.execute("SELECT COUNT(*) AS cnt FROM player_profiles_agg").fetchone()["cnt"]
            mpe_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_rows,
                    SUM(CASE WHEN past_games_count >= ? AND role_status = 'PRIMARY' THEN 1 ELSE 0 END) AS n_pri,
                    SUM(CASE WHEN past_games_count >= ? AND role_status = 'SECONDARY' THEN 1 ELSE 0 END) AS n_sec,
                    SUM(CASE WHEN past_games_count >= ? AND role_status = 'AUTOFILL' THEN 1 ELSE 0 END) AS n_af
                FROM mat_match_participants_enriched
                """,
                (MIN_PAST_GAMES, MIN_PAST_GAMES, MIN_PAST_GAMES),
            ).fetchone()
        else:
            ms_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_matches,
                    AVG(game_duration_minutes) AS avg_dur,
                    AVG(blue_win) AS blue_wr,
                    AVG(is_upset) AS upset_rate
                FROM match_summaries
                WHERE region = ?
                """,
                (reg_norm,),
            ).fetchone()
            player_cnt = conn.execute(
                "SELECT COUNT(*) AS cnt FROM player_profiles_agg WHERE region = ?",
                (reg_norm,),
            ).fetchone()["cnt"]
            mpe_row = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_rows,
                    SUM(CASE WHEN past_games_count >= ? AND role_status = 'PRIMARY' THEN 1 ELSE 0 END) AS n_pri,
                    SUM(CASE WHEN past_games_count >= ? AND role_status = 'SECONDARY' THEN 1 ELSE 0 END) AS n_sec,
                    SUM(CASE WHEN past_games_count >= ? AND role_status = 'AUTOFILL' THEN 1 ELSE 0 END) AS n_af
                FROM mat_match_participants_enriched
                WHERE region = ?
                """,
                (MIN_PAST_GAMES, MIN_PAST_GAMES, MIN_PAST_GAMES, reg_norm),
            ).fetchone()

        region_rows = conn.execute(
            """
            SELECT
                region,
                COUNT(DISTINCT match_id) AS matches,
                COUNT(DISTINCT puuid) AS players,
                COUNT(*) AS rows,
                SUM(CASE WHEN past_games_count >= ? AND role_status = 'AUTOFILL' THEN 1 ELSE 0 END) AS af_cnt,
                SUM(CASE WHEN past_games_count >= ? AND role_status IS NOT NULL THEN 1 ELSE 0 END) AS elig_cnt
            FROM mat_match_participants_enriched
            GROUP BY region
            ORDER BY matches DESC
            """,
            (MIN_PAST_GAMES, MIN_PAST_GAMES),
        ).fetchall()

    n_pri = int(mpe_row["n_pri"] or 0)
    n_sec = int(mpe_row["n_sec"] or 0)
    n_af = int(mpe_row["n_af"] or 0)
    elig_total = max(n_pri + n_sec + n_af, 1)

    regions_out: List[RegionCountItem] = []
    for rr in region_rows:
        r_elig = max(int(rr["elig_cnt"] or 0), 1)
        regions_out.append(
            RegionCountItem(
                region=str(rr["region"]),
                matches=int(rr["matches"]),
                players=int(rr["players"]),
                rows=int(rr["rows"]),
                strict_autofill_rate=round(int(rr["af_cnt"] or 0) / r_elig, 4),
            )
        )

    snap = model_service.get_snapshot(region=model_reg, granularity="8x5", autofill_only=True)
    p = snap.params
    model_gain = ModelGainSummary(
        granularity="8x5",
        baseline_log_loss=round(float(p["baseline_log_loss"]), 6),
        fitted_log_loss=round(float(p["fitted_log_loss"]), 6),
        log_loss_reduction=round(float(p["log_loss_reduction"]), 6),
        b_blue=round(float(p["b_blue"]), 4),
        w_mmr=round(float(p["w_mmr"]), 4),
        alpha=round(float(p["alpha"]), 4),
        n_matches_evaluated=int(p["n_matches_evaluated"]),
    )

    return OverviewResponse(
        region="all" if is_all else reg_norm,
        ddragon_version=riot_bridge.get_ddragon_version(),
        total_matches=int(ms_row["total_matches"] or 0),
        total_players=int(player_cnt or 0),
        total_participant_rows=int(mpe_row["total_rows"] or 0),
        avg_game_duration_minutes=round(float(ms_row["avg_dur"] or 0.0), 2),
        blue_winrate=round(float(ms_row["blue_wr"] or 0.0), 4),
        upset_rate=round(float(ms_row["upset_rate"] or 0.0), 4),
        role_status_distribution=RoleStatusDistribution(
            primary=n_pri,
            secondary=n_sec,
            autofill=n_af,
            eligible_total=n_pri + n_sec + n_af,
            primary_pct=round(n_pri / elig_total * 100.0, 2),
            secondary_pct=round(n_sec / elig_total * 100.0, 2),
            autofill_pct=round(n_af / elig_total * 100.0, 2),
        ),
        regions=regions_out,
        model_gain=model_gain,
    )


@router.get("/search", response_model=SearchResponse)
def search_entities(
    q: str = Query(..., min_length=1, max_length=128, description="PUUID, Riot ID, Match ID, or Champion"),
    limit: int = Query(default=10, ge=1, le=50),
) -> SearchResponse:
    query_str = q.strip()
    like_pat = f"%{query_str}%"
    prefix_pat = f"{query_str}%"
    notice: Optional[str] = None

    with get_cache_readonly_conn() as conn:
        # 1. Players (by puuid prefix/substring or resolved game_name / tag_line)
        p_rows = conn.execute(
            """
            SELECT
                p.puuid, p.region, p.current_main_role, p.current_main_archetype,
                p.latest_base_mmr, p.total_games, p.winrate, p.avg_sido_score,
                i.game_name, i.tag_line
            FROM player_profiles_agg p
            LEFT JOIN player_identities i ON i.puuid = p.puuid
            WHERE p.puuid LIKE ?
               OR i.game_name LIKE ?
               OR (i.game_name || '#' || i.tag_line) LIKE ?
            ORDER BY
                CASE WHEN p.puuid LIKE ? THEN 0 ELSE 1 END,
                p.latest_base_mmr DESC
            LIMIT ?
            """,
            (like_pat, like_pat, like_pat, prefix_pat, limit),
        ).fetchall()

        # Optional live Riot ID lookup when searching "gameName#tagLine" and not cached locally
        if not p_rows and "#" in query_str:
            parts = query_str.split("#", 1)
            gn, tl = parts[0].strip(), parts[1].strip()
            if gn and tl:
                try:
                    resolved = riot_bridge.resolve_by_riot_id(gn, tl)
                    r_puuid = resolved["puuid"]
                    p_match = conn.execute(
                        """
                        SELECT
                            p.puuid, p.region, p.current_main_role, p.current_main_archetype,
                            p.latest_base_mmr, p.total_games, p.winrate, p.avg_sido_score,
                            ? AS game_name, ? AS tag_line
                        FROM player_profiles_agg p
                        WHERE p.puuid = ?
                        """,
                        (resolved["game_name"], resolved["tag_line"], r_puuid),
                    ).fetchall()
                    if p_match:
                        p_rows = p_match
                    else:
                        notice = (
                            f"Riot ID {resolved['game_name']}#{resolved['tag_line']} resolved, "
                            "but this account is not in the local Master–Challenger VN2/NA1 dataset."
                        )
                except Exception as exc:
                    notice = str(exc)

        # 2. Matches (by match_id)
        m_rows = conn.execute(
            """
            SELECT
                match_id, region, game_creation, game_duration_minutes,
                blue_win, blue_autofill_count, red_autofill_count, is_upset
            FROM match_summaries
            WHERE match_id LIKE ?
            ORDER BY game_creation DESC
            LIMIT ?
            """,
            (like_pat, limit),
        ).fetchall()

        # 3. Champions
        c_rows = conn.execute(
            """
            SELECT
                champion_name,
                team_position,
                archetype,
                COUNT(*) AS games,
                AVG(win) AS winrate
            FROM mat_match_participants_enriched
            WHERE champion_name LIKE ?
            GROUP BY champion_name, team_position, archetype
            ORDER BY games DESC
            LIMIT ?
            """,
            (like_pat, limit),
        ).fetchall()

    players = [
        SearchPlayerItem(
            puuid=str(r["puuid"]),
            display_name=format_player_alias(r["puuid"], r["region"], r["game_name"], r["tag_line"]),
            region=str(r["region"]),
            current_main_role=str(r["current_main_role"]),
            current_main_archetype=str(r["current_main_archetype"]),
            latest_base_mmr=round(float(r["latest_base_mmr"]), 3),
            total_games=int(r["total_games"]),
            winrate=round(float(r["winrate"]), 4),
            avg_sido_score=round(float(r["avg_sido_score"]), 3),
        )
        for r in p_rows
    ]

    matches = [
        SearchMatchItem(
            match_id=str(r["match_id"]),
            region=str(r["region"]),
            game_creation=int(r["game_creation"]),
            game_duration_minutes=round(float(r["game_duration_minutes"]), 2),
            blue_win=int(r["blue_win"]),
            blue_autofill_count=int(r["blue_autofill_count"]),
            red_autofill_count=int(r["red_autofill_count"]),
            is_upset=int(r["is_upset"]),
        )
        for r in m_rows
    ]

    # Deduplicate champions by name (keep highest-playrate role)
    seen_champs = set()
    champions: List[SearchChampionItem] = []
    for r in c_rows:
        cname = str(r["champion_name"])
        if cname in seen_champs:
            continue
        seen_champs.add(cname)
        champions.append(
            SearchChampionItem(
                champion_name=cname,
                ddragon_key=normalize_ddragon_champion_key(cname),
                primary_role=str(r["team_position"]),
                archetype=str(r["archetype"]),
                games=int(r["games"]),
                winrate=round(float(r["winrate"]), 4),
            )
        )

    return SearchResponse(
        query=query_str,
        players=players,
        matches=matches,
        champions=champions,
        notice=notice,
    )
