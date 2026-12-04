# SPEC.md — Thiết kế Chi tiết Web **OP.GG VIP** (High-Elo Autofill & SIDO Analytics Platform)

> **Phiên bản:** 1.0.0  
> **Nguồn dữ liệu & lõi thuật toán:** `lol_challenger_elo.db`, `autofill_cosine_model.py`, `archetypes.py`, `feature_extraction.sql`  
> **Mục tiêu:** Xây dựng nền tảng phân tích Liên Minh Huyền Thoại bậc Cao Thủ – Thách Đấu (**OP.GG VIP**) tích hợp trực tiếp mô hình **8x5 Archetype Cosine Similarity Autofill Logit**, hệ thống chấm điểm **Challenger SIDO Timeline**, công cụ **Draft/Lobby Win-Prob & Role-Swap Optimizer**, và phòng lab **Cross-Region Analytics (VN2 vs NA1)**.

---

## 1. Tầm nhìn Sản phẩm & Giá trị Cốt lõi (Product Vision)

Khác với các trang tra cứu thông thường chỉ hiển thị KDA, CS và Winrate cơ bản, **OP.GG VIP** khai thác dữ liệu cấp độ timeline và mô hình xác suất từ `autofill_cosine_model.py` để cung cấp 5 tính năng độc quyền:

1. **8x5 Archetype Autofill Intelligence:** Thay vì chỉ đánh dấu "lệch lane" nhị phân, hệ thống phân loại lối chơi của từng người chơi vào **8 Archetypes** (`TOP_FIGHTER`, `TOP_TANK`, `JUNGLE_CONTROL`, `JUNGLE_CARRY`, `MID_ROAM`, `MID_CARRY`, `BOTTOM`, `UTILITY`), chiếu lên **5 trục kỹ năng (`S1`–`S5`)** và tính mức phạt xác suất thắng chính xác theo ma trận Cosine Similarity 8x5.
2. **Challenger SIDO Score (Micro-Timeline Analytics):** Đánh giá chất lượng đóng góp ẩn của người chơi bậc Thách Đấu thông qua 4 chỉ số trích xuất từ Riot Timeline (`v_pre_obj`, `t_roam`, `e_engage`, `r_deficit`), chuẩn hóa Z-score theo từng vị trí (`team_position`) để loại bỏ thiên lệch giữa các role.
3. **3-State Anti-Leakage Role Detection:** Phân loại trạng thái vị trí hoàn toàn dựa trên lịch sử trước trận (`game_creation < current`):
   - `PRIMARY` (≥ 60% số trận quá khứ ở vị trí đó)
   - `SECONDARY` (15% – < 60%)
   - `AUTOFILL` (< 15%)
4. **Live Lobby Win-Probability & Role-Swap Optimizer:** Dự đoán xác suất thắng Blue/Red trước trận (phân rã rõ: lợi thế đội Xanh $b_{\text{blue}}$, chênh lệch MMR, phạt Autofill từng thành viên) và tự động tìm phương án đổi lane tối ưu ($5! = 120$ hoán vị) để giảm thiểu tối đa thiệt hại Autofill.
5. **Cross-Region Meta & Model Lab (VN2 vs NA1):** Trực quan hóa ma trận Cosine 5x5 / 8x5, ma trận phạt Logit, hệ số nhạy cảm vị trí $\gamma_c$, kiểm định thống kê 5-Fold CV (Bootstrap 95% CI, Wilcoxon, ROC-AUC, ECE) và biểu đồ Pareto Frontier (tích hợp tùy chọn từ `queue_simulator.py`).

---

## 2. Phân tích Hiện trạng Dữ liệu & Thuật toán

### 2.1. Thống kê Thực tế từ `lol_challenger_elo.db`
Kết quả kiểm tra trực tiếp trên cơ sở dữ liệu hiện tại (`~34.9 MB`):

| Hạng mục | Giá trị thực tế | Ghi chú kỹ thuật |
| :--- | :--- | :--- |
| **Tổng số bản ghi (`match_participants`)** | `50,170` dòng | 10 dòng / trận, khóa chính `(match_id, puuid)` |
| **Tổng số trận đấu** | `5,017` trận | `2,811` trận **NA1** + `2,206` trận **VN2** |
| **Số người chơi duy nhất (`puuid`)** | `4,876` người chơi | `2,619` NA1 + `2,257` VN2 |
| **Độ sâu lịch sử người chơi** | `2,155` (≥5 trận), `1,414` (≥10 trận), `848` (≥20 trận) | Tối đa `228` trận/người chơi |
| **Số trận đủ điều kiện đánh giá (`min_past_games=5`)** | `4,865` trận | Chiếm `97.0%` tổng số trận |
| **Số lượng tướng (`champion_name`)** | `173` tướng | Đủ phủ toàn bộ pool tướng hiện hành |
| **Phân bố `role_status` (≥5 trận quá khứ)** | `PRIMARY`: `20,102` (58.5%)<br>`SECONDARY`: `8,073` (23.5%)<br>`AUTOFILL`: `6,203` (18.0%) | Dữ liệu thực tế rất giàu tín hiệu Autofill |
| **Thang đo `base_mmr`** | Mean `2.48`, Min `-0.97`, Max `+7.58` | **Quan trọng:** Đây là **Z-score LP** trong cụm Master/GM/Challenger (từ `riot_collector.py`), không phải Elo thô 2400! |
| **Độ phủ chỉ số SIDO (khác 0)** | `v_pre_obj`: 61.9%, `t_roam`: 35.1%, `e_engage`: 33.3%, `r_deficit`: 50.8% | `t_roam` chỉ áp dụng cho `MIDDLE` và `JUNGLE` |
| **Thời lượng trận trung bình** | NA1: `27.29` phút, VN2: `26.12` phút | Đã lọc bỏ remake (< 15 phút) |

