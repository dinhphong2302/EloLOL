# BOARD — Dự án Web OP.GG VIP

Bảng theo dõi tiến độ xây dựng nền tảng phân tích LMHT bậc Cao Thủ – Thách Đấu **OP.GG VIP** (tại `Desktop/EloLOL`).

---

## Phiên bản v1 — Core Platform (Đã nghiệm thu & Hoàn thành)

### 1. Thiết kế & Data Materialization
- [x] Chốt đặc tả kỹ thuật chi tiết (`SPEC.md`) cho 6 màn hình & 14 REST API
- [x] Xây dựng pipeline ETL (`backend/scripts/build_materialized_db.py`) chuyển 5.017 trận / 50.170 dòng sang `opgg_vip_cache.db` (WAL mode, truy vấn < 50ms)
- [x] Huấn luyện & lưu sẵn 12 bộ Model Snapshots (`POOLED`, `VN2`, `NA1` × `8x5`, `5x5` × `strict`, `all`)

### 2. Code Backend (FastAPI)
- [x] Khởi tạo FastAPI + CORS + Lifespan nạp sẵn ModelService vào RAM
- [x] Hoàn thiện 6 nhóm API cốt lõi: Overview/Search, Leaderboard/Player Profile, Match Detail/Featured, Live Lobby Simulator + Role-Swap 5! AI, Champions Meta (Autofill-Safe), Model Lab (Heatmap + 5-Fold CV + VN2↔NA1 Transfer)
- [x] Chuẩn hóa mapping tên tướng Riot Data Dragon (25+ ngoại lệ) & tích hợp sẵn Riot Account-v1 rate-limited bridge

### 3. Code Frontend (React + Vite + Tailwind v4 + ECharts)
- [x] Dựng Design System Challenger Obsidian, Navbar + Global Search + Global Region Switcher (`POOLED / VN2 / NA1`)
- [x] Hoàn thiện 6 trang: Trang chủ & Leaderboard, Hồ sơ Người chơi (5-Axis Radar + SIDO + Autofill Risk), Chi tiết Trận đấu (Logit Waterfall + Lane Diff), Draft Simulator (Gauge + Dodge Advisor + Role-Swap AI), Champions Meta, Model Lab

### 4. QA & Kiểm thử v1
- [x] Pass 11/11 bài test tự động Backend (`pytest`: API contract, Model invariants, Role-Swap 100% không làm tệ hơn trên 20 trận thật)
- [x] Xử lý lỗi thứ tự route `/matches/featured`, vỡ ảnh DDragon, vỡ dòng Navbar, ký hiệu `γ_c` và thông báo tìm kiếm Riot ID

---

## Phiên bản v2 — Đã chốt phạm vi (Triển khai song song 4 Track theo `V2_CONTRACT.md`)

> **Quyết định CEO:** Chốt toàn bộ 4 hạng mục v2 dưới đây; **tạm bỏ qua** Tài khoản người dùng & Phân quyền VIP.

### Chuẩn bị & Kiến trúc
- [x] Cập nhật `BOARD.md`
- [x] Tạo hợp đồng tách file & API `V2_CONTRACT.md` đảm bảo 4 người làm song song không xung đột

### Track 1 (Dev 1) — Riot ID Batch Resolver (`identities`)
- [x] Backend: Giải mã Riot ID (`gameName#tagLine`) theo lô an toàn (`backend/app/services/riot_client.py`, giới hạn `<= 20 PUUID/lượt`, `>= 1.2s/request`) & lưu `player_identities`
- [x] Frontend: Hiển thị tên thật Riot ID trên Leaderboard, Search, Player Profile & Live Game
- [x] Unit & Integration Test: Đã xác minh tên thật Riot ID trong `opgg_vip_cache.db` & API `/search`, `/players/{puuid}`

### Track 2 (Dev 2) — Live Game Spectator Bridge & Auto-Refresh Pipeline (`live_game`)
- [x] Data & Riot API Core: `backend/app/services/riot_client.py` (Account-v1 giải mã PUUID → `gameName#tagLine` lưu `player_identities`, giới hạn an toàn ≤20 PUUID/lượt & ≥1.2s/request, Spectator-v5) & `backend/app/routers/live_game.py` (`/live-game/lookup` có fallback chuẩn `V2_CONTRACT.md` không báo lỗi 500, `/pipeline/status`, `/pipeline/refresh`)
- [x] Backend Integration: Đã gắn `live_game.router` vào `backend/app/main.py`
- [x] Frontend: Tích hợp thanh **Live Game (Riot Spectator-v5)** vào `frontend/src/pages/SimulatorPage.tsx` & `frontend/src/lib/api.ts` (mở tự do Open Access)
- [x] Unit & Integration Test: Pass `test_v2_live_game_and_pareto_endpoints` trong `backend/tests/test_api_endpoints.py` & kiểm thử live trên `localhost:5173`

