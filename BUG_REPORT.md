# BUG REPORT — OP.GG VIP (`EloLOL`)

## Ca bệnh `#DBG-20261201-01`
- **Trạng thái:** `RESOLVED`
- **Thời gian phát hiện:** 2026-12-01 07:56 (+07:00)
- **Thời gian đóng hồ sơ:** 2026-12-01 08:09 (+07:00)
- **Người báo cáo:** CEO (`/debug hiện tại web không hoạt động`)
- **Phân tuyến xử lý:** Hạ tầng tiến trình local / `@backend`

---

## 1. Triệu chứng thực tế (3 Lớp chẩn đoán)

### Lớp 1 — Trình duyệt & Console
- **Lần truy cập đầu tiên (`http://localhost:5173`):** Màn hình trắng hoàn toàn, trình duyệt báo `net::ERR_CONNECTION_REFUSED` vì Frontend Vite dev server (`5173`) không chạy.
- **Sau khi khởi động Vite (`5173`) và Uvicorn (`8000`):** Giao diện React render bình thường (`0` lỗi JS/React Console), nhưng toàn bộ khối dữ liệu trên **Leaderboard**, **Featured Matches**, **Search (`Jordi#2302`)**, **Champions Meta**, và nút **Load Random Real Match** trong **Draft Simulator** đều hiển thị `API Connection Error — HTTP 500`.

### Lớp 2 — Network
- **Nhóm endpoint trả về `500 Internal Server Error` (truy vấn SQLite `opgg_vip_cache.db`):**
  - `GET /api/v1/overview?region=pooled` → `500`
  - `GET /api/v1/matches/featured?type=autofill&region=pooled&limit=6` → `500`
  - `GET /api/v1/leaderboard?region=pooled&sort_by=mmr&min_games=5&page=1&limit=25` → `500`
  - `GET /api/v1/search?q=Jordi%232302&limit=6` → `500`
  - `GET /api/v1/champions?region=pooled&autofill_only=false&min_games=10` → `500`
  - `GET /api/v1/simulator/random-match?min_autofills=2&region=pooled` → `500`
- **Nhóm endpoint trả về `200 OK` (phục vụ từ RAM snapshot):**
  - `POST /api/v1/simulator/predict`, `GET /api/v1/model/matrices`, `GET /api/v1/model/ablation`, `GET /api/v1/model/pareto`.

### Lớp 3 — Backend, Tiến trình & Dữ liệu
- Chạy trực tiếp `pytest` (`12/12 PASSED`) và `TestClient(app)` trên đúng 6 URL lỗi ở trên đều trả về **`200 OK`** kèm dữ liệu hợp lệ (bao gồm `Jordi#2302`).
- Khi khởi động `uvicorn` không dùng `--reload` để bắt traceback thực tế, Windows báo lỗi:
  `ERROR: [Errno 10048] error while attempting to bind on address ('127.0.0.1', 8000)`.
- Kiểm tra `netstat -ano` và `Win32_Process` phát hiện **2 tiến trình con zombie của `uvicorn --reload`** từ phiên cũ lúc `07:42 AM`:
  - `PID 9376` (`ParentProcessId: 15864`, `--multiprocessing-fork`, tạo lúc `07:42:11`)
  - `PID 14936` (`ParentProcessId: 9908`, `--multiprocessing-fork`, tạo lúc `07:42:22`)
- Tiến trình cha (`15864`, `9908`) đã chết, nhưng 2 worker con vẫn sống và **giữ chặt socket lắng nghe trên `127.0.0.1:8000`** (trước thời điểm `opgg_vip_cache.db` được ghi lại lúc `07:44:37`), khiến toàn bộ request từ Vite proxy bị định tuyến vào worker cũ lỗi thay vì backend mới.

---

