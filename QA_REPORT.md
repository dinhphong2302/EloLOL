# QA REPORT — OP.GG VIP (`Autopilot Cycle: Official LoL Rank Emblems`)

- **Thời gian nghiệm thu:** 2026-12-05 03:18 (+07:00)
- **Trạng thái:** **PASS 100%**

## 1. Kiểm thử tự động & Build
- **Backend `pytest`:** `14/14 PASSED` (`17.06s`), bao gồm bài test mới `test_official_rank_emblems_and_rank_info` kiểm tra đầy đủ ảnh PNG, mini SVG, 404 với tier không hợp lệ, và payload `rank_info` trên `/leaderboard` & `/players/{puuid}`.
- **Frontend `npm run typecheck`:** `0` lỗi TypeScript.
- **Frontend `npm run build`:** Build Vite production thành công (`6.59s`), `0` lỗi.

## 2. Kiểm thử thực tế trên `http://localhost:5173`
- **Leaderboard (`http://localhost:5173/`):**
  - `/api/v1/assets/ranks/mini/challenger`, `/mini/grandmaster`, `/mini/master` trả về **`200 OK`** (`image/svg+xml`, `2,256` bytes), hiển thị sắc nét `24×24px` trong cột `Bậc hạng`, không vỡ hay cắt chữ.
- **Hồ sơ kiểm chuẩn `Jordi#2302` (`http://localhost:5173/players/d5tg0HY8maUeuwm8VFsj_TuC0TsKN8Qg4Dx6I_GYPUd49NPguqQ0VupmQU0HqQZSWNRcjCJxtrS6ng`):**
  - `/api/v1/assets/ranks/master` trả về **`200 OK`** (`image/png`, `500×500px`), hiển thị sắc nét và căn giữa trong thẻ **Xếp hạng Đơn/Đôi**.
- **Hồ sơ Top #1 Challenger (`never type#1998`):**
  - `/api/v1/assets/ranks/challenger` trả về **`200 OK`** (`image/png`, `500×500px`), hiển thị sắc nét.
- **Console & Network:** `0` lỗi Console, `0` lỗi HTTP `4xx/5xx`.

## 3. Rà soát Hiến pháp (`company-constitution.md`)
- `lol_challenger_elo.db`: Nguyên vẹn 100% (chỉ đọc).
- Bảo mật & Fallback offline: `0` lộ API key; khi `RIOT_API_KEY` trả về `401`, `rank_service.py` tự động fallback sang dữ liệu ước lượng MMR/hạng không gây HTTP 500.
- Open Access: 100% mở tự do, không đăng nhập/paywall.


---

## Nghiệm thu v2.2 — Autopilot Audit & Tinh gọn Giao diện Cho Game Thủ (2026-12-05)
- **Trạng thái:** `PASS 100%`
- **Backend `pytest`:** `14/14 PASSED` (`3.81s`), `lol_challenger_elo.db` chỉ đọc nguyên vẹn.
- **Frontend Build:** `npm run typecheck` (`0` lỗi) & `npm run build` (`737ms`, `0` lỗi).
- **Live Verification (`http://localhost:5173` + `Jordi#2302`):**
  - `0` lỗi Console, `0` lỗi Network `4xx/5xx`, `0` ảnh vỡ.
  - Đã xóa hoàn toàn `ModelLabPage` (`/analytics/model` redirect sạch về `/`), `ParetoChart`, `Logit Waterfall`, biểu đồ `Archetype DNA S1–S5`, và toàn bộ ký hiệu thống kê (`σ`, `Z-Score`, `Δθ`, `γ_c`, `LL`, `5-Fold CV`).
  - Đã sửa tràn bảng Leaderboard, cắt chữ input Live Game và Việt hóa 100% các nhãn/cảnh báo trên `SimulatorPage`, `MatchDetailPage`, `MatchTenPlayersTable`, `ChampionsPage`, `PlayerProfilePage` và `GlossaryDrawer`.
  - **Hiến pháp:** `0` API key leak, `100%` Open Access (không login/paywall), `lol_challenger_elo.db` nguyên vẹn.
