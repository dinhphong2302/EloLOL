-- =============================================================================
-- feature_extraction.sql
-- Riot API match-v5 + timeline feature schema, 8-archetype leak-free skill
-- vectors view, and Challenger SIDO composite view.
-- Compatible with SQLite 3.25+ (window functions) with SQRT() function.
-- =============================================================================

DROP VIEW IF EXISTS vw_challenger_sido;
DROP VIEW IF EXISTS vw_player_skill_vectors;
DROP TABLE IF EXISTS match_participants;

CREATE TABLE match_participants (
    match_id                            TEXT    NOT NULL,
    game_creation                       INTEGER NOT NULL, -- Unix timestamp in ms
    game_duration_minutes               REAL    NOT NULL,
    puuid                               TEXT    NOT NULL,
    team_id                             INTEGER NOT NULL, -- 100 (Blue) or 200 (Red)
    win                                 INTEGER NOT NULL, -- 1 = Win, 0 = Loss
    team_position                       TEXT    NOT NULL, -- TOP, JUNGLE, MIDDLE, BOTTOM, UTILITY
    champion_name                       TEXT    NOT NULL,
    base_mmr                            REAL    NOT NULL,

    -- S1: Laning & Trade indicators
    lane_minions_first_10_min           REAL    DEFAULT 0.0,
    max_cs_advantage_on_lane_opponent   REAL    DEFAULT 0.0,
    solo_kills                          REAL    DEFAULT 0.0,
    turret_plates_taken                 REAL    DEFAULT 0.0,
    gold_per_minute                     REAL    DEFAULT 0.0,

    -- S2: Macro & Objective indicators
    damage_dealt_to_objectives          REAL    DEFAULT 0.0,
    damage_dealt_to_buildings           REAL    DEFAULT 0.0,
    dragon_takedowns                    REAL    DEFAULT 0.0,
    baron_takedowns                     REAL    DEFAULT 0.0,
    rift_herald_takedowns               REAL    DEFAULT 0.0,

    -- S3: Roaming & Tempo indicators (includes timeline-derived roam_takedowns < 14m)
    roam_takedowns                      REAL    DEFAULT 0.0,
    kill_participation                  REAL    DEFAULT 0.0,
    takedowns_first_15_min              REAL    DEFAULT 0.0,
    enemy_jungle_monster_kills          REAL    DEFAULT 0.0,

    -- S4: Vision & Engage indicators
    vision_score_per_minute             REAL    DEFAULT 0.0,
    control_wards_placed                REAL    DEFAULT 0.0,
    ward_takedowns                      REAL    DEFAULT 0.0,
    time_ccing_others                   REAL    DEFAULT 0.0,
    effective_heal_and_shielding        REAL    DEFAULT 0.0,

    -- S5: Teamfight & Survival indicators
    damage_per_minute                   REAL    DEFAULT 0.0,
    team_damage_percentage              REAL    DEFAULT 0.0,
    kda                                 REAL    DEFAULT 0.0,
    deaths_per_minute                   REAL    DEFAULT 0.0,

    -- 8-Archetype Sub-Role, Region Tag & 4 Challenger SIDO Metrics (from timeline)
    archetype                           TEXT    DEFAULT NULL,
    region                              TEXT    DEFAULT 'vn2',
    v_pre_obj                           REAL    DEFAULT 0.0,
    t_roam                              REAL    DEFAULT 0.0,
    e_engage                            REAL    DEFAULT 0.0,
    r_deficit                           REAL    DEFAULT 0.0,

    PRIMARY KEY (match_id, puuid)
);

-- Indexes for fast historical main_role / main_archetype lookup (anti-leakage)
CREATE INDEX idx_mp_puuid_time
    ON match_participants (puuid, game_creation, team_position);

CREATE INDEX idx_mp_puuid_time_arch
    ON match_participants (puuid, game_creation, archetype);

CREATE INDEX idx_mp_match_team
    ON match_participants (match_id, team_id);

CREATE INDEX idx_mp_region_match
    ON match_participants (region, match_id);


