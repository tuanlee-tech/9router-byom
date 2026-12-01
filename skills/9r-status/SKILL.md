---
name: 9r-status
description: Check health of 9Router, agy-byom gateway, OpenCode Free model count, active providers, and alive/dead models in the 3 Vibe combos (read-only). Trigger on /9r-status or when the user asks to check 9Router or combo status ("kiểm tra 9router", "check combo", "trạng thái 9router").
---

# Kiểm tra trạng thái 9Router + agy-byom (`/9r-status`)

Chạy kiểm tra nhanh **chỉ đọc (read-only)** toàn bộ hệ thống 9Router, `agy-byom`, OpenCode và 3 combo Vibe. Không sửa bất kỳ file hay database nào.

## Các bước thực hiện

1. Chạy preflight check:

```bash
python3 ../9r-setup/scripts/preflight.py
```

2. Nếu `nineRouter.reachable` là `true`, quét model sống và phân tích 3 combo hiện tại:

```bash
python3 ../9r-rebuild/scripts/inspect_models.py
```

3. Nếu `agyByom.binaryPath` khác `null`, kiểm tra đồng bộ gateway:

```bash
agy-byom doctor
```

4. Trình bày báo cáo ngắn gọn theo ngôn ngữ của user gồm:
   - **9Router**: trạng thái cài đặt (`binaryPath`), trạng thái kết nối (`reachable`), số model OpenCode Free (`opencodeModelCount`), danh sách provider đang active, trạng thái Default Key (`hasActiveApiKey`)
   - **3 Combo hiện tại**: bảng `vibe-architect`, `vibe-coder`, `vibe-fast` kèm số model `alive` vs `dead` (liệt kê tên model dead nếu có)
   - **agy-byom & OpenCode**: trạng thái gateway, sync với Antigravity (`agy-byom doctor`), và file `~/.config/opencode/opencode.jsonc`
   - **Gợi ý bước tiếp theo**:
     - Nếu 9Router chưa cài/chưa chạy, hoặc thiếu combo / OpenCode Free chưa bật → gợi ý chạy `/9r-setup` (tự cài & khởi chạy 9Router luôn)
     - Nếu có model chết hoặc user mới thêm provider chưa nằm trong combo → gợi ý chạy `/9r-rebuild`

## Bảo mật & An toàn

- Chỉ đọc (read-only): tuyệt đối không sửa `~/.9router/db/data.sqlite`, `~/.config/agy-byom/config.json` hay `~/.config/opencode/opencode.jsonc`.
- Không bao giờ in, echo hay log API key.
