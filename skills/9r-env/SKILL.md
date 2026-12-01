---
name: 9r-env
description: Trigger on /9r-env or when the user asks to persist BYOM environment variables at the OS user level so Antigravity opened from the normal icon loads [9Router] models automatically ("bật biến môi trường cố định", "mở icon bình thường có luôn 9router", "tắt biến môi trường byom", "phương án 2"). Designed for personal machines to avoid running /9r-start (saving tokens); automatically falls back to Option 1 (/9r-start) if setting persistent env vars fails.
---

# Bật / Tắt biến môi trường BYOM cố định (`/9r-env` — Phương án 2)

Phù hợp cho **máy cá nhân**: lưu cố định 3 biến môi trường cấp User (`CLOUD_CODE_URL`, `GOOGLE_GEMINI_BASE_URL`, `AICODE_ENDPOINT_URL` = `http://127.0.0.1:24180`) để mỗi lần mở Antigravity từ icon bình thường, danh sách `[9Router]` tự động xuất hiện mà **không cần chạy `/9r-start` mỗi phiên** (tiết kiệm token).

- Với **máy công ty** (hạn chế ghi Registry / không muốn đổi env toàn user), dùng **Phương án 1 (`/9r-start`)** hoặc chạy tay `%APPDATA%\agy-byom\launch-antigravity.cmd`.
- Nếu bật Phương án 2 gặp lỗi (ví dụ gateway chưa chạy hoặc không ghi được User env), skill tự động **fallback sang Phương án 1 (`/9r-start`)**.

> [!WARNING]
> Khi đã bật `/9r-env`, mọi cuộc gọi Gemini của Antigravity đi qua `http://127.0.0.1:24180`. Đảm bảo dịch vụ nền `agy-byom` luôn chạy (Windows có Scheduled Task `agy-byom-gateway` tự khởi động khi đăng nhập). Nếu tắt `agy-byom` vĩnh viễn, chạy `/9r-env` kèm yêu cầu tắt (`--disable`) để gỡ biến môi trường.

## Runbook

1. Xác định ý định người dùng:
   - **Tắt / gỡ** ("tắt", "gỡ", "disable", "off") -> chạy `--disable`.
   - **Kiểm tra** ("kiểm tra", "status", "trạng thái") -> chạy `--status`.
   - **Mặc định (bật)** -> chạy `--enable`.

2. Chạy script (trên Windows dùng `python`, trên Ubuntu/macOS dùng `python3`):

```bash
python3 scripts/manage_byom_env.py --enable
```

(Hoặc `--disable` / `--status` tùy bước 1.)

3. Đọc kết quả JSON:
   - Nếu `enabled: true` -> báo ngắn gọn cho người dùng: đã lưu 3 biến môi trường User (`http://127.0.0.1:24180`). Đóng và mở lại Antigravity từ icon bình thường một lần là danh sách `[9Router]` sẽ tự có sẵn, không cần gọi `/9r-start` nữa.
   - Nếu `fallbackToOption1: true` -> báo lý do ngắn gọn và tự động chạy Phương án 1:

```bash
python3 ../9r-start/scripts/start_and_relaunch.py --relaunch
```

   - Nếu `disabled: true` -> xác nhận đã gỡ 3 biến môi trường User; Antigravity sẽ dùng endpoint gốc ở lần mở tiếp theo.
