"""
build_materialized_db.py

Offline ETL script that reads `lol_challenger_elo.db` (read-only) and builds
the high-speed materialized cache database `opgg_vip_cache.db` in WAL mode:
  1. mat_match_participants_enriched (50,170 rows, <15ms queries)
  2. player_profiles_agg             (4,876 rows, <5ms leaderboard/profile)
  3. match_summaries                 (5,017 rows, pre-computed win probs & upsets)
  4. player_identities               (preserved across rebuilds)
  5. model_snapshots                 (L-BFGS-B params, 8x5 & 5x5 matrices, 5-Fold CV & Cross-Region transfer)

Usage:
    python backend/scripts/build_materialized_db.py
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.metrics import roc_auc_score

# Ensure project root & backend are importable when executed as a standalone script
SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
for p in (str(PROJECT_ROOT), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from archetypes import ARCHETYPES, ARCHETYPE_TO_ROLE, ROLES, get_archetype
from autofill_cosine_model import (
    SKILL_COLS,
    _build_match_design_matrices,
    compute_archetype_profiles_and_cosine_8x5,
    compute_ece,
    compute_role_profiles_and_cosine_matrix,
    evaluate_5fold_cv_ablation,
    fit_autofill_cosine_model,
    paired_bootstrap_and_wilcoxon,
)
from app.config import CACHE_DB_PATH, MIN_PAST_GAMES, RAW_DB_PATH
from app.services.scoring import (
    compute_player_profile_tags,
    compute_vip_score,
    normalize_ddragon_champion_key,
)


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA synchronous=NORMAL;

DROP TABLE IF EXISTS mat_match_participants_enriched;
DROP TABLE IF EXISTS player_profiles_agg;
DROP TABLE IF EXISTS match_summaries;
DROP TABLE IF EXISTS model_snapshots;

CREATE TABLE mat_match_participants_enriched (
    match_id                  TEXT NOT NULL,
    game_creation             INTEGER NOT NULL,
    game_duration_minutes     REAL NOT NULL,
    puuid                     TEXT NOT NULL,
    team_id                   INTEGER NOT NULL,
    win                       INTEGER NOT NULL,
    team_position             TEXT NOT NULL,
    champion_name             TEXT NOT NULL,
    archetype                 TEXT NOT NULL,
    region                    TEXT NOT NULL,
    base_mmr                  REAL NOT NULL,

    -- Core box-score stats for OP.GG match cards
    kda                       REAL,
    deaths_per_minute         REAL,
    gold_per_minute           REAL,
    damage_per_minute         REAL,
    team_damage_percentage    REAL,
    vision_score_per_minute   REAL,
    kill_participation        REAL,
    lane_minions_first_10_min REAL,
    solo_kills                REAL,

    -- 5-Axis Z-score Skill Vectors
    s1_laning_trade           REAL,
    s2_macro_objective        REAL,
    s3_roaming_tempo          REAL,
    s4_vision_engage          REAL,
    s5_teamfight_survival     REAL,

    -- Challenger SIDO raw + Z-scores
    v_pre_obj                 REAL,
    t_roam                    REAL,
    e_engage                  REAL,
    r_deficit                 REAL,
    z_v_pre_obj               REAL,
    z_t_roam                  REAL,
    z_e_engage                REAL,
    z_r_deficit               REAL,
    sido_score                REAL,

    -- Anti-leakage role history
    main_role                 TEXT,
    main_archetype            TEXT,
    past_games_count          INTEGER,
    past_same_role_count      INTEGER,
    past_role_ratio           REAL,
    role_status               TEXT,
    is_autofill               INTEGER,

    -- Pre-computed VIP metrics
    vip_score                 REAL,
    cosine_sim_8x5            REAL,
    autofill_logit_penalty    REAL,
    badge                     TEXT,

    PRIMARY KEY (match_id, puuid)
);

CREATE INDEX idx_mpe_puuid_time ON mat_match_participants_enriched (puuid, game_creation DESC);
CREATE INDEX idx_mpe_match_team ON mat_match_participants_enriched (match_id, team_id);
CREATE INDEX idx_mpe_region_role ON mat_match_participants_enriched (region, team_position, archetype);
CREATE INDEX idx_mpe_champ ON mat_match_participants_enriched (champion_name, team_position, role_status);

CREATE TABLE player_profiles_agg (
    puuid                   TEXT PRIMARY KEY,
    region                  TEXT NOT NULL,
    total_games             INTEGER NOT NULL,
    wins                    INTEGER NOT NULL,
    winrate                 REAL NOT NULL,
    latest_base_mmr         REAL NOT NULL,
    latest_game_creation    INTEGER NOT NULL,

    -- Current inferred identity (computed across full available history)
    current_main_role       TEXT NOT NULL,
    current_main_archetype  TEXT NOT NULL,
    primary_games           INTEGER DEFAULT 0,
    primary_wins            INTEGER DEFAULT 0,
    secondary_games         INTEGER DEFAULT 0,
    secondary_wins          INTEGER DEFAULT 0,
    autofill_games          INTEGER DEFAULT 0,
    autofill_wins           INTEGER DEFAULT 0,

    -- Mean 5-axis skill vector
    avg_s1                  REAL,
    avg_s2                  REAL,
    avg_s3                  REAL,
    avg_s4                  REAL,
    avg_s5                  REAL,

    -- Mean Challenger SIDO
    avg_v_pre_obj           REAL,
    avg_t_roam              REAL,
    avg_e_engage            REAL,
    avg_r_deficit           REAL,
    avg_sido_score          REAL,
    sido_percentile         REAL,
    avg_vip_score           REAL,

    -- JSON serialized top 5 champions, role breakdown & tags
    top_champions_json      TEXT,
    role_distribution_json  TEXT,
    tags_json               TEXT
);

CREATE INDEX idx_ppa_region_mmr ON player_profiles_agg (region, latest_base_mmr DESC);
CREATE INDEX idx_ppa_region_sido ON player_profiles_agg (region, avg_sido_score DESC);
CREATE INDEX idx_ppa_role_arch ON player_profiles_agg (current_main_role, current_main_archetype);

CREATE TABLE match_summaries (
    match_id                TEXT PRIMARY KEY,
    region                  TEXT NOT NULL,
    game_creation           INTEGER NOT NULL,
    game_duration_minutes   REAL NOT NULL,
    blue_win                INTEGER NOT NULL,
    blue_avg_mmr            REAL NOT NULL,
    red_avg_mmr             REAL NOT NULL,
    mmr_diff                REAL NOT NULL,
    blue_autofill_count     INTEGER NOT NULL,
    red_autofill_count      INTEGER NOT NULL,
    blue_win_prob_base      REAL NOT NULL,
    blue_win_prob_cosine    REAL NOT NULL,
    net_autofill_logit      REAL NOT NULL,
    is_upset                INTEGER NOT NULL,
    mvp_puuid               TEXT,
    ace_puuid               TEXT
);

CREATE INDEX idx_ms_region_time ON match_summaries (region, game_creation DESC);

CREATE TABLE IF NOT EXISTS player_identities (
    puuid            TEXT PRIMARY KEY,
    region           TEXT NOT NULL,
    game_name        TEXT,
    tag_line         TEXT,
    profile_icon_id  INTEGER,
    resolved_at      INTEGER NOT NULL
);

CREATE TABLE model_snapshots (
    snapshot_key         TEXT PRIMARY KEY,
    region               TEXT NOT NULL,
    granularity          TEXT NOT NULL,
    autofill_only        INTEGER NOT NULL,
    params_json          TEXT NOT NULL,
    profiles_json        TEXT NOT NULL,
    cosine_matrix_json   TEXT NOT NULL,
    penalty_matrix_json  TEXT NOT NULL,
    cv_ablation_json     TEXT,
    created_at           TEXT NOT NULL
);
"""


