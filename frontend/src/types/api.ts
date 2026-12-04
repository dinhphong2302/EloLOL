export type RegionCode = 'all' | 'pooled' | 'vn2' | 'na1';
export type RoleCode = 'TOP' | 'JUNGLE' | 'MIDDLE' | 'BOTTOM' | 'UTILITY';
export type ArchetypeCode =
  | 'TOP_FIGHTER'
  | 'TOP_TANK'
  | 'JUNGLE_CONTROL'
  | 'JUNGLE_CARRY'
  | 'MID_ROAM'
  | 'MID_CARRY'
  | 'BOTTOM'
  | 'UTILITY';
export type RoleStatus = 'PRIMARY' | 'SECONDARY' | 'AUTOFILL';

export const ROLES: RoleCode[] = ['TOP', 'JUNGLE', 'MIDDLE', 'BOTTOM', 'UTILITY'];
export const ARCHETYPES: ArchetypeCode[] = [
  'TOP_FIGHTER',
  'TOP_TANK',
  'JUNGLE_CONTROL',
  'JUNGLE_CARRY',
  'MID_ROAM',
  'MID_CARRY',
  'BOTTOM',
  'UTILITY',
];

// Overview & Search
export interface RegionCountItem {
  region: string;
  matches: number;
  players: number;
  rows: number;
  strict_autofill_rate: number;
}

export interface RoleStatusDistribution {
  primary: number;
  secondary: number;
  autofill: number;
  eligible_total: number;
  primary_pct: number;
  secondary_pct: number;
  autofill_pct: number;
}

export interface ModelGainSummary {
  granularity: string;
  baseline_log_loss: number;
  fitted_log_loss: number;
  log_loss_reduction: number;
  b_blue: number;
  w_mmr: number;
  alpha: number;
  n_matches_evaluated: number;
}

export interface OverviewResponse {
  region: string;
  ddragon_version: string;
  total_matches: number;
  total_players: number;
  total_participant_rows: number;
  avg_game_duration_minutes: number;
  blue_winrate: number;
  upset_rate: number;
  role_status_distribution: RoleStatusDistribution;
  regions: RegionCountItem[];
  model_gain: ModelGainSummary;
}

export interface SearchPlayerItem {
  puuid: string;
  display_name: string;
  region: string;
  current_main_role: string;
  current_main_archetype: string;
  latest_base_mmr: number;
  total_games: number;
  winrate: number;
  avg_sido_score: number;
}

export interface SearchMatchItem {
  match_id: string;
  region: string;
  game_creation: number;
  game_duration_minutes: number;
  blue_win: number;
  blue_autofill_count: number;
  red_autofill_count: number;
  is_upset: number;
}

export interface SearchChampionItem {
  champion_name: string;
  ddragon_key: string;
  primary_role: string;
  archetype: string;
  games: number;
  winrate: number;
}

export interface SearchResponse {
  query: string;
  players: SearchPlayerItem[];
  matches: SearchMatchItem[];
  champions: SearchChampionItem[];
  notice?: string | null;
}

// Leaderboard & Player Profile
export interface TopChampionItem {
  champion_name: string;
  ddragon_key: string;
  games: number;
  wins: number;
  winrate: number;
  avg_kda: number;
  avg_sido: number;
  avg_vip: number;
  role: string;
  archetype: string;
}

export interface RoleDistributionItem {
  games: number;
  wins: number;
  share: number;
  winrate: number;
}

export interface RankInfo {
  tier: string;
  division: string | null;
  label: string;
  short_label: string;
  lp: number;
  emblem_url: string;
  mini_emblem_url: string;
  color: string;
  bg: string;
  border: string;
  source: string;
}

export interface LeaderboardEntry {
  rank: number;
  puuid: string;
  display_name: string;
  region: string;
  current_main_role: string;
  current_main_archetype: string;
  latest_base_mmr: number;
  total_games: number;
  wins: number;
  losses: number;
  winrate: number;
  avg_sido_score: number;
  sido_grade: string;
  sido_percentile: number;
  avg_vip_score: number;
  autofill_games: number;
  autofill_wins: number;
  autofill_winrate: number | null;
  top_champions: TopChampionItem[];
  tags: string[];
  rank_info?: RankInfo | null;
}

