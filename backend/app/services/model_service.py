"""
model_service.py

Singleton service wrapping `model_snapshots` (fit by `autofill_cosine_model.py`).
Provides O(1) in-memory access to:
  - 8x5 & 5x5 Cosine Similarity matrices and Logit Penalty matrices
  - Fitted L-BFGS-B parameters (b_blue, w_mmr, alpha, gamma_c)
  - 5-Fold CV Ablation & Cross-Region Transfer metrics
  - Real-time Lobby Win-Probability & Attribution Waterfall prediction (<1ms)
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy.special import expit

from app.config import CACHE_DB_PATH, PROJECT_ROOT, VALID_GRANULARITIES, VALID_REGIONS

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ARCHETYPES, ARCHETYPE_TO_ROLE, ROLES  # noqa: E402


class ModelSnapshot:
    """In-memory representation of a single fitted model snapshot."""

    def __init__(
        self,
        snapshot_key: str,
        region: str,
        granularity: str,
        autofill_only: bool,
        params: Dict[str, Any],
        profiles: Dict[str, Dict[str, float]],
        cosine_matrix: Dict[str, Dict[str, float]],
        penalty_matrix: Dict[str, Dict[str, float]],
        cv_ablation: Dict[str, Any],
        created_at: str,
    ) -> None:
        self.snapshot_key = snapshot_key
        self.region = region
        self.granularity = granularity
        self.autofill_only = autofill_only
        self.params = params
        self.profiles = profiles
        self.cosine_matrix = cosine_matrix
        self.penalty_matrix = penalty_matrix
        self.cv_ablation = cv_ablation
        self.created_at = created_at

    @property
    def b_blue(self) -> float:
        return float(self.params["b_blue"])

    @property
    def w_mmr(self) -> float:
        return float(self.params["w_mmr"])

    @property
    def baseline_b_blue(self) -> float:
        return float(self.params["baseline_b_blue"])

    @property
    def baseline_w_mmr(self) -> float:
        return float(self.params["baseline_w_mmr"])

    @property
    def alpha(self) -> float:
        return float(self.params["alpha"])

    @property
    def gamma(self) -> Dict[str, float]:
        return self.params["gamma"]

    def get_source_key(self, main_archetype: Optional[str], main_role: Optional[str]) -> Optional[str]:
        """Resolve source row key for 8x5 (archetype) or 5x5 (role) matrix."""
        if self.granularity == "8x5":
            if main_archetype and main_archetype in self.cosine_matrix:
                return main_archetype
            if main_role:
                # Fallback from role to default archetype
                fallback = {
                    "TOP": "TOP_FIGHTER",
                    "JUNGLE": "JUNGLE_CONTROL",
                    "MIDDLE": "MID_CARRY",
                    "BOTTOM": "BOTTOM",
                    "UTILITY": "UTILITY",
                }.get(main_role)
                return fallback
            return None
        # 5x5
        if main_role and main_role in self.cosine_matrix:
            return main_role
        if main_archetype and main_archetype in ARCHETYPE_TO_ROLE:
            return ARCHETYPE_TO_ROLE[main_archetype]
        return None

    def compute_player_penalty(
        self,
        assigned_role: str,
        main_archetype: Optional[str] = None,
        main_role: Optional[str] = None,
        role_status: str = "PRIMARY",
    ) -> Tuple[float, float, float]:
        """
        Compute (cosine_similarity, gamma_c, logit_penalty) for a single player.

        SPEC.md 5.2:
          Delta_theta_i = 0 if (autofill_only and role_status != 'AUTOFILL')
                            or native_role(src) == assigned_role
                        = -alpha * gamma_c * (1 - delta^{cos}_{src -> assigned_role})
        """
        role = assigned_role.upper()
        gamma_c = float(self.gamma.get(role, 1.0))
        src_key = self.get_source_key(main_archetype, main_role)

        if src_key is None or role not in ROLES:
            return 1.0, gamma_c, 0.0

        cos_sim = float(self.cosine_matrix.get(src_key, {}).get(role, 1.0))
        native_role = ARCHETYPE_TO_ROLE[src_key] if self.granularity == "8x5" else src_key

        if native_role == role:
            return cos_sim, gamma_c, 0.0

        status_up = (role_status or "PRIMARY").upper()
        if self.autofill_only and status_up != "AUTOFILL":
            return cos_sim, gamma_c, 0.0
        if not self.autofill_only and status_up == "PRIMARY":
            return cos_sim, gamma_c, 0.0

        penalty = -self.alpha * gamma_c * (1.0 - cos_sim)
        return cos_sim, gamma_c, float(penalty)


class ModelService:
    """
    Singleton holding all pre-computed `ModelSnapshot` objects in RAM.
    """

    def __init__(self, cache_db_path: Path = CACHE_DB_PATH) -> None:
        self.cache_db_path = cache_db_path
        self._snapshots: Dict[str, ModelSnapshot] = {}
        self._loaded: bool = False

    def load(self) -> int:
        """Load all snapshots from `opgg_vip_cache.db` into memory."""
        if not self.cache_db_path.exists():
            raise FileNotFoundError(
                f"Cache DB not found at {self.cache_db_path}. "
                "Run `python backend/scripts/build_materialized_db.py` first."
            )
        uri = f"file:{self.cache_db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute("SELECT * FROM model_snapshots").fetchall()
        finally:
            conn.close()

        loaded: Dict[str, ModelSnapshot] = {}
        for row in rows:
            snap = ModelSnapshot(
                snapshot_key=str(row["snapshot_key"]),
                region=str(row["region"]).lower(),
                granularity=str(row["granularity"]),
                autofill_only=bool(row["autofill_only"]),
                params=json.loads(row["params_json"]),
                profiles=json.loads(row["profiles_json"]),
                cosine_matrix=json.loads(row["cosine_matrix_json"]),
                penalty_matrix=json.loads(row["penalty_matrix_json"]),
                cv_ablation=json.loads(row["cv_ablation_json"]) if row["cv_ablation_json"] else {},
                created_at=str(row["created_at"]),
            )
            loaded[snap.snapshot_key] = snap

        self._snapshots = loaded
        self._loaded = True
        return len(loaded)

    @property
    def is_loaded(self) -> bool:
        return self._loaded and len(self._snapshots) > 0

    def get_snapshot(
        self,
        region: str = "pooled",
        granularity: str = "8x5",
        autofill_only: bool = True,
    ) -> ModelSnapshot:
        if not self.is_loaded:
            self.load()
        reg = (region or "pooled").lower()
        if reg == "all":
            reg = "pooled"
        if reg not in VALID_REGIONS:
            reg = "pooled"
        gran = granularity if granularity in VALID_GRANULARITIES else "8x5"
        key = f"{reg}_{gran}_{'strict' if autofill_only else 'all'}"
        if key not in self._snapshots:
            # Fallback to pooled
            key = f"pooled_{gran}_{'strict' if autofill_only else 'all'}"
        return self._snapshots[key]

    def get_all_region_params(
        self,
        granularity: str = "8x5",
        autofill_only: bool = True,
    ) -> Dict[str, Dict[str, Any]]:
        """Return parameter comparison dict across pooled, vn2, na1."""
        out: Dict[str, Dict[str, Any]] = {}
        for reg in VALID_REGIONS:
            key = f"{reg}_{granularity}_{'strict' if autofill_only else 'all'}"
            if key in self._snapshots:
                snap = self._snapshots[key]
                out[reg] = {
                    "n_matches_evaluated": snap.params["n_matches_evaluated"],
                    "b_blue": snap.b_blue,
                    "w_mmr": snap.w_mmr,
                    "alpha": snap.alpha,
                    "gamma": snap.gamma,
                }
        return out

    def predict_lobby(
        self,
        blue_players: List[Dict[str, Any]],
        red_players: List[Dict[str, Any]],
        region: str = "pooled",
        granularity: str = "8x5",
        autofill_only: bool = True,
    ) -> Dict[str, Any]:
        """
        Compute pre-game win probability, logit attribution waterfall, dodge advisor,
        and per-player marginal win-prob & equivalent MMR sigma impact (SPEC.md 5.2 & 7).
        """
        snap = self.get_snapshot(region=region, granularity=granularity, autofill_only=autofill_only)

        blue_mmr = float(np.mean([float(p["base_mmr"]) for p in blue_players]))
        red_mmr = float(np.mean([float(p["base_mmr"]) for p in red_players]))
        mmr_diff = blue_mmr - red_mmr

        blue_penalties: List[Tuple[Dict[str, Any], float, float, float]] = []
        red_penalties: List[Tuple[Dict[str, Any], float, float, float]] = []

        for p in blue_players:
            cos_s, g_c, pen = snap.compute_player_penalty(
                assigned_role=p["assigned_role"],
                main_archetype=p.get("main_archetype"),
                main_role=p.get("main_role"),
                role_status=p.get("role_status", "PRIMARY"),
            )
            blue_penalties.append((p, cos_s, g_c, pen))

        for p in red_players:
            cos_s, g_c, pen = snap.compute_player_penalty(
                assigned_role=p["assigned_role"],
                main_archetype=p.get("main_archetype"),
                main_role=p.get("main_role"),
                role_status=p.get("role_status", "PRIMARY"),
            )
            red_penalties.append((p, cos_s, g_c, pen))

        blue_af_logit = float(sum(x[3] for x in blue_penalties))
        red_af_logit = float(sum(x[3] for x in red_penalties))
        # Net autofill impact on Blue logit: Blue penalty (<=0) - Red penalty (<=0)
        net_af_logit = blue_af_logit - red_af_logit

        b_blue_logit = snap.b_blue
        mmr_diff_logit = snap.w_mmr * mmr_diff
        total_logit = b_blue_logit + mmr_diff_logit + net_af_logit

        baseline_logit = snap.baseline_b_blue + snap.baseline_w_mmr * mmr_diff
        blue_prob_base = float(expit(baseline_logit))
        blue_prob_cosine = float(expit(total_logit))
        red_prob_cosine = 1.0 - blue_prob_cosine

        # Per-player marginal win-prob delta & equivalent MMR sigma
        player_impacts: List[Dict[str, Any]] = []
        w_mmr = snap.w_mmr if abs(snap.w_mmr) > 1e-9 else 1e-9

        for team_id, sign, group in ((100, 1.0, blue_penalties), (200, -1.0, red_penalties)):
            for p, cos_s, g_c, pen in group:
                # Marginal effect of player i on their own team's win probability
                if abs(pen) > 1e-12:
                    prob_without_i = float(expit(total_logit - sign * pen))
                    # For Blue (sign=+1): blue_prob_cosine - prob_without_i (negative)
                    # For Red (sign=-1): (1 - blue_prob_cosine) - (1 - prob_without_i) = prob_without_i - blue_prob_cosine (negative)
                    delta_p_team = (blue_prob_cosine - prob_without_i) * sign
                    eq_mmr = pen / w_mmr
                else:
                    delta_p_team = 0.0
                    eq_mmr = 0.0

                player_impacts.append(
                    {
                        "team_id": team_id,
                        "puuid": p.get("puuid"),
                        "assigned_role": p["assigned_role"].upper(),
                        "main_archetype": p.get("main_archetype")
                        or snap.get_source_key(p.get("main_archetype"), p.get("main_role"))
                        or "UNKNOWN",
                        "role_status": (p.get("role_status") or "PRIMARY").upper(),
                        "cosine_similarity": round(cos_s, 4),
                        "gamma_c": round(g_c, 4),
                        "logit_penalty": round(pen, 4),
                        "win_prob_delta_pct": round(delta_p_team * 100.0, 2),
                        "equivalent_mmr_sigma": round(eq_mmr, 3),
                    }
                )

        # Dodge Advisor assessment
        prob_no_af = float(expit(b_blue_logit + mmr_diff_logit))
        af_swing_pct = (blue_prob_cosine - prob_no_af) * 100.0
        abs_swing = abs(af_swing_pct)

        if abs_swing >= 4.5:
            risk_level = "HIGH_DODGE_RISK"
        elif abs_swing >= 2.0:
            risk_level = "CAUTION"
        else:
            risk_level = "BALANCED"

        # Find worst autofill impact for human-readable summary
        penalized = [pi for pi in player_impacts if pi["logit_penalty"] < -1e-6]
        if not penalized:
            summary = "Balanced lobby: no penalized autofill mismatch detected."
        else:
            worst = min(penalized, key=lambda x: x["logit_penalty"])
            t_name = "Blue" if worst["team_id"] == 100 else "Red"
            summary = (
                f"{t_name} team suffers {worst['win_prob_delta_pct']:+.2f}% win probability "
                f"from {worst['main_archetype']} autofilled to {worst['assigned_role']} "
                f"(equivalent to {worst['equivalent_mmr_sigma']:+.2f}σ MMR)."
            )

        return {
            "region": snap.region,
            "granularity": snap.granularity,
            "autofill_only": snap.autofill_only,
            "blue_win_prob_baseline": round(blue_prob_base, 4),
            "blue_win_prob_cosine": round(blue_prob_cosine, 4),
            "red_win_prob_cosine": round(red_prob_cosine, 4),
            "attribution": {
                "b_blue_logit": round(b_blue_logit, 4),
                "mmr_diff_logit": round(mmr_diff_logit, 4),
                "blue_autofill_logit": round(blue_af_logit, 4),
                "red_autofill_logit": round(red_af_logit, 4),
                "net_autofill_logit": round(net_af_logit, 4),
                "total_logit": round(total_logit, 4),
            },
            "dodge_advisor": {
                "risk_level": risk_level,
                "autofill_winrate_swing_pct": round(af_swing_pct, 2),
                "summary": summary,
            },
            "player_impacts": player_impacts,
        }


# Global singleton instance
model_service = ModelService()