## 2. Nguyên nhân gốc rễ (Root Cause)
1. **Frontend dev server (`127.0.0.1:5173`) chưa chạy**, gây `ERR_CONNECTION_REFUSED` khi mở web.
2. **Xung đột cổng `127.0.0.1:8000` do tiến trình zombie `uvicorn --reload` trên Windows:** Khi dừng `uvicorn --reload` đột ngột trên Windows, 2 worker con (`PID 9376`, `PID 14936`) tạo lúc `07:42` vẫn kế thừa socket `127.0.0.1:8000` với trạng thái DB cũ (trước lần cập nhật `opgg_vip_cache.db` lúc `07:44:37`), khiến mọi API truy vấn DB trả về `HTTP 500`.

---

## 3. Phác đồ xử lý đã thực hiện
1. Dừng triệt để 2 tiến trình zombie `PID 9376` và `PID 14936` và xác nhận cổng `127.0.0.1:8000` hoàn toàn trống.
2. Khởi động Backend sạch không dùng `--reload` (`python -u -m uvicorn app.main:app --host 127.0.0.1 --port 8000`, `PID 11508`) để tránh phát sinh worker con mồ côi trên Windows.
3. Khởi động Frontend Vite dev server (`npm run dev` tại `http://localhost:5173`).

---

## 4. Kết quả xác minh (`@qa` & `@doctor`)
- **Backend `pytest`:** `12 passed in 2.84s` (100% pass).
- **Frontend `npm run typecheck` & `npm run build`:** `0` lỗi TypeScript, build Vite thành công (`720ms`).
- **Kiểm tra thực tế trên `http://localhost:5173`:**
  - **0 lỗi Console**, **0 lỗi Network `4xx/5xx`**.
  - **Home / Leaderboard:** KPI (`5,017` matches, `4,876` players), 6 Featured Matches, 25/2,155 players đều `200 OK`.
  - **Luồng `Jordi#2302`:** Search (`200 OK`) → Profile (`#1654`, `VN2 • MID`, Skill Radar, SIDO `A`, Autofill Risk Matrix, Match History + inline 10-player expand) → Match Detail (`VN2_1653025450`, Logit Waterfall, 5v5 Scoreboard, Lane Diff) hoạt động đầy đủ.
  - **Draft Simulator:** `Load Random Real Match` (`200 OK`) + `Optimize Team Roles (5! AI)` (`200 OK`) hoạt động chính xác.
  - **Champions Meta & Model Lab (8×5 CV + Pareto Frontier):** Tất cả bảng và biểu đồ ECharts render đầy đủ (`200 OK`).


---

## Ca bệnh `#DBG-20261201-02`
- **Trạng thái:** `RESOLVED`
- **Thời gian phát hiện:** 2026-12-01 08:10 (+07:00)
- **Thời gian đóng hồ sơ:** 2026-12-01 08:17 (+07:00)
- **Người báo cáo:** CEO (`đang bị lỗi, match history không hiện ra 20 trận gần nhất` trên hồ sơ `Jordi#2302`)
- **Phân tuyến xử lý:** `@backend` + `@frontend`

### 1. Triệu chứng thực tế
- Mở hồ sơ `Jordi#2302` (`http://localhost:5173/players/d5tg0HY8maUeuwm8VFsj_TuC0TsKN8Qg4Dx6I_GYPUd49NPguqQ0VupmQU0HqQZSWNRcjCJxtrS6ng`): mục **Match History (OP.GG VIP)** chỉ hiển thị **7 trận** thay vì **20 trận gần nhất**.
- Trên các hồ sơ khác có > 20 trận, mỗi trang chỉ tải **15 trận** thay vì **20 trận**.