def _open_raw_readonly(raw_db_path: Path) -> sqlite3.Connection:
    uri = f"file:{raw_db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.create_function(
        "SQRT",
        1,
        lambda x: math.sqrt(max(0.0, float(x))) if x is not None else None,
    )
    return conn


def _df_to_nested_dict(df: pd.DataFrame) -> Dict[str, Dict[str, float]]:
    return {
        str(row_idx): {str(col): float(df.loc[row_idx, col]) for col in df.columns}
        for row_idx in df.index
    }


def _compute_cross_region_transfer(
    df_filtered: pd.DataFrame,
    regions: List[str],
    granularity: str,
    min_past_games: int,
) -> List[Dict[str, Any]]:
    if len(regions) < 2:
        return []
    transfer_rows: List[Dict[str, Any]] = []
    for r_tr in regions:
        df_tr = df_filtered[df_filtered["region"] == r_tr]
        if granularity == "8x5":
            _, cos_tr = compute_archetype_profiles_and_cosine_8x5(df_tr)
        else:
            _, cos_tr = compute_role_profiles_and_cosine_matrix(df_tr)

        fit_tr_all = fit_autofill_cosine_model(
            df_tr, cos_tr, min_past_games=min_past_games, granularity=granularity, autofill_only=False
        )
        fit_tr_af = fit_autofill_cosine_model(
            df_tr, cos_tr, min_past_games=min_past_games, granularity=granularity, autofill_only=True
        )

        for r_te in regions:
            if r_te == r_tr:
                continue
            df_te = df_filtered[df_filtered["region"] == r_te]
            for label, fit_obj, af_only in [
                ("All Off-Role", fit_tr_all, False),
                ("AUTOFILL <15%", fit_tr_af, True),
            ]:
                y_te, mmr_te, d_te = _build_match_design_matrices(
                    df_te, cos_tr, min_past_games=min_past_games, granularity=granularity, autofill_only=af_only
                )
                base_logits = fit_obj["baseline_b_blue"] + fit_obj["baseline_w_mmr"] * mmr_te
                base_p = np.clip(expit(base_logits), 1e-15, 1.0 - 1e-15)
                base_losses = -(y_te * np.log(base_p) + (1.0 - y_te) * np.log(1.0 - base_p))

                mod_logits = (
                    fit_obj["b_blue"]
                    + fit_obj["w_mmr"] * mmr_te
                    - fit_obj["alpha"] * np.dot(d_te, fit_obj["gamma"].values)
                )
                mod_p = np.clip(expit(mod_logits), 1e-15, 1.0 - 1e-15)
                mod_losses = -(y_te * np.log(mod_p) + (1.0 - y_te) * np.log(1.0 - mod_p))

                sig = paired_bootstrap_and_wilcoxon(base_losses, mod_losses, n_bootstrap=10000, seed=42)
                transfer_rows.append(
                    {
                        "train_region": r_tr,
                        "test_region": r_te,
                        "mode": label,
                        "autofill_only": af_only,
                        "n_test": int(len(y_te)),
                        "base_log_loss": float(np.mean(base_losses)),
                        "cosine_log_loss": float(np.mean(mod_losses)),
                        "delta": float(sig["delta"]),
                        "ci_low": float(sig["ci_low"]),
                        "ci_high": float(sig["ci_high"]),
                        "p_boot": float(sig["p_boot"]),
                        "p_wilcox": float(sig["p_wilcoxon"]),
                        "roc_auc": float(roc_auc_score(y_te, mod_p)),
                        "ece": float(compute_ece(y_te, mod_p, n_bins=10)),
                    }
                )
    return transfer_rows


