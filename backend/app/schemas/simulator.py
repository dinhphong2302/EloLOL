"""Schemas for Live Lobby Simulator & Role-Swap Optimizer."""

from __future__ import annotations

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

VALID_ROLES = {"TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"}
VALID_ARCHETYPES = {
    "TOP_FIGHTER",
    "TOP_TANK",
    "JUNGLE_CONTROL",
    "JUNGLE_CARRY",
    "MID_ROAM",
    "MID_CARRY",
    "BOTTOM",
    "UTILITY",
}
VALID_STATUSES = {"PRIMARY", "SECONDARY", "AUTOFILL"}


class LobbyPlayerInput(BaseModel):
    puuid: Optional[str] = None
    name: Optional[str] = None
    base_mmr: float = Field(default=2.5, ge=-5.0, le=15.0)
    main_archetype: Optional[str] = None
    main_role: Optional[str] = None
    assigned_role: str
    role_status: str = "PRIMARY"
    past_role_ratios: Optional[Dict[str, float]] = None

    @field_validator("assigned_role")
    @classmethod
    def validate_assigned_role(cls, v: str) -> str:
        up = v.strip().upper()
        if up not in VALID_ROLES:
            raise ValueError(f"assigned_role must be one of {sorted(VALID_ROLES)}")
        return up

    @field_validator("main_archetype")
    @classmethod
    def validate_main_archetype(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        up = v.strip().upper()
        if up not in VALID_ARCHETYPES:
            raise ValueError(f"main_archetype must be one of {sorted(VALID_ARCHETYPES)}")
        return up

    @field_validator("main_role")
    @classmethod
    def validate_main_role(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        up = v.strip().upper()
        if up not in VALID_ROLES:
            raise ValueError(f"main_role must be one of {sorted(VALID_ROLES)}")
        return up

    @field_validator("role_status")
    @classmethod
    def validate_role_status(cls, v: str) -> str:
        up = v.strip().upper()
        if up not in VALID_STATUSES:
            raise ValueError(f"role_status must be one of {sorted(VALID_STATUSES)}")
        return up


class SimulatorPredictRequest(BaseModel):
    region: Literal["pooled", "vn2", "na1", "all"] = "pooled"
    granularity: Literal["8x5", "5x5"] = "8x5"
    autofill_only: bool = True
    blue: List[LobbyPlayerInput] = Field(..., min_length=5, max_length=5)
    red: List[LobbyPlayerInput] = Field(..., min_length=5, max_length=5)


class LobbyAttribution(BaseModel):
    b_blue_logit: float
    mmr_diff_logit: float
    blue_autofill_logit: float
    red_autofill_logit: float
    net_autofill_logit: float
    total_logit: float


class DodgeAdvisor(BaseModel):
    risk_level: str
    autofill_winrate_swing_pct: float
    summary: str


class PlayerImpactItem(BaseModel):
    team_id: int
    puuid: Optional[str] = None
    assigned_role: str
    main_archetype: str
    role_status: str
    cosine_similarity: float
    gamma_c: float
    logit_penalty: float
    win_prob_delta_pct: float
    equivalent_mmr_sigma: float


class SimulatorPredictResponse(BaseModel):
    region: str
    granularity: str
    autofill_only: bool
    blue_win_prob_baseline: float
    blue_win_prob_cosine: float
    red_win_prob_cosine: float
    attribution: LobbyAttribution
    dodge_advisor: DodgeAdvisor
    player_impacts: List[PlayerImpactItem]


class RoleSwapOptimizeRequest(BaseModel):
    region: Literal["pooled", "vn2", "na1", "all"] = "pooled"
    granularity: Literal["8x5", "5x5"] = "8x5"
    autofill_only: bool = True
    base_logit: float = 0.0
    top_k: int = Field(default=3, ge=1, le=10)
    team_players: List[LobbyPlayerInput] = Field(..., min_length=5, max_length=5)


class RoleSwapAssignmentItem(BaseModel):
    player_index: int
    puuid: Optional[str] = None
    main_archetype: Optional[str] = None
    from_role: str
    to_role: str
    role_status: str
    cosine_similarity: float
    logit_penalty: float
    changed: bool


class RoleSwapSuggestion(BaseModel):
    rank: int
    total_logit_penalty: float
    logit_gain: float
    win_prob_gain_pct: float
    players_moved: int
    assignments: List[RoleSwapAssignmentItem]
    swap_summary: List[str]


class RoleSwapOptimizeResponse(BaseModel):
    region: str
    granularity: str
    autofill_only: bool
    current_total_logit_penalty: float
    best_total_logit_penalty: float
    max_win_prob_gain_pct: float
    suggestions: List[RoleSwapSuggestion]
