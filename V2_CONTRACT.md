# V2_CONTRACT.md — Hợp đồng Kiến trúc & Phân tách File OP.GG VIP v2

> **Phiên bản:** 2.0.0-draft  
> **Mục tiêu:** Quy định rõ ranh giới thư mục, tên file độc lập, hợp đồng REST API (Request/Response JSON) và nguyên tắc chống xung đột để **4 lập trình viên làm song song hoàn toàn mà không ai sửa trùng file của ai**.  
> **Phạm vi v2 đã được CEO phê duyệt:**
> 1. **Track 1 (`identities`):** Đồng bộ tên thật Riot ID (`gameName#tagLine`) theo lô.
> 2. **Track 2 (`live_game` & `pipeline`):** Tích hợp Live Game (Riot Spectator-v5) vào Draft Simulator & Tự động làm mới dữ liệu trận đấu.
> 3. **Track 3 (`pareto`):** Biểu đồ Pareto Frontier (Hàng chờ vs Công bằng trận đấu VN2/NA1) trong Model Lab.
> 4. **Track 4 (`match_preview`):** Bảng điểm rút gọn 10 người mở rộng trực tiếp ngay trong Lịch sử đấu.
>
> *(Đã loại trừ theo quyết định CEO: Hệ thống Tài khoản đăng nhập & Phân quyền gói VIP.)*

---

## 1. Luật Chống Xung Đột (Zero-Conflict Rules)

1. **Sở hữu file độc quyền (Strict File Ownership):** Mỗi Track chỉ được **tạo mới và chỉnh sửa** đúng danh sách file thuộc quyền sở hữu của mình ở Mục 2.
2. **Đóng băng các file dùng chung (Shared Files Lock):** Trong suốt quá trình 4 người code song song, **TUYỆT ĐỐI KHÔNG** sửa các file lõi v1 sau:
   - `backend/app/main.py`
   - `backend/app/config.py`, `backend/app/db.py`
   - `frontend/src/lib/api.ts`, `frontend/src/types/api.ts`
   - `frontend/src/pages/HomePage.tsx`, `SimulatorPage.tsx`, `ModelLabPage.tsx`, `PlayerProfilePage.tsx`
3. **API Client & Types tách riêng theo từng tính năng:**
   - Thay vì sửa chung `frontend/src/lib/api.ts` và `frontend/src/types/api.ts`, mỗi Track đặt `types.ts` và `api.ts` riêng trong thư mục `frontend/src/features/<track>/`.
   - Frontend gọi API qua đường dẫn tương đối `/api/v1/...` (Vite proxy đã tự chuyển tiếp sang `http://127.0.0.1:8000`).
4. **Cơ sở dữ liệu SQLite:**
   - Đọc dữ liệu dùng `get_cache_readonly_conn()` từ `app.db`.
   - Ghi dữ liệu (Track 1 ghi `player_identities`, Track 2 ghi trạng thái job nếu cần) dùng `get_cache_rw_conn()` từ `app.db` (đã bật WAL mode & `busy_timeout = 5000`). Không thay đổi schema các bảng v1 đã có.
5. **Tích hợp tập trung ở bước cuối (Integration Phase):** Sau khi cả 4 Track vượt qua bộ test riêng (`pytest` + `npm run typecheck`), Tech Lead sẽ ghép nối các router vào `main.py` và gắn 4 component vào 4 trang tương ứng trong 1 lần duy nhất (mỗi file chỉ thêm 2–5 dòng import).

---

## 2. Bản đồ Phân tách File cho 4 Người (File Ownership Matrix)

