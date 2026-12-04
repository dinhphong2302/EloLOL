---
description: Kích hoạt @doctor khám bệnh tìm chính xác nguyên nhân gốc rễ từ mô tả lỗi hoặc ảnh chụp, tự động gọi đúng bộ phận (@backend/@frontend) sửa dứt điểm và test lại trên localhost.
---

# WORKFLOW: `/debug` — Khám bệnh, Tìm Nguyên nhân Gốc rễ & Tự Sửa Dứt điểm

> **Cách kích hoạt:** `/debug [mô tả lỗi hoặc dán ảnh chụp màn hình]`
> **Nguyên tắc cốt lõi:** **Chẩn đoán xong mới sửa.** Tuyệt đối không sửa mò mẫm. Tuân thủ `.agent/rules/company-constitution.md` và ranh giới vai trò trong `.agent/roles/agents-directory.md`. Không dừng lại hỏi lặt vặt.

---

## Bước 1 — `@doctor`: Tiếp nhận Ca bệnh & Tái hiện Lỗi
1. Đọc kỹ mô tả lỗi và/hoặc phân tích chi tiết ảnh chụp màn hình do CEO cung cấp (URL đang mở, thông báo lỗi, thành phần UI bị vỡ, dữ liệu hiển thị sai).
2. Kiểm tra xem server local đã chạy chưa; nếu chưa, tự khởi động:
   - Backend: `http://127.0.0.1:8000` (từ `backend/`)
   - Frontend: `http://127.0.0.1:5173` (từ `frontend/`)
3. Mở trình duyệt truy cập đúng màn hình gặp sự cố trên `localhost:5173` để tái hiện lỗi thực tế (ưu tiên kiểm tra thêm với tài khoản mẫu **`Jordi#2302`** nếu lỗi liên quan tới hồ sơ, tìm kiếm hoặc trận đấu).

---

## Bước 2 — `@doctor`: Khám bệnh 3 Lớp & Xuất `BUG_REPORT.md`
Thu thập đồng thời bằng chứng từ cả 3 tầng hệ thống để truy tìm **nguyên nhân gốc rễ (Root Cause)**:
1. **Tầng Browser Console:** Ghi nhận mọi lỗi JavaScript/TypeScript runtime, React error boundary, uncaught promise rejection, lỗi render ECharts.
2. **Tầng Network:** Kiểm tra mọi request HTTP thất bại (`4xx / 5xx`, timeout, CORS), đối chiếu payload trả về với `API_CONTRACT.md` và type của Frontend.
3. **Tầng Backend & Dữ liệu:** Đọc log terminal của FastAPI (Python traceback), kiểm tra truy vấn tới `opgg_vip_cache.db` / `cache.db`, kiểm tra trạng thái `.env` và cơ chế Fallback offline.

Sau khi xác định chính xác gốc rễ, **`@doctor` ghi hồ sơ chẩn đoán vào `BUG_REPORT.md`** gồm:
- **Mã ca bệnh & Thời gian**
- **Triệu chứng thực tế** (kèm bằng chứng log Console / Network / Backend)
- **Nguyên nhân gốc rễ (Root Cause):** Chỉ đích danh file, hàm, dòng code gây lỗi
- **Phân tuyến xử lý:** Chỉ định rõ giao cho **`@backend`**, **`@frontend`**, hay **cả hai** (nếu lệch hợp đồng API)
- **Phác đồ sửa đề xuất:** Sửa triệt để tận gốc, không vá tạm

---

## Bước 3 — `@backend` và/hoặc `@frontend`: Sửa Dứt điểm Theo Phác đồ
1. Tự động triệu hồi đúng bộ phận được chỉ định trong `BUG_REPORT.md`:
   - **`@backend`** chỉ sửa trong thư mục `backend/` (giữ nguyên tính chỉ đọc của `lol_challenger_elo.db`, đảm bảo Fallback offline và không lộ key).
   - **`@frontend`** chỉ sửa trong thư mục `frontend/` (giữ nguyên 100% Open Access và chuẩn Esports UI).
2. Thực hiện sửa dứt điểm đúng nguyên nhân gốc rễ.
3. Bổ sung hoặc cập nhật test hồi quy (`pytest` cho backend) để lỗi tương tự không tái phát.
4. Nếu có lựa chọn kỹ thuật đáng chú ý, ghi lại ngắn gọn vào `DECISIONS.md`.

---

## Bước 4 — `@qa` & `@doctor`: Kiểm tra Chéo & Xác minh Trên Localhost
1. Chạy bộ kiểm tra tự động tương ứng:
   - Backend: `pytest` (phải pass 100%).
   - Frontend: `npm run typecheck` và `npm run build` (phải 0 lỗi).
2. Mở trình duyệt kiểm tra lại **chính xác kịch bản gây lỗi ban đầu** trên `http://localhost:5173` (và test nhanh luồng `Jordi#2302`).
3. Xác nhận đạt đồng thời 4 tiêu chí:
   - Không còn lỗi tái hiện trên UI.
   - `0` lỗi Console mới phát sinh.
   - `0` lỗi Network `4xx/5xx` bất thường.
   - Không làm hỏng các tính năng xung quanh (no regression).
4. Nếu lỗi vẫn còn hoặc phát sinh lỗi phụ -> quay lại **Bước 2** cho đến khi dứt điểm **100%**.

---

## Bước 5 — Đóng Hồ sơ & Báo cáo Ngắn gọn cho CEO
1. Cập nhật trạng thái ca bệnh trong **`BUG_REPORT.md`** thành **`RESOLVED`** (và cập nhật `BOARD.md` nếu ca bệnh gắn với task trên bảng).
2. Báo cáo ngắn gọn cho CEO gồm 4 ý rõ ràng:
   - **Nguyên nhân gốc rễ** (file & lý do lỗi).
   - **Bộ phận đã xử lý & thay đổi chính** (`@backend` / `@frontend`).
   - **Kết quả xác minh** (`pytest` / `build` / test thực tế trên `localhost`).
   - **Link tới `BUG_REPORT.md`**.
