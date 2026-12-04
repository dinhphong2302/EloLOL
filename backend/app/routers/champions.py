"""
champions.py

Routes:
  - GET /api/v1/champions  (173-champion Meta Tier List + Autofill-Safe Mode + 8-Archetype DNA)
"""

from __future__ import annotations

import sys
from typing import Any, List, Optional

from fastapi import APIRouter, Query

from app.config import MIN_PAST_GAMES, PROJECT_ROOT
from app.db import get_cache_readonly_conn
from app.schemas.champion import ArchetypeDnaItem, ChampionMetaItem, ChampionsResponse
from app.services.scoring import grade_sido, normalize_ddragon_champion_key

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ARCHETYPE_TO_ROLE  # noqa: E402

router = APIRouter(tags=["Champions & Archetypes"])


def _assign_tier(winrate: float, avg_sido: float, pick_rate: float) -> str:
    score = (winrate - 0.50) * 100.0 + avg_sido * 4.5 + min(pick_rate * 100.0, 15.0) * 0.25
    if score >= 5.5:
        return "S+"
    if score >= 2.5:
        return "S"
    if score >= 0.0:
        return "A"
    if score >= -2.5:
        return "B"
    return "C"


@router.get("/champions", response_model=ChampionsResponse)
def get_champions(
    region: str = Query(default="all", description="all | pooled | vn2 | na1"),
    role: Optional[str] = Query(default=None, description="TOP | JUNGLE | MIDDLE | BOTTOM | UTILITY"),
    archetype: Optional[str] = Query(default=None, description="One of 8 archetypes"),
    autofill_only: bool = Query(default=False, description="Filter to Autofill-Safe Tier List"),
    min_games: int = Query(default=10, ge=1, le=500),
) -> ChampionsResponse:
    reg_norm = (region or "all").strip().lower()
    is_all = reg_norm in ("all", "pooled")

    where_clauses: List[str] = ["1 = 1"]
    params: List[Any] = []

    if not is_all:
        where_clauses.append("region = ?")
        params.append(reg_norm)

    if role and role.upper() != "ALL":
        where_clauses.append("team_position = ?")
        params.append(role.strip().upper())

    if archetype and archetype.upper() != "ALL":
        where_clauses.append("archetype = ?")
        params.append(archetype.strip().upper())

    if autofill_only:
        where_clauses.append("past_games_count >= ? AND role_status = 'AUTOFILL'")
        params.append(MIN_PAST_GAMES)

    where_sql = " AND ".join(where_clauses)

    with get_cache_readonly_conn() as conn:
        # Total matches for pick_rate denominator
        if is_all:
            total_matches = max(
                int(conn.execute("SELECT COUNT(*) AS cnt FROM match_summaries").fetchone()["cnt"]),
                1,
            )
        else:
            total_matches = max(
                int(
                    conn.execute(
                        "SELECT COUNT(*) AS cnt FROM match_summaries WHERE region = ?",
                        (reg_norm,),
                    ).fetchone()["cnt"]
                ),
                1,
            )

        rows = conn.execute(
            f"""
            SELECT
                champion_name,
                team_position,
                archetype,
                COUNT(*) AS games,
                SUM(win) AS wins,
                AVG(kda) AS avg_kda,
                AVG(damage_per_minute) AS avg_dpm,
                AVG(gold_per_minute) AS avg_gpm,
                AVG(sido_score) AS avg_sido,
                AVG(vip_score) AS avg_vip,
                SUM(CASE WHEN past_games_count >= ? AND role_status = 'AUTOFILL' THEN 1 ELSE 0 END) AS af_games,
                SUM(CASE WHEN past_games_count >= ? AND role_status = 'AUTOFILL' THEN win ELSE 0 END) AS af_wins,
                AVG(CASE WHEN past_games_count >= ? AND role_status = 'AUTOFILL' THEN sido_score END) AS af_sido
            FROM mat_match_participants_enriched
            WHERE {where_sql}
            GROUP BY champion_name, team_position, archetype
            HAVING COUNT(*) >= ?
            ORDER BY
                CASE WHEN ? = 1 THEN AVG(win) * 0.7 + AVG(sido_score) * 0.1 ELSE AVG(win) END DESC,
                COUNT(*) DESC
            """,
            [MIN_PAST_GAMES, MIN_PAST_GAMES, MIN_PAST_GAMES, *params, min_games, 1 if autofill_only else 0],
        ).fetchall()

        # 8-Archetype DNA overview
        dna_where = "" if is_all else "WHERE region = ?"
        dna_params = [] if is_all else [reg_norm]
        dna_rows = conn.execute(
            f"""
            SELECT
                archetype,
                COUNT(*) AS games,
                AVG(win) AS winrate,
                AVG(sido_score) AS avg_sido,
                AVG(s1_laning_trade) AS s1,
                AVG(s2_macro_objective) AS s2,
                AVG(s3_roaming_tempo) AS s3,
                AVG(s4_vision_engage) AS s4,
                AVG(s5_teamfight_survival) AS s5
            FROM mat_match_participants_enriched
            {dna_where}
            GROUP BY archetype
            ORDER BY archetype ASC
            """,
            dna_params,
        ).fetchall()

    champions: List[ChampionMetaItem] = []
    for r in rows:
        games = int(r["games"])
        wins = int(r["wins"])
        wr = wins / games if games > 0 else 0.0
        pr = games / total_matches
        avg_sido = float(r["avg_sido"] or 0.0)
        af_g = int(r["af_games"] or 0)
        af_w = int(r["af_wins"] or 0)

        champions.append(
            ChampionMetaItem(
                champion_name=str(r["champion_name"]),
                ddragon_key=normalize_ddragon_champion_key(str(r["champion_name"])),
                team_position=str(r["team_position"]),
                archetype=str(r["archetype"]),
                games=games,
                wins=wins,
                winrate=round(wr, 4),
                pick_rate=round(pr, 4),
                avg_kda=round(float(r["avg_kda"] or 0.0), 2),
                avg_dpm=round(float(r["avg_dpm"] or 0.0), 1),
                avg_gpm=round(float(r["avg_gpm"] or 0.0), 1),
                avg_sido_score=round(avg_sido, 3),
                sido_grade=grade_sido(avg_sido),
                avg_vip_score=round(float(r["avg_vip"] or 50.0), 1),
                autofill_games=af_g,
                autofill_winrate=round(af_w / af_g, 4) if af_g > 0 else None,
                autofill_avg_sido=round(float(r["af_sido"]), 3) if r["af_sido"] is not None else None,
                tier=_assign_tier(wr, avg_sido, pr),
            )
        )

    archetype_dna = [
        ArchetypeDnaItem(
            archetype=str(r["archetype"]),
            native_role=ARCHETYPE_TO_ROLE.get(str(r["archetype"]), "MIDDLE"),
            games=int(r["games"]),
            winrate=round(float(r["winrate"]), 4),
            avg_sido_score=round(float(r["avg_sido"] or 0.0), 3),
            avg_s1=round(float(r["s1"] or 0.0), 3),
            avg_s2=round(float(r["s2"] or 0.0), 3),
            avg_s3=round(float(r["s3"] or 0.0), 3),
            avg_s4=round(float(r["s4"] or 0.0), 3),
            avg_s5=round(float(r["s5"] or 0.0), 3),
        )
        for r in dna_rows
    ]

    return ChampionsResponse(
        region="all" if is_all else reg_norm,
        role=role.upper() if role else None,
        archetype=archetype.upper() if archetype else None,
        autofill_only=autofill_only,
        min_games=min_games,
        total_champions=len(champions),
        champions=champions,
        archetype_dna=archetype_dna,
    )
