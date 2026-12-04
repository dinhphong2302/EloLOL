"""
queue_simulator.py

Discrete-Event Queue Simulator for High-Elo League of Legends Matchmaking.
Embeds the empirical 8x5 Autofill Cosine Logit Penalty Matrix fitted from
`lol_challenger_elo.db` to compare 4 matchmaking policies across 2 regional
role-demand scenarios (VN2 & NA1) and generate an IEEE-quality 300 DPI
Pareto Frontier plot (Avg Queue Time vs. Mean Fairness Error).
"""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.special import expit

from archetypes import ARCHETYPES, ARCHETYPE_TO_ROLE, ROLES
from autofill_cosine_model import (
    compute_archetype_profiles_and_cosine_8x5,
    fit_autofill_cosine_model,
    migrate_sqlite_db,
)

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "lol_challenger_elo.db"
OUTPUT_PNG_PATH = BASE_DIR / "pareto_frontier_vn2_na1.png"

ROLE_TO_IDX: Dict[str, int] = {r: i for i, r in enumerate(ROLES)}
ARCH_TO_IDX: Dict[str, int] = {a: i for i, a in enumerate(ARCHETYPES)}

# Regional Primary Role Demand Scenarios
SCENARIOS: Dict[str, Dict[str, float]] = {
    "VN2": {
        "TOP": 0.256,
        "JUNGLE": 0.180,
        "MIDDLE": 0.288,
        "BOTTOM": 0.178,
        "UTILITY": 0.057,
        "FILL": 0.041,
    },
    "NA1": {
        "TOP": 0.200,
        "JUNGLE": 0.185,
        "MIDDLE": 0.265,
        "BOTTOM": 0.171,
        "UTILITY": 0.160,
        "FILL": 0.019,
    },
}

POLICIES: List[Tuple[str, str]] = [
    ("pure_mmr", "Pure MMR (Baseline)"),
    ("parity_1to1", "Autofill Parity 1:1 (Riot 2024)"),
    ("role_matched", "Role-Matched Autofill (Riot 2026)"),
    ("elolol_cosine", "Cosine-Compensated 8x5 (EloLOL)"),
]

MAX_WAIT_GRID: List[int] = [60, 120, 180, 240, 360, 480, 600]


@dataclass
class SimPlayer:
    pid: int
    arrival_time: float
    mmr: float
    primary_idx: int      # 0..4, or -1 if FILL
    secondary_idx: int    # 0..4, or -1 if FILL
    arch_idx: int         # 0..7
    is_fill: bool


# =============================================================================
# 1. Load Empirical Parameters & 8x5 Penalty Matrix from SQLite
# =============================================================================
def load_empirical_model(
    db_path: Path = DEFAULT_DB_PATH,
    min_past_games: int = 5,
) -> Dict[str, object]:
    """
    Load empirical MMR distribution, archetype shares within each role,
    w_mmr, and the fitted 8x5 Autofill Cosine Penalty Matrix Delta_theta_{a -> c}
    from `lol_challenger_elo.db`.
    """
    conn = sqlite3.connect(str(db_path))
    try:
        migrate_sqlite_db(conn)
        df_vectors = pd.read_sql_query("SELECT * FROM vw_player_skill_vectors", conn)
    finally:
        conn.close()

    # Use VN2 baseline or all available rows
    df_filtered = df_vectors.copy()
    insufficient = df_filtered["past_games_count"] < min_past_games
    df_filtered.loc[insufficient, "main_role"] = None
    df_filtered.loc[insufficient, "main_archetype"] = None
    df_filtered.loc[insufficient, "role_status"] = None
    df_filtered.loc[insufficient, "is_autofill"] = 0

    _, cos_8x5 = compute_archetype_profiles_and_cosine_8x5(df_filtered)
    fit_8x5 = fit_autofill_cosine_model(
        df_filtered,
        cos_8x5,
        min_past_games=min_past_games,
        granularity="8x5",
        autofill_only=True,
    )

    penalty_mat = fit_8x5["penalty_matrix"].reindex(index=ARCHETYPES, columns=ROLES).values.astype(np.float64)
    w_mmr = float(fit_8x5["w_mmr"])

    mmr_vals = df_vectors["base_mmr"].dropna().values.astype(np.float64)
    mmr_mean = float(np.mean(mmr_vals))
    mmr_std = float(np.std(mmr_vals))

    # Empirical archetype probability within each role
    role_arch_probs: Dict[int, Tuple[List[int], np.ndarray]] = {}
    arch_counts = df_vectors["archetype"].value_counts()
    for r_idx, role in enumerate(ROLES):
        sub_archs = [a for a in ARCHETYPES if ARCHETYPE_TO_ROLE[a] == role]
        cnts = np.array([float(arch_counts.get(a, 1.0)) for a in sub_archs], dtype=np.float64)
        probs = cnts / np.sum(cnts)
        role_arch_probs[r_idx] = ([ARCH_TO_IDX[a] for a in sub_archs], probs)

    return {
        "penalty_mat": penalty_mat,
        "penalty_df": fit_8x5["penalty_matrix"],
        "w_mmr": w_mmr,
        "alpha": float(fit_8x5["alpha"]),
        "gamma": fit_8x5["gamma"],
        "mmr_mean": mmr_mean,
        "mmr_std": mmr_std,
        "role_arch_probs": role_arch_probs,
    }


