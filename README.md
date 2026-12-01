# TuanLee 9Router + BYOM

Cài plugin này trên máy mới, rồi bảo Antigravity: **"Setup toàn bộ 9Router + agy-byom cho máy này giúp tôi"**.

Mở [guide.html](guide.html) bằng trình duyệt để xem hướng dẫn đầy đủ có hình, hoặc gửi file đó kèm thư mục plugin này cho người khác.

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

Sau khi clone, restart Antigravity một lần rồi mở `guide.html` bằng trình duyệt để làm theo từng bước.

## Kiến trúc

```
Antigravity (Gemini native orchestrator)
   |
agy-byom (:24180)  ->  3 model combo
   |
9Router (:20128)   ->  4 provider free tier
   |
nvidia / oc / openrouter / cf
```

## Tự động hoàn toàn

| Việc | Script |
|---|---|
| Dò môi trường (9Router, agy-byom, OpenCode) | `preflight.py` |
| Tạo/cập nhật 3 combo trong SQLite 9Router (có backup) | `setup_9router_combos.py` |
| Cài đặt provider `9router` + routing trong agy-byom, sync sang Antigravity | `setup_byom_and_opencode.py` |
| Ghi/cập nhật `~/.config/opencode/opencode.jsonc` | `setup_byom_and_opencode.py` |
| Cài agy-byom nếu thiếu | `get.sh` / `get.ps1` (agent chạy) |
| Test 3 combo qua gateway | `setup_byom_and_opencode.py` |

## Phải làm tay

1. **Cài 9Router** và mở `http://localhost:20128/` (agent chỉ dẫn, không tự cài).
2. **Tự lấy API key free** cho 4 provider và kết nối trong tab Providers:
   - OpenCode Free (không cần key)
   - NVIDIA NIM: https://build.nvidia.com
   - OpenRouter: https://openrouter.ai/keys
   - Cloudflare Workers AI: https://dash.cloudflare.com (cần API token + Account ID)
3. **Restart Antigravity** một lần sau khi sync.
4. **Settings → Orchestrator Settings → Executor Model → `[9Router] Vibe Coder`**.

Bước 3 và 4 không script được: Executor Model là UI state, không nằm trong file settings nào.

## 3 combo

| Combo | Dùng cho |
|---|---|
| `vibe-architect` | Suy luận sâu, lên plan, debug khó |
| `vibe-coder` | Viết code chính, gọi tool (mặc định) |
| `vibe-fast` | Đọc lướt, tóm tắt, commit, sub-agent |

Mỗi combo là một fallback chain 7 model, tự nhảy sang model kế khi model trước chết.

## Chuyển sang máy khác

Copy nguyên thư mục này vào `~/.gemini/config/plugins/` trên máy đích, rồi restart Antigravity:

```bash
scp -r ~/.gemini/config/plugins/tuanlee-9router-byom may-moi:~/.gemini/config/plugins/
```

Không cần cài gì thêm. Script chỉ dùng Python stdlib.

## An toàn

- Không script nào in ra API key.
- Mọi thao tác ghi SQLite đều backup trước vào `~/.9router/db/backups/`.
- Không sửa file nội bộ của Antigravity.