export interface LeaderboardResponse {
  region: string;
  page: number;
  limit: number;
  total: number;
  total_pages: number;
  items: LeaderboardEntry[];
}

export interface SkillRadar5Axis {
  s1_laning_trade: number;
  s2_macro_objective: number;
  s3_roaming_tempo: number;
  s4_vision_engage: number;
  s5_teamfight_survival: number;
}

export interface SidoBreakdown {
  avg_sido_score: number;
  sido_grade: string;
  sido_percentile: number;
  avg_v_pre_obj: number;
  avg_t_roam: number;
  avg_e_engage: number;
  avg_r_deficit: number;
  avg_z_v_pre_obj: number;
  avg_z_t_roam: number;
  avg_z_e_engage: number;
  avg_z_r_deficit: number;
}

export interface RoleMasteryStats {
  primary_games: number;
  primary_wins: number;
  primary_winrate: number | null;
  secondary_games: number;
  secondary_wins: number;
  secondary_winrate: number | null;
  autofill_games: number;
  autofill_wins: number;
  autofill_winrate: number | null;
}

export interface AutofillRiskEntry {
  target_role: string;
  is_native_role: boolean;
  cosine_similarity: number;
  gamma_c: number;
  logit_penalty: number;
  expected_winrate_delta_pct: number;
  equivalent_mmr_sigma: number;
}

export interface PlayerProfileResponse {
  puuid: string;
  display_name: string;
  game_name: string | null;
  tag_line: string | null;
  region: string;
  leaderboard_rank: number;
  total_games: number;
  wins: number;
  losses: number;
  winrate: number;
  latest_base_mmr: number;
  latest_game_creation: number;
  current_main_role: string;
  current_main_archetype: string;
  avg_vip_score: number;
  tags: string[];
  skill_radar_player: SkillRadar5Axis;
  skill_radar_archetype_avg: SkillRadar5Axis;
  sido_breakdown: SidoBreakdown;
  role_mastery: RoleMasteryStats;
  role_distribution: Record<string, RoleDistributionItem>;
  autofill_risk_matrix: AutofillRiskEntry[];
  top_champions: TopChampionItem[];
  rank_info?: RankInfo | null;
}

export interface PlayerMatchItem {
  match_id: string;
  region: string;
  game_creation: number;
  game_duration_minutes: number;
  team_id: number;
  win: number;
  team_position: string;
  champion_name: string;
  ddragon_key: string;
  archetype: string;
  base_mmr: number;
  kda: number;
  deaths_per_minute: number;
  gold_per_minute: number;
  damage_per_minute: number;
  team_damage_percentage: number;
  vision_score_per_minute: number;
  kill_participation: number;
  lane_minions_first_10_min: number;
  solo_kills: number;
  sido_score: number;
  sido_grade: string;
  vip_score: number;
  badge: string | null;
  main_role: string | null;
  main_archetype: string | null;
  role_status: string | null;
  is_autofill: number;
  cosine_sim_8x5: number | null;
  autofill_logit_penalty: number;
  team_pre_game_win_prob: number;
  is_upset: number;
  tags: string[];
}

export interface PlayerMatchesResponse {
  puuid: string;
  page: number;
  limit: number;
  total: number;
  total_pages: number;
  items: PlayerMatchItem[];
}

// Match Detail & Featured
export interface MatchParticipantDetail {
  puuid: string;
  display_name: string;
  team_id: number;
  win: number;
  team_position: string;
  champion_name: string;
  ddragon_key: string;
  archetype: string;
  base_mmr: number;
  kda: number;
  deaths_per_minute: number;
  gold_per_minute: number;
  damage_per_minute: number;
  team_damage_percentage: number;
  vision_score_per_minute: number;
  kill_participation: number;
  lane_minions_first_10_min: number;
  solo_kills: number;
  s1_laning_trade: number;
  s2_macro_objective: number;
  s3_roaming_tempo: number;
  s4_vision_engage: number;
  s5_teamfight_survival: number;
  v_pre_obj: number;
  t_roam: number;
  e_engage: number;
  r_deficit: number;
  z_v_pre_obj: number;
  z_t_roam: number;
  z_e_engage: number;
  z_r_deficit: number;
  sido_score: number;
  sido_grade: string;
  vip_score: number;
  badge: string | null;
  main_role: string | null;
  main_archetype: string | null;
  past_games_count: number;
  past_role_ratio: number | null;
  role_status: string | null;
  is_autofill: number;
  cosine_sim_8x5: number | null;
  autofill_logit_penalty: number;
  tags: string[];
}