### Track 3 (Dev 3) — Pareto Frontier Analytics (`pareto`)
- [x] Backend: Bổ sung `GET /api/v1/model/pareto` vào `backend/app/routers/model_lab.py` chuẩn `V2_CONTRACT.md` (VN2 & NA1, <5ms)
- [x] Frontend & Data Viz: Tạo `frontend/src/components/ParetoChart.tsx` & gắn tab **"Pareto Frontier (Hàng chờ)"** vào `frontend/src/pages/ModelLabPage.tsx` (biểu đồ ECharts đánh đổi Thời gian chờ vs Sai số công bằng / Tỷ lệ Autofill cho VN2 & NA1, tối ưu hiển thị không cắt chữ ở 1440×900, tự động dùng `/api/v1/model/pareto` và có fallback chuẩn `V2_CONTRACT.md`)
- [x] Unit & Integration Test: Pass `test_v2_live_game_and_pareto_endpoints` trong `backend/tests/test_api_endpoints.py`

### Track 4 (Dev 4) — Expanded 10-Player Mini-Scoreboard (`match_preview`)
- [x] Backend: Cung cấp đầy đủ dữ liệu 10 người chơi (5 Blue – 5 Red, S1–S5, Autofill, SIDO/VIP) qua `/api/v1/matches/{match_id}`
- [x] Frontend & Data Viz: Tạo `frontend/src/components/MatchTenPlayersTable.tsx` & gắn nút mở rộng nhanh (accordion/drawer) ngay dưới mỗi thẻ trận đấu trong `frontend/src/pages/PlayerProfilePage.tsx` (hiển thị đội hình 5 Xanh – 5 Đỏ, tướng, KDA, vai trò thực tế, điểm 5 trục S1–S5 tóm tắt, badge cảnh báo Autofill, có cache RAM theo `matchId`)
- [x] Unit & Integration Test: Pass `test_featured_and_match_detail` & kiểm thử live API

### Tích hợp & Nghiệm thu v2 (QA Lead & Integration Engineer) — DONE
- [x] Ghép router `live_game` vào `backend/app/main.py` & `/model/pareto` vào `backend/app/routers/model_lab.py`
- [x] Kiểm tra & đảm bảo 100% Open Access (không còn code đăng nhập, `VipGateModal` hay khóa Free/VIP)
- [x] Gắn đầy đủ giao diện v2 vào `SimulatorPage` (`Live Game`), `ModelLabPage` (`Pareto Frontier`), `PlayerProfilePage` (`Bảng 10 người`)
- [x] Chạy toàn bộ `pytest` (12/12 pass) + `npm run typecheck` (pass) + `npm run build` (pass) + kiểm thử live `localhost` (11/11 pass) và xuất báo cáo nghiệm thu `QA_V2_REPORT.md`


---

## Phiên bản v2.1 — Nâng cấp Biểu tượng Rank LMHT Chính thức (Autopilot Cycle) — DONE
- [x] **Done:** `@backend` — Tích hợp bộ 10 bậc rank LMHT chính thức từ Riot (`iron` → `challenger`, gồm full PNG `500×500` và mini-crest SVG) trong `backend/app/static/ranks/`, phục vụ qua `/api/v1/assets/ranks/{tier}` & `/api/v1/assets/ranks/mini/{tier}` (100% offline-capable).
- [x] **Done:** `@backend` — Tạo `backend/app/services/rank_service.py` (hỗ trợ Riot League-v4 có cache SQLite `player_ranks_cache` trong `opgg_vip_cache.db` + fallback offline an toàn khi thiếu/hết hạn API key) và trả `rank_info` trong `/api/v1/leaderboard` & `/api/v1/players/{puuid}`.
- [x] **Done:** `@frontend` — Nâng cấp `RankEmblem.tsx`, `HomePage.tsx`, `PlayerProfilePage.tsx` hiển thị biểu tượng rank LMHT chính thức từ Backend với fallback an toàn.
- [x] **Done:** `@qa` — Pass `pytest` (`14/14`), `npm run typecheck`, `npm run build` và nghiệm thu trực tiếp trên `http://localhost:5173` (Leaderboard + `Jordi#2302` + Top #1 Challenger).

---

## Phiên bản v2.2 — Autopilot Audit & Tinh gọn Giao diện (Loại bỏ tính năng quá học thuật) — DONE
- [x] **Done:** `@qa` & `@doctor` — Kiểm thử toàn diện live `localhost:5173` (`Jordi#2302` và toàn bộ luồng), ghi nhận chẩn đoán vào `BUG_REPORT.md` (`#DBG-20261205-01`).
- [x] **Done:** `@frontend` — Xóa hoàn toàn các trang/biểu đồ quá học thuật (`ModelLabPage`, `ParetoChart`, `Logit Waterfall`, `Archetype DNA S1–S5` bar chart, `MMR Z-Score σ`, `Δθ`, `γ_c`, `Log-Loss`, `5-Fold CV`), quy đổi chỉ số kỹ năng sang thang điểm trực quan `0–100` / `% thắng` / hạng chữ (`S+`–`C`), và sửa toàn bộ lỗi hiển thị & Việt hóa phát hiện trong audit.
- [x] **Done:** `@qa` — Pass `pytest` (`14/14`), `npm run typecheck`, `npm run build` và kiểm thử thực tế trên `http://localhost:5173` với `Jordi#2302` (`0` console/network/image errors), xuất `QA_REPORT.md`.