### 2.2. Các điểm nghẽn & Ràng buộc Kỹ thuật Phát hiện được
1. **Điểm nghẽn hiệu năng SQLite View (Critical):**
   - View `vw_player_skill_vectors` thực thi **4 correlated subqueries** (`main_role`, `main_archetype`, `past_games_count`, `past_same_role_count`) trên mỗi dòng của 50,170 bản ghi.
   - Đo thực tế: Một câu lệnh `SELECT * FROM vw_player_skill_vectors` tốn **~35–40 giây**.
   - **Yêu cầu bắt buộc:** Web Backend **TUYỆT ĐỐI KHÔNG** truy vấn trực tiếp 2 SQLite Views này trong vòng đời HTTP request. Phải có tầng **Materialized Tables** (bảng tổng hợp tĩnh) được build sẵn bằng script ETL để giảm độ trễ xuống **< 15ms**.
2. **Thiếu Riot ID (`gameName#tagLine`) trong DB gốc:**
   - Bảng `match_participants` chỉ lưu `puuid`.
   - **Giải pháp:** Tạo bảng `player_identities` để cache mapping `puuid -> gameName#tagLine` (lấy lười / lazy-fetch qua Riot Account-v1 khi có `RIOT_API_KEY`, hoặc hiển thị bí danh thân thiện `VN2 Challenger #a8f2` + badge Archetype khi chạy offline).
3. **Hàm `SQRT()` tùy biến trong SQLite:**
   - Hai view trong `feature_extraction.sql` yêu cầu đăng ký UDF `SQRT(x)` trên mỗi connection SQLite (giống `init_sqlite_db` và `migrate_sqlite_db`). Khi dùng Materialized Tables, các truy vấn web thường ngày sẽ không còn phụ thuộc vào UDF này.

---

## 3. Kiến trúc Hệ thống (System Architecture)

### 3.1. Sơ đồ Kiến trúc Tổng thể

```mermaid
flowchart TD
    subgraph Client ["Frontend — Next.js 15 (App Router + TypeScript)"]
        UI_Home["Trang chủ & Leaderboard VIP"]
        UI_Profile["Summoner Profile (5-Axis Radar + SIDO)"]
        UI_Match["Match Detail & Attribution Waterfall"]
        UI_Sim["Draft Simulator & Role-Swap Optimizer"]
        UI_Lab["Model Lab (8x5 Heatmap + Cross-Region CV)"]
    end

    subgraph API ["Backend — FastAPI (Python 3.11+)"]
        Router["REST API Router (/api/v1/*)"]
        ModelSvc["ModelService Singleton<br/>(Wrap autofill_cosine_model.py)"]
        OptSvc["RoleSwapOptimizer<br/>(5! = 120 Permutations)"]
        RiotSvc["RiotAPIBridge (Optional)<br/>(Account-v1 + Match-v5 + RateLimiter)"]
    end

    subgraph Data ["Data & Artifact Layer"]
        DB_Raw[("lol_challenger_elo.db<br/>(match_participants)")]
        DB_Mat[("Materialized Tables<br/>mat_skill_vectors, mat_sido,<br/>player_profiles_agg, match_summaries")]
        Artifacts["In-Memory / JSON Model Cache<br/>(V_a, cos_8x5, penalty_8x5, params)"]
    end

    subgraph External ["External Services"]
        DDragon["Riot Data Dragon CDN<br/>(Champion Icons, Assets)"]
        RiotAPI["Riot Games API<br/>(account-v1, match-v5)"]
    end

    Client -->|HTTP JSON| Router
    Client -->|Static Images| DDragon
    Router --> DB_Mat
    Router --> ModelSvc
    Router --> OptSvc
    Router --> RiotSvc
    ModelSvc --> Artifacts
    RiotSvc --> RiotAPI
    RiotSvc -->|ingest_match_to_db| DB_Raw
    DB_Raw -->|ETL Script ~40s| DB_Mat
    DB_Mat -->|Fit L-BFGS-B| Artifacts
```

### 3.2. Lựa chọn Công nghệ (Tech Stack)

| Tầng | Công nghệ đề xuất | Lý do lựa chọn |
| :--- | :--- | :--- |
| **Frontend** | **Next.js 15 (App Router)**, React 19, TypeScript | SSR/SEO tốt cho trang profile & match, routing sạch, dễ tích hợp server components. |
| **Styling & UI** | **Tailwind CSS v4**, shadcn/ui, Lucide Icons, Framer Motion | Dễ dựng giao diện **Dark Esports Glassmorphism** đậm chất OP.GG VIP, micro-interactions mượt. |
| **Data Viz** | **Apache ECharts** (hoặc Recharts + Nivo Heatmap) | ECharts hỗ trợ cực mạnh **Radar Chart 5 trục**, **Heatmap 8x5**, **Waterfall Attribution**, và **Scatter Pareto Frontier** với hiệu năng cao. |
| **Backend** | **FastAPI** + Uvicorn + Pydantic v2 | Chạy trực tiếp trên Python — **tái sử dụng 100%** code toán học (`scipy`, `numpy`, `pandas`, `sklearn`) trong `autofill_cosine_model.py` và `archetypes.py` mà không cần port sang Node.js. |
| **Database** | **SQLite 3 (WAL Mode)** + Materialized Tables | Zero-setup, đọc đồng thời siêu nhanh trên file `lol_challenger_elo.db` sẵn có; có thể nâng cấp lên PostgreSQL sau này qua SQLAlchemy/SQLite adapter nếu scale > 1 triệu trận. |
| **Assets** | **Riot Data Dragon (DDragon) CDN** | Lấy miễn phí icon tướng, phép bổ trợ, rank emblem với độ phân giải cao mà không tốn băng thông server. |

---

## 4. Thiết kế Cơ sở Dữ liệu Mở rộng (Materialized Schema)

Nguyên tắc: **Không xóa hoặc phá vỡ cấu trúc bảng gốc `match_participants`**. Bổ sung các bảng materialized và bảng phục vụ web ngay trong `lol_challenger_elo.db` (hoặc một file DB phụ `opgg_vip_cache.db` gắn qua `ATTACH DATABASE` để giữ `lol_challenger_elo.db` sạch tuyệt đối — **khuyến nghị dùng DB phụ `opgg_vip_cache.db`**).

