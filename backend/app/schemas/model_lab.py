"""Schemas for Research & Model Lab (/api/v1/model/*)."""

from __future__ import annotations

from typing import Any, Dict, List
from pydantic import BaseModel


class ModelParamsResponse(BaseModel):
    b_blue: float
    w_mmr: float
    w_mmr_std: float
    alpha: float
    gamma: Dict[str, float]
    baseline_b_blue: float
    baseline_w_mmr: float
    baseline_log_loss: float
    fitted_log_loss: float
    log_loss_reduction: float
    n_matches_evaluated: int
    success: bool
    min_past_games: int
    pure_autofill: Dict[str, Any]


class ModelMatricesResponse(BaseModel):
    snapshot_key: str
    region: str
    granularity: str
    autofill_only: bool
    created_at: str
    rows: List[str]
    cols: List[str]
    skill_axes: List[str]
    params: ModelParamsResponse
    profiles: Dict[str, Dict[str, float]]
    cosine_matrix: Dict[str, Dict[str, float]]
    penalty_matrix: Dict[str, Dict[str, float]]
    region_comparison: Dict[str, Dict[str, Any]]


class CvAblationRow(BaseModel):
    model: str
    oos_log_loss: float
    delta: float
    ci_95: str
    p_boot: float
    p_wilcox: float
    roc_auc: float
    ece: float


class CrossRegionTransferRow(BaseModel):
    train_region: str
    test_region: str
    mode: str
    autofill_only: bool
    n_test: int
    base_log_loss: float
    cosine_log_loss: float
    delta: float
    ci_low: float
    ci_high: float
    p_boot: float
    p_wilcox: float
    roc_auc: float
    ece: float


class ModelAblationResponse(BaseModel):
    region: str
    granularity: str
    cv_ablation: List[CvAblationRow]
    cross_region_transfer: List[CrossRegionTransferRow]
    region_comparison: Dict[str, Dict[str, Any]]