export interface WaterfallStep {
  label: string;
  logit_delta: number;
  cumulative_logit: number;
  cumulative_blue_prob: number;
}

export interface MatchAttribution {
  b_blue_logit: number;
  mmr_diff_logit: number;
  blue_autofill_logit: number;
  red_autofill_logit: number;
  net_autofill_logit: number;
  total_logit: number;
  blue_win_prob_base: number;
  blue_win_prob_cosine: number;
  red_win_prob_cosine: number;
  waterfall: WaterfallStep[];
}

export interface LaneComparisonItem {
  role: string;
  blue_puuid: string | null;
  red_puuid: string | null;
  blue_champion: string | null;
  red_champion: string | null;
  sido_diff: number;
  z_v_pre_obj_diff: number;
  z_t_roam_diff: number;
  z_e_engage_diff: number;
  z_r_deficit_diff: number;
  s1_diff: number;
  s2_diff: number;
  s3_diff: number;
  s4_diff: number;
  s5_diff: number;
  vip_score_diff: number;
}

export interface MatchDetailResponse {
  match_id: string;
  region: string;
  game_creation: number;
  game_duration_minutes: number;
  blue_win: number;
  blue_avg_mmr: number;
  red_avg_mmr: number;
  mmr_diff: number;
  blue_autofill_count: number;
  red_autofill_count: number;
  is_upset: number;
  mvp_puuid: string | null;
  ace_puuid: string | null;
  attribution: MatchAttribution;
  blue_team: MatchParticipantDetail[];
  red_team: MatchParticipantDetail[];
  lane_diffs: LaneComparisonItem[];
}

export interface FeaturedMatchItem {
  match_id: string;
  region: string;
  game_creation: number;
  game_duration_minutes: number;
  blue_win: number;
  blue_avg_mmr: number;
  red_avg_mmr: number;
  mmr_diff: number;
  blue_autofill_count: number;
  red_autofill_count: number;
  total_autofill_count: number;
  blue_win_prob_base: number;
  blue_win_prob_cosine: number;
  net_autofill_logit: number;
  is_upset: number;
  highlight_metric: number;
  highlight_label: string;
}

export interface FeaturedMatchesResponse {
  type: string;
  region: string;
  items: FeaturedMatchItem[];
}

// Simulator
export interface LobbyPlayerInput {
  puuid?: string | null;
  name?: string | null;
  base_mmr: number;
  main_archetype?: string | null;
  main_role?: string | null;
  assigned_role: RoleCode;
  role_status: RoleStatus;
  past_role_ratios?: Record<string, number> | null;
}

export interface SimulatorPredictRequest {
  region: RegionCode;
  granularity: '8x5' | '5x5';
  autofill_only: boolean;
  blue: LobbyPlayerInput[];
  red: LobbyPlayerInput[];
}

export interface LobbyAttribution {
  b_blue_logit: number;
  mmr_diff_logit: number;
  blue_autofill_logit: number;
  red_autofill_logit: number;
  net_autofill_logit: number;
  total_logit: number;
}

export interface DodgeAdvisor {
  risk_level: string;
  autofill_winrate_swing_pct: number;
  summary: string;
}

export interface PlayerImpactItem {
  team_id: number;
  puuid: string | null;
  assigned_role: string;
  main_archetype: string;
  role_status: string;
  cosine_similarity: number;
  gamma_c: number;
  logit_penalty: number;
  win_prob_delta_pct: number;
  equivalent_mmr_sigma: number;
}

export interface SimulatorPredictResponse {
  region: string;
  granularity: string;
  autofill_only: boolean;
  blue_win_prob_baseline: number;
  blue_win_prob_cosine: number;
  red_win_prob_cosine: number;
  attribution: LobbyAttribution;
  dodge_advisor: DodgeAdvisor;
  player_impacts: PlayerImpactItem[];
}

export interface RoleSwapOptimizeRequest {
  region: RegionCode;
  granularity: '8x5' | '5x5';
  autofill_only: boolean;
  base_logit: number;
  top_k?: number;
  team_players: LobbyPlayerInput[];
}