### 4.1. Bảng `mat_skill_vectors` (Materialized từ `vw_player_skill_vectors`)
Lưu toàn bộ 26 cột từ `vw_player_skill_vectors` + ghép thêm `sido_score`, `z_v_pre_obj`, `z_t_roam`, `z_e_engage`, `z_r_deficit` từ `vw_challenger_sido` và `game_duration_minutes`, `kda`, `deaths_per_minute`, `gold_per_minute`, `damage_per_minute`, `vision_score_per_minute`, `kill_participation`, `solo_kills` từ `match_participants`.

```sql
CREATE TABLE mat_match_participants_enriched (
    match_id                TEXT NOT NULL,
    game_creation           INTEGER NOT NULL,
    game_duration_minutes   REAL NOT NULL,
    puuid                   TEXT NOT NULL,
    team_id                 INTEGER NOT NULL,
    win                     INTEGER NOT NULL,
    team_position           TEXT NOT NULL,
    champion_name           TEXT NOT NULL,
    archetype               TEXT NOT NULL,
    region                  TEXT NOT NULL,
    base_mmr                REAL NOT NULL,

    -- Core box-score stats for OP.GG match cards
    kda                     REAL,
    deaths_per_minute       REAL,
    gold_per_minute         REAL,
    damage_per_minute       REAL,
    team_damage_percentage  REAL,
    vision_score_per_minute REAL,
    kill_participation      REAL,
    lane_minions_first_10_min REAL,
    solo_kills              REAL,

    -- 5-Axis Z-score Skill Vectors
    s1_laning_trade         REAL,
    s2_macro_objective      REAL,
    s3_roaming_tempo        REAL,
    s4_vision_engage        REAL,
    s5_teamfight_survival   REAL,

    -- Challenger SIDO raw + Z-scores
    v_pre_obj               REAL,
    t_roam                  REAL,
    e_engage                REAL,
    r_deficit               REAL,
    z_v_pre_obj             REAL,
    z_t_roam                REAL,
    z_e_engage              REAL,
    z_r_deficit             REAL,
    sido_score              REAL,

    -- Anti-leakage role history
    main_role               TEXT,
    main_archetype          TEXT,
    past_games_count        INTEGER,
    past_same_role_count    INTEGER,
    past_role_ratio         REAL,
    role_status             TEXT, -- PRIMARY | SECONDARY | AUTOFILL | NULL
    is_autofill             INTEGER,

    -- Pre-computed VIP metrics
    vip_score               REAL, -- 0..100 composite match score
    cosine_sim_8x5          REAL, -- delta^{cos}_{main_arch -> assigned_role}
    autofill_logit_penalty  REAL, -- Delta_theta for this player in this match
    badge                   TEXT, -- MVP | ACE | NULL

    PRIMARY KEY (match_id, puuid)
);

CREATE INDEX idx_mpe_puuid_time ON mat_match_participants_enriched (puuid, game_creation DESC);
CREATE INDEX idx_mpe_match_team ON mat_match_participants_enriched (match_id, team_id);
CREATE INDEX idx_mpe_region_role ON mat_match_participants_enriched (region, team_position, archetype);
CREATE INDEX idx_mpe_champ ON mat_match_participants_enriched (champion_name, team_position, role_status);
```

### 4.2. Bảng `player_profiles_agg` (1 dòng / PUUID — phục vụ Leaderboard & Profile < 5ms)
```sql
CREATE TABLE player_profiles_agg (
    puuid                   TEXT PRIMARY KEY,
    region                  TEXT NOT NULL,
    total_games             INTEGER NOT NULL,
    wins                    INTEGER NOT NULL,
    winrate                 REAL NOT NULL,
    latest_base_mmr         REAL NOT NULL,
    latest_game_creation    INTEGER NOT NULL,

    -- Current inferred identity (tính trên toàn bộ lịch sử hiện có)
    current_main_role       TEXT NOT NULL,
    current_main_archetype  TEXT NOT NULL,
    primary_games           INTEGER DEFAULT 0,
    primary_wins            INTEGER DEFAULT 0,
    secondary_games         INTEGER DEFAULT 0,
    secondary_wins          INTEGER DEFAULT 0,
    autofill_games          INTEGER DEFAULT 0,
    autofill_wins           INTEGER DEFAULT 0,

    -- Mean 5-axis skill vector (trên các trận main role & toàn bộ)
    avg_s1                  REAL,
    avg_s2                  REAL,
    avg_s3                  REAL,
    avg_s4                  REAL,
    avg_s5                  REAL,

    -- Mean Challenger SIDO
    avg_v_pre_obj           REAL,
    avg_t_roam              REAL,
    avg_e_engage            REAL,
    avg_r_deficit           REAL,
    avg_sido_score          REAL,
    sido_percentile         REAL, -- 0..100 trong cùng current_main_role
    avg_vip_score           REAL,

    -- JSON serialized top 5 champions & role breakdown
    top_champions_json      TEXT,
    role_distribution_json  TEXT,
    tags_json               TEXT  -- VD: ["Vision God", "Autofill Survivor"]
);

CREATE INDEX idx_ppa_region_mmr ON player_profiles_agg (region, latest_base_mmr DESC);
CREATE INDEX idx_ppa_region_sido ON player_profiles_agg (region, avg_sido_score DESC);
CREATE INDEX idx_ppa_role_arch ON player_profiles_agg (current_main_role, current_main_archetype);
```