### 2. Nguyên nhân gốc rễ (Root Cause)
1. **Frontend (`frontend/src/pages/PlayerProfilePage.tsx`, dòng 130):** Gọi `api.getPlayerMatches(puuid, { ..., page, limit: 15 })` thay vì `limit: 20`.
2. **Backend (`backend/app/routers/players.py`, hàm `get_player_matches`):** Chỉ truy vấn bảng tĩnh `mat_match_participants_enriched` trong `opgg_vip_cache.db` (chỉ có 7 trận cũ của `Jordi#2302`), không đồng bộ 20 trận gần nhất từ Riot Match-v5 API dù `RIOT_API_KEY` đã được cấu hình và trả về đủ 20 trận Ranked Solo/Duo mới nhất (`VN2_1657684215`, `VN2_1657588377`, ...).

### 3. Phác đồ sửa đề xuất
1. **`@backend`:** Tạo `backend/app/services/live_matches.py` tích hợp Riot Match-v5 (routing `sea/asia/americas/europe`, rate-limited, cache bền vững vào `live_matches_cache` & `live_match_history_sync` trong `opgg_vip_cache.db` với TTL 10 phút, tuyệt đối không ghi `lol_challenger_elo.db`, fallback offline an toàn 100%).
2. **`@backend`:** Cập nhật `GET /api/v1/players/{puuid}/matches` để hợp nhất 20 trận mới nhất từ Riot Match-v5 với dữ liệu enriched cục bộ (ưu tiên bản ghi enriched khi trùng `match_id`), và cập nhật `GET /api/v1/matches/{match_id}` để hỗ trợ xem bảng 10 người / chi tiết cho các trận live vừa đồng bộ.
3. **`@frontend`:** Sửa `limit: 15` → `limit: 20` trong `frontend/src/pages/PlayerProfilePage.tsx`.

### 4. Kết quả xác minh (`@qa` & `@doctor`)
- **Backend `pytest`:** `13/13 PASSED` (`10.96s`), bao gồm bài test hồi quy `test_player_matches_20_and_live_fallback`.
- **Frontend `npm run typecheck` & `npm run build`:** `0` lỗi TypeScript, build Vite thành công (`726ms`).
- **Kiểm tra thực tế trên hồ sơ `Jordi#2302` (`http://localhost:5173/players/d5tg0HY8maUeuwm8VFsj_TuC0TsKN8Qg4Dx6I_GYPUd49NPguqQ0VupmQU0HqQZSWNRcjCJxtrS6ng`):**
  - `GET /api/v1/players/.../matches?page=1&limit=20` → **`200 OK`**, hiển thị đủ **20 trận trên Trang 1** (`22 matches recorded`, `Page 1 / 2`), đứng đầu là các trận mới nhất (`VN2_1657684215`, `VN2_1657588377`, `VN2_1657033630`).
  - Mở rộng **"10 người"** và vào trang chi tiết trận live `/matches/VN2_1657684215` → **`200 OK`**, đầy đủ 10 người chơi với Riot ID thật, Logit Attribution Waterfall và Lane Diff.
  - **`0` lỗi Console**, **`0` lỗi API `4xx/5xx`**.


---

## Ca bệnh `#DBG-20261201-03`
- **Trạng thái:** `RESOLVED`
- **Thời gian phát hiện:** 2026-12-01 22:10 (+07:00)
- **Thời gian đóng hồ sơ:** 2026-12-01 22:27 (+07:00)
- **Người báo cáo:** CEO (`thiết kế web quá không thân thiện với người mới, muốn thiết kế lại sao cho người không thuộc chuyên ngành vẫn hiểu, từ chuyên ngành như SIDO nên có chú thích riêng`)
- **Phân tuyến xử lý:** `@frontend`

### 1. Triệu chứng thực tế
- Giao diện cũ dùng dày đặc thuật ngữ chuyên ngành dữ liệu/AI pha trộn tiếng Anh – Việt (`8×5 Archetype Cosine Engine`, `MMR Z-Score σ`, `Strict Autofill Rate`, `Log-Loss`, `SIDO`, `Logit Δθ`, `5-Fold CV`, `Pareto Frontier`, `5! Role-Swap`) nhưng không có chú thích hay từ điển cho người mới.
- Không có phần giới thiệu ngắn giúp người không chuyên hiểu cách đọc các chỉ số ngay khi vào trang.

