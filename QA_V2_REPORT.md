# QA_V2_REPORT.md — Báo cáo Nghiệm thu Hệ thống OP.GG VIP v2

- **Ngày nghiệm thu:** 2026-12-01
- **Phiên bản:** `2.0.0` (Open Access — không đăng nhập, không khóa Free/VIP)
- **Thư mục dự án:** `C:\Users\PC\Desktop\EloLOL`
- **Vai trò thực hiện:** QA Lead & Integration Engineer

---

## 1. Tổng hợp Ghép nối & Mở khóa Tự do (Open Access Audit)

| Hạng mục kiểm tra | Trạng thái | Chi tiết thực hiện |
| :--- | :---: | :--- |
| **`backend/app/main.py`** | **PASS** | Đã import & gắn `live_game.router` (`/api/v1/live-game/lookup`, `/api/v1/pipeline/status`, `/api/v1/pipeline/refresh`), nâng `version="2.0.0"`. |
| **`backend/app/routers/model_lab.py`** | **PASS** | Đã bổ sung endpoint `GET /api/v1/model/pareto` (chuẩn `V2_CONTRACT.md`, phản hồi `< 5ms`) giúp tab Pareto Frontier tải dữ liệu Live API không bị 404. |
| **`frontend/src/App.tsx` & `Navbar.tsx`** | **PASS** | Quét toàn bộ `backend/app/**/*.py` và `frontend/src/**/*.{ts,tsx}` xác nhận **0 dòng code** đăng nhập (`login`/`signup`), **0** `VipGateModal`, **0** khóa phân quyền Free/VIP. Mọi người dùng truy cập trực tiếp 100% tính năng (Role-Swap 5! AI, Autofill-Safe Champions, Model Lab, Live Game). |
| **`frontend/src/pages/SimulatorPage.tsx`** | **PASS** | Đã tích hợp thanh **Live Game (Riot Spectator-v5)** kèm bộ chọn khu vực `VN2/NA1`, ô nhập `Tên#Tag` / `PUUID`, nút **Nạp trận thật (Live Game)** và banner phân biệt `LIVE SPECTATOR-V5` vs `FALLBACK SAMPLE`. |
| **`frontend/src/pages/ModelLabPage.tsx`** | **PASS** | Đã có sẵn tab **Pareto Frontier (Hàng chờ)** gắn `<ParetoChart />` hiển thị ECharts cho `VN2` & `NA1` (tự động nhận dữ liệu từ `/api/v1/model/pareto`). |
| **`frontend/src/pages/PlayerProfilePage.tsx`** | **PASS** | Đã có sẵn nút accordion **10 người** gắn `<MatchTenPlayersTable />` hiển thị 5 Xanh – 5 Đỏ, tướng, KDA, vai trò thực tế, điểm 5 trục `S1–S5`, cảnh báo `AUTOFILL`, SIDO/VIP và cache RAM theo `matchId`. |

---

## 2. Kiểm tra Bảo mật, Rate Limit Riot API & Toàn vẹn Dữ liệu

| Kiểm tra | Kết quả | Bằng chứng |
| :--- | :---: | :--- |
| **Lộ `RIOT_API_KEY` trong mã nguồn** | **PASS (0 leak)** | Quét regex `RGAPI-[A-Za-z0-9\-]{10,}` trên toàn bộ `backend/**/*.py` và `frontend/src/**/*` trả về `[]`. File `.env` được liệt kê trong `.gitignore`. |
| **Toàn vẹn `lol_challenger_elo.db`** | **PASS** | `PRAGMA integrity_check` trả về `ok`; kích thước `34,885,632 bytes`; bảng `match_participants` giữ nguyên **50,170 dòng** (5,017 trận). Không có endpoint nào ghi vào DB gốc. |
| **Giới hạn tần suất Riot API (Anti-429)** | **PASS** | `backend/app/services/riot_client.py` khóa cứng `MAX_BATCH_PUUIDS = 20`, `MIN_REQUEST_INTERVAL_SEC = 1.2s`, sliding window (`20 req / 1.05s`, `100 req / 121s`), dừng ngay khi gặp HTTP `401/403/429`. |
| **Tên thật Riot ID trong `opgg_vip_cache.db`** | **PASS** | Đã giải mã và lưu cache thành công các Riot ID thật trong `player_identities` (ví dụ: `Ashley#8877`, `CơmTấmLongXuyên#GQui`, `Woshiri#201`, `BLG Viper#char`, `BLG knight1#4165`). |

