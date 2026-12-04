"""Schemas for GET /api/v1/overview and GET /api/v1/search."""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel


class RegionCountItem(BaseModel):
    region: str
    matches: int
    players: int
    rows: int
    strict_autofill_rate: float


class RoleStatusDistribution(BaseModel):
    primary: int
    secondary: int
    autofill: int
    eligible_total: int
    primary_pct: float
    secondary_pct: float
    autofill_pct: float


class ModelGainSummary(BaseModel):
    granularity: str
    baseline_log_loss: float
    fitted_log_loss: float
    log_loss_reduction: float
    b_blue: float
    w_mmr: float
    alpha: float
    n_matches_evaluated: int


class OverviewResponse(BaseModel):
    region: str
    ddragon_version: str
    total_matches: int
    total_players: int
    total_participant_rows: int
    avg_game_duration_minutes: float
    blue_winrate: float
    upset_rate: float
    role_status_distribution: RoleStatusDistribution
    regions: List[RegionCountItem]
    model_gain: ModelGainSummary


class SearchPlayerItem(BaseModel):
    puuid: str
    display_name: str
    region: str
    current_main_role: str
    current_main_archetype: str
    latest_base_mmr: float
    total_games: int
    winrate: float
    avg_sido_score: float


class SearchMatchItem(BaseModel):
    match_id: str
    region: str
    game_creation: int
    game_duration_minutes: float
    blue_win: int
    blue_autofill_count: int
    red_autofill_count: int
    is_upset: int


class SearchChampionItem(BaseModel):
    champion_name: str
    ddragon_key: str
    primary_role: str
    archetype: str
    games: int
    winrate: float


class SearchResponse(BaseModel):
    query: str
    players: List[SearchPlayerItem]
    matches: List[SearchMatchItem]
    champions: List[SearchChampionItem]
    notice: Optional[str] = None
