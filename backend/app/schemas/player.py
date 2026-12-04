"""Schemas for Leaderboard, Summoner Profile, and Player Match History."""

from __future__ import annotations

from typing import Dict, List, Optional
from pydantic import BaseModel


class TopChampionItem(BaseModel):
    champion_name: str
    ddragon_key: str
    games: int
    wins: int
    winrate: float
    avg_kda: float
    avg_sido: float
    avg_vip: float
    role: str
    archetype: str


class RoleDistributionItem(BaseModel):
    games: int
    wins: int
    share: float
    winrate: float


class RankInfo(BaseModel):
    tier: str
    division: Optional[str] = None
    label: str
    short_label: str
    lp: int
    emblem_url: str
    mini_emblem_url: str
    color: str
    bg: str
    border: str
    source: str = "estimated"


class LeaderboardEntry(BaseModel):
    rank: int
    puuid: str
    display_name: str
    region: str
    current_main_role: str
    current_main_archetype: str
    latest_base_mmr: float
    total_games: int
    wins: int
    losses: int
    winrate: float
    avg_sido_score: float
    sido_grade: str
    sido_percentile: float
    avg_vip_score: float
    autofill_games: int
    autofill_wins: int
    autofill_winrate: Optional[float]
    top_champions: List[TopChampionItem]
    tags: List[str]
    rank_info: Optional[RankInfo] = None


class LeaderboardResponse(BaseModel):
    region: str
    page: int
    limit: int
    total: int
    total_pages: int
    items: List[LeaderboardEntry]


class SkillRadar5Axis(BaseModel):
    s1_laning_trade: float
    s2_macro_objective: float
    s3_roaming_tempo: float
    s4_vision_engage: float
    s5_teamfight_survival: float


class SidoBreakdown(BaseModel):
    avg_sido_score: float
    sido_grade: str
    sido_percentile: float
    avg_v_pre_obj: float
    avg_t_roam: float
    avg_e_engage: float
    avg_r_deficit: float
    avg_z_v_pre_obj: float
    avg_z_t_roam: float
    avg_z_e_engage: float
    avg_z_r_deficit: float


class RoleMasteryStats(BaseModel):
    primary_games: int
    primary_wins: int
    primary_winrate: Optional[float]
    secondary_games: int
    secondary_wins: int
    secondary_winrate: Optional[float]
    autofill_games: int
    autofill_wins: int
    autofill_winrate: Optional[float]


class AutofillRiskEntry(BaseModel):
    target_role: str
    is_native_role: bool
    cosine_similarity: float
    gamma_c: float
    logit_penalty: float
    expected_winrate_delta_pct: float
    equivalent_mmr_sigma: float


class PlayerProfileResponse(BaseModel):
    puuid: str
    display_name: str
    game_name: Optional[str] = None
    tag_line: Optional[str] = None
    region: str
    leaderboard_rank: int
    total_games: int
    wins: int
    losses: int
    winrate: float
    latest_base_mmr: float
    latest_game_creation: int
    current_main_role: str
    current_main_archetype: str
    avg_vip_score: float
    tags: List[str]
    skill_radar_player: SkillRadar5Axis
    skill_radar_archetype_avg: SkillRadar5Axis
    sido_breakdown: SidoBreakdown
    role_mastery: RoleMasteryStats
    role_distribution: Dict[str, RoleDistributionItem]
    autofill_risk_matrix: List[AutofillRiskEntry]
    top_champions: List[TopChampionItem]
    rank_info: Optional[RankInfo] = None


class PlayerMatchItem(BaseModel):
    match_id: str
    region: str
    game_creation: int
    game_duration_minutes: float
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
    sido_score: float
    sido_grade: str
    vip_score: float
    badge: Optional[str] = None
    main_role: Optional[str] = None
    main_archetype: Optional[str] = None
    role_status: Optional[str] = None
    is_autofill: int
    cosine_sim_8x5: Optional[float] = None
    autofill_logit_penalty: float
    team_pre_game_win_prob: float
    is_upset: int
    tags: List[str]


class PlayerMatchesResponse(BaseModel):
    puuid: str
    page: int
    limit: int
    total: int
    total_pages: int
    items: List[PlayerMatchItem]