| Track | Phụ trách | Backend Files (Độc quyền) | Frontend Files (Độc quyền) | API Prefix |
| :--- | :--- | :--- | :--- | :--- |
| **Track 1** | **Dev 1** — Riot ID Batch Resolver | `backend/app/schemas/identities.py`<br>`backend/app/services/identity_sync_service.py`<br>`backend/app/routers/identities.py`<br>`backend/scripts/sync_identities.py`<br>`backend/tests/test_identities_v2.py` | `frontend/src/features/identities/types.ts`<br>`frontend/src/features/identities/api.ts`<br>`frontend/src/features/identities/IdentitySyncWidget.tsx` | `/api/v1/identities/*` |
| **Track 2** | **Dev 2** — Live Game & Auto-Refresh Pipeline | `backend/app/schemas/live_game.py`<br>`backend/app/services/live_game_service.py`<br>`backend/app/services/refresh_scheduler.py`<br>`backend/app/routers/live_game.py`<br>`backend/tests/test_live_game_v2.py` | `frontend/src/features/live-game/types.ts`<br>`frontend/src/features/live-game/api.ts`<br>`frontend/src/features/live-game/LiveGameImportBar.tsx`<br>`frontend/src/features/live-game/DataFreshnessBadge.tsx` | `/api/v1/live-game/*`<br>`/api/v1/pipeline/*` |
| **Track 3** | **Dev 3** — Pareto Frontier Analytics | `backend/app/schemas/pareto.py`<br>`backend/app/services/pareto_service.py`<br>`backend/app/routers/pareto.py`<br>`backend/scripts/export_pareto_json.py`<br>`backend/tests/test_pareto_v2.py` | `frontend/src/features/pareto/types.ts`<br>`frontend/src/features/pareto/api.ts`<br>`frontend/src/features/pareto/ParetoFrontierPanel.tsx` | `/api/v1/model/pareto` |
| **Track 4** | **Dev 4** — Expanded 10-Player Mini-Scoreboard | `backend/app/schemas/match_preview.py`<br>`backend/app/services/match_preview_service.py`<br>`backend/app/routers/match_preview.py`<br>`backend/tests/test_match_preview_v2.py` | `frontend/src/features/match-preview/types.ts`<br>`frontend/src/features/match-preview/api.ts`<br>`frontend/src/features/match-preview/MiniScoreboardDrawer.tsx` | `/api/v1/matches-preview/*` |

---

## 3. Đặc tả Chi tiết API & Component từng Track

### Track 1 (Dev 1): Riot ID Batch Resolver & Identity Sync

* **Mục tiêu:** Chạy quét nền phân giải `puuid → gameName#tagLine` qua Riot Account-v1 (tái sử dụng `riot_bridge` đã có rate limiter 20 req/s & 100 req/2m), lưu vào bảng `player_identities` trong `opgg_vip_cache.db`.
* **Router:** `backend/app/routers/identities.py` (`router = APIRouter(prefix="/identities", tags=["Identities v2"])`)

#### Endpoints:
1. **`GET /api/v1/identities/status`**
   * **Response `200`:**
     ```json
     {
       "has_api_key": true,
       "total_players": 4876,
       "resolved_players": 120,
       "coverage_pct": 2.46,
       "job": {
         "running": false,
         "target_count": 100,
         "processed": 100,
         "succeeded": 98,
         "failed": 2,
         "last_error": null,
         "started_at": "2026-12-01T07:30:00Z",
         "finished_at": "2026-12-01T07:32:10Z"
       }
     }
     ```
2. **`POST /api/v1/identities/sync`**
   * **Request Body:**
     ```json
     {
       "region": "all",
       "limit": 100,
       "sort_by": "mmr",
       "force_refresh": false
     }
     ```
   * **Response `202` (hoặc `200`):** Trả về trạng thái job vừa khởi chạy; trả `409` nếu đang có job chạy, `503` nếu chưa cấu hình `RIOT_API_KEY`.
3. **`POST /api/v1/identities/sync/cancel`**
   * Dừng an toàn vòng lặp đồng bộ hiện tại.

#### Frontend Component Contract:
* File: `frontend/src/features/identities/IdentitySyncWidget.tsx`
* Props: `export function IdentitySyncWidget({ region, onSyncComplete }: { region: string; onSyncComplete?: () => void })`
* Hiển thị: Tỷ lệ tên thật đã phân giải (`X / 4,876`), nút **Sync Top 100 Riot IDs**, thanh tiến độ khi đang chạy, thông báo rõ nếu thiếu `RIOT_API_KEY`.

---

### Track 2 (Dev 2): Live Game Spectator Bridge & Auto-Refresh Data Pipeline

* **Mục tiêu:**
  1. Đọc trận đang diễn ra trực tiếp từ **Riot Spectator-v5** bằng `Tên#Tag` hoặc `PUUID`, khớp 10 người chơi với `player_profiles_agg` để lấy `base_mmr`, `main_archetype`, `past_role_ratios` và đổ thẳng vào Draft Simulator.
  2. Cung cấp cơ chế làm mới dữ liệu tự động / theo yêu cầu (gọi tăng trưởng `riot_collector.py` + `build_materialized_db.py` + reload `model_service`).
* **Router:** `backend/app/routers/live_game.py` (`router = APIRouter(tags=["Live Game & Pipeline v2"])`)

