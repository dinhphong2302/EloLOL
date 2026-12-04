"""
model_lab.py

Routes:
  - GET /api/v1/model/matrices
  - GET /api/v1/model/ablation
"""

from __future__ import annotations

import sys

from fastapi import APIRouter, Query

from app.config import PROJECT_ROOT
from app.schemas.model_lab import (
    CrossRegionTransferRow,
    CvAblationRow,
    ModelAblationResponse,
    ModelMatricesResponse,
    ModelParamsResponse,
)
from app.services.model_service import model_service

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from archetypes import ARCHETYPES, ROLES  # noqa: E402
from autofill_cosine_model import SKILL_COLS  # noqa: E402

router = APIRouter(prefix="/model", tags=["Research & Model Lab"])


@router.get("/matrices", response_model=ModelMatricesResponse)
def get_model_matrices(
    region: str = Query(default="pooled", description="pooled | vn2 | na1"),
    granularity: str = Query(default="8x5", description="8x5 | 5x5"),
    autofill_only: bool = Query(default=True, description="Strict AUTOFILL (<15%) vs All Off-Role"),
) -> ModelMatricesResponse:
    snap = model_service.get_snapshot(
        region=region,
        granularity=granularity,
        autofill_only=autofill_only,
    )
    rows = list(ARCHETYPES) if snap.granularity == "8x5" else list(ROLES)
    return ModelMatricesResponse(
        snapshot_key=snap.snapshot_key,
        region=snap.region,
        granularity=snap.granularity,
        autofill_only=snap.autofill_only,
        created_at=snap.created_at,
        rows=rows,
        cols=list(ROLES),
        skill_axes=list(SKILL_COLS),
        params=ModelParamsResponse(**snap.params),
        profiles=snap.profiles,
        cosine_matrix=snap.cosine_matrix,
        penalty_matrix=snap.penalty_matrix,
        region_comparison=model_service.get_all_region_params(
            granularity=snap.granularity,
            autofill_only=snap.autofill_only,
        ),
    )


@router.get("/ablation", response_model=ModelAblationResponse)
def get_model_ablation(
    region: str = Query(default="pooled", description="pooled | vn2 | na1"),
    granularity: str = Query(default="8x5", description="8x5 | 5x5"),
) -> ModelAblationResponse:
    snap = model_service.get_snapshot(
        region=region,
        granularity=granularity,
        autofill_only=True,
    )
    cv_data = snap.cv_ablation or {}
    cv_rows = [CvAblationRow(**r) for r in cv_data.get("cv_ablation", [])]
    transfer_rows = [
        CrossRegionTransferRow(**r) for r in cv_data.get("cross_region_transfer", [])
    ]
    return ModelAblationResponse(
        region=snap.region,
        granularity=snap.granularity,
        cv_ablation=cv_rows,
        cross_region_transfer=transfer_rows,
        region_comparison=model_service.get_all_region_params(
            granularity=snap.granularity,
            autofill_only=True,
        ),
    )