-- =============================================================================
-- View 1: vw_player_skill_vectors
-- 1. Computes per-match Z-scores for orthogonal skill indicators separating
--    Laners (S1), Junglers (S2), Roamers (S3), Supports/Vision (S4), and
--    Teamfight/Resilience (S5).
-- 2. Aggregates indicators into 5 orthogonal skill axes (S1..S5) and Z-score
--    normalizes each axis within each match (mean = 0, std = 1 per match_id).
-- 3. Determines `main_role` (5 roles), `main_archetype` (8 clusters), and
--    3-state `role_status` (PRIMARY >= 60%, SECONDARY 15%-60%, AUTOFILL < 15%)
--    strictly from past matches (game_creation < current) to guarantee zero
--    data leakage.
-- =============================================================================
CREATE VIEW vw_player_skill_vectors AS
WITH base_features AS (
    SELECT
        p.*,
        -- Jungle CS ratio proxy: enemy jungle monsters vs (enemy jungle + early lane CS + 1)
        COALESCE(enemy_jungle_monster_kills, 0.0) /
            (COALESCE(enemy_jungle_monster_kills, 0.0) + COALESCE(lane_minions_first_10_min, 0.0) + 1.0)
            AS jungle_cs_ratio,
        COALESCE(v_pre_obj, 0.0) AS v_pre_obj_clean,
        COALESCE(t_roam, 0.0)    AS t_roam_clean,
        COALESCE(e_engage, 0.0)  AS e_engage_clean,
        COALESCE(r_deficit, 0.0) AS r_deficit_clean
    FROM match_participants p
),
indicator_stats AS (
    SELECT
        b.*,

        -- S1: Laning & Carry (damage/min, team dmg %, pure lane CS, GPM, building dmg)
        AVG(damage_per_minute) OVER (PARTITION BY match_id) AS m_dpm,
        SQRT(MAX(0.0, AVG(damage_per_minute * damage_per_minute) OVER (PARTITION BY match_id)
            - AVG(damage_per_minute) OVER (PARTITION BY match_id) * AVG(damage_per_minute) OVER (PARTITION BY match_id))) AS sd_dpm,

        AVG(team_damage_percentage) OVER (PARTITION BY match_id) AS m_tdp,
        SQRT(MAX(0.0, AVG(team_damage_percentage * team_damage_percentage) OVER (PARTITION BY match_id)
            - AVG(team_damage_percentage) OVER (PARTITION BY match_id) * AVG(team_damage_percentage) OVER (PARTITION BY match_id))) AS sd_tdp,

        AVG(lane_minions_first_10_min) OVER (PARTITION BY match_id) AS m_cs10,
        SQRT(MAX(0.0, AVG(lane_minions_first_10_min * lane_minions_first_10_min) OVER (PARTITION BY match_id)
            - AVG(lane_minions_first_10_min) OVER (PARTITION BY match_id) * AVG(lane_minions_first_10_min) OVER (PARTITION BY match_id))) AS sd_cs10,

        AVG(gold_per_minute) OVER (PARTITION BY match_id) AS m_gpm,
        SQRT(MAX(0.0, AVG(gold_per_minute * gold_per_minute) OVER (PARTITION BY match_id)
            - AVG(gold_per_minute) OVER (PARTITION BY match_id) * AVG(gold_per_minute) OVER (PARTITION BY match_id))) AS sd_gpm,

        AVG(damage_dealt_to_buildings) OVER (PARTITION BY match_id) AS m_bldg,
        SQRT(MAX(0.0, AVG(damage_dealt_to_buildings * damage_dealt_to_buildings) OVER (PARTITION BY match_id)
            - AVG(damage_dealt_to_buildings) OVER (PARTITION BY match_id) * AVG(damage_dealt_to_buildings) OVER (PARTITION BY match_id))) AS sd_bldg,

        -- S2: Jungle & Objective Macro (jungle_cs_ratio, enemy jg kills, epic monsters, t_roam)
        AVG(jungle_cs_ratio) OVER (PARTITION BY match_id) AS m_jgratio,
        SQRT(MAX(0.0, AVG(jungle_cs_ratio * jungle_cs_ratio) OVER (PARTITION BY match_id)
            - AVG(jungle_cs_ratio) OVER (PARTITION BY match_id) * AVG(jungle_cs_ratio) OVER (PARTITION BY match_id))) AS sd_jgratio,

        AVG(enemy_jungle_monster_kills) OVER (PARTITION BY match_id) AS m_ejg,
        SQRT(MAX(0.0, AVG(enemy_jungle_monster_kills * enemy_jungle_monster_kills) OVER (PARTITION BY match_id)
            - AVG(enemy_jungle_monster_kills) OVER (PARTITION BY match_id) * AVG(enemy_jungle_monster_kills) OVER (PARTITION BY match_id))) AS sd_ejg,

        AVG(dragon_takedowns) OVER (PARTITION BY match_id) AS m_drag,
        SQRT(MAX(0.0, AVG(dragon_takedowns * dragon_takedowns) OVER (PARTITION BY match_id)
            - AVG(dragon_takedowns) OVER (PARTITION BY match_id) * AVG(dragon_takedowns) OVER (PARTITION BY match_id))) AS sd_drag,

        AVG(baron_takedowns) OVER (PARTITION BY match_id) AS m_baron,
        SQRT(MAX(0.0, AVG(baron_takedowns * baron_takedowns) OVER (PARTITION BY match_id)
            - AVG(baron_takedowns) OVER (PARTITION BY match_id) * AVG(baron_takedowns) OVER (PARTITION BY match_id))) AS sd_baron,

        AVG(rift_herald_takedowns) OVER (PARTITION BY match_id) AS m_herald,
        SQRT(MAX(0.0, AVG(rift_herald_takedowns * rift_herald_takedowns) OVER (PARTITION BY match_id)
            - AVG(rift_herald_takedowns) OVER (PARTITION BY match_id) * AVG(rift_herald_takedowns) OVER (PARTITION BY match_id))) AS sd_herald,

        AVG(t_roam_clean) OVER (PARTITION BY match_id) AS m_troam,
        SQRT(MAX(0.0, AVG(t_roam_clean * t_roam_clean) OVER (PARTITION BY match_id)
            - AVG(t_roam_clean) OVER (PARTITION BY match_id) * AVG(t_roam_clean) OVER (PARTITION BY match_id))) AS sd_troam,

        -- S3: Roaming & Tempo (t_roam, roam_takedowns < 14m, KP, early takedowns)
        AVG(roam_takedowns) OVER (PARTITION BY match_id) AS m_roam,
        SQRT(MAX(0.0, AVG(roam_takedowns * roam_takedowns) OVER (PARTITION BY match_id)
            - AVG(roam_takedowns) OVER (PARTITION BY match_id) * AVG(roam_takedowns) OVER (PARTITION BY match_id))) AS sd_roam,

        AVG(kill_participation) OVER (PARTITION BY match_id) AS m_kp,
        SQRT(MAX(0.0, AVG(kill_participation * kill_participation) OVER (PARTITION BY match_id)
            - AVG(kill_participation) OVER (PARTITION BY match_id) * AVG(kill_participation) OVER (PARTITION BY match_id))) AS sd_kp,

        AVG(takedowns_first_15_min) OVER (PARTITION BY match_id) AS m_td15,
        SQRT(MAX(0.0, AVG(takedowns_first_15_min * takedowns_first_15_min) OVER (PARTITION BY match_id)
            - AVG(takedowns_first_15_min) OVER (PARTITION BY match_id) * AVG(takedowns_first_15_min) OVER (PARTITION BY match_id))) AS sd_td15,

        -- S4: Vision & Engage (vision/min, v_pre_obj, control wards, ward takedowns, e_engage, CC, heal/shield)
        AVG(vision_score_per_minute) OVER (PARTITION BY match_id) AS m_vspm,
        SQRT(MAX(0.0, AVG(vision_score_per_minute * vision_score_per_minute) OVER (PARTITION BY match_id)
            - AVG(vision_score_per_minute) OVER (PARTITION BY match_id) * AVG(vision_score_per_minute) OVER (PARTITION BY match_id))) AS sd_vspm,

        AVG(v_pre_obj_clean) OVER (PARTITION BY match_id) AS m_vpre,
        SQRT(MAX(0.0, AVG(v_pre_obj_clean * v_pre_obj_clean) OVER (PARTITION BY match_id)
            - AVG(v_pre_obj_clean) OVER (PARTITION BY match_id) * AVG(v_pre_obj_clean) OVER (PARTITION BY match_id))) AS sd_vpre,

        AVG(control_wards_placed) OVER (PARTITION BY match_id) AS m_cw,
        SQRT(MAX(0.0, AVG(control_wards_placed * control_wards_placed) OVER (PARTITION BY match_id)
            - AVG(control_wards_placed) OVER (PARTITION BY match_id) * AVG(control_wards_placed) OVER (PARTITION BY match_id))) AS sd_cw,

        AVG(ward_takedowns) OVER (PARTITION BY match_id) AS m_wtd,
        SQRT(MAX(0.0, AVG(ward_takedowns * ward_takedowns) OVER (PARTITION BY match_id)
            - AVG(ward_takedowns) OVER (PARTITION BY match_id) * AVG(ward_takedowns) OVER (PARTITION BY match_id))) AS sd_wtd,

        AVG(e_engage_clean) OVER (PARTITION BY match_id) AS m_eeng,
        SQRT(MAX(0.0, AVG(e_engage_clean * e_engage_clean) OVER (PARTITION BY match_id)
            - AVG(e_engage_clean) OVER (PARTITION BY match_id) * AVG(e_engage_clean) OVER (PARTITION BY match_id))) AS sd_eeng,

        AVG(time_ccing_others) OVER (PARTITION BY match_id) AS m_cc,
        SQRT(MAX(0.0, AVG(time_ccing_others * time_ccing_others) OVER (PARTITION BY match_id)
            - AVG(time_ccing_others) OVER (PARTITION BY match_id) * AVG(time_ccing_others) OVER (PARTITION BY match_id))) AS sd_cc,

        AVG(effective_heal_and_shielding) OVER (PARTITION BY match_id) AS m_hs,
        SQRT(MAX(0.0, AVG(effective_heal_and_shielding * effective_heal_and_shielding) OVER (PARTITION BY match_id)
            - AVG(effective_heal_and_shielding) OVER (PARTITION BY match_id) * AVG(effective_heal_and_shielding) OVER (PARTITION BY match_id))) AS sd_hs,

        -- S5: Teamfight & Survival (r_deficit, KDA, low deaths/min, solo kills)
        AVG(r_deficit_clean) OVER (PARTITION BY match_id) AS m_rdef,
        SQRT(MAX(0.0, AVG(r_deficit_clean * r_deficit_clean) OVER (PARTITION BY match_id)
            - AVG(r_deficit_clean) OVER (PARTITION BY match_id) * AVG(r_deficit_clean) OVER (PARTITION BY match_id))) AS sd_rdef,

        AVG(kda) OVER (PARTITION BY match_id) AS m_kda,
        SQRT(MAX(0.0, AVG(kda * kda) OVER (PARTITION BY match_id)
            - AVG(kda) OVER (PARTITION BY match_id) * AVG(kda) OVER (PARTITION BY match_id))) AS sd_kda,

        AVG(deaths_per_minute) OVER (PARTITION BY match_id) AS m_deaths,
        SQRT(MAX(0.0, AVG(deaths_per_minute * deaths_per_minute) OVER (PARTITION BY match_id)
            - AVG(deaths_per_minute) OVER (PARTITION BY match_id) * AVG(deaths_per_minute) OVER (PARTITION BY match_id))) AS sd_deaths,

        AVG(solo_kills) OVER (PARTITION BY match_id) AS m_solo,
        SQRT(MAX(0.0, AVG(solo_kills * solo_kills) OVER (PARTITION BY match_id)
            - AVG(solo_kills) OVER (PARTITION BY match_id) * AVG(solo_kills) OVER (PARTITION BY match_id))) AS sd_solo
    FROM base_features b
),
raw_axes AS (
    SELECT
        match_id,
        game_creation,
        puuid,
        team_id,
        win,
        team_position,
        champion_name,
        archetype,
        COALESCE(region, 'vn2') AS region,
        base_mmr,
        v_pre_obj_clean AS v_pre_obj,
        t_roam_clean    AS t_roam,
        e_engage_clean  AS e_engage,
        r_deficit_clean AS r_deficit,

        -- S1: Laning & Carry (pure lane CS, GPM, DPM, team damage %, building damage)
        (
            (CASE WHEN sd_dpm  > 1e-9 THEN (damage_per_minute - m_dpm) / sd_dpm ELSE 0.0 END) +
            (CASE WHEN sd_tdp  > 1e-9 THEN (team_damage_percentage - m_tdp) / sd_tdp ELSE 0.0 END) +
            (CASE WHEN sd_cs10 > 1e-9 THEN (lane_minions_first_10_min - m_cs10) / sd_cs10 ELSE 0.0 END) +
            (CASE WHEN sd_gpm  > 1e-9 THEN (gold_per_minute - m_gpm) / sd_gpm ELSE 0.0 END) +
            (CASE WHEN sd_bldg > 1e-9 THEN (damage_dealt_to_buildings - m_bldg) / sd_bldg ELSE 0.0 END)
        ) / 5.0 AS s1_raw,

        -- S2: Jungle & Objective Macro (jungle_cs_ratio weighted x2, enemy jg kills, epic monsters, t_roam)
        (
            2.0 * (CASE WHEN sd_jgratio > 1e-9 THEN (jungle_cs_ratio - m_jgratio) / sd_jgratio ELSE 0.0 END) +
            (CASE WHEN sd_ejg    > 1e-9 THEN (enemy_jungle_monster_kills - m_ejg) / sd_ejg ELSE 0.0 END) +
            (CASE WHEN sd_drag   > 1e-9 THEN (dragon_takedowns - m_drag) / sd_drag ELSE 0.0 END) +
            (CASE WHEN sd_baron  > 1e-9 THEN (baron_takedowns - m_baron) / sd_baron ELSE 0.0 END) +
            (CASE WHEN sd_herald > 1e-9 THEN (rift_herald_takedowns - m_herald) / sd_herald ELSE 0.0 END) +
            (CASE WHEN sd_troam  > 1e-9 THEN (t_roam_clean - m_troam) / sd_troam ELSE 0.0 END)
        ) / 7.0 AS s2_raw,

        -- S3: Roaming & Tempo (t_roam x2, roam_takedowns < 14m, KP, early takedowns)
        (
            2.0 * (CASE WHEN sd_troam > 1e-9 THEN (t_roam_clean - m_troam) / sd_troam ELSE 0.0 END) +
            (CASE WHEN sd_roam > 1e-9 THEN (roam_takedowns - m_roam) / sd_roam ELSE 0.0 END) +
            (CASE WHEN sd_kp   > 1e-9 THEN (kill_participation - m_kp) / sd_kp ELSE 0.0 END) +
            (CASE WHEN sd_td15 > 1e-9 THEN (takedowns_first_15_min - m_td15) / sd_td15 ELSE 0.0 END)
        ) / 5.0 AS s3_raw,

        -- S4: Vision & Engage (vision/min, v_pre_obj, control wards, ward kills, e_engage, CC, heal/shield)
        (
            (CASE WHEN sd_vspm > 1e-9 THEN (vision_score_per_minute - m_vspm) / sd_vspm ELSE 0.0 END) +
            (CASE WHEN sd_vpre > 1e-9 THEN (v_pre_obj_clean - m_vpre) / sd_vpre ELSE 0.0 END) +
            (CASE WHEN sd_cw   > 1e-9 THEN (control_wards_placed - m_cw) / sd_cw ELSE 0.0 END) +
            (CASE WHEN sd_wtd  > 1e-9 THEN (ward_takedowns - m_wtd) / sd_wtd ELSE 0.0 END) +
            (CASE WHEN sd_eeng > 1e-9 THEN (e_engage_clean - m_eeng) / sd_eeng ELSE 0.0 END) +
            (CASE WHEN sd_cc   > 1e-9 THEN (time_ccing_others - m_cc) / sd_cc ELSE 0.0 END) +
            (CASE WHEN sd_hs   > 1e-9 THEN (effective_heal_and_shielding - m_hs) / sd_hs ELSE 0.0 END)
        ) / 7.0 AS s4_raw,

        -- S5: Teamfight & Survival (r_deficit, KDA, low deaths/min, solo kills)
        (
            (CASE WHEN sd_rdef   > 1e-9 THEN (r_deficit_clean - m_rdef) / sd_rdef ELSE 0.0 END) +
            (CASE WHEN sd_kda    > 1e-9 THEN (kda - m_kda) / sd_kda ELSE 0.0 END) -
            (CASE WHEN sd_deaths > 1e-9 THEN (deaths_per_minute - m_deaths) / sd_deaths ELSE 0.0 END) +
            (CASE WHEN sd_solo   > 1e-9 THEN (solo_kills - m_solo) / sd_solo ELSE 0.0 END)
        ) / 4.0 AS s5_raw
    FROM indicator_stats
),
axes_stats AS (
    SELECT
        r.*,

        AVG(s1_raw) OVER (PARTITION BY match_id) AS m_s1,
        SQRT(MAX(0.0, AVG(s1_raw * s1_raw) OVER (PARTITION BY match_id)
            - AVG(s1_raw) OVER (PARTITION BY match_id) * AVG(s1_raw) OVER (PARTITION BY match_id))) AS sd_s1,

        AVG(s2_raw) OVER (PARTITION BY match_id) AS m_s2,
        SQRT(MAX(0.0, AVG(s2_raw * s2_raw) OVER (PARTITION BY match_id)
            - AVG(s2_raw) OVER (PARTITION BY match_id) * AVG(s2_raw) OVER (PARTITION BY match_id))) AS sd_s2,

        AVG(s3_raw) OVER (PARTITION BY match_id) AS m_s3,
        SQRT(MAX(0.0, AVG(s3_raw * s3_raw) OVER (PARTITION BY match_id)
            - AVG(s3_raw) OVER (PARTITION BY match_id) * AVG(s3_raw) OVER (PARTITION BY match_id))) AS sd_s3,

        AVG(s4_raw) OVER (PARTITION BY match_id) AS m_s4,
        SQRT(MAX(0.0, AVG(s4_raw * s4_raw) OVER (PARTITION BY match_id)
            - AVG(s4_raw) OVER (PARTITION BY match_id) * AVG(s4_raw) OVER (PARTITION BY match_id))) AS sd_s4,

        AVG(s5_raw) OVER (PARTITION BY match_id) AS m_s5,
        SQRT(MAX(0.0, AVG(s5_raw * s5_raw) OVER (PARTITION BY match_id)
            - AVG(s5_raw) OVER (PARTITION BY match_id) * AVG(s5_raw) OVER (PARTITION BY match_id))) AS sd_s5
    FROM raw_axes r
),
with_history AS (
    SELECT
        a.match_id,
        a.game_creation,
        a.puuid,
        a.team_id,
        a.win,
        a.team_position,
        a.champion_name,
        a.archetype,
        a.region,
        a.base_mmr,
        a.v_pre_obj,
        a.t_roam,
        a.e_engage,
        a.r_deficit,

        CASE WHEN a.sd_s1 > 1e-9 THEN (a.s1_raw - a.m_s1) / a.sd_s1 ELSE 0.0 END AS s1_laning_trade,
        CASE WHEN a.sd_s2 > 1e-9 THEN (a.s2_raw - a.m_s2) / a.sd_s2 ELSE 0.0 END AS s2_macro_objective,
        CASE WHEN a.sd_s3 > 1e-9 THEN (a.s3_raw - a.m_s3) / a.sd_s3 ELSE 0.0 END AS s3_roaming_tempo,
        CASE WHEN a.sd_s4 > 1e-9 THEN (a.s4_raw - a.m_s4) / a.sd_s4 ELSE 0.0 END AS s4_vision_engage,
        CASE WHEN a.sd_s5 > 1e-9 THEN (a.s5_raw - a.m_s5) / a.sd_s5 ELSE 0.0 END AS s5_teamfight_survival,

        -- Anti-leakage main_role (5 roles): strictly from past matches
        (
            SELECT p2.team_position
            FROM match_participants p2
            WHERE p2.puuid = a.puuid
              AND p2.game_creation < a.game_creation
            GROUP BY p2.team_position
            ORDER BY COUNT(*) DESC, MAX(p2.game_creation) DESC, p2.team_position ASC
            LIMIT 1
        ) AS main_role,

        -- Anti-leakage main_archetype (8 clusters): strictly from past matches
        (
            SELECT p2.archetype
            FROM match_participants p2
            WHERE p2.puuid = a.puuid
              AND p2.game_creation < a.game_creation
              AND p2.archetype IS NOT NULL
            GROUP BY p2.archetype
            ORDER BY COUNT(*) DESC, MAX(p2.game_creation) DESC, p2.archetype ASC
            LIMIT 1
        ) AS main_archetype,

        (
            SELECT COUNT(*)
            FROM match_participants p2
            WHERE p2.puuid = a.puuid
              AND p2.game_creation < a.game_creation
        ) AS past_games_count,

        (
            SELECT COUNT(*)
            FROM match_participants p2
            WHERE p2.puuid = a.puuid
              AND p2.game_creation < a.game_creation
              AND p2.team_position = a.team_position
        ) AS past_same_role_count
    FROM axes_stats a
)
SELECT
    match_id,
    game_creation,
    puuid,
    team_id,
    win,
    team_position,
    champion_name,
    archetype,
    region,
    base_mmr,
    s1_laning_trade,
    s2_macro_objective,
    s3_roaming_tempo,
    s4_vision_engage,
    s5_teamfight_survival,
    v_pre_obj,
    t_roam,
    e_engage,
    r_deficit,
    main_role,
    main_archetype,
    past_games_count,
    past_same_role_count,
    CASE
        WHEN past_games_count > 0 THEN CAST(past_same_role_count AS REAL) / past_games_count
        ELSE NULL
    END AS past_role_ratio,
    CASE
        WHEN past_games_count = 0 THEN NULL
        WHEN CAST(past_same_role_count AS REAL) / past_games_count >= 0.60 THEN 'PRIMARY'
        WHEN CAST(past_same_role_count AS REAL) / past_games_count >= 0.15 THEN 'SECONDARY'
        ELSE 'AUTOFILL'
    END AS role_status,
    CASE
        WHEN main_role IS NOT NULL AND main_role <> team_position THEN 1
        ELSE 0
    END AS is_autofill
