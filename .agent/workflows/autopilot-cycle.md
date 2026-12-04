---
description: Chạy trọn vẹn 1 vòng lặp phát triển sản phẩm OP.GG VIP khép kín từ nghiên cứu đối thủ, thiết kế, code full-stack đến tự kiểm thử, tự sửa lỗi trên localhost và báo cáo CEO.
---

# WORKFLOW: `/autopilot-cycle` — Vòng lặp Phát triển Sản phẩm Tự động Khép kín

> **Nguyên tắc tối thượng:** Khi CEO kích hoạt `/autopilot-cycle`, hệ thống tự động chạy liền mạch **từ Bước 1 đến Bước 5** mà **KHÔNG dừng lại hỏi lặt vặt**. Mọi quyết định kỹ thuật tự chọn phương án tối ưu nhất và ghi vào `DECISIONS.md`. Tuân thủ tuyệt đối `.agent/rules/company-constitution.md` và ranh giới vai trò trong `.agent/roles/agents-directory.md`.

---

## Chuẩn bị Trước khi Chạy
1. Đọc `.agent/rules/company-constitution.md` và `.agent/roles/agents-directory.md`.
2. Đọc nhanh `BOARD.md` để nắm trạng thái hiện tại của dự án và tránh trùng lặp tính năng đã làm.

---

## Bước 1 — `@scout`: Nghiên cứu Đối thủ & Đề xuất Tính năng Đột phá
1. Phân tích **OP.GG, U.GG, Blitz, Lolalytics** để chỉ ra **2 điểm yếu rõ rệt** mà các nền tảng này chưa làm được hoặc làm còn hời hợt — tập trung vào một trong các trụ cột cốt lõi của OP.GG VIP:
   - **Autofill Intelligence** (dự đoán, né/đổi lane, chọn tướng an toàn khi lệch lane)
   - **Tâm lý chuỗi thua / Tilt Analytics** (nhận diện chuỗi thua, điểm rơi phong độ, khuyến nghị nghỉ/reset)
   - **Phân tích Timeline vi mô** (đóng góp ẩn trước mục tiêu, biến động từng phút, sai lầm chí mạng)
   - **Macro & Kiểm soát bản đồ** (roam, thiết lập tầm nhìn trước Rồng/Baron, mở giao tranh)
2. Xuất báo cáo phân tích 2 điểm yếu và giải pháp đề xuất vào **`COMPETITOR_INTEL.md`** (ghi bổ sung theo ngày/chu kỳ mới nhất).
3. Chọn **1 tính năng đột phá nhất**, khả thi cao với dữ liệu hiện có (`lol_challenger_elo.db` chỉ đọc + `cache.db`/`opgg_vip_cache.db` + Riot/Gemini API có fallback), và thêm thẻ tác vụ vào cột **`To Do`** của **`BOARD.md`**.

---

## Bước 2 — `@architect`: Thiết kế Kiến trúc, API & UI
1. Chuyển thẻ tính năng mới trong **`BOARD.md`** từ `To Do` -> **`In Progress`**.
2. Cập nhật **`SPEC.md`** với đầy đủ:
   - Mục tiêu sản phẩm, công thức/logic định lượng hoặc AI prompt (nếu có).
   - Bố cục giao diện Esports UI/UX, vị trí gắn vào ứng dụng hiện tại, trạng thái hiển thị Live vs Fallback Offline.
3. Cập nhật **`API_CONTRACT.md`** với:
   - Danh sách Endpoint, Method, Query/Body params, Response JSON schema mẫu.
   - Cơ chế Fallback offline (cam kết không HTTP 500).
   - Bảng **phân tách file rõ ràng** giữa `backend/` và `frontend/` để hai bộ phận code không xung đột.
4. Ghi các lựa chọn kiến trúc quan trọng vào **`DECISIONS.md`**.

---

## Bước 3 — `@backend` & `@frontend`: Code Hoàn chỉnh Cả Hai Đầu
1. **`@backend`** (chỉ sửa file trong `backend/`):
   - Triển khai đầy đủ router, service, thuật toán định lượng / AI Coach theo `API_CONTRACT.md`.
   - Đọc `RIOT_API_KEY` / `GEMINI_API_KEY` từ `.env`; cài đặt **Fallback offline** hoàn chỉnh.
   - Lưu mọi bảng/cache mới vào `cache.db` hoặc `opgg_vip_cache.db` (tuyệt đối không ghi vào `lol_challenger_elo.db`).
   - Viết test tự động trong `backend/tests/` cho endpoint và logic mới.