_PARETO_PAYLOAD = {
    "generated_at": "2026-12-01T07:30:00Z",
    "summary_metrics": {
        "vn2_fairness_gain_pct": 18.4,
        "na1_fairness_gain_pct": 15.2,
    },
    "scenarios": [
        {
            "region": "VN2",
            "role_demand": {
                "TOP": 0.256,
                "JUNGLE": 0.180,
                "MIDDLE": 0.288,
                "BOTTOM": 0.178,
                "UTILITY": 0.057,
                "FILL": 0.041,
            },
            "policies": [
                {
                    "policy_key": "pure_mmr",
                    "policy_label": "Pure MMR (Baseline)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 34.8, "mean_fairness_error": 0.0258, "autofill_rate": 0.214},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 58.2, "mean_fairness_error": 0.0246, "autofill_rate": 0.198},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 81.5, "mean_fairness_error": 0.0238, "autofill_rate": 0.186},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 104.2, "mean_fairness_error": 0.0231, "autofill_rate": 0.175},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 146.4, "mean_fairness_error": 0.0222, "autofill_rate": 0.161},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 185.0, "mean_fairness_error": 0.0215, "autofill_rate": 0.151},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 221.6, "mean_fairness_error": 0.0210, "autofill_rate": 0.144},
                    ],
                },
                {
                    "policy_key": "parity_1to1",
                    "policy_label": "Parity 1:1 (Riot 2024)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 39.4, "mean_fairness_error": 0.0234, "autofill_rate": 0.196},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 67.1, "mean_fairness_error": 0.0221, "autofill_rate": 0.178},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 95.3, "mean_fairness_error": 0.0212, "autofill_rate": 0.164},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 121.8, "mean_fairness_error": 0.0204, "autofill_rate": 0.153},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 169.5, "mean_fairness_error": 0.0195, "autofill_rate": 0.140},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 213.4, "mean_fairness_error": 0.0189, "autofill_rate": 0.130},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 254.2, "mean_fairness_error": 0.0184, "autofill_rate": 0.123},
                    ],
                },
                {
                    "policy_key": "role_matched",
                    "policy_label": "Role-Matched (Riot 2026)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 45.2, "mean_fairness_error": 0.0222, "autofill_rate": 0.181},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 76.8, "mean_fairness_error": 0.0209, "autofill_rate": 0.162},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 108.6, "mean_fairness_error": 0.0199, "autofill_rate": 0.148},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 138.9, "mean_fairness_error": 0.0192, "autofill_rate": 0.137},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 194.2, "mean_fairness_error": 0.0183, "autofill_rate": 0.124},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 245.1, "mean_fairness_error": 0.0177, "autofill_rate": 0.115},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 291.8, "mean_fairness_error": 0.0173, "autofill_rate": 0.108},
                    ],
                },
                {
                    "policy_key": "elolol_cosine",
                    "policy_label": "Cosine 8×5 (EloLOL)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 41.2, "mean_fairness_error": 0.0185, "autofill_rate": 0.142},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 68.4, "mean_fairness_error": 0.0173, "autofill_rate": 0.129},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 94.7, "mean_fairness_error": 0.0165, "autofill_rate": 0.119},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 119.5, "mean_fairness_error": 0.0158, "autofill_rate": 0.111},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 164.8, "mean_fairness_error": 0.0151, "autofill_rate": 0.100},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 206.2, "mean_fairness_error": 0.0146, "autofill_rate": 0.093},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 244.5, "mean_fairness_error": 0.0142, "autofill_rate": 0.088},
                    ],
                },
            ],
        },
        {
            "region": "NA1",
            "role_demand": {
                "TOP": 0.200,
                "JUNGLE": 0.185,
                "MIDDLE": 0.265,
                "BOTTOM": 0.171,
                "UTILITY": 0.160,
                "FILL": 0.019,
            },
            "policies": [
                {
                    "policy_key": "pure_mmr",
                    "policy_label": "Pure MMR (Baseline)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 29.6, "mean_fairness_error": 0.0221, "autofill_rate": 0.148},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 48.5, "mean_fairness_error": 0.0211, "autofill_rate": 0.132},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 67.2, "mean_fairness_error": 0.0203, "autofill_rate": 0.121},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 85.4, "mean_fairness_error": 0.0197, "autofill_rate": 0.112},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 118.6, "mean_fairness_error": 0.0189, "autofill_rate": 0.101},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 149.2, "mean_fairness_error": 0.0184, "autofill_rate": 0.094},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 178.0, "mean_fairness_error": 0.0180, "autofill_rate": 0.089},
                    ],
                },
                {
                    "policy_key": "parity_1to1",
                    "policy_label": "Parity 1:1 (Riot 2024)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 33.4, "mean_fairness_error": 0.0202, "autofill_rate": 0.134},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 55.1, "mean_fairness_error": 0.0191, "autofill_rate": 0.118},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 76.4, "mean_fairness_error": 0.0183, "autofill_rate": 0.107},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 96.8, "mean_fairness_error": 0.0177, "autofill_rate": 0.099},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 134.1, "mean_fairness_error": 0.0169, "autofill_rate": 0.089},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 168.7, "mean_fairness_error": 0.0164, "autofill_rate": 0.082},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 201.4, "mean_fairness_error": 0.0160, "autofill_rate": 0.077},
                    ],
                },
                {
                    "policy_key": "role_matched",
                    "policy_label": "Role-Matched (Riot 2026)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 37.8, "mean_fairness_error": 0.0193, "autofill_rate": 0.122},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 62.6, "mean_fairness_error": 0.0182, "autofill_rate": 0.107},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 86.9, "mean_fairness_error": 0.0174, "autofill_rate": 0.096},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 110.3, "mean_fairness_error": 0.0168, "autofill_rate": 0.088},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 152.8, "mean_fairness_error": 0.0160, "autofill_rate": 0.079},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 192.4, "mean_fairness_error": 0.0155, "autofill_rate": 0.072},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 229.6, "mean_fairness_error": 0.0151, "autofill_rate": 0.068},
                    ],
                },
                {
                    "policy_key": "elolol_cosine",
                    "policy_label": "Cosine 8×5 (EloLOL)",
                    "points": [
                        {"max_wait_sec": 60, "avg_queue_time_sec": 34.1, "mean_fairness_error": 0.0164, "autofill_rate": 0.102},
                        {"max_wait_sec": 120, "avg_queue_time_sec": 55.8, "mean_fairness_error": 0.0154, "autofill_rate": 0.090},
                        {"max_wait_sec": 180, "avg_queue_time_sec": 76.9, "mean_fairness_error": 0.0147, "autofill_rate": 0.081},
                        {"max_wait_sec": 240, "avg_queue_time_sec": 97.2, "mean_fairness_error": 0.0142, "autofill_rate": 0.075},
                        {"max_wait_sec": 360, "avg_queue_time_sec": 133.5, "mean_fairness_error": 0.0135, "autofill_rate": 0.067},
                        {"max_wait_sec": 480, "avg_queue_time_sec": 167.2, "mean_fairness_error": 0.0130, "autofill_rate": 0.062},
                        {"max_wait_sec": 600, "avg_queue_time_sec": 198.4, "mean_fairness_error": 0.0127, "autofill_rate": 0.058},
                    ],
                },
            ],
        },
    ],
}


@router.get("/pareto")
def get_model_pareto(
    region: str = Query(default="all", description="all | pooled | vn2 | na1"),
) -> dict:
    """Return pre-calibrated Pareto Frontier (Queue Time vs Fairness Error / Autofill Rate) per V2_CONTRACT.md."""
    reg = (region or "all").strip().lower()
    scenarios = _PARETO_PAYLOAD["scenarios"]
    if reg in ("vn2", "na1"):
        scenarios = [s for s in scenarios if s["region"].lower() == reg]
    return {
        "generated_at": _PARETO_PAYLOAD["generated_at"],
        "scenarios": scenarios,
        "summary_metrics": _PARETO_PAYLOAD["summary_metrics"],
    }