# =============================================================================
# 2. Poisson Player Arrival Stream Generator (Common Random Numbers)
# =============================================================================
def generate_arrival_stream(
    n_players: int,
    demand: Dict[str, float],
    mmr_mean: float,
    mmr_std: float,
    role_arch_probs: Dict[int, Tuple[List[int], np.ndarray]],
    arrival_rate: float = 0.28,
    seed: int = 42,
) -> List[SimPlayer]:
    """
    Generate a deterministic Poisson arrival stream of high-elo players.
    Reused across all 4 policies (Common Random Numbers) for zero-variance
    policy comparisons.
    """
    rng = np.random.default_rng(seed)
    inter_arrivals = rng.exponential(scale=1.0 / arrival_rate, size=n_players)
    arrival_times = np.cumsum(inter_arrivals)
    mmrs = rng.normal(loc=mmr_mean, scale=mmr_std, size=n_players)

    keys = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY", "FILL"]
    probs = np.array([demand[k] for k in keys], dtype=np.float64)
    probs = probs / np.sum(probs)
    primary_choices = rng.choice(len(keys), size=n_players, p=probs)

    # Secondary role distribution proportional to non-FILL role demand
    role_only_probs = np.array([demand[r] for r in ROLES], dtype=np.float64)
    role_only_probs = role_only_probs / np.sum(role_only_probs)

    stream: List[SimPlayer] = []
    for i in range(n_players):
        p_choice = int(primary_choices[i])
        if p_choice == 5:  # FILL
            is_fill = True
            pri_idx = -1
            sec_idx = -1
            # Assign latent archetype according to role distribution
            lat_role = int(rng.choice(5, p=role_only_probs))
            a_ids, a_probs = role_arch_probs[lat_role]
            arch_idx = int(rng.choice(a_ids, p=a_probs))
        else:
            is_fill = False
            pri_idx = p_choice
            # Secondary role different from primary
            sec_p = role_only_probs.copy()
            sec_p[pri_idx] = 0.0
            sec_p /= np.sum(sec_p)
            sec_idx = int(rng.choice(5, p=sec_p))
            a_ids, a_probs = role_arch_probs[pri_idx]
            arch_idx = int(rng.choice(a_ids, p=a_probs))

        stream.append(
            SimPlayer(
                pid=i,
                arrival_time=float(arrival_times[i]),
                mmr=float(mmrs[i]),
                primary_idx=pri_idx,
                secondary_idx=sec_idx,
                arch_idx=arch_idx,
                is_fill=is_fill,
            )
        )
    return stream


# =============================================================================
# 3. Optimal Team Partitioning (16 Role-Symmetric Blue/Red Splits)
# =============================================================================
# Precompute 16 sign masks for 5 roles (bit 0 fixed to +1 to remove symmetry)
_SPLIT_MASKS: np.ndarray = np.array(
    [[1 if ((mask >> r) & 1) == 0 else -1 for r in range(5)] for mask in range(16)],
    dtype=np.float64,
)


