"""Schemas for Match Detail, Featured Matches, Waterfall Attribution, and Lane Diff."""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel


class MatchParticipantDetail(BaseModel):
    puuid: str
    display_name: str
    team_id: int
    win: int
    team_position: str
    champion_name: str
    ddragon_key: str
    archetype: str
    base_mmr: float
    kda: float
    deaths_per_minute: float
    gold_per_minute: float
    damage_per_minute: float
    team_damage_percentage: float
    vision_score_per_minute: float
    kill_participation: float
    lane_minions_first_10_min: float
    solo_kills: float
    s1_laning_trade: float
    s2_macro_objective: float
    s3_roaming_tempo: float
    s4_vision_engage: float
    s5_teamfight_survival: float
    v_pre_obj: float
    t_roam: float
    e_engage: float
    r_deficit: float
    z_v_pre_obj: float
    z_t_roam: float
    z_e_engage: float
    z_r_deficit: float
    sido_score: float
    sido_grade: str
    vip_score: float
    badge: Optional[str] = None
    main_role: Optional[str] = None
    main_archetype: Optional[str] = None
    past_games_count: int
    past_role_ratio: Optional[float] = None
    role_status: Optional[str] = None
    is_autofill: int
    cosine_sim_8x5: Optional[float] = None
    autofill_logit_penalty: float
    tags: List[str]


class WaterfallStep(BaseModel):
    label: str
    logit_delta: float
    cumulative_logit: float
    cumulative_blue_prob: float


class MatchAttribution(BaseModel):
    b_blue_logit: float
    mmr_diff_logit: float
    blue_autofill_logit: float
    red_autofill_logit: float
    net_autofill_logit: float
    total_logit: float
    blue_win_prob_base: float
    blue_win_prob_cosine: float
    red_win_prob_cosine: float
    waterfall: List[WaterfallStep]


class LaneComparisonItem(BaseModel):
    role: str
    blue_puuid: Optional[str] = None
    red_puuid: Optional[str] = None
    blue_champion: Optional[str] = None
    red_champion: Optional[str] = None
    sido_diff: float
    z_v_pre_obj_diff: float
    z_t_roam_diff: float
    z_e_engage_diff: float
    z_r_deficit_diff: float
    s1_diff: float
    s2_diff: float
    s3_diff: float
    s4_diff: float
    s5_diff: float
    vip_score_diff: float


class MatchDetailResponse(BaseModel):
    match_id: str
    region: str
    game_creation: int
    game_duration_minutes: float
    blue_win: int
    blue_avg_mmr: float
    red_avg_mmr: float
    mmr_diff: float
    blue_autofill_count: int
    red_autofill_count: int
    is_upset: int
    mvp_puuid: Optional[str] = None
    ace_puuid: Optional[str] = None
    attribution: MatchAttribution
    blue_team: List[MatchParticipantDetail]
    red_team: List[MatchParticipantDetail]
    lane_diffs: List[LaneComparisonItem]


class FeaturedMatchItem(BaseModel):
    match_id: str
    region: str
    game_creation: int
    game_duration_minutes: float
    blue_win: int
    blue_avg_mmr: float
    red_avg_mmr: float
    mmr_diff: float
    blue_autofill_count: int
    red_autofill_count: int
    total_autofill_count: int
    blue_win_prob_base: float
    blue_win_prob_cosine: float
    net_autofill_logit: float
    is_upset: int
    highlight_metric: float
    highlight_label: str


class FeaturedMatchesResponse(BaseModel):
    type: str
    region: str
    items: List[FeaturedMatchItem]