2. **`@frontend`** (chỉ sửa file trong `frontend/`):
   - Triển khai component, trang/tab mới, biểu đồ ECharts và client gọi API theo `API_CONTRACT.md`.
   - Đảm bảo 100% Open Access (không login, không VIP lock), hiển thị mượt mà, không vỡ chữ/layout ở `1440×900` và màn hình nhỏ hơn.
   - Xử lý đầy đủ trạng thái Loading, Empty, và Fallback Offline.
3. Cập nhật trạng thái tác vụ trong **`BOARD.md`** từ `In Progress` -> **`In Review`**.

---

## Bước 4 — `@doctor` & `@qa`: Kiểm thử Thực tế trên Localhost & Vòng lặp Tự Sửa 100% Pass
1. **Kiểm thử tĩnh & Build (`@qa`):**
   - Chạy `pytest` trong `backend/` (phải pass 100%).
   - Chạy `npm run typecheck` và `npm run build` trong `frontend/` (phải 0 lỗi).
2. **Kiểm thử thực tế trên Localhost (`@qa`):**
   - Tự khởi động Backend (`uvicorn app.main:app --host 127.0.0.1 --port 8000` trong `backend/`) và Frontend (`npm run dev -- --host 127.0.0.1 --port 5173` trong `frontend/`) nếu chưa chạy.
   - Mở trình duyệt truy cập `http://localhost:5173`, tra cứu và kiểm tra thực tế với người chơi kiểm chuẩn **`Jordi#2302`** cùng toàn bộ luồng của tính năng mới.
   - Kiểm tra Browser Console, Network tab, và Backend logs.
   - Rà soát Hiến pháp: 0 lộ API key, 0 login/paywall, `lol_challenger_elo.db` nguyên vẹn.
3. **Vòng lặp Tự Sửa Dứt điểm (Self-Healing Loop):**
   - Nếu phát hiện **BẤT KỲ** lỗi nào (lỗi console, API 4xx/5xx, dữ liệu rỗng/sai, vỡ UI, fail `pytest` hoặc fail build):
     1. **`@doctor`** kiểm tra log console + network + backend, xuất chẩn đoán chính xác nguyên nhân gốc rễ vào **`BUG_REPORT.md`**.
     2. Giao ngay cho đúng bộ phận (**`@backend`** hoặc **`@frontend`**) sửa dứt điểm nguyên nhân gốc rễ.
     3. **`@qa`** chạy lại build, `pytest` và kiểm tra thực tế trên `localhost` với `Jordi#2302`.
     4. Lặp lại cho đến khi **PASS 100%** (0 lỗi console, 0 lỗi API, UI hoàn chỉnh).
4. Khi đạt 100% PASS:
   - **`@qa`** xuất báo cáo nghiệm thu vào **`QA_REPORT.md`**.
   - Chuyển thẻ tác vụ trong **`BOARD.md`** từ `In Review` -> **`Done`**.

---

## Bước 5 — `@orchestrator`: Thuyết trình Báo cáo 10 Dòng cho CEO
Trình bày kết quả nghiệm thu cho CEO thật sắc gọn trong **đúng 10 dòng**, bao gồm:
1. **Tính năng đột phá vừa hoàn thành** (tên & giá trị cốt lõi).
2. **Điểm yếu đối thủ đã đánh trúng** (OP.GG / U.GG / Blitz / Lolalytics).
3. **Thay đổi Backend** (endpoint mới, thuật toán/AI, cơ chế Fallback).
4. **Thay đổi Frontend** (vị trí hiển thị, biểu đồ/UI Esports mới).
5. **Kết quả Build & Test tự động** (`pytest`, `typecheck`, `npm run build`).
6. **Kết quả kiểm thử thực tế trên `localhost`** với `Jordi#2302`.
7. **Các lỗi `@doctor` đã phát hiện & tự sửa dứt điểm** (số lượng & tóm tắt).
8. **Xác nhận tuân thủ Hiến pháp** (DB gốc nguyên vẹn, 0 key leak, 100% Open Access).
9. **Quyết định kỹ thuật nổi bật** (tham chiếu `DECISIONS.md`).
10. **Tài liệu nghiệm thu** (link tới `COMPETITOR_INTEL.md`, `SPEC.md`, `QA_REPORT.md`, `BOARD.md`).