### 2. Nguyên nhân gốc rễ (Root Cause)
- Toàn bộ nhãn UI, tiêu đề cột và biểu đồ trong `frontend/src/pages/*` và `frontend/src/components/layout/Navbar.tsx` được viết theo ngôn ngữ kỹ thuật nội bộ của mô hình ML mà thiếu tầng diễn giải (glossary + inline tooltip) dành cho người dùng phổ thông.

### 3. Phác đồ xử lý đã thực hiện (`@frontend`)
1. Tạo hệ thống chú thích thuật ngữ tập trung:
   - `frontend/src/data/glossary.ts`: Từ điển 14 thuật ngữ chuyên ngành giải thích bằng tiếng Việt đời thường, kèm "Cách đọc nhanh" và ví dụ cụ thể (SIDO, Autofill, MMR σ, Điểm VIP, 8 Nhóm lối chơi, 5 Trục kỹ năng, Lật kèo, Mô hình 8×5 Cosine, Logit/Δθ, Log-Loss & 5-Fold CV, Độ nhạy γ, Đường biên Pareto, Đổi vị trí AI 5!, Khu vực).
   - `frontend/src/components/common/TermTooltip.tsx`: Popover chú thích gắn trực tiếp cạnh mọi thuật ngữ (`(?)`), render qua React Portal (không bị cắt trong bảng), hỗ trợ cả hover và click ghim, có nút mở thẳng Từ điển.
   - `frontend/src/components/common/GlossaryDrawer.tsx`: Ngăn kéo **Từ điển chỉ số OP.GG VIP** mở được từ nút **Thuật ngữ** trên Navbar hoặc từ bất kỳ chú thích nào, có ô tìm kiếm và lọc 3 nhóm (`Cơ bản cho người mới`, `Chỉ số phong độ`, `Mô hình AI & Dữ liệu`).
2. Việt hóa & làm thân thiện toàn bộ 6 màn hình (`HomePage`, `PlayerProfilePage`, `MatchDetailPage`, `SimulatorPage`, `ChampionsPage`, `ModelLabPage`) cùng `Navbar`, `AppShell`, `Badges`, `ddragon`, `MatchTenPlayersTable`, đồng thời thêm khung **"Mới vào lần đầu? Hiểu các chỉ số chỉ trong 30 giây"** có thể thu gọn trên Trang chủ.
3. Sửa lỗi phụ phát hiện trong vòng QA live: tách nút tooltip khỏi nút tab Pareto để loại bỏ cảnh báo nested `<button>` trên `/analytics/model`, tinh chỉnh độ rộng Navbar ở màn hình `1067px`, sửa click ghim popover trên `TermTooltip`, và Việt hóa các thẻ lối chơi (`PlaystyleTag`, `JUNGLE_CONTROL`).

### 4. Kết quả xác minh (`@qa` & `@doctor`)
- **Frontend `npm run typecheck` & `npm run build`:** `0` lỗi TypeScript, build Vite thành công.
- **Kiểm tra thực tế trên `http://localhost:5173`:** Đã xác minh trên Trang chủ, Tooltip SIDO + Từ điển thuật ngữ, Hồ sơ `Jordi#2302`, `/simulator`, `/champions`, `/analytics/model` với `0` lỗi Network `4xx/5xx` và đã xử lý dứt điểm cảnh báo Console nested button.


---

## Ca bệnh `#DBG-20261205-01`
- **Trạng thái:** `RESOLVED`
- **Thời gian phát hiện:** 2026-12-05 03:28 (+07:00)
- **Thời gian đóng hồ sơ:** 2026-12-05 03:38 (+07:00)
- **Người báo cáo:** CEO (`/autopilot-cycle bật lên và tự động check lỗi, sau đó xóa những tính năng quá học thuật mà người dùng không giỏi toán không hiểu`)
- **Phân tuyến xử lý:** `@frontend`