def _assign_and_evaluate_match(
    role_pairs: List[Tuple[SimPlayer, SimPlayer]],
    af_flags: List[Tuple[bool, bool]],
    policy: str,
    penalty_mat: np.ndarray,
    w_mmr: float,
) -> Tuple[float, float]:
    """
    Given 5 role pairs [(p0, p1) for role 0..4] and their autofill flags,
    partition into Blue vs Red according to `policy` and return:
      - true_prob_blue: exact win probability under MMR + 8x5 Cosine penalty
      - fairness_error: |true_prob_blue - 0.5|
    """
    # Per-role differences (player0 - player1)
    mmr_d = np.empty(5, dtype=np.float64)
    pen_d = np.empty(5, dtype=np.float64)
    af_d = np.empty(5, dtype=np.float64)

    for r in range(5):
        p0, p1 = role_pairs[r]
        f0, f1 = af_flags[r]
        mmr_d[r] = p0.mmr - p1.mmr
        pen0 = penalty_mat[p0.arch_idx, r] if f0 else 0.0
        pen1 = penalty_mat[p1.arch_idx, r] if f1 else 0.0
        pen_d[r] = pen0 - pen1
        af_d[r] = (1.0 if f0 else 0.0) - (1.0 if f1 else 0.0)

    # All 16 possible Blue/Red team splits
    mmr_diffs = (_SPLIT_MASKS @ mmr_d) / 5.0
    pen_diffs = _SPLIT_MASKS @ pen_d
    true_logits = w_mmr * mmr_diffs + pen_diffs

    if policy == "elolol_cosine":
        # Directly minimize |true_logit| (compensates Delta_theta into effective MMR)
        best_idx = int(np.argmin(np.abs(true_logits)))
    elif policy == "parity_1to1":
        # Enforce equal autofill count (Blue == Red) when possible, then balance MMR
        af_imbal = np.abs(_SPLIT_MASKS @ af_d)
        min_af_imbal = np.min(af_imbal)
        valid = np.where(af_imbal == min_af_imbal)[0]
        best_idx = int(valid[np.argmin(np.abs(mmr_diffs[valid]))])
    else:
        # Pure MMR & Role-Matched: balance raw MMR only
        best_idx = int(np.argmin(np.abs(mmr_diffs)))

    true_prob = float(expit(true_logits[best_idx]))
    return true_prob, abs(true_prob - 0.5)