### 4.3. Bảng `match_summaries` (1 dòng / Match)
```sql
CREATE TABLE match_summaries (
    match_id                TEXT PRIMARY KEY,
    region                  TEXT NOT NULL,
    game_creation           INTEGER NOT NULL,
    game_duration_minutes   REAL NOT NULL,
    blue_win                INTEGER NOT NULL,
    blue_avg_mmr            REAL NOT NULL,
    red_avg_mmr             REAL NOT NULL,
    mmr_diff                REAL NOT NULL, -- Blue - Red
    blue_autofill_count     INTEGER NOT NULL,
    red_autofill_count      INTEGER NOT NULL,
    blue_win_prob_base      REAL NOT NULL, -- Chỉ MMR + b_blue
    blue_win_prob_cosine    REAL NOT NULL, -- Full 8x5 Cosine Autofill model
    net_autofill_logit      REAL NOT NULL, -- -alpha * dot(d_vec, gamma)
    is_upset                INTEGER NOT NULL, -- 1 nếu đội cửa dưới (<45%) thắng
    mvp_puuid               TEXT,
    ace_puuid               TEXT
);

CREATE INDEX idx_ms_region_time ON match_summaries (region, game_creation DESC);
```

### 4.4. Bảng `player_identities` & `model_snapshots`
- **`player_identities`:** `(puuid PK, region, game_name, tag_line, profile_icon_id, resolved_at)` — phục vụ tra cứu tên hiển thị Riot ID qua Account-v1 và cache vĩnh viễn (TTL 7 ngày).
- **`model_snapshots`:** `(snapshot_key PK, region, granularity, autofill_only, params_json, profiles_json, cosine_matrix_json, penalty_matrix_json, cv_ablation_json, created_at)` — lưu sẵn kết quả fit L-BFGS-B cho các tổ hợp `(pooled | vn2 | na1) x (8x5 | 5x5) x (autofill_only | all_offrole)`.

---

## 5. Thiết kế Core Analytics & ML Service

### 5.1. Đóng gói `autofill_cosine_model.py` vào `ModelService`
Backend khởi tạo `ModelService` một lần lúc startup (đọc từ `model_snapshots`, nếu chưa có thì gọi các hàm gốc trong `autofill_cosine_model.py` để tính và lưu):
- `compute_role_profiles_and_cosine_matrix(df)` → $V_r$ (5×5), $\delta^{\cos}_{r \to c}$ (5×5)
- `compute_archetype_profiles_and_cosine_8x5(df)` → $V_a$ (8×5), $\delta^{\cos}_{a \to c}$ (8×5)
- `fit_autofill_cosine_model(..., granularity="8x5", autofill_only=True)` → $(\hat{b}_{\text{blue}}, \hat{w}_{\text{mmr}}, \hat{\alpha}, \hat{\gamma}_c)$ và ma trận phạt $\Delta\theta_{a \to c}$
- `evaluate_5fold_cv_ablation(...)` → Bảng so sánh 7 mô hình (OOS Log-Loss, Delta, 95% Boot CI, `p_boot`, `p_wilcox`, ROC-AUC, ECE).

### 5.2. Công thức Dự đoán & Phân rã Logit (Win-Prob Attribution)
Với một trận đấu gồm 5 người đội Xanh ($T=100$) và 5 người đội Đỏ ($T=200$):

1. **Tính phạt Autofill cá nhân** cho người chơi $i$ có `main_archetype` $a_i$ bị xếp vào vị trí $c_i$:
   $$\Delta\theta_i = \begin{cases} 0 & \text{nếu } \text{role\_status}_i \neq \text{AUTOFILL (chế độ strict) hoặc } \text{native\_role}(a_i) = c_i \\ -\hat{\alpha} \cdot \hat{\gamma}_{c_i} \cdot \left(1 - \delta^{\cos}_{a_i \to c_i}\right) & \text{ngược lại} \end{cases}$$

2. **Tổng Logit đội Xanh:**
   $$\text{logit}_{\text{Blue}} = \underbrace{\hat{b}_{\text{blue}}}_{\text{Side Bias}} + \underbrace{\hat{w}_{\text{mmr}} \cdot (\overline{\text{MMR}}_{\text{Blue}} - \overline{\text{MMR}}_{\text{Red}})}_{\text{Skill/MMR Diff}} + \underbrace{\sum_{i \in \text{Blue}} \Delta\theta_i - \sum_{j \in \text{Red}} \Delta\theta_j}_{\text{Net Autofill Impact}}$$

3. **Xác suất thắng & Quy đổi sang % Winrate / LP tương đương:**
   - $P(\text{Blue Win}) = \sigma(\text{logit}_{\text{Blue}}) = \frac{1}{1 + e^{-\text{logit}_{\text{Blue}}}}$
   - **Tác động % Winrate biên của từng người chơi $i$:**
     $$\Delta P_i = \sigma(\text{logit}_{\text{Blue}}) - \sigma(\text{logit}_{\text{Blue}} - s_i \Delta\theta_i), \quad s_i \in \{+1, -1\}$$
   - **Quy đổi sang MMR Z-score tương đương (Equivalent MMR Penalty):**
     $$\Delta\text{MMR}_i = \frac{\Delta\theta_i}{\hat{w}_{\text{mmr}}}$$
     *(Hiển thị cho user dễ hiểu: VD *"Autofill MID_CARRY → JUNGLE làm giảm -3.8% tỉ lệ thắng, tương đương hụt ~0.42σ MMR"*).*

### 5.3. Thuật toán Tối ưu Đổi Lane (Role-Swap Optimizer — Tính năng VIP)
Cho 5 người chơi trong 1 đội với lịch sử `main_archetype` và `past_role_ratios` cho cả 5 vị trí:
- Duyệt toàn bộ $5! = 120$ hoán vị gán 5 người vào 5 vị trí `["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]`.
- Với mỗi hoán vị $\pi$, tính tổng phạt đội:
  $$\text{Penalty}(\pi) = \sum_{k=1}^{5} \Delta\theta(p_k \to \pi_k)$$
- Trả về **Top 3 phương án đổi vị trí tối ưu nhất**, kèm mức tăng xác suất thắng (`+X.X% Win Prob`) so với đội hình mặc định của Riot Matchmaker. Thời gian tính toán: **< 1ms**.

