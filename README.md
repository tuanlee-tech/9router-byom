# TuanLee 9Router + BYOM (v2.4.0)

Cài plugin này trên máy mới, chỉ cần **Node.js 18+ & Python 3**, rồi gõ cheat code **`/9r-setup`** trong Antigravity — agent tự cài & khởi chạy **9Router** với **OpenCode Free (0 API key)**, cài `agy-byom` và tạo đủ 3 combo trong ~2 phút.

Gõ **`/9r`** trong ô chat Antigravity, menu gợi ý sẽ hiện ngay 5 lệnh nhanh (câu tiếng Việt tự nhiên vẫn hoạt động bình thường):

## Slash Command (Cheat Codes)

| Lệnh | Công dụng |
|---|---|
| `/9r-setup` | Tự cài & khởi chạy 9Router + agy-byom + 3 combo (OpenCode Free, 0 API key) |
| `/9r-start` | Bật ngầm 9Router + agy-byom & tự relaunch Antigravity qua `launch-antigravity.cmd` để nạp biến BYOM |
| `/9r-env` | Bật/tắt biến môi trường BYOM cố định cho máy cá nhân (tự fallback sang `/9r-start` nếu lỗi) |
| `/9r-rebuild` | Quét model sống & tạo lại 3 combo khi thêm API key mới hoặc OpenCode đổi list model |
| `/9r-status` | Kiểm tra nhanh trạng thái 9Router, agy-byom & model sống/chết trong 3 combo |

Mở [guide.html](guide.html) bằng trình duyệt để xem hướng dẫn đầy đủ có sơ đồ, hoặc gửi file đó kèm thư mục plugin này cho người khác.

## Cài nhanh từ GitHub

Repo: https://github.com/tuanlee-tech/9router-byom

macOS / Linux:

```bash
git clone https://github.com/tuanlee-tech/9router-byom.git ~/.gemini/config/plugins/tuanlee-9router-byom
```

Windows PowerShell:

```powershell
git clone https://github.com/tuanlee-tech/9router-byom.git "$env:USERPROFILE\.gemini\config\plugins\tuanlee-9router-byom"
```

Cập nhật về sau:

```bash
git -C ~/.gemini/config/plugins/tuanlee-9router-byom pull
```

Sau khi clone, restart Antigravity một lần để nạp các slash command `/9r-*`, rồi mở `guide.html` bằng trình duyệt nếu cần xem hướng dẫn trực quan.

## Kiến trúc

```text
Antigravity (Gemini native orchestrator)
   |
agy-byom (:24180)  ->  3 model combo (vibe-architect / vibe-coder / vibe-fast)
   |
9Router (:20128)   ->  OpenCode Free (mặc định, 0 API key)
                       + Tuỳ chọn mở rộng: NVIDIA NIM / OpenRouter / Cloudflare / ...
```

## Tự động hoàn toàn

| Việc | Script / Slash Command |
|---|---|
| Dò môi trường (Node/npm, 9Router, OpenCode Free, agy-byom, OpenCode) | `skills/9r-setup/scripts/preflight.py` (`/9r-setup`, `/9r-status`) |
| Tự cài `9router` (nếu thiếu) & khởi chạy nền trên `:20128` | `skills/9r-setup/scripts/ensure_9router.py` (`/9r-setup`) |
| Tạo/cập nhật 3 combo mặc định từ OpenCode Free (tự lọc model chết & bổ sung) | `skills/9r-setup/scripts/setup_9router_combos.py` (`/9r-setup`) |
| Cài đặt provider `9router` + routing trong agy-byom, sync sang Antigravity | `skills/9r-setup/scripts/setup_byom_and_opencode.py` (`/9r-setup`) |
| Ghi/cập nhật `~/.config/opencode/opencode.jsonc` | `skills/9r-setup/scripts/setup_byom_and_opencode.py` (`/9r-setup`) |
| Cài agy-byom nếu thiếu | `get.sh` / `get.ps1` (agent chạy trong `/9r-setup`) |
| Bật ngầm 9Router + agy-byom & relaunch Antigravity nạp `CLOUD_CODE_URL` | `skills/9r-start/scripts/start_and_relaunch.py` (`/9r-start`) |
| Bật/tắt biến môi trường BYOM cố định cấp User (máy cá nhân, auto fallback `/9r-start`) | `skills/9r-env/scripts/manage_byom_env.py` (`/9r-env`) |
| Quét mọi model sống trên các provider đang bật để rebuild 3 combo | `/9r-rebuild` (`skills/9r-rebuild/scripts/inspect_models.py` + `apply_combos.py`) |
| Kiểm tra nhanh sức khoẻ hệ thống & model alive/dead (read-only) | `/9r-status` (`skills/9r-status/SKILL.md`) |

## Phải làm tay