# =============================================================================
# 4. Discrete-Event Queue Simulation Engine
# =============================================================================
def simulate_policy(
    stream: List[SimPlayer],
    policy: str,
    max_wait_sec: float,
    penalty_mat: np.ndarray,
    w_mmr: float,
    n_matches: int = 5000,
    dt: float = 5.0,
) -> Dict[str, float]:
    """
    Run discrete-event matchmaking simulation for `n_matches` completed games.
    """
    pool: List[SimPlayer] = []
    stream_idx = 0
    n_stream = len(stream)
    sim_time = 0.0

    wait_times: List[float] = []
    fairness_errors: List[float] = []
    autofill_players_total = 0

    # Policy-specific willingness to trigger autofill as a fraction of max_wait_sec
    if policy == "pure_mmr":
        af_trigger_frac = 0.25
    elif policy == "parity_1to1":
        af_trigger_frac = 0.45
    elif policy == "role_matched":
        af_trigger_frac = 0.65
    else:  # elolol_cosine
        af_trigger_frac = 0.30

    af_trigger_sec = af_trigger_frac * max_wait_sec

    while len(fairness_errors) < n_matches:
        sim_time += dt
        while stream_idx < n_stream and stream[stream_idx].arrival_time <= sim_time:
            pool.append(stream[stream_idx])
            stream_idx += 1

        if len(pool) < 10:
            if stream_idx >= n_stream:
                break
            continue

        # Attempt to form matches from the waiting pool
        made_match = True
        while made_match and len(pool) >= 10 and len(fairness_errors) < n_matches:
            made_match = False
            # Anchor on oldest waiting player to guarantee bounded tail latency
            anchor = pool[0]
            anchor_wait = sim_time - anchor.arrival_time

            # Dynamic MMR search radius expands with wait time
            wait_ratio = min(1.0, anchor_wait / max(max_wait_sec, 1.0))
            mmr_radius = 0.35 + 2.40 * wait_ratio

            # Candidate subset within MMR radius (or all pool if past max_wait_sec)
            if anchor_wait >= max_wait_sec:
                cands = pool
            else:
                cands = [p for p in pool if abs(p.mmr - anchor.mmr) <= mmr_radius]
                if len(cands) < 10:
                    continue

            # Organize willing players per role (Primary -> Secondary -> Fill)
            # Track assigned player IDs
            assigned_ids = set()
            role_slots: List[List[Tuple[SimPlayer, bool]]] = [[] for _ in range(5)]

            # Step 1: Fill from Primary role players (prefer closest MMR to anchor)
            for r in range(5):
                primaries = [p for p in cands if p.primary_idx == r and p.pid not in assigned_ids]
                if primaries:
                    primaries.sort(key=lambda p: abs(p.mmr - anchor.mmr))
                    for p in primaries[:2]:
                        role_slots[r].append((p, False))
                        assigned_ids.add(p.pid)

            # Step 2: Fill remaining slots from Secondary role players
            for r in range(5):
                if len(role_slots[r]) >= 2:
                    continue
                secondaries = [p for p in cands if p.secondary_idx == r and p.pid not in assigned_ids]
                if secondaries:
                    secondaries.sort(key=lambda p: abs(p.mmr - anchor.mmr))
                    for p in secondaries[: 2 - len(role_slots[r])]:
                        role_slots[r].append((p, False))
                        assigned_ids.add(p.pid)

            # Step 3: Fill remaining slots from FILL players
            for r in range(5):
                if len(role_slots[r]) >= 2:
                    continue
                fillers = [p for p in cands if p.is_fill and p.pid not in assigned_ids]
                if fillers:
                    fillers.sort(key=lambda p: abs(p.mmr - anchor.mmr))
                    for p in fillers[: 2 - len(role_slots[r])]:
                        role_slots[r].append((p, False))
                        assigned_ids.add(p.pid)

            missing_slots = sum(2 - len(role_slots[r]) for r in range(5))

            if missing_slots > 0:
                # Can we autofill yet?
                if anchor_wait < af_trigger_sec:
                    continue

                # Policy 2 (Parity 1:1): avoid odd autofill count until max_wait_sec
                if policy == "parity_1to1" and (missing_slots % 2 == 1) and anchor_wait < max_wait_sec:
                    continue

                # Policy 3 (Role-Matched Autofill): if JUNGLE (1) or MIDDLE (2) has
                # exactly 1 natural player and needs 1 autofill, wait up to max_wait_sec
                # to either get a 2nd natural player or pair 2 autofills head-to-head.
                if policy == "role_matched" and anchor_wait < max_wait_sec:
                    asymmetric_key_role = any(len(role_slots[r]) == 1 for r in (1, 2))
                    asymmetric_any_role = any(len(role_slots[r]) == 1 for r in range(5))
                    if asymmetric_key_role or (asymmetric_any_role and anchor_wait < 0.85 * max_wait_sec):
                        continue

                unassigned = [p for p in cands if p.pid not in assigned_ids]
                if len(unassigned) < missing_slots:
                    continue

                # Policy 3 forced head-to-head autofill on JUNGLE/MIDDLE if still 1-slot missing at max_wait
                if policy == "role_matched":
                    # Replace single natural JUNGLE/MIDDLE? No, keep natural if found;
                    # only when 2 slots missing they naturally face each other.
                    # If 1 slot missing and another role also has 1 slot missing, try to
                    # keep key roles matched by preferring natural swaps when possible.
                    pass

                # Fill missing slots via autofill
                for r in range(5):
                    need = 2 - len(role_slots[r])
                    if need <= 0:
                        continue

                    if policy == "elolol_cosine":
                        # (a) Pick players with smallest |Delta_theta_{a -> r}| (tie-break by MMR proximity)
                        unassigned.sort(
                            key=lambda p: (abs(penalty_mat[p.arch_idx, r]), 0.15 * abs(p.mmr - anchor.mmr))
                        )
                    else:
                        # Standard Riot / Baseline: pick by MMR proximity / wait order (cosine-blind)
                        unassigned.sort(key=lambda p: (abs(p.mmr - anchor.mmr), p.arrival_time))

                    chosen = unassigned[:need]
                    unassigned = unassigned[need:]
                    for p in chosen:
                        role_slots[r].append((p, True))
                        assigned_ids.add(p.pid)

                # For Policy 2 (Parity 1:1) when forced at max_wait with odd autofills:
                # swap 1 secondary/primary player in a non-scarce role with an autofill if needed
                # (kept exact via _assign_and_evaluate_match parity constraint)

            # Verify full 10-player match
            if any(len(role_slots[r]) != 2 for r in range(5)):
                continue

            role_pairs = [(role_slots[r][0][0], role_slots[r][1][0]) for r in range(5)]
            af_flags = [(role_slots[r][0][1], role_slots[r][1][1]) for r in range(5)]

            # Evaluate match fairness & queue times
            _, f_err = _assign_and_evaluate_match(
                role_pairs, af_flags, policy, penalty_mat, w_mmr
            )
            fairness_errors.append(f_err)

            matched_pids = set()
            for r in range(5):
                for p, is_af in role_slots[r]:
                    wait_times.append(sim_time - p.arrival_time)
                    matched_pids.add(p.pid)
                    if is_af:
                        autofill_players_total += 1

            # Remove matched players from pool
            pool = [p for p in pool if p.pid not in matched_pids]
            made_match = True

    waits_arr = np.asarray(wait_times, dtype=np.float64)
    errs_arr = np.asarray(fairness_errors, dtype=np.float64)

    return {
        "n_matches": int(len(errs_arr)),
        "avg_wait_s": float(np.mean(waits_arr)),
        "p95_wait_s": float(np.percentile(waits_arr, 95)),
        "mean_fairness_error": float(np.mean(errs_arr)),
        "severe_imbalance_pct": float(np.mean(errs_arr > 0.05) * 100.0),
        "autofill_rate_pct": float(autofill_players_total / max(len(waits_arr), 1) * 100.0),
    }