### 5.4. Hệ thống Chấm điểm **VIP Match Score (0–100)** & Thẻ Hành vi (Playstyle Tags)
Để tạo trải nghiệm giống OP.GG Score nhưng vượt trội hơn nhờ dữ liệu Timeline:
$$\text{VIP\_Score} = \text{clip}\Big(50 + 18 \cdot \text{sido\_score} + 12 \cdot \bar{S}_{\text{role\_weighted}} + 5 \cdot \mathbb{I}[\text{win}],\; 0,\; 100\Big)$$
- **MVP:** Người chơi có `VIP_Score` cao nhất bên đội thắng.
- **ACE:** Người chơi có `VIP_Score` cao nhất bên đội thua.
- **Auto-generated VIP Tags** (gắn tự động trên Profile & Match Card):
  - `Pre-Obj Vision God`: `z_v_pre_obj >= 1.5`
  - `Tempo Catalyst`: `z_t_roam >= 1.5` (Mid/Jungle)
  - `Sacrifice Initiator`: `z_e_engage >= 1.5`
  - `Unbreakable Mental`: `z_r_deficit >= 1.5`
  - `Autofill Survivor`: Thắng trận khi `role_status == 'AUTOFILL'` và `sido_score > 0.5`
  - `Giant Slayer`: Thắng trận khi đội có `pre_game_win_prob < 0.42`.

---

## 6. Thiết kế Chi tiết Giao diện & Chức năng (Pages & UX)

### 6.1. Hệ thống Thiết kế (Design System — "Challenger Obsidian")
- **Bảng màu (Color Palette):**
  - Background chính: `#090D16` (Obsidian Navy)
  - Card Surface (Glassmorphism): `#111827` với viền `1px solid rgba(255,255,255,0.08)`
  - Blue Team / Primary Accent: `#00E5FF` (Electric Cyan)
  - Red Team / Autofill Warning: `#FF4655` (Valorant/Esports Crimson)
  - Challenger / MVP / VIP Gold: `#F5B841`
  - Win / Primary Role: `#10B981` (Emerald)
  - Secondary Role: `#F59E0B` (Amber)
- **Typography:** `Inter` / `Plus Jakarta Sans` cho UI; `JetBrains Mono` cho mọi chỉ số số học (MMR, Logit, Cosine, SIDO, Win%).

### 6.2. Chi tiết 6 Màn hình Chính

#### Màn hình 1: Trang chủ & Bảng Xếp Hạng VIP (`/`)
- **Hero Search Bar:** Tìm nhanh theo PUUID, Riot ID (`Name#Tag`), Match ID (`VN2_...` / `NA1_...`), hoặc tên tướng. Hỗ trợ autocomplete.
- **Global Region Switcher:** `POOLED (VN2 + NA1)` | `VN2` | `NA1`.
- **Live Telemetry Strip:** Hiển thị 4 thẻ KPI: `5,017 Matches`, `4,876 Master+ Players`, `18.0% Strict Autofill`, `8x5 Model Gain (ΔLog-Loss)`.
- **VIP Leaderboard Table:**
  - Bộ lọc: Region, Role (`ALL/TOP/JG/MID/BOT/SUP`), Archetype (8 loại), Sort by (`MMR Z-Score`, `SIDO Score`, `VIP Score`, `Autofill Winrate`), Min Games (`≥5`, `≥10`, `≥20`).
  - Cột hiển thị: Rank, Player (Name/Short PUUID + Region), Main Role & Archetype Pill, MMR Z-Score (kèm thanh tiến độ), Winrate (W/L), Avg SIDO Score (màu phân cấp S+/S/A/B), Autofill Survival Rate, Top 3 Champions (icon DDragon).

#### Màn hình 2: Hồ sơ Người chơi — Summoner Profile VIP (`/players/[puuid]`)
- **Profile Header:** Avatar DDragon, Riot ID / Alias, Region Tag, Main Role + Main Archetype Badge, MMR Z-Score & Ranking trong DB, nút **"Refresh / Resolve Riot ID"** (nếu bật API key).
- **Khu vực Phân tích 3 Cột (Bento Grid):**
  1. **5-Axis Skill DNA Radar (`S1`–`S5`):** Biểu đồ mạng nhện chồng 2 lớp: Đường màu Cyan (Người chơi) vs vùng mờ xám (Trung bình cụm `main_archetype` bậc Thách Đấu).
  2. **Challenger SIDO Breakdown:** Điểm tổng `sido_score` (cỡ chữ lớn + Percentile bar *Top X% trong role*), 4 thanh ngang chi tiết `v_pre_obj`, `t_roam`, `e_engage`, `r_deficit` kèm tooltip giải thích cơ chế timeline (VD: *"Cắm/phá mắt trong 60s trước Rồng/Baron bán kính 3000 units"*).
  3. **Autofill Risk & Role Mastery Matrix:**
     - Thống kê Winrate theo 3 trạng thái: `PRIMARY` vs `SECONDARY` vs `AUTOFILL`.
     - Bảng dự báo rủi ro nếu người chơi này bị autofill sang 4 role còn lại (trích từ dòng `main_archetype` trong ma trận Cosine 8x5: hiển thị Cosine Sim & Dự kiến mất bao nhiêu % Winrate).
- **Lịch sử Đấu (Match History — OP.GG VIP Style):**
  - Filter theo Role, Role Status (`ALL / PRIMARY / SECONDARY / AUTOFILL`), Champion.
  - Mỗi thẻ trận đấu hiển thị: Kết quả (Win/Loss), Thời lượng, Tướng, KDA, CS/10m, GPM, DPM, Badge `PRIMARY/SECONDARY/AUTOFILL`, Huy hiệu `MVP/ACE`, `SIDO Score`, và **Pre-game Win Prob** (kèm tag `UPSET` nếu lật kèo).
  - Click vào thẻ để mở nhanh **Expanded 10-Player Mini-Scoreboard** hoặc chuyển sang trang `/matches/[match_id]`.

