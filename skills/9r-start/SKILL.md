---
name: 9r-start
description: Trigger on /9r-start or when the user asks to start 9Router + agy-byom and relaunch Antigravity with BYOM environment variables ("bật 9router", "khởi động 9router byom", "mở lại antigravity với 9router", "nạp biến môi trường 9router"). Ensures 9Router (:20128) and agy-byom (:24180) are running in the background and, if Antigravity was opened normally without CLOUD_CODE_URL (especially on Windows), automatically relaunches Antigravity via launch-antigravity.cmd so the 3 [9Router] models appear.
---

# Khởi chạy 9Router + agy-byom & Relaunch Antigravity (`/9r-start`)

Dùng khi bạn mở Antigravity bằng icon thông thường trên Windows (hoặc vừa khởi động lại máy) và muốn:
1. Đảm bảo **9Router (`:20128`)** và **agy-byom (`:24180`)** đang chạy ngầm ổn định (tách khỏi Windows Job Object của Antigravity).
2. Tự động **đóng và mở lại Antigravity** qua `launch-antigravity.cmd` để nạp `CLOUD_CODE_URL=http://127.0.0.1:24180` giúp danh sách `[9Router]` xuất hiện trong **Executor Model**.

## Runbook

1. Kiểm tra trạng thái dịch vụ và biến môi trường hiện tại (trên Windows dùng `python`, trên Ubuntu/macOS dùng `python3`):

```bash
python3 scripts/start_and_relaunch.py --check-only
```

2. Đọc kết quả JSON:
   - Nếu `nineRouterReachable` hoặc `agyByomReachable` là `false` → kiểm tra `nineRouterError` / `agyByomError` và gợi ý chạy `/9r-setup` nếu chưa cài đặt.
   - Nếu `alreadyInjected` là `true` → báo cho người dùng biết `9Router` (`:20128`), `agy-byom` (`:24180`) và biến `CLOUD_CODE_URL` đều đã sẵn sàng trong phiên Antigravity hiện tại (không cần relaunch).
   - Nếu `relaunchNeeded` là `true`:
     Chạy lệnh relaunch:

```bash
python3 scripts/start_and_relaunch.py --relaunch
```

3. Khi `relaunchScheduled` là `true`:
   - Báo ngắn gọn 1–2 câu cho người dùng: **Antigravity sẽ tự đóng và mở lại sau ~3 giây với đầy đủ biến môi trường BYOM (qua `launch-antigravity.cmd`)**, sau đó dừng gọi thêm tool.
   - Nhắc nhẹ người dùng có thể mở tay bất kỳ lúc nào bằng `%APPDATA%\agy-byom\launch-antigravity.cmd` trên Windows nếu muốn.