---

## 3. Kết quả Kiểm thử Tự động & Live Integration (`localhost:8000` + `localhost:5173`)

### 3.1. Bộ test tự động (Unit & Build)
- **Backend `pytest`:** **12 / 12 PASSED** trong `2.85s` (11 test v1 + 1 test tích hợp v2 `test_v2_live_game_and_pareto_endpoints`).
- **Frontend TypeScript (`npm run typecheck`):** **PASS** (0 lỗi).
- **Frontend Production Build (`npm run build`):** **PASS** (built trong `753ms`).

### 3.2. Kiểm thử Live Server (`http://127.0.0.1:5173` proxy → `http://127.0.0.1:8000`)
- **Lưu ý môi trường trình duyệt:** `webview_browser` tích hợp báo `conversation is not open in any Hub window` nên không thể mở tab Webview trực tiếp trong phiên chạy nền này. Đã thực hiện kiểm thử end-to-end trực tiếp qua Vite Dev Server + Proxy tại `http://127.0.0.1:5173` với kết quả **11 / 11 PASSED**:
  1. `GET /`, `/simulator`, `/analytics/model`, `/champions`: **HTTP 200** (SPA HTML hợp lệ).
  2. `GET /api/v1/health`: **HTTP 200** (`raw_db_exists=True`, `cache_db_exists=True`, `model_snapshots_loaded=True`).
  3. **Riot ID Search + Player Profile + 10-Player Table API**: Tìm `Ashley` trả về `Ashley#8877`; nạp hồ sơ & chi tiết trận `VN2_1655779474` đủ 5 Blue + 5 Red cùng đầy đủ 5 trục `S1–S5`, KDA, SIDO, VIP (`70.1ms`).
  4. **Live Game Lookup (rỗng → fallback)**: **HTTP 200**, `source=fallback_sample`, `game_id=VN2_1656152712`, khớp `10/10` người chơi DB (`5.7ms`).
  5. **Live Game Lookup (`Ashley#8877`)**: Gọi thật Riot Account-v1 + Spectator-v5, nhận `404` (người chơi không trong trận) và tự động fallback mượt về trận mẫu DB với **HTTP 200** và thông báo rõ ràng (`826.2ms`, không lỗi 500).
  6. **Draft Simulator + Role-Swap 5! AI (Open Access)**: Dự đoán Blue WR `58.1%` & trả về 3 gợi ý hoán vị đổi lane không yêu cầu đăng nhập (`22.1ms`).
  7. **Model Lab — Pareto Frontier API**: **HTTP 200** (`3.6ms`), trả đủ 2 kịch bản `VN2` (+18.4% công bằng) & `NA1` (+15.2% công bằng) với 4 đường chính sách.
  8. **Champions Meta — Autofill-Safe (Open Access)**: **HTTP 200** (`129.5ms`), trả về `287` tướng Autofill-Safe (top: `Zyra`) không khóa VIP.

---

## 4. Kết luận Nghiệm thu

**ĐẠT NGHIỆM THU v2 (READY FOR RELEASE).** Toàn bộ các tính năng v2 (`Live Game`, `Riot ID`, `Pareto Frontier`, `Bảng 10 người`) đã được ghép nối hoàn chỉnh, mở tự do 100% không có lớp đăng nhập/VIP, vượt qua toàn bộ kiểm thử tự động & tích hợp live, đảm bảo an toàn API key và toàn vẹn dữ liệu gốc.