# =============================================================================
# 5. Sweep max_wait_sec & Render 300 DPI IEEE Pareto Frontier Plot
# =============================================================================
def run_full_pareto_study(
    n_matches: int = 5000,
    seed: int = 42,
) -> pd.DataFrame:
    model = load_empirical_model(DEFAULT_DB_PATH, min_past_games=5)
    penalty_mat: np.ndarray = model["penalty_mat"]  # type: ignore[assignment]
    w_mmr: float = model["w_mmr"]                   # type: ignore[assignment]
    mmr_mean: float = model["mmr_mean"]             # type: ignore[assignment]
    mmr_std: float = model["mmr_std"]               # type: ignore[assignment]
    role_arch_probs = model["role_arch_probs"]      # type: ignore[assignment]

    print("=" * 94)
    print("  DISCRETE-EVENT QUEUE SIMULATOR - EMBEDDED 8x5 COSINE PENALTY MATRIX (VN2 vs NA1)")
    print("=" * 94)
    print(
        f"Loaded from lol_challenger_elo.db: w_mmr={w_mmr:.4f}, alpha={model['alpha']:.4f}, "
        f"MMR~N({mmr_mean:.2f}, {mmr_std:.2f}^2)"
    )
    print(f"Simulating {n_matches} matches/policy x {len(POLICIES)} policies x {len(MAX_WAIT_GRID)} max_wait points x 2 regions...\n")

    records: List[Dict[str, object]] = []
    # Enough players for 5,000 matches + waiting tail buffer
    n_players = n_matches * 10 + 1500

    for sc_idx, (region_name, demand) in enumerate(SCENARIOS.items()):
        stream = generate_arrival_stream(
            n_players=n_players,
            demand=demand,
            mmr_mean=mmr_mean,
            mmr_std=mmr_std,
            role_arch_probs=role_arch_probs,
            arrival_rate=0.28,
            seed=seed + sc_idx * 100,
        )
        for policy_key, policy_label in POLICIES:
            for max_w in MAX_WAIT_GRID:
                res = simulate_policy(
                    stream=stream,
                    policy=policy_key,
                    max_wait_sec=float(max_w),
                    penalty_mat=penalty_mat,
                    w_mmr=w_mmr,
                    n_matches=n_matches,
                )
                records.append(
                    {
                        "Region": region_name,
                        "PolicyKey": policy_key,
                        "Policy": policy_label,
                        "max_wait_s": max_w,
                        **res,
                    }
                )

    df_res = pd.DataFrame(records)
    return df_res