1. *(Chỉ khi 9Router mới cài chưa tự bật sẵn OpenCode Free / Default Key)* Agent sẽ tự báo bạn mở `http://localhost:20128/` (9Router đã chạy sẵn), vào **Providers → OpenCode Free** bấm **Active All** và kiểm tra **Endpoint & Key** có Default Key đang bật.
   *(Tuỳ chọn sau này: muốn tăng quota có thể kết nối thêm NVIDIA NIM / OpenRouter / Cloudflare Workers AI bất kỳ lúc nào rồi chạy `/9r-rebuild`).*
2. **Restart Antigravity** một lần sau khi `/9r-setup` sync xong.
   - **Lưu ý riêng trên Windows**: Mở Antigravity bằng icon thông thường không nạp biến `CLOUD_CODE_URL=http://127.0.0.1:24180`, nên danh sách model sẽ chưa hiện `[9Router]`. Bạn có thể chọn 1 trong 3 cách:
     - **Máy cá nhân (Phương án 2)**: Gõ **`/9r-env`** một lần để lưu cố định 3 biến cấp User (tự fallback sang `/9r-start` nếu lỗi). Từ lần sau mở icon bình thường có luôn `[9Router]` mà không tốn token chạy skill mỗi phiên.
     - **Máy công ty (Phương án 1)**: Cứ mở Antigravity bình thường rồi gõ **`/9r-start`** (agent tự bật dịch vụ & relaunch qua `launch-antigravity.cmd`).
     - **Chạy tay**: Đóng Antigravity rồi chạy file `%APPDATA%\agy-byom\launch-antigravity.cmd`.
3. **Settings → Orchestrator Settings → Executor Model → `[9Router] Vibe Coder`**.

Bước 2 và 3 không script được: Executor Model là UI state, không nằm trong file settings nào.

## 3 combo mặc định (OpenCode Free · 0 API Key)

| Combo | Dùng cho | Chuỗi fallback mặc định (Top 3 OpenCode Free) |
|---|---|---|
| `vibe-architect` | Suy luận sâu, lên plan, debug khó | `oc/nemotron-3.5-super-vl-free` → `oc/deepseek-v4.1-flash-free` → `oc/big-pickle` |
| `vibe-coder` | Viết code chính, gọi tool (mặc định) | `oc/deepseek-v4.1-flash-free` → `oc/big-pickle` → `oc/mimo-v2.6-flash-free` |
| `vibe-fast` | Đọc lướt, tóm tắt, commit, sub-agent | `oc/nemotron-3.5-lightning-free` → `oc/mimo-v2.6-flash-free` → `oc/hy4-flash-free` |

Mỗi combo là một fallback chain tự nhảy sang model kế tiếp khi model trước chết hoặc nghẽn. Nếu OpenCode xoay vòng model khiến combo mặc định còn dưới 2 model sống, script tự chọn model OpenCode Free phù hợp nhất để bổ sung.

## Dùng cheat code `/9r-*` hằng ngày

Gõ `/9r` để chọn nhanh trong Antigravity (không cần restart Antigravity khi rebuild combo):

- **`/9r-setup`** — Setup trọn gói lần đầu trên máy mới (hoặc đồng bộ lại từ đầu).
- **`/9r-start`** — Mở Antigravity bình thường trên Windows rồi gõ `/9r-start` để tự bật 9Router + agy-byom và relaunch kèm biến BYOM.
- **`/9r-env`** — Bật/tắt biến môi trường BYOM cố định cấp User cho máy cá nhân (mở icon bình thường có luôn `[9Router]`, tiết kiệm token; tự fallback sang `/9r-start` nếu lỗi).
- **`/9r-rebuild`** — Dùng khi vừa thêm API key / provider mới hoặc OpenCode vừa đổi danh sách model free.
- **`/9r-status`** — Kiểm tra nhanh xem 9Router, agy-byom và 3 combo có model nào bị chết không.

*(Các câu tiếng Việt tự nhiên như `"Tôi vừa thêm provider/API key mới vào 9Router, tạo lại 3 combo giúp tôi"` vẫn kích hoạt đúng skill như bình thường.)*

## Chuyển sang máy khác

Clone repo hoặc copy nguyên thư mục này vào `~/.gemini/config/plugins/` trên máy đích, rồi restart Antigravity:

```bash
scp -r ~/.gemini/config/plugins/tuanlee-9router-byom may-moi:~/.gemini/config/plugins/
```

Không cần cài thêm thư viện ngoài. Toàn bộ script chỉ dùng Python 3 stdlib.

## An toàn

- Không script nào in ra hay log API key.
- Đọc SQLite bằng `mode=ro`; mọi thao tác ghi SQLite đều backup trước bằng `sqlite3.Connection.backup()` vào `~/.9router/db/backups/`.
- Không sửa file UI nội bộ của Antigravity và không bao giờ ghi combo rỗng.