### 1. Chẩn đoán 3 Lớp (Live Audit trên `http://localhost:5173` + `Jordi#2302`)
- **Lớp 1 (Console):** `0` lỗi JavaScript/React Console.
- **Lớp 2 (Network):** `0` lỗi HTTP `4xx/5xx`, `0` ảnh vỡ (`Locke.png` và toàn bộ icon DDragon `200 OK`).
- **Lớp 3 (UI/UX & Trải nghiệm thực tế):**
  1. **Tràn bảng Leaderboard (`HomePage.tsx`):** Ở chiều rộng ~1060px, bảng xếp hạng hơi tràn phải khiến cột `"Tướng tủ"` bị cắt bớt icon tướng thứ 2–3 (nguyên nhân do thừa cột `MMR (σ)`).
  2. **Pha trộn tiếng Anh / enum thô trên giao diện tiếng Việt:**
     - `SimulatorPage.tsx`: Hiển thị raw enum `HIGH_DODGE_RISK`, câu tiếng Anh thô từ backend (`"Blue team suffers -5.83%..."`), nhãn `Main Archetype`, `Assigned Role`, `Role Status` (`PRIMARY/SECONDARY/AUTOFILL`), `MMR Z-Score`, `Pick DB Player`, `Loaded real match from DB / Dismiss`.
     - `SimulatorPage.tsx`: Ô nhập Riot ID Live Game bị hẹp làm cắt chữ placeholder (`"...hoặc để t"`).
     - `MatchTenPlayersTable.tsx`: Dùng lẫn `VICTORY/DEFEAT`, `BLUE TEAM/RED TEAM`, `AUTOFILL`, `Main`, `Pre-Game Cosine`.
     - `ChampionsPage.tsx`: Dùng lẫn `21 games`, `(8G)`.
  3. **Quá tải tính năng & ký hiệu học thuật khó hiểu:** Trang `/analytics/model` (`ModelLabPage`, `ParetoChart`), biểu đồ `Logit Δ` Waterfall (`MatchDetailPage`), bảng `Chi tiết điểm lợi thế toán học` & hệ số `γ_c` (`SimulatorPage`), biểu đồ `Archetype DNA S1–S5` (`ChampionsPage`), cùng dày đặc ký hiệu `σ`, `Δθ`, `LL`, `Cosine`, `S1–S5`.

### 2. Phác đồ xử lý (`@frontend`)
1. Xóa hoàn toàn `ModelLabPage.tsx`, `ParetoChart.tsx`, route `/analytics/model`, và tab `"Phòng phân tích"` trên `Navbar.tsx`.
2. Tinh gọn `HomePage.tsx`, `PlayerProfilePage.tsx`, `MatchDetailPage.tsx`, `SimulatorPage.tsx`, `ChampionsPage.tsx`, `MatchTenPlayersTable.tsx`, và `data/glossary.ts`: loại bỏ toàn bộ thuật ngữ/biểu đồ học thuật, quy đổi sang thang `0–100` / `% thắng` / hạng `S+–C`, sửa tràn bảng Leaderboard, mở rộng input Live Game và Việt hóa 100% nhãn/cảnh báo.

### 3. Kết quả xác minh (`@qa` & `@doctor`)
- **Backend `pytest`:** `14/14 PASSED` (`3.81s`).
- **Frontend `npm run typecheck` & `npm run build`:** `0` lỗi TypeScript, build Vite thành công (`737ms`).
- **Kiểm tra thực tế trên `http://localhost:5173` (`Jordi#2302` & toàn bộ luồng):** `0` lỗi Console, `0` lỗi Network `4xx/5xx`, `0` ảnh vỡ; bảng Leaderboard hết tràn (`1246px` trong `1280px`), input Live Game hết cắt chữ, 100% tiếng Việt tự nhiên, `/analytics/model` redirect sạch về `/`.