#### Màn hình 3: Chi tiết Trận đấu (`/matches/[match_id]`)
- **Pre-Game Prediction Banner:**
  - Thanh xác suất thắng Blue vs Red (`Baseline MMR` vs `8x5 Cosine Autofill Model`).
  - **Logit Attribution Waterfall Chart:** Trực quan hóa đóng góp từng phần vào xác suất thắng: `Blue Side Bias` + `MMR Difference` + `Blue Autofill Penalties` + `Red Autofill Penalties` = `Final Win Prob`.
- **Full 5v5 Scoreboard:**
  - Tách rõ Blue Team (100) & Red Team (200).
  - Mỗi hàng người chơi hiển thị: Tướng, Archetype tag, Role Status (`PRIMARY`/`SECONDARY`/`AUTOFILL`), nếu Autofill sẽ hiện mũi tên `Main Archetype → Assigned Role` + mức phạt `Δθ`, KDA, Damage Bar, Vision, `SIDO Score`, `VIP Score`, `MVP/ACE`.
- **Tab "Lane-by-Lane SIDO & 5-Axis Diff":** So sánh trực diện 5 cặp đấu cùng đường (TOP vs TOP, JG vs JG, ...) trên 4 chỉ số SIDO và 5 trục kỹ năng.

#### Màn hình 4: Live Lobby & Draft Simulator (`/simulator`) — Tính năng Đinh VIP
- **Giao diện 2 Đội (Blue 5 slots vs Red 5 slots):**
  - Mỗi slot cho phép:
    - **Chế độ 1 (Pick từ DB):** Gõ tìm bất kỳ người chơi nào trong `lol_challenger_elo.db` → tự động điền `base_mmr`, `main_archetype`, lịch sử role.
    - **Chế độ 2 (Custom Sandbox):** Tự chọn `Main Archetype` (8 loại), `Assigned Role` (5 loại), `Role Status` (`PRIMARY/SECONDARY/AUTOFILL`), kéo thanh trượt `MMR Z-score` (`-1.0` đến `+7.5`).
  - Nút **"Load Random Real Match"** để nạp nhanh một trận có nhiều Autofill từ DB để demo ngay.
- **Bảng Kết quả Real-Time (cập nhật tức thì < 100ms):**
  - Đồng hồ đo xác suất thắng **Blue vs Red** (Gauge Chart).
  - **Dodge Advisor Card:** Đánh giá độ công bằng của lobby (`Balanced` / `Autofill Skewed` / `High Dodge Risk`).
  - **Nút "Optimize Team Roles (Role-Swap AI)":** Chạy thuật toán hoán vị $5! = 120$ cho từng đội, đề xuất ai nên đổi lane cho ai (VD: *"Đổi MID_ROAM sang UTILITY và UTILITY sang... → tăng +4.1% tỉ lệ thắng"*).

#### Màn hình 5: Champion & 8-Archetype Meta (`/champions`)
- Bảng xếp hạng 173 tướng phân theo 5 Role và 8 Archetypes (`archetypes.py`).
- **Bộ lọc đặc biệt VIP — "Autofill-Safe Tier List":** Lọc riêng các trận có `role_status = 'AUTOFILL'` để chỉ ra những vị tướng có tỷ lệ thắng và `sido_score` cao nhất khi người chơi bị ép trái sở trường (VD: chơi Tank/Utility đơn giản khi bị autofill Top/Jungle).
- **Archetype DNA Overview:** So sánh trung bình 5 trục kỹ năng `S1–S5` và `sido_score` của cả 8 Archetypes.

#### Màn hình 6: Research & Model Lab (`/analytics/model`)
- Dành cho người chơi hardcore, analyst và nhà nghiên cứu muốn kiểm chứng độ tin cậy của mô hình:
  - **Interactive Heatmap:** Chuyển đổi giữa **8×5 Archetype** và **5×5 Role**, chuyển đổi giữa **Cosine Similarity Matrix** ($\delta^{\cos}$) và **Logit Penalty Matrix** ($\Delta\theta$), chuyển đổi region (`POOLED`, `VN2`, `NA1`).
  - **Role Sensitivity Chart ($\gamma_c$):** Biểu đồ cột so sánh mức độ nhạy cảm khi bị autofill của 5 vị trí (`TOP`, `JUNGLE`, `MIDDLE`, `BOTTOM`, `UTILITY`) kèm đường chuẩn trung bình `1.0` và so sánh giữa `VN2` vs `NA1`.
  - **5-Fold Cross-Validation Ablation Table:** Hiển thị bảng 7 mô hình (từ `evaluate_5fold_cv_ablation`) với `OOS Log-Loss`, `Delta`, `95% Boot CI`, `p_boot`, `p_wilcox`, `ROC-AUC`, `ECE(10)`.
  - **Matchmaking Pareto Frontier (Optional Tab):** Hiển thị kết quả mô phỏng từ `queue_simulator.py` (`pareto_frontier_vn2_na1.png` hoặc dữ liệu JSON tương tác).

---

## 7. Đặc tả REST API (Backend Contract)

Base URL: `/api/v1` — Toàn bộ response chuẩn hóa JSON, dùng Pydantic schemas, hỗ trợ CORS cho Frontend.