def _build_model_snapshots(
    df_vectors: pd.DataFrame,
    min_past_games: int = MIN_PAST_GAMES,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """
    Fit all (region x granularity x autofill_only) model snapshots using the exact
    functions from `autofill_cosine_model.py`.
    Returns:
      - snapshot_rows: list of dicts ready for `model_snapshots` table
      - pooled_8x5_strict_bundle: dict with params, cos_8x5, v_r_5x5 for ETL enrichment
      - v_r_5x5_pooled, cos_8x5_pooled
    """
    df_filtered = df_vectors.copy()
    df_filtered["region"] = df_filtered["region"].fillna("vn2").astype(str).str.lower()
    insufficient = df_filtered["past_games_count"] < min_past_games
    df_filtered.loc[insufficient, "main_role"] = None
    df_filtered.loc[insufficient, "main_archetype"] = None
    df_filtered.loc[insufficient, "role_status"] = None
    df_filtered.loc[insufficient, "is_autofill"] = 0

    available_regions = sorted(df_filtered["region"].unique().tolist())
    region_subsets: List[Tuple[str, pd.DataFrame]] = [("pooled", df_filtered)]
    for reg in available_regions:
        region_subsets.append((reg, df_filtered[df_filtered["region"] == reg]))

    # Compute cross-region transfer once per granularity
    transfer_by_gran: Dict[str, List[Dict[str, Any]]] = {}
    for gran in ("8x5", "5x5"):
        transfer_by_gran[gran] = _compute_cross_region_transfer(
            df_filtered, available_regions, gran, min_past_games
        )

    created_at = datetime.now(timezone.utc).isoformat()
    snapshot_rows: List[Dict[str, Any]] = []
    pooled_bundle: Dict[str, Any] = {}
    v_r_5x5_pooled: Optional[pd.DataFrame] = None
    cos_8x5_pooled: Optional[pd.DataFrame] = None

    for reg_key, df_sub in region_subsets:
        t0 = time.perf_counter()
        v_r_5x5, cos_5x5 = compute_role_profiles_and_cosine_matrix(df_sub)
        v_a_8x5, cos_8x5 = compute_archetype_profiles_and_cosine_8x5(df_sub)

        # 5-Fold CV Ablation for this region
        cv_df = evaluate_5fold_cv_ablation(
            df_sub, cos_5x5, cos_8x5, min_past_games=min_past_games, n_splits=5, seed=42
        )
        cv_records = [
            {
                "model": str(r["Model"]),
                "oos_log_loss": float(r["OOS Log-Loss"]),
                "delta": float(r["Delta"]),
                "ci_95": str(r["95% Boot CI"]),
                "p_boot": float(r["p_boot"]),
                "p_wilcox": float(r["p_wilcox"]),
                "roc_auc": float(r["ROC-AUC"]),
                "ece": float(r["ECE(10)"]),
            }
            for _, r in cv_df.iterrows()
        ]

        for gran, profiles_df, cos_df in (("8x5", v_a_8x5, cos_8x5), ("5x5", v_r_5x5, cos_5x5)):
            for af_only in (True, False):
                fit_res = fit_autofill_cosine_model(
                    df_sub,
                    cos_df,
                    min_past_games=min_past_games,
                    granularity=gran,
                    pure_autofill=False,
                    autofill_only=af_only,
                )
                pure_res = fit_autofill_cosine_model(
                    df_sub,
                    cos_df,
                    min_past_games=min_past_games,
                    granularity=gran,
                    pure_autofill=True,
                    autofill_only=af_only,
                )

                params_payload = {
                    "b_blue": float(fit_res["b_blue"]),
                    "w_mmr": float(fit_res["w_mmr"]),
                    "w_mmr_std": float(fit_res["w_mmr_std"]),
                    "alpha": float(fit_res["alpha"]),
                    "gamma": {r: float(fit_res["gamma"][r]) for r in ROLES},
                    "baseline_b_blue": float(fit_res["baseline_b_blue"]),
                    "baseline_w_mmr": float(fit_res["baseline_w_mmr"]),
                    "baseline_log_loss": float(fit_res["baseline_log_loss"]),
                    "fitted_log_loss": float(fit_res["fitted_log_loss"]),
                    "log_loss_reduction": float(fit_res["log_loss_reduction"]),
                    "n_matches_evaluated": int(fit_res["n_matches_evaluated"]),
                    "success": bool(fit_res["success"]),
                    "min_past_games": int(min_past_games),
                    "pure_autofill": {
                        "b_blue": float(pure_res["b_blue"]),
                        "alpha": float(pure_res["alpha"]),
                        "gamma": {r: float(pure_res["gamma"][r]) for r in ROLES},
                        "baseline_log_loss": float(pure_res["baseline_log_loss"]),
                        "fitted_log_loss": float(pure_res["fitted_log_loss"]),
                    },
                }

                cv_payload = {
                    "cv_ablation": cv_records,
                    "cross_region_transfer": transfer_by_gran[gran],
                }

                snap_key = f"{reg_key}_{gran}_{'strict' if af_only else 'all'}"
                snapshot_rows.append(
                    {
                        "snapshot_key": snap_key,
                        "region": reg_key,
                        "granularity": gran,
                        "autofill_only": 1 if af_only else 0,
                        "params_json": json.dumps(params_payload),
                        "profiles_json": json.dumps(_df_to_nested_dict(profiles_df)),
                        "cosine_matrix_json": json.dumps(_df_to_nested_dict(cos_df)),
                        "penalty_matrix_json": json.dumps(_df_to_nested_dict(fit_res["penalty_matrix"])),
                        "cv_ablation_json": json.dumps(cv_payload),
                        "created_at": created_at,
                    }
                )

                if reg_key == "pooled" and gran == "8x5" and af_only:
                    pooled_bundle = {
                        "params": params_payload,
                        "cos_8x5": cos_8x5,
                        "v_r_5x5": v_r_5x5,
                    }
                    v_r_5x5_pooled = v_r_5x5
                    cos_8x5_pooled = cos_8x5

        print(f"[ETL] Fitted model snapshots for region={reg_key} in {time.perf_counter() - t0:.2f}s")

    assert v_r_5x5_pooled is not None and cos_8x5_pooled is not None
    return snapshot_rows, pooled_bundle, v_r_5x5_pooled, cos_8x5_pooled


def build_materialized_db(
    raw_db_path: Path = RAW_DB_PATH,
    cache_db_path: Path = CACHE_DB_PATH,
    min_past_games: int = MIN_PAST_GAMES,
) -> Dict[str, Any]:
    """
    Execute the full ETL pipeline from `lol_challenger_elo.db` -> `opgg_vip_cache.db`.
    """
    t_start = time.perf_counter()
    if not raw_db_path.exists():
        raise FileNotFoundError(f"Source database not found: {raw_db_path}")

    print(f"[ETL] Reading views from {raw_db_path} (read-only)...")
    raw_conn = _open_raw_readonly(raw_db_path)
    try:
        t0 = time.perf_counter()
        df_vec = pd.read_sql_query("SELECT * FROM vw_player_skill_vectors", raw_conn)
        print(f"[ETL] Loaded vw_player_skill_vectors: {len(df_vec):,} rows in {time.perf_counter() - t0:.2f}s")

        t0 = time.perf_counter()
        df_sido = pd.read_sql_query(
            """
            SELECT match_id, puuid, z_v_pre_obj, z_t_roam, z_e_engage, z_r_deficit, sido_score
            FROM vw_challenger_sido
            """,
            raw_conn,
        )
        print(f"[ETL] Loaded vw_challenger_sido: {len(df_sido):,} rows in {time.perf_counter() - t0:.2f}s")

        t0 = time.perf_counter()
        df_box = pd.read_sql_query(
            """
            SELECT
                match_id, puuid, game_duration_minutes,
                kda, deaths_per_minute, gold_per_minute, damage_per_minute,
                team_damage_percentage, vision_score_per_minute, kill_participation,
                lane_minions_first_10_min, solo_kills
            FROM match_participants
            """,
            raw_conn,
        )
        print(f"[ETL] Loaded box-score columns: {len(df_box):,} rows in {time.perf_counter() - t0:.2f}s")
    finally:
        raw_conn.close()

    # Clean region & archetype fallbacks
    df_vec["region"] = df_vec["region"].fillna("vn2").astype(str).str.lower()
    if df_vec["archetype"].isna().any():
        mask = df_vec["archetype"].isna()
        df_vec.loc[mask, "archetype"] = [
            get_archetype(pos, champ)
            for pos, champ in zip(df_vec.loc[mask, "team_position"], df_vec.loc[mask, "champion_name"])
        ]

    # Step 1: Fit all model snapshots (using exact df_vec before merging extra cols)
    snapshot_rows, pooled_bundle, v_r_5x5_pooled, cos_8x5_pooled = _build_model_snapshots(
        df_vec, min_past_games=min_past_games
    )

    # Step 2: Merge enriched participant frame
    df = df_vec.merge(df_sido, on=["match_id", "puuid"], how="left")
    df = df.merge(df_box, on=["match_id", "puuid"], how="left")

    for col in ("z_v_pre_obj", "z_t_roam", "z_e_engage", "z_r_deficit", "sido_score"):
        df[col] = df[col].fillna(0.0)

    # Pre-compute cosine_sim_8x5, autofill_logit_penalty, vip_score
    params = pooled_bundle["params"]
    alpha_hat = float(params["alpha"])
    gamma_map = params["gamma"]
    b_blue_hat = float(params["b_blue"])
    w_mmr_hat = float(params["w_mmr"])
    base_b_blue = float(params["baseline_b_blue"])
    base_w_mmr = float(params["baseline_w_mmr"])

    cos_lookup: Dict[Tuple[str, str], float] = {
        (arch, role): float(cos_8x5_pooled.loc[arch, role])
        for arch in ARCHETYPES
        for role in ROLES
    }
    role_weight_map: Dict[str, List[float]] = {
        role: [float(v_r_5x5_pooled.loc[role, c]) for c in SKILL_COLS] for role in ROLES
    }

    cosine_sims: List[Optional[float]] = []
    penalties: List[float] = []
    vip_scores: List[float] = []

    for row in df.itertuples(index=False):
        pg = int(row.past_games_count) if row.past_games_count is not None else 0
        m_arch = row.main_archetype
        t_pos = row.team_position
        r_status = row.role_status

        if pg >= min_past_games and m_arch in ARCHETYPE_TO_ROLE and t_pos in ROLES:
            csim = cos_lookup[(m_arch, t_pos)]
            cosine_sims.append(csim)
            if r_status == "AUTOFILL" and ARCHETYPE_TO_ROLE[m_arch] != t_pos:
                pen = -alpha_hat * float(gamma_map[t_pos]) * (1.0 - csim)
            else:
                pen = 0.0
            penalties.append(pen)
        else:
            cosine_sims.append(None)
            penalties.append(0.0)

        v_score = compute_vip_score(
            sido_score=float(row.sido_score),
            skill_vector=[
                float(row.s1_laning_trade),
                float(row.s2_macro_objective),
                float(row.s3_roaming_tempo),
                float(row.s4_vision_engage),
                float(row.s5_teamfight_survival),
            ],
            role_weights=role_weight_map.get(t_pos),
            win=int(row.win),
        )
        vip_scores.append(v_score)

    df["cosine_sim_8x5"] = cosine_sims
    df["autofill_logit_penalty"] = penalties
    df["vip_score"] = vip_scores
    df["badge"] = None

    # Step 3: Compute MVP / ACE badges and build `match_summaries`
    t0 = time.perf_counter()
    match_summary_rows: List[Dict[str, Any]] = []
    badge_map: Dict[Tuple[str, str], str] = {}

    for match_id, g in df.groupby("match_id", sort=False):
        blue = g[g["team_id"] == 100]
        red = g[g["team_id"] == 200]
        if blue.empty or red.empty:
            continue

        blue_win = int(blue["win"].iloc[0])
        blue_avg_mmr = float(blue["base_mmr"].mean())
        red_avg_mmr = float(red["base_mmr"].mean())
        mmr_diff = blue_avg_mmr - red_avg_mmr

        blue_af_cnt = int(((blue["role_status"] == "AUTOFILL") & (blue["past_games_count"] >= min_past_games)).sum())
        red_af_cnt = int(((red["role_status"] == "AUTOFILL") & (red["past_games_count"] >= min_past_games)).sum())

        blue_pen_sum = float(blue["autofill_logit_penalty"].sum())
        red_pen_sum = float(red["autofill_logit_penalty"].sum())
        net_af_logit = blue_pen_sum - red_pen_sum

        prob_base = float(expit(base_b_blue + base_w_mmr * mmr_diff))
        prob_cosine = float(expit(b_blue_hat + w_mmr_hat * mmr_diff + net_af_logit))

        winner_prob = prob_cosine if blue_win == 1 else (1.0 - prob_cosine)
        is_upset = 1 if winner_prob < 0.45 else 0

        winners = blue if blue_win == 1 else red
        losers = red if blue_win == 1 else blue

        mvp_row = winners.loc[winners["vip_score"].idxmax()]
        ace_row = losers.loc[losers["vip_score"].idxmax()]
        mvp_puuid = str(mvp_row["puuid"])
        ace_puuid = str(ace_row["puuid"])
        badge_map[(str(match_id), mvp_puuid)] = "MVP"
        badge_map[(str(match_id), ace_puuid)] = "ACE"

        match_summary_rows.append(
            {
                "match_id": str(match_id),
                "region": str(g["region"].iloc[0]),
                "game_creation": int(g["game_creation"].iloc[0]),
                "game_duration_minutes": float(g["game_duration_minutes"].iloc[0]),
                "blue_win": blue_win,
                "blue_avg_mmr": blue_avg_mmr,
                "red_avg_mmr": red_avg_mmr,
                "mmr_diff": mmr_diff,
                "blue_autofill_count": blue_af_cnt,
                "red_autofill_count": red_af_cnt,
                "blue_win_prob_base": prob_base,
                "blue_win_prob_cosine": prob_cosine,
                "net_autofill_logit": net_af_logit,
                "is_upset": is_upset,
                "mvp_puuid": mvp_puuid,
                "ace_puuid": ace_puuid,
            }
        )

    df["badge"] = [badge_map.get((str(m), str(p))) for m, p in zip(df["match_id"], df["puuid"])]
    print(f"[ETL] Built {len(match_summary_rows):,} match_summaries in {time.perf_counter() - t0:.2f}s")

    # Step 4: Build `player_profiles_agg`
    t0 = time.perf_counter()
    df_sorted = df.sort_values(["puuid", "game_creation"], ascending=[True, True])
    profile_rows: List[Dict[str, Any]] = []

    for puuid, g in df_sorted.groupby("puuid", sort=False):
        total_games = int(len(g))
        wins = int(g["win"].sum())
        winrate = wins / total_games if total_games > 0 else 0.0
        latest = g.iloc[-1]

        # Current inferred main_role & main_archetype (most frequent, tie-break by latest game_creation)
        role_counts = (
            g.groupby("team_position")
            .agg(cnt=("match_id", "count"), last_ts=("game_creation", "max"))
            .sort_values(["cnt", "last_ts"], ascending=[False, False])
        )
        current_main_role = str(role_counts.index[0])

        arch_counts = (
            g.groupby("archetype")
            .agg(cnt=("match_id", "count"), last_ts=("game_creation", "max"))
            .sort_values(["cnt", "last_ts"], ascending=[False, False])
        )
        current_main_arch = str(arch_counts.index[0])

        # Eligible role_status counts (past_games_count >= min_past_games)
        elig = g[g["past_games_count"] >= min_past_games]
        pri = elig[elig["role_status"] == "PRIMARY"]
        sec = elig[elig["role_status"] == "SECONDARY"]
        af = elig[elig["role_status"] == "AUTOFILL"]

        # Top 5 champions
        champ_stats = (
            g.groupby("champion_name")
            .agg(
                games=("match_id", "count"),
                wins=("win", "sum"),
                avg_kda=("kda", "mean"),
                avg_sido=("sido_score", "mean"),
                avg_vip=("vip_score", "mean"),
                primary_role=("team_position", lambda s: s.mode().iloc[0] if len(s) else "MIDDLE"),
                archetype=("archetype", lambda s: s.mode().iloc[0] if len(s) else "MID_CARRY"),
            )
            .sort_values(["games", "wins"], ascending=[False, False])
            .head(5)
        )
        top_champs = [
            {
                "champion_name": str(c_name),
                "ddragon_key": normalize_ddragon_champion_key(str(c_name)),
                "games": int(r["games"]),
                "wins": int(r["wins"]),
                "winrate": round(float(r["wins"]) / max(int(r["games"]), 1), 4),
                "avg_kda": round(float(r["avg_kda"]), 2),
                "avg_sido": round(float(r["avg_sido"]), 3),
                "avg_vip": round(float(r["avg_vip"]), 1),
                "role": str(r["primary_role"]),
                "archetype": str(r["archetype"]),
            }
            for c_name, r in champ_stats.iterrows()
        ]

        # Role distribution across all games
        role_dist: Dict[str, Dict[str, Any]] = {}
        for r_name in ROLES:
            r_sub = g[g["team_position"] == r_name]
            r_cnt = int(len(r_sub))
            r_wins = int(r_sub["win"].sum()) if r_cnt > 0 else 0
            role_dist[r_name] = {
                "games": r_cnt,
                "wins": r_wins,
                "share": round(r_cnt / total_games, 4) if total_games > 0 else 0.0,
                "winrate": round(r_wins / r_cnt, 4) if r_cnt > 0 else 0.0,
            }

        profile_rows.append(
            {
                "puuid": str(puuid),
                "region": str(latest["region"]),
                "total_games": total_games,
                "wins": wins,
                "winrate": float(winrate),
                "latest_base_mmr": float(latest["base_mmr"]),
                "latest_game_creation": int(latest["game_creation"]),
                "current_main_role": current_main_role,
                "current_main_archetype": current_main_arch,
                "primary_games": int(len(pri)),
                "primary_wins": int(pri["win"].sum()),
                "secondary_games": int(len(sec)),
                "secondary_wins": int(sec["win"].sum()),
                "autofill_games": int(len(af)),
                "autofill_wins": int(af["win"].sum()),
                "avg_s1": float(g["s1_laning_trade"].mean()),
                "avg_s2": float(g["s2_macro_objective"].mean()),
                "avg_s3": float(g["s3_roaming_tempo"].mean()),
                "avg_s4": float(g["s4_vision_engage"].mean()),
                "avg_s5": float(g["s5_teamfight_survival"].mean()),
                "avg_v_pre_obj": float(g["v_pre_obj"].mean()),
                "avg_t_roam": float(g["t_roam"].mean()),
                "avg_e_engage": float(g["e_engage"].mean()),
                "avg_r_deficit": float(g["r_deficit"].mean()),
                "avg_z_v_pre_obj": float(g["z_v_pre_obj"].mean()),
                "avg_z_t_roam": float(g["z_t_roam"].mean()),
                "avg_z_e_engage": float(g["z_e_engage"].mean()),
                "avg_z_r_deficit": float(g["z_r_deficit"].mean()),
                "avg_sido_score": float(g["sido_score"].mean()),
                "sido_percentile": 50.0,
                "avg_vip_score": float(g["vip_score"].mean()),
                "top_champions_json": json.dumps(top_champs),
                "role_distribution_json": json.dumps(role_dist),
                "tags_json": "[]",
            }
        )

    df_profiles = pd.DataFrame(profile_rows)
    # Compute sido_percentile within each current_main_role (0..100)
    df_profiles["sido_percentile"] = (
        df_profiles.groupby("current_main_role")["avg_sido_score"].rank(pct=True) * 100.0
    )

    # Compute profile tags using avg_z_* and sido_percentile
    tags_list: List[str] = []
    for row in df_profiles.itertuples(index=False):
        tags = compute_player_profile_tags(
            avg_z_v_pre_obj=float(row.avg_z_v_pre_obj),
            avg_z_t_roam=float(row.avg_z_t_roam),
            avg_z_e_engage=float(row.avg_z_e_engage),
            avg_z_r_deficit=float(row.avg_z_r_deficit),
            current_main_role=str(row.current_main_role),
            autofill_games=int(row.autofill_games),
            autofill_wins=int(row.autofill_wins),
            avg_sido_score=float(row.avg_sido_score),
            sido_percentile=float(row.sido_percentile),
        )
        tags_list.append(json.dumps(tags))
    df_profiles["tags_json"] = tags_list

    # Drop helper columns not in table schema
    df_profiles = df_profiles.drop(
        columns=["avg_z_v_pre_obj", "avg_z_t_roam", "avg_z_e_engage", "avg_z_r_deficit"]
    )
    print(f"[ETL] Built {len(df_profiles):,} player_profiles_agg in {time.perf_counter() - t0:.2f}s")

    # Step 5: Write everything to `opgg_vip_cache.db` (preserving player_identities)
    t0 = time.perf_counter()
    cache_db_path.parent.mkdir(parents=True, exist_ok=True)
    cache_conn = sqlite3.connect(str(cache_db_path))
    try:
        cache_conn.executescript(SCHEMA_SQL)

        # Insert mat_match_participants_enriched
        mpe_cols = [
            "match_id", "game_creation", "game_duration_minutes", "puuid", "team_id", "win",
            "team_position", "champion_name", "archetype", "region", "base_mmr",
            "kda", "deaths_per_minute", "gold_per_minute", "damage_per_minute",
            "team_damage_percentage", "vision_score_per_minute", "kill_participation",
            "lane_minions_first_10_min", "solo_kills",
            "s1_laning_trade", "s2_macro_objective", "s3_roaming_tempo",
            "s4_vision_engage", "s5_teamfight_survival",
            "v_pre_obj", "t_roam", "e_engage", "r_deficit",
            "z_v_pre_obj", "z_t_roam", "z_e_engage", "z_r_deficit", "sido_score",
            "main_role", "main_archetype", "past_games_count", "past_same_role_count",
            "past_role_ratio", "role_status", "is_autofill",
            "vip_score", "cosine_sim_8x5", "autofill_logit_penalty", "badge",
        ]
        df_mpe = df[mpe_cols].where(pd.notna(df[mpe_cols]), None)
        df_mpe.to_sql(
            "mat_match_participants_enriched",
            cache_conn,
            if_exists="append",
            index=False,
            chunksize=2000,
        )

        # Insert player_profiles_agg
        df_profiles.to_sql(
            "player_profiles_agg",
            cache_conn,
            if_exists="append",
            index=False,
            chunksize=1000,
        )

        # Insert match_summaries
        pd.DataFrame(match_summary_rows).to_sql(
            "match_summaries",
            cache_conn,
            if_exists="append",
            index=False,
            chunksize=1000,
        )

        # Insert model_snapshots
        pd.DataFrame(snapshot_rows).to_sql(
            "model_snapshots",
            cache_conn,
            if_exists="append",
            index=False,
        )

        cache_conn.execute("ANALYZE;")
        cache_conn.commit()
    finally:
        cache_conn.close()

    elapsed = time.perf_counter() - t_start
    summary = {
        "cache_db_path": str(cache_db_path),
        "enriched_rows": int(len(df)),
        "player_profiles": int(len(df_profiles)),
        "match_summaries": int(len(match_summary_rows)),
        "model_snapshots": int(len(snapshot_rows)),
        "elapsed_seconds": round(elapsed, 2),
    }
    print(f"[ETL] Completed in {elapsed:.2f}s -> {summary}")
    return summary


if __name__ == "__main__":
    build_materialized_db()