FROM with_history;


-- =============================================================================
-- View 2: vw_challenger_sido
-- Computes role-normalized (PARTITION BY team_position) Z-scores for the 4
-- Challenger SIDO indicators and standardizes `sido_score` within each
-- `team_position` so every position has mean = 0.0 and std = 1.0 (preventing
-- bias from t_roam = 0 on TOP/BOTTOM/UTILITY).
-- =============================================================================
CREATE VIEW vw_challenger_sido AS
WITH sido_stats AS (
    SELECT
        match_id,
        game_creation,
        puuid,
        team_id,
        win,
        team_position,
        champion_name,
        archetype,
        COALESCE(v_pre_obj, 0.0) AS v_pre_obj,
        COALESCE(t_roam, 0.0)    AS t_roam,
        COALESCE(e_engage, 0.0)  AS e_engage,
        COALESCE(r_deficit, 0.0) AS r_deficit,

        AVG(COALESCE(v_pre_obj, 0.0)) OVER (PARTITION BY team_position) AS m_v,
        SQRT(MAX(0.0, AVG(COALESCE(v_pre_obj, 0.0) * COALESCE(v_pre_obj, 0.0)) OVER (PARTITION BY team_position)
            - AVG(COALESCE(v_pre_obj, 0.0)) OVER (PARTITION BY team_position) * AVG(COALESCE(v_pre_obj, 0.0)) OVER (PARTITION BY team_position))) AS sd_v,

        AVG(COALESCE(t_roam, 0.0)) OVER (PARTITION BY team_position) AS m_t,
        SQRT(MAX(0.0, AVG(COALESCE(t_roam, 0.0) * COALESCE(t_roam, 0.0)) OVER (PARTITION BY team_position)
            - AVG(COALESCE(t_roam, 0.0)) OVER (PARTITION BY team_position) * AVG(COALESCE(t_roam, 0.0)) OVER (PARTITION BY team_position))) AS sd_t,

        AVG(COALESCE(e_engage, 0.0)) OVER (PARTITION BY team_position) AS m_e,
        SQRT(MAX(0.0, AVG(COALESCE(e_engage, 0.0) * COALESCE(e_engage, 0.0)) OVER (PARTITION BY team_position)
            - AVG(COALESCE(e_engage, 0.0)) OVER (PARTITION BY team_position) * AVG(COALESCE(e_engage, 0.0)) OVER (PARTITION BY team_position))) AS sd_e,

        AVG(COALESCE(r_deficit, 0.0)) OVER (PARTITION BY team_position) AS m_r,
        SQRT(MAX(0.0, AVG(COALESCE(r_deficit, 0.0) * COALESCE(r_deficit, 0.0)) OVER (PARTITION BY team_position)
            - AVG(COALESCE(r_deficit, 0.0)) OVER (PARTITION BY team_position) * AVG(COALESCE(r_deficit, 0.0)) OVER (PARTITION BY team_position))) AS sd_r
    FROM match_participants
),
z_sido AS (
    SELECT
        match_id,
        game_creation,
        puuid,
        team_id,
        win,
        team_position,
        champion_name,
        archetype,
        v_pre_obj,
        t_roam,
        e_engage,
        r_deficit,
        CASE WHEN sd_v > 1e-9 THEN (v_pre_obj - m_v) / sd_v ELSE 0.0 END AS z_v_pre_obj,
        CASE WHEN sd_t > 1e-9 THEN (t_roam    - m_t) / sd_t ELSE 0.0 END AS z_t_roam,
        CASE WHEN sd_e > 1e-9 THEN (e_engage  - m_e) / sd_e ELSE 0.0 END AS z_e_engage,
        CASE WHEN sd_r > 1e-9 THEN (r_deficit - m_r) / sd_r ELSE 0.0 END AS z_r_deficit,
        CASE WHEN sd_t > 1e-9 THEN 4.0 ELSE 3.0 END AS active_axes
    FROM sido_stats
),
sido_raw AS (
    SELECT
        *,
        (z_v_pre_obj + z_t_roam + z_e_engage + z_r_deficit) / active_axes AS raw_sido
    FROM z_sido
),
sido_norm AS (
    SELECT
        *,
        AVG(raw_sido) OVER (PARTITION BY team_position) AS m_sido,
        SQRT(MAX(0.0, AVG(raw_sido * raw_sido) OVER (PARTITION BY team_position)
            - AVG(raw_sido) OVER (PARTITION BY team_position) * AVG(raw_sido) OVER (PARTITION BY team_position))) AS sd_sido
    FROM sido_raw
)
SELECT
    match_id,
    game_creation,
    puuid,
    team_id,
    win,
    team_position,
    champion_name,
    archetype,
    v_pre_obj,
    t_roam,
    e_engage,
    r_deficit,
    z_v_pre_obj,
    z_t_roam,
    z_e_engage,
    z_r_deficit,
    CASE WHEN sd_sido > 1e-9 THEN (raw_sido - m_sido) / sd_sido ELSE 0.0 END AS sido_score
FROM sido_norm;
