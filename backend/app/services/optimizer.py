"""
optimizer.py

Role-Swap Optimizer (5! = 120 permutations) for OP.GG VIP Live Lobby Simulator.
Evaluates all 120 assignments of 5 teammates to ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
to minimize total team autofill logit penalty (SPEC.md Section 5.3).
"""

from __future__ import annotations

import itertools
import sys
from typing import Any, Dict, List, Optional, Tuple

from scipy.special import expit

from app.config import PROJECT_ROOT
from app.services.model_service import ModelService, ModelSnapshot

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ARCHETYPE_TO_ROLE, ROLES  # noqa: E402


def _infer_role_status_for_candidate(
    player: Dict[str, Any],
    candidate_role: str,
    native_role: Optional[str],
) -> str:
    """
    Determine role_status if `player` is assigned to `candidate_role`:
      1. If `past_role_ratios` dict is provided (from DB history), apply exact 3-state thresholds:
         >= 0.60 PRIMARY, >= 0.15 SECONDARY, < 0.15 AUTOFILL.
      2. Otherwise, if candidate_role == native_role -> PRIMARY;
         else if candidate_role == current assigned_role -> keep player's given role_status;
         else -> AUTOFILL.
    """
    ratios = player.get("past_role_ratios")
    if isinstance(ratios, dict) and candidate_role in ratios and ratios[candidate_role] is not None:
        share = float(ratios[candidate_role])
        if share >= 0.60:
            return "PRIMARY"
        if share >= 0.15:
            return "SECONDARY"
        return "AUTOFILL"

    if native_role and candidate_role == native_role:
        return "PRIMARY"
    if player.get("assigned_role") and candidate_role == str(player["assigned_role"]).upper():
        return str(player.get("role_status") or "AUTOFILL").upper()
    return "AUTOFILL"


class RoleSwapOptimizer:
    """
    Exhaustive 5! = 120 permutation solver for optimal team lane assignments.
    Executes in < 1ms.
    """

    def __init__(self, svc: ModelService) -> None:
        self.svc = svc

    def optimize_team_roles(
        self,
        team_players: List[Dict[str, Any]],
        region: str = "pooled",
        granularity: str = "8x5",
        autofill_only: bool = True,
        base_logit: float = 0.0,
        top_k: int = 3,
    ) -> Dict[str, Any]:
        if len(team_players) != 5:
            raise ValueError("team_players must contain exactly 5 players.")

        snap: ModelSnapshot = self.svc.get_snapshot(
            region=region, granularity=granularity, autofill_only=autofill_only
        )

        # Precompute 5x5 penalty matrix: penalty[player_idx][role_idx]
        # Note: penalties are <= 0.0 (less negative = better)
        n = 5
        pen_table: List[List[Tuple[float, float, str]]] = []
        current_roles: List[str] = []
        current_penalty = 0.0

        for idx, p in enumerate(team_players):
            src_key = snap.get_source_key(p.get("main_archetype"), p.get("main_role"))
            native_role = (
                ARCHETYPE_TO_ROLE[src_key]
                if (src_key and snap.granularity == "8x5" and src_key in ARCHETYPE_TO_ROLE)
                else src_key
            )
            assigned = str(p.get("assigned_role") or ROLES[idx]).upper()
            current_roles.append(assigned)

            # Current assignment penalty
            _, _, cur_pen = snap.compute_player_penalty(
                assigned_role=assigned,
                main_archetype=p.get("main_archetype"),
                main_role=p.get("main_role"),
                role_status=p.get("role_status", "PRIMARY"),
            )
            current_penalty += cur_pen

            row_entries: List[Tuple[float, float, str]] = []
            for role in ROLES:
                cand_status = _infer_role_status_for_candidate(p, role, native_role)
                cos_s, _, pen = snap.compute_player_penalty(
                    assigned_role=role,
                    main_archetype=p.get("main_archetype"),
                    main_role=p.get("main_role"),
                    role_status=cand_status,
                )
                row_entries.append((pen, cos_s, cand_status))
            pen_table.append(row_entries)

        # Evaluate all 5! = 120 permutations
        scored: List[Tuple[float, int, Tuple[int, ...]]] = []
        for perm in itertools.permutations(range(n)):
            # perm[player_idx] = role_idx
            total_pen = sum(pen_table[p_i][r_i][0] for p_i, r_i in enumerate(perm))
            swaps_needed = sum(1 for p_i, r_i in enumerate(perm) if ROLES[r_i] != current_roles[p_i])
            # Sort key: maximize total_pen (closest to 0), tie-break by fewest swaps
            scored.append((total_pen, -swaps_needed, perm))

        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

        current_prob = float(expit(base_logit + current_penalty))
        suggestions: List[Dict[str, Any]] = []

        for rank, (total_pen, neg_swaps, perm) in enumerate(scored[:top_k], start=1):
            opt_prob = float(expit(base_logit + total_pen))
            win_prob_gain_pct = (opt_prob - current_prob) * 100.0
            logit_gain = total_pen - current_penalty

            assignments = []
            swaps = []
            for p_i, r_i in enumerate(perm):
                new_role = ROLES[r_i]
                old_role = current_roles[p_i]
                pen, cos_s, cand_status = pen_table[p_i][r_i]
                player_label = (
                    team_players[p_i].get("name")
                    or team_players[p_i].get("puuid")
                    or f"Player {p_i + 1}"
                )
                assignments.append(
                    {
                        "player_index": p_i,
                        "puuid": team_players[p_i].get("puuid"),
                        "main_archetype": team_players[p_i].get("main_archetype"),
                        "from_role": old_role,
                        "to_role": new_role,
                        "role_status": cand_status,
                        "cosine_similarity": round(cos_s, 4),
                        "logit_penalty": round(pen, 4),
                        "changed": old_role != new_role,
                    }
                )
                if old_role != new_role:
                    swaps.append(
                        f"{player_label} ({team_players[p_i].get('main_archetype') or 'Unknown'}): "
                        f"{old_role} -> {new_role}"
                    )

            suggestions.append(
                {
                    "rank": rank,
                    "total_logit_penalty": round(total_pen, 4),
                    "logit_gain": round(logit_gain, 4),
                    "win_prob_gain_pct": round(win_prob_gain_pct, 2),
                    "players_moved": -neg_swaps,
                    "assignments": assignments,
                    "swap_summary": swaps if swaps else ["Keep current lane assignments (already optimal)."],
                }
            )

        return {
            "region": snap.region,
            "granularity": snap.granularity,
            "autofill_only": snap.autofill_only,
            "current_total_logit_penalty": round(current_penalty, 4),
            "best_total_logit_penalty": suggestions[0]["total_logit_penalty"],
            "max_win_prob_gain_pct": suggestions[0]["win_prob_gain_pct"],
            "suggestions": suggestions,
        }