export interface RoleSwapAssignmentItem {
  player_index: number;
  puuid: string | null;
  main_archetype: string | null;
  from_role: string;
  to_role: string;
  role_status: string;
  cosine_similarity: number;
  logit_penalty: number;
  changed: boolean;
}

export interface RoleSwapSuggestion {
  rank: number;
  total_logit_penalty: number;
  logit_gain: number;
  win_prob_gain_pct: number;
  players_moved: number;
  assignments: RoleSwapAssignmentItem[];
  swap_summary: string[];
}

export interface RoleSwapOptimizeResponse {
  region: string;
  granularity: string;
  autofill_only: boolean;
  current_total_logit_penalty: number;
  best_total_logit_penalty: number;
  max_win_prob_gain_pct: number;
  suggestions: RoleSwapSuggestion[];
}

export interface RandomSimulatorMatchResponse {
  match_id: string;
  region: string;
  blue_win: number;
  blue: LobbyPlayerInput[];
  red: LobbyPlayerInput[];
}

export interface LiveGameLookupResponse {
  source: 'riot_spectator' | 'fallback_sample' | string;
  game_id: string;
  region: string;
  game_mode: string;
  game_length_sec: number;
  matched_db_players: number;
  notice: string | null;
  blue: LobbyPlayerInput[];
  red: LobbyPlayerInput[];
}

// Champions
export interface ChampionMetaItem {
  champion_name: string;
  ddragon_key: string;
  team_position: string;
  archetype: string;
  games: number;
  wins: number;
  winrate: number;
  pick_rate: number;
  avg_kda: number;
  avg_dpm: number;
  avg_gpm: number;
  avg_sido_score: number;
  sido_grade: string;
  avg_vip_score: number;
  autofill_games: number;
  autofill_winrate: number | null;
  autofill_avg_sido: number | null;
  tier: string;
}

export interface ArchetypeDnaItem {
  archetype: string;
  native_role: string;
  games: number;
  winrate: number;
  avg_sido_score: number;
  avg_s1: number;
  avg_s2: number;
  avg_s3: number;
  avg_s4: number;
  avg_s5: number;
}

export interface ChampionsResponse {
  region: string;
  role: string | null;
  archetype: string | null;
  autofill_only: boolean;
  min_games: number;
  total_champions: number;
  champions: ChampionMetaItem[];
  archetype_dna: ArchetypeDnaItem[];
}

// Model Lab
export interface ModelParamsResponse {
  b_blue: number;
  w_mmr: number;
  w_mmr_std: number;
  alpha: number;
  gamma: Record<string, number>;
  baseline_b_blue: number;
  baseline_w_mmr: number;
  baseline_log_loss: number;
  fitted_log_loss: number;
  log_loss_reduction: number;
  n_matches_evaluated: number;
  success: boolean;
  min_past_games: number;
  pure_autofill: Record<string, unknown>;
}

export interface ModelMatricesResponse {
  snapshot_key: string;
  region: string;
  granularity: string;
  autofill_only: boolean;
  created_at: string;
  rows: string[];
  cols: string[];
  skill_axes: string[];
  params: ModelParamsResponse;
  profiles: Record<string, Record<string, number>>;
  cosine_matrix: Record<string, Record<string, number>>;
  penalty_matrix: Record<string, Record<string, number>>;
  region_comparison: Record<string, Record<string, unknown>>;
}

export interface CvAblationRow {
  model: string;
  oos_log_loss: number;
  delta: number;
  ci_95: string;
  p_boot: number;
  p_wilcox: number;
  roc_auc: number;
  ece: number;
}

export interface CrossRegionTransferRow {
  train_region: string;
  test_region: string;
  mode: string;
  autofill_only: boolean;
  n_test: number;
  base_log_loss: number;
  cosine_log_loss: number;
  delta: number;
  ci_low: number;
  ci_high: number;
  p_boot: number;
  p_wilcox: number;
  roc_auc: number;
  ece: number;
}

export interface ModelAblationResponse {
  region: string;
  granularity: string;
  cv_ablation: CvAblationRow[];
  cross_region_transfer: CrossRegionTransferRow[];
  region_comparison: Record<string, Record<string, unknown>>;
}