#### Endpoints:
1. **`GET /api/v1/live-game/lookup`**
   * **Query Params:** `region` (`vn2 | na1`), `query` (`gameName#tagLine` hoặc `puuid`)
   * **Response `200`:**
     ```json
     {
       "source": "riot_spectator",
       "game_id": "VN2_999999999",
       "region": "vn2",
       "game_mode": "CLASSIC",
       "game_length_sec": 245,
       "matched_db_players": 7,
       "notice": null,
       "blue": [
         {
           "puuid": "...",
           "name": "Player#VN2",
           "base_mmr": 3.12,
           "main_archetype": "TOP_FIGHTER",
           "main_role": "TOP",
           "assigned_role": "TOP",
           "role_status": "PRIMARY",
           "past_role_ratios": { "TOP": 0.78, "JUNGLE": 0.05, "MIDDLE": 0.10, "BOTTOM": 0.04, "UTILITY": 0.03 }
         }
       ],
       "red": [ "... 5 players ..." ]
     }
     ```
   * **Lỗi chuẩn:** Trả `404` nếu người chơi hiện không trong trận; trả `503` với thông báo dễ hiểu nếu thiếu hoặc hết hạn `RIOT_API_KEY`.
2. **`GET /api/v1/pipeline/status`**
   * **Response `200`:**
     ```json
     {
       "last_updated_at": "2026-12-01T02:00:00Z",
       "total_matches": 5017,
       "running": false,
       "auto_refresh_enabled": false,
       "next_scheduled_run": null,
       "last_result": null
     }
     ```
3. **`POST /api/v1/pipeline/refresh`**
   * **Request Body:** `{ "regions": ["vn2", "na1"], "max_new_matches": 50, "rebuild_cache": true }`
   * Chạy nền không chặn request web; trả `409` nếu đang chạy.

#### Frontend Component Contracts:
* File 1: `frontend/src/features/live-game/LiveGameImportBar.tsx`
  * Props:
    ```ts
    export interface LiveGameImportBarProps {
      defaultRegion: 'vn2' | 'na1';
      onImportLobby: (payload: {
        blue: LobbyPlayerInput[];
        red: LobbyPlayerInput[];
        matchLabel: string;
      }) => void;
    }
    ```
* File 2: `frontend/src/features/live-game/DataFreshnessBadge.tsx`
  * Props: `export function DataFreshnessBadge()` — hiển thị thời điểm cập nhật DB gần nhất và nút **Refresh Data** kèm trạng thái chạy nền.

---

### Track 3 (Dev 3): Pareto Frontier Analytics (Model Lab)

* **Mục tiêu:** Đưa dữ liệu đường biên Pareto (Thời gian chờ hàng chờ trung bình vs Sai số công bằng trận đấu) từ `queue_simulator.py` lên Model Lab để so sánh 4 chính sách ghép trận (`Pure MMR`, `Parity 1:1`, `Role-Matched`, `Cosine-Compensated 8x5 EloLOL`) trên cả 2 kịch bản **VN2** và **NA1**.
* **Router:** `backend/app/routers/pareto.py` (`router = APIRouter(prefix="/model", tags=["Pareto Frontier v2"])`)
* **Cache Artifact:** `backend/app/data/pareto_frontier_cache.json` (tạo sẵn bởi `backend/scripts/export_pareto_json.py` để API phản hồi **< 10ms** thay vì chạy lại mô phỏng Monte Carlo mỗi request).

#### Endpoints:
1. **`GET /api/v1/model/pareto`**
   * **Query Params:** `region` (`all | pooled | vn2 | na1`, mặc định `all`)
   * **Response `200`:**
     ```json
     {
       "generated_at": "2026-12-01T07:30:00Z",
       "scenarios": [
         {
           "region": "VN2",
           "role_demand": { "TOP": 0.256, "JUNGLE": 0.180, "MIDDLE": 0.288, "BOTTOM": 0.178, "UTILITY": 0.057, "FILL": 0.041 },
           "policies": [
             {
               "policy_key": "elolol_cosine",
               "policy_label": "Cosine-Compensated 8x5 (EloLOL)",
               "points": [
                 {
                   "max_wait_sec": 60,
                   "avg_queue_time_sec": 41.2,
                   "mean_fairness_error": 0.0185,
                   "autofill_rate": 0.142
                 }
               ]
             }
           ]
         }
       ],
       "summary_metrics": {
         "vn2_fairness_gain_pct": 18.4,
         "na1_fairness_gain_pct": 15.2
       }
     }
     ```