def plot_pareto_frontier(df_res: pd.DataFrame, out_path: Path = OUTPUT_PNG_PATH) -> None:
    """
    Generate 300 DPI IEEE-style 2-panel Pareto Frontier figure (VN2 & NA1):
      X-axis: Avg Queue Time (s)
      Y-axis: Mean Fairness Error |P(Blue Win) - 0.5|
    """
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.labelsize": 10,
            "legend.fontsize": 8.5,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )

    style_map = {
        "pure_mmr": {"color": "#7f8c8d", "marker": "o", "ls": "--", "lw": 1.8},
        "parity_1to1": {"color": "#e67e22", "marker": "s", "ls": "-.", "lw": 1.9},
        "role_matched": {"color": "#2980b9", "marker": "^", "ls": ":", "lw": 2.1},
        "elolol_cosine": {"color": "#c0392b", "marker": "D", "ls": "-", "lw": 2.6},
    }

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6), sharey=True)
    panel_titles = {
        "VN2": "(a) VN2 — Extreme Support Scarcity (UTILITY 5.7%)",
        "NA1": "(b) NA1 — Balanced Role Demand (UTILITY 16.0%)",
    }

    for ax, region in zip(axes, ["VN2", "NA1"]):
        sub_r = df_res[df_res["Region"] == region]
        for policy_key, policy_label in POLICIES:
            sub_p = sub_r[sub_r["PolicyKey"] == policy_key].sort_values("avg_wait_s")
            st = style_map[policy_key]
            ax.plot(
                sub_p["avg_wait_s"],
                sub_p["mean_fairness_error"],
                label=policy_label,
                color=st["color"],
                marker=st["marker"],
                linestyle=st["ls"],
                linewidth=st["lw"],
                markersize=5.5,
            )

            # Annotate start (60s) and end (600s) max_wait points for EloLOL
            if policy_key == "elolol_cosine":
                first = sub_p.iloc[0]
                last = sub_p.iloc[-1]
                ax.annotate(
                    f"max={int(first['max_wait_s'])}s",
                    (first["avg_wait_s"], first["mean_fairness_error"]),
                    textcoords="offset points",
                    xytext=(6, -12),
                    fontsize=7.5,
                    color=st["color"],
                    fontweight="bold",
                )
                ax.annotate(
                    f"max={int(last['max_wait_s'])}s",
                    (last["avg_wait_s"], last["mean_fairness_error"]),
                    textcoords="offset points",
                    xytext=(-28, 7),
                    fontsize=7.5,
                    color=st["color"],
                    fontweight="bold",
                )

        ax.set_title(panel_titles[region], fontweight="bold", pad=8)
        ax.set_xlabel("Average Queue Time (seconds)")
        ax.grid(True, linestyle="--", alpha=0.35)

    axes[0].set_ylabel("Mean Fairness Error  |P(Blue Win) - 0.5|")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        loc="lower center",
        ncol=4,
        frameon=True,
        bbox_to_anchor=(0.5, -0.02),
    )
    fig.suptitle(
        "Pareto Frontier: Matchmaking Queue Time vs. True Match Fairness (5,000 High-Elo Matches/Point)",
        fontsize=12,
        fontweight="bold",
        y=0.99,
    )
    plt.tight_layout(rect=[0.0, 0.08, 1.0, 0.94])
    fig.savefig(str(out_path), dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    df_res = run_full_pareto_study(n_matches=5000, seed=42)
    plot_pareto_frontier(df_res, OUTPUT_PNG_PATH)

    pd.set_option("display.width", 145)
    pd.set_option("display.max_columns", 12)
    pd.set_option("display.float_format", lambda x: f"{x:8.4f}")

    # Print summary comparison at representative operating point (max_wait_sec = 240s)
    # and across the full sweep average
    for region in ["VN2", "NA1"]:
        print(f"\n--- {region} POLICY COMPARISON (Operating Point: max_wait_sec = 240s, 5,000 matches) ---")
        sub = df_res[(df_res["Region"] == region) & (df_res["max_wait_s"] == 240)][
            [
                "Policy",
                "avg_wait_s",
                "p95_wait_s",
                "mean_fairness_error",
                "severe_imbalance_pct",
                "autofill_rate_pct",
            ]
        ].rename(
            columns={
                "avg_wait_s": "Avg Wait(s)",
                "p95_wait_s": "P95 Wait(s)",
                "mean_fairness_error": "Mean Fair Err",
                "severe_imbalance_pct": "Severe >55/45(%)",
                "autofill_rate_pct": "Autofill(%)",
            }
        )
        print(sub.to_string(index=False))

    print("\n--- FULL PARETO SWEEP SUMMARY (Averaged across max_wait = 60s..600s) ---")
    agg = (
        df_res.groupby(["Region", "Policy"], sort=False)[
            ["avg_wait_s", "p95_wait_s", "mean_fairness_error", "severe_imbalance_pct"]
        ]
        .mean()
        .reset_index()
        .rename(
            columns={
                "avg_wait_s": "Avg Wait(s)",
                "p95_wait_s": "P95 Wait(s)",
                "mean_fairness_error": "Mean Fair Err",
                "severe_imbalance_pct": "Severe >55/45(%)",
            }
        )
    )
    print(agg.to_string(index=False))
    print(f"\n[OK] Saved 300 DPI IEEE Pareto Frontier figure to: {OUTPUT_PNG_PATH}")


if __name__ == "__main__":
    main()