| Method | Endpoint | Mô tả | Query / Body chính |
| :--- | :--- | :--- | :--- |
| `GET` | `/overview` | Thống kê tổng quan DB, phân bố region, role status, tóm tắt model gain | `region=all\|vn2\|na1` |
| `GET` | `/search` | Autocomplete tìm kiếm PUUID, Riot ID, Match ID, Champion | `q`, `limit=10` |
| `GET` | `/leaderboard` | Bảng xếp hạng người chơi VIP có phân trang & bộ lọc | `region`, `role`, `archetype`, `sort_by`, `min_games=5`, `page`, `limit=25` |
| `GET` | `/players/{puuid}` | Hồ sơ đầy đủ: 5-axis radar, SIDO breakdown, role mastery, autofill risk matrix, top champions | `region` (optional) |
| `GET` | `/players/{puuid}/matches` | Lịch sử đấu phân trang kèm pre-game win prob & SIDO | `role`, `role_status`, `champion`, `page`, `limit=20` |
| `GET` | `/matches/{match_id}` | Chi tiết trận đấu 10 người, Win-Prob Waterfall, Lane SIDO Diff | — |
| `GET` | `/matches/featured` | Danh sách trận đấu nổi bật (nhiều Autofill nhất, Upset lớn nhất, SIDO cao nhất) | `type=upset\|autofill\|sido`, `region`, `limit=10` |
| `POST` | `/simulator/predict` | Tính xác suất thắng & phân rã Logit cho 10 người chơi tùy chỉnh | Body: `{ region, granularity, autofill_only, blue: [...5], red: [...5] }` |
| `POST` | `/simulator/optimize-roles` | Tìm top 3 hoán vị đổi lane tối ưu trong 1 đội ($5! = 120$) | Body: `{ region, granularity, team_players: [...5] }` |
| `GET` | `/champions` | Tier list 173 tướng theo Role, Archetype và chế độ Autofill-Safe | `region`, `role`, `archetype`, `autofill_only=false`, `min_games=10` |
| `GET` | `/model/matrices` | Lấy $V_a$/$V_r$, Cosine Matrix, Penalty Matrix, params $(b_{\text{blue}}, w_{\text{mmr}}, \alpha, \gamma_c)$ | `region=pooled\|vn2\|na1`, `granularity=8x5\|5x5`, `autofill_only=true` |
| `GET` | `/model/ablation` | Bảng 5-Fold CV Ablation & Cross-Region Transfer | `region=pooled\|vn2\|na1`, `granularity=8x5\|5x5` |
| `POST` | `/admin/resolve-identity/{puuid}` | (Optional) Gọi Riot Account-v1 phân giải `gameName#tagLine` và lưu cache | Header: `X-Admin-Key` (nếu public) |
| `POST` | `/admin/rebuild-cache` | (Optional) Kích hoạt chạy lại ETL materialization & refit model | Header: `X-Admin-Key` |

### Ví dụ Payload `POST /api/v1/simulator/predict`
```json
{
  "region": "pooled",
  "granularity": "8x5",
  "autofill_only": true,
  "blue": [
    { "puuid": "optional", "base_mmr": 3.1, "main_archetype": "TOP_FIGHTER", "assigned_role": "TOP", "role_status": "PRIMARY" },
    { "base_mmr": 2.4, "main_archetype": "MID_CARRY", "assigned_role": "JUNGLE", "role_status": "AUTOFILL" },
    { "base_mmr": 2.9, "main_archetype": "MID_ROAM", "assigned_role": "MIDDLE", "role_status": "PRIMARY" },
    { "base_mmr": 2.7, "main_archetype": "BOTTOM", "assigned_role": "BOTTOM", "role_status": "PRIMARY" },
    { "base_mmr": 2.2, "main_archetype": "UTILITY", "assigned_role": "UTILITY", "role_status": "PRIMARY" }
  ],
  "red": [ ... ]
}
```

### Ví dụ Response `POST /api/v1/simulator/predict`
```json
{
  "blue_win_prob_baseline": 0.5214,
  "blue_win_prob_cosine": 0.4832,
  "red_win_prob_cosine": 0.5168,
  "attribution": {
    "b_blue_logit": 0.0412,
    "mmr_diff_logit": 0.0445,
    "blue_autofill_logit": -0.1530,
    "red_autofill_logit": 0.0000,
    "total_logit": -0.0673
  },
  "dodge_advisor": {
    "risk_level": "CAUTION",
    "autofill_winrate_swing_pct": -3.82,
    "summary": "Blue team suffers -3.82% win probability from MID_CARRY autofilled to JUNGLE."
  },
  "player_impacts": [
    {
      "team_id": 100,
      "assigned_role": "JUNGLE",
      "main_archetype": "MID_CARRY",
      "role_status": "AUTOFILL",
      "cosine_similarity": 0.612,
      "gamma_c": 1.38,
      "logit_penalty": -0.1530,
      "win_prob_delta_pct": -3.82,
      "equivalent_mmr_sigma": -0.42
    }
  ]
}
```

---

## 8. Cấu trúc Thư mục Dự án (Project Structure)

Đề xuất tổ chức dự án ngay trong thư mục `EloLOL/` mà không làm ảnh hưởng đến các script nghiên cứu hiện có:

```text
EloLOL/
├── lol_challenger_elo.db          # DB gốc (chỉ đọc bởi Web/ETL, ghi bởi riot_collector.py)
├── opgg_vip_cache.db              # DB materialized do ETL tạo ra (Web đọc tốc độ cao)
├── archetypes.py                  # Core 8-archetype mapping (tái sử dụng trực tiếp)
├── autofill_cosine_model.py       # Core ML & SIDO pipeline (tái sử dụng trực tiếp)
├── feature_extraction.sql         # Schema & views gốc
├── riot_collector.py              # Script thu thập dữ liệu Riot API
├── queue_simulator.py             # Mô phỏng hàng chờ & Pareto Frontier
├── SPEC.md                        # Tài liệu thiết kế này
│
├── backend/
│   ├── requirements.txt           # fastapi, uvicorn, pydantic, numpy, pandas, scipy, scikit-learn
│   ├── app/
│   │   ├── main.py                # FastAPI entrypoint, CORS, lifespan load ModelService
│   │   ├── config.py              # Đường dẫn DB, RIOT_API_KEY, DDragon version
│   │   ├── db.py                  # SQLite WAL connection helper (read-only pool)
│   │   ├── schemas/               # Pydantic models (player, match, simulator, model_lab)
│   │   ├── services/
│   │   │   ├── model_service.py   # Wrapper quanh autofill_cosine_model.py + cache
│   │   │   ├── optimizer.py       # Role-Swap 5! permutation solver
│   │   │   ├── scoring.py         # VIP Score (0-100), MVP/ACE, Playstyle Tags
│   │   │   └── riot_bridge.py     # Optional Account-v1 identity resolver + rate limiter
│   │   └── routers/
│   │       ├── overview.py
│   │       ├── players.py
│   │       ├── matches.py
│   │       ├── simulator.py
│   │       ├── champions.py
│   │       └── model_lab.py
│   └── scripts/
│       └── build_materialized_db.py  # ETL: đọc views -> build opgg_vip_cache.db + model_snapshots
│
└── frontend/
    ├── package.json               # next, react, tailwindcss, echarts, lucide-react, framer-motion
    ├── next.config.ts             # Allow images from ddragon.leagueoflegends.com
    └── src/
        ├── app/
        │   ├── layout.tsx         # Dark theme shell, Navbar, Global Search, Region Context
        │   ├── page.tsx           # Home + VIP Leaderboard
        │   ├── players/[puuid]/page.tsx
        │   ├── matches/[match_id]/page.tsx
        │   ├── simulator/page.tsx
        │   ├── champions/page.tsx
        │   └── analytics/model/page.tsx
        ├── components/
        │   ├── charts/            # SkillRadar5Axis, CosineHeatmap8x5, LogitWaterfall, SidoBars
        │   ├── match/             # MatchCard, Scoreboard5v5, AutofillBadge
        │   ├── simulator/         # LobbySlotPicker, RoleSwapSuggestions, DodgeGauge
        │   └── common/            # ChampionIcon (DDragon), RoleIcon, TierBadge
        └── lib/
            ├── api.ts             # Typed API client
            └── ddragon.ts         # Mapping tên tướng (VD: MonkeyKing, Fiddlesticks) -> CDN URL
```