#### Frontend Component Contract:
* File: `frontend/src/features/pareto/ParetoFrontierPanel.tsx`
* Props: `export function ParetoFrontierPanel({ region }: { region: 'pooled' | 'vn2' | 'na1' })`
* Hiển thị: Biểu đồ tương tác **ECharts** (trục X: Thời gian chờ trung bình giây, trục Y: Sai số công bằng trận đấu) với 4 đường chính sách, chuyển đổi nhanh `VN2 / NA1 / So sánh song song`, và bảng tóm tắt lợi ích của thuật toán **EloLOL 8×5**.

---

### Track 4 (Dev 4): Expanded 10-Player Mini-Scoreboard

* **Mục tiêu:** Cho phép người dùng bấm mở rộng bất kỳ thẻ trận đấu nào trong Lịch sử đấu (Player Profile) để xem ngay đội hình 10 người (Blue 5 vs Red 5) mà không cần rời trang.
* **Router:** `backend/app/routers/match_preview.py` (`router = APIRouter(prefix="/matches-preview", tags=["Match Preview v2"])`)
  *(Dùng prefix `/matches-preview` để tách biệt hoàn toàn khỏi `backend/app/routers/matches.py`.)*

#### Endpoints:
1. **`GET /api/v1/matches-preview/{match_id}`**
   * **Response `200`:**
     ```json
     {
       "match_id": "VN2_123456789",
       "region": "vn2",
       "game_duration_minutes": 26.5,
       "blue_win": 1,
       "blue_win_prob_cosine": 0.542,
       "blue_team": [
         {
           "puuid": "...",
           "display_name": "VN2 Challenger #a8f2",
           "champion_name": "Ahri",
           "ddragon_key": "Ahri",
           "team_position": "MIDDLE",
           "role_status": "PRIMARY",
           "is_autofill": 0,
           "kda": 4.5,
           "damage_per_minute": 712.4,
           "sido_score": 0.84,
           "sido_grade": "S",
           "vip_score": 76.2,
           "badge": "MVP"
         }
       ],
       "red_team": [ "... 5 players ..." ]
     }
     ```
2. **`POST /api/v1/matches-preview/batch`**
   * **Request Body:** `{ "match_ids": ["VN2_1", "VN2_2"] }` (tối đa 20 trận/lần)
   * **Response `200`:** `{ "items": { "VN2_1": { ... }, "VN2_2": { ... } } }`

#### Frontend Component Contract:
* File: `frontend/src/features/match-preview/MiniScoreboardDrawer.tsx`
* Props:
  ```ts
  export interface MiniScoreboardDrawerProps {
    matchId: string;
    highlightPuuid?: string;
    isOpen: boolean;
  }
  ```
* Hành vi: Chỉ gọi API khi `isOpen === true`, có cache trong RAM theo `matchId` (đóng mở lại không gọi lại API), highlight rõ hàng của người chơi đang xem (`highlightPuuid`), bấm vào tên người chơi khác để nhảy sang hồ sơ của họ, có nút **"Xem chi tiết đầy đủ →"** dẫn tới `/matches/:matchId`.

---

## 4. Kế hoạch Ghép nối Cuối (Tech Lead Integration Checklist)

Chỉ thực hiện **sau khi 4 Track đã hoàn tất và pass test độc lập**:

1. **`backend/app/main.py`:** Import và gắn 4 router mới vào `API_PREFIX = "/api/v1"`:
   - `identities.router`
   - `live_game.router`
   - `pareto.router`
   - `match_preview.router`
2. **`frontend/src/pages/HomePage.tsx`:** Gắn `<IdentitySyncWidget />` và `<DataFreshnessBadge />` ở phần header/telemetry.
3. **`frontend/src/pages/SimulatorPage.tsx`:** Gắn `<LiveGameImportBar />` phía trên 2 cột Blue/Red.
4. **`frontend/src/pages/ModelLabPage.tsx`:** Thêm tab **"Pareto Frontier"** hiển thị `<ParetoFrontierPanel />`.
5. **`frontend/src/pages/PlayerProfilePage.tsx`:** Thêm nút mở rộng (`ChevronDown`) trên mỗi thẻ trận đấu để mở `<MiniScoreboardDrawer />`.

---

## 5. Tiêu chí Nghiệm thu v2 (Verification)

* **Backend:** `python -m pytest backend/tests -v` pass 100% (bao gồm 11 test v1 + 4 bộ test v2 mới).
* **Frontend:** `npm run typecheck` và `npm run build` tại `frontend/` không có bất kỳ lỗi TypeScript/Vite nào.
* **Zero Merge Conflict:** Không có bất kỳ file nào bị 2 Track cùng chỉnh sửa trong quá trình phát triển song song.
