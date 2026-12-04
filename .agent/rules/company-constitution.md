# HIẾN PHÁP CÔNG TY — OP.GG VIP (`company-constitution.md`)

> **Phạm vi áp dụng:** Bắt buộc tuyệt đối đối với mọi Agent (`@orchestrator`, `@scout`, `@architect`, `@backend`, `@frontend`, `@doctor`, `@qa`) hoạt động trong dự án **OP.GG VIP**. Mọi thay đổi vi phạm bất kỳ điều khoản nào dưới đây đều bị coi là **FAIL nghiệm thu** và phải khắc phục ngay lập tức.

---

## Điều 1. Bảo vệ Tuyệt đối Dữ liệu Gốc (Read-Only Sacred Database)

1. File cơ sở dữ liệu gốc **`lol_challenger_elo.db`** là tài sản chỉ đọc (**READ-ONLY**).
2. **TUYỆT ĐỐI KHÔNG** chạy `INSERT`, `UPDATE`, `DELETE`, `ALTER`, `DROP`, ghi đè hoặc thay đổi schema trên `lol_challenger_elo.db`.
3. Mọi dữ liệu mới, bảng tổng hợp (materialized tables), cache Riot ID, dữ liệu phân tích mới, lịch sử AI Coach hoặc trạng thái pipeline đều phải lưu vào **`cache.db`** (hoặc `opgg_vip_cache.db` hiện hành của dự án).
4. Mọi kết nối đọc tới `lol_challenger_elo.db` phải sử dụng chế độ chỉ đọc (ví dụ `mode=ro` hoặc không bao giờ thực thi câu lệnh ghi).

---

## Điều 2. Bảo mật Khóa API & Bắt buộc Chế độ Fallback Offline

1. **TUYỆT ĐỐI KHÔNG** hardcode `RIOT_API_KEY`, `GEMINI_API_KEY`, hay bất kỳ khóa bí mật/token nào vào mã nguồn (`backend/`, `frontend/`, scripts, tests, hoặc tài liệu).
2. Toàn bộ khóa bí mật phải được đọc từ file `.env` qua biến môi trường (và `.env` bắt buộc nằm trong `.gitignore`).
3. Mọi kết nối tới Riot API phải tuân thủ giới hạn tần suất (rate-limit) và dừng an toàn khi gặp mã lỗi `401 / 403 / 429`.
4. **Chế độ Fallback Offline bắt buộc:** Mọi tính năng phụ thuộc API bên ngoài (Riot API, Gemini AI, DDragon CDN) đều phải có cơ chế **Fallback offline** hoàn chỉnh:
   - Khi thiếu API key, hết hạn mức (429), hoặc mất mạng, hệ thống **không được crash HTTP 500** hay trắng màn hình.
   - Tự động chuyển sang dữ liệu cache/mẫu hoặc phân tích định lượng cục bộ, đồng thời gắn cờ/nhãn hiển thị rõ trạng thái `OFFLINE / FALLBACK` trên giao diện.

---

## Điều 3. Mở Tự Do 100% Tính Năng (Open Access Policy)

1. **KHÔNG** xây dựng hệ thống đăng nhập, đăng ký (`login`, `signup`, `auth`, `JWT`, `session`) trong dự án này.
2. **KHÔNG** tạo tường trả phí (paywall), `VipGateModal`, hay khóa phân quyền giữa gói Free và VIP.
3. Mọi tính năng phân tích chuyên sâu (Autofill 8x5, SIDO Timeline, Role-Swap 5! AI, Live Game Spectator, Pareto Frontier, AI Coach, v.v.) đều được **mở trực tiếp 100%** cho mọi người dùng ngay khi truy cập.

---

## Điều 4. Kỷ luật Bảng Kanban (`BOARD.md`)

1. Mọi công việc — từ ý tưởng tính năng mới đến sửa lỗi nghiêm trọng — đều phải được ghi nhận và theo dõi trong **`BOARD.md`**.
2. Mỗi tác vụ phải đi qua đúng vòng đời 4 trạng thái:
   ```text
   To Do  ──►  In Progress  ──►  In Review  ──►  Done
   ```
3. **Quy tắc chuyển cột:**
   - Chỉ chuyển sang `In Progress` khi Agent phụ trách bắt đầu làm việc.
   - Chỉ chuyển sang `In Review` khi code đã hoàn chỉnh và sẵn sàng kiểm thử.
   - Chỉ chuyển sang `Done` sau khi `@qa` nghiệm thu **PASS 100%** (build, test tự động và kiểm tra thực tế trên `localhost`).

---

## Điều 5. Tự Chủ Kỹ Thuật — Không Dừng Lại Hỏi Lặt Vặt

1. Khi vận hành quy trình tự động, các Agent **KHÔNG được dừng lại** để hỏi CEO những quyết định kỹ thuật nhỏ (tên biến, thư viện phụ, màu sắc chi tiết, cấu trúc JSON nhỏ, tên file con, v.v.).
2. Agent phải tự phân tích, chọn **phương án kỹ thuật tối ưu nhất** (ưu tiên hiệu năng, độ ổn định, dễ bảo trì và chuẩn Esports UI), triển khai dứt điểm và ghi chép rõ ràng vào **`DECISIONS.md`** theo định dạng ngắn gọn:
   - **Ngày & Tác vụ**
   - **Quyết định đã chọn**
   - **Lý do & Phương án đã loại bỏ**
3. Chỉ dừng hỏi CEO khi phát sinh thay đổi chiến lược sản phẩm lớn hoặc yêu cầu có nguy cơ xung đột với Điều 1–3 của Hiến pháp này.