---

## 9. Yêu cầu Phi chức năng, Hiệu năng & Bảo mật

1. **Hiệu năng (Performance Targets):**
   - API đọc (`leaderboard`, `player`, `match`, `champions`): **p95 < 50ms** nhờ bảng materialized và composite indexes.
   - API mô phỏng (`simulator/predict`, `optimize-roles`): **p95 < 100ms** (tính hoàn toàn bằng NumPy trong RAM).
   - ETL `build_materialized_db.py`: Chạy offline/scheduled mất **~45–60 giây** cho 50,170 dòng (chỉ chạy lại khi `riot_collector.py` cào thêm trận mới).
2. **Xử lý đồng thời SQLite:**
   - Bật `PRAGMA journal_mode=WAL;` và `PRAGMA query_only=ON;` cho mọi kết nối đọc của FastAPI để không bao giờ gặp lỗi `database is locked`.
3. **Chuẩn hóa Asset Riot Data Dragon (DDragon):**
   - Tự động fetch phiên bản mới nhất từ `https://ddragon.leagueoflegends.com/api/versions.json` (cache 24h).
   - Xử lý ngoại lệ tên tướng trong DB so với DDragon (VD: `FiddleSticks` → `Fiddlesticks`, `Wukong` → `MonkeyKing`, loại bỏ dấu nháy/khoảng trắng) để không bị vỡ ảnh icon.
4. **Bảo mật:**
   - `RIOT_API_KEY` đọc từ `.env` duy nhất ở Backend, tuyệt đối không expose sang `NEXT_PUBLIC_*`.
   - Áp dụng `RiotRateLimiter` (20 req/s, 100 req/2m) cho mọi lời gọi phân giải Riot ID để tránh bị Riot khóa key.
   - Chống SQL Injection tuyệt đối bằng parameterized queries (`?`).

---

## 10. Lộ trình Triển khai & Tiêu chí Nghiệm thu (Roadmap & Verification)

### Phase 1 — Data Materialization & ML Service
- Viết `backend/scripts/build_materialized_db.py` để tạo `opgg_vip_cache.db` gồm 4 bảng materialized (`mat_match_participants_enriched`, `player_profiles_agg`, `match_summaries`, `model_snapshots`).
- Đóng gói `ModelService` đọc snapshot và cung cấp hàm dự đoán + tối ưu đổi lane.
- **Nghiệm thu:** Toàn bộ 50,170 dòng & 5,017 trận được materialize không thiếu dòng nào; kết quả `b_blue`, `w_mmr`, `alpha`, `gamma_c`, và ma trận 8×5 khớp **100% (sai số < 1e-6)** với chạy trực tiếp `python autofill_cosine_model.py --mode real --granularity 8x5`.

### Phase 2 — FastAPI Backend
- Xây dựng đầy đủ 6 nhóm router API và Pydantic schemas + OpenAPI Swagger docs (`/docs`).
- Viết unit test (pytest) cho `ModelService`, `RoleSwapOptimizer` và API contract tests.
- **Nghiệm thu:** Toàn bộ endpoints trả mã `200`, p95 < 50ms trên dữ liệu thực tế `lol_challenger_elo.db`.

### Phase 3 — Next.js OP.GG VIP Core UI
- Dựng Design System **Challenger Obsidian**, Layout chung, Global Search & Region Switcher.
- Hoàn thiện 3 trang cốt lõi: `/` (Leaderboard), `/players/[puuid]` (5-Axis Radar + SIDO + Match History), `/matches/[match_id]` (5v5 Scoreboard + Logit Waterfall).
- **Nghiệm thu:** Hiển thị chuẩn ảnh tướng DDragon cho toàn bộ 173 tướng, responsive tốt trên Desktop & Tablet, không có lỗi console/hydration.

### Phase 4 — Tính năng VIP Nâng cao (Simulator, Champions & Model Lab)
- Hoàn thiện `/simulator` (Live Lobby Predictor + Role-Swap AI + Dodge Advisor), `/champions` (8-Archetype & Autofill-Safe Tier List), và `/analytics/model` (Interactive 8×5 Heatmap + Cross-Region CV Ablation).
- Tích hợp tùy chọn `RiotAPIBridge` để phân giải Riot ID khi có API Key hợp lệ.
- **Nghiệm thu:** Thử nghiệm nạp trận thực tế vào Simulator, kiểm chứng thuật toán Role-Swap đề xuất phương án có tổng phạt Autofill ≤ phương án gốc trong 100% trường hợp.
