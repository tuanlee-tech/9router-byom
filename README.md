# TuanLee 9Router + BYOM (v2.0.0)

Cài plugin này trên máy mới, chỉ cần **OpenCode Free (0 API key)** là chạy được ngay trong ~2 phút, rồi bảo Antigravity: **"Setup toàn bộ 9Router + agy-byom cho máy này giúp tôi"**.

Về sau nếu OpenCode Free xoay vòng model hoặc bạn muốn thêm API key của NVIDIA NIM, OpenRouter, Cloudflare Workers AI..., chỉ cần gọi skill **`rebuild-9router-combos`** để agent quét lại model sống và sắp xếp lại 3 combo tối ưu hơn.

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

Sau khi clone, restart Antigravity một lần rồi mở `guide.html` bằng trình duyệt để làm theo từng bước.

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

| Việc | Script / Skill |
|---|---|
| Dò môi trường (9Router, OpenCode Free, agy-byom, OpenCode) | `setup-9router-byom/scripts/preflight.py` |
| Tạo/cập nhật 3 combo mặc định từ OpenCode Free (tự lọc model chết & bổ sung) | `setup-9router-byom/scripts/setup_9router_combos.py` |
| Cài đặt provider `9router` + routing trong agy-byom, sync sang Antigravity | `setup-9router-byom/scripts/setup_byom_and_opencode.py` |
| Ghi/cập nhật `~/.config/opencode/opencode.jsonc` | `setup-9router-byom/scripts/setup_byom_and_opencode.py` |
| Cài agy-byom nếu thiếu | `get.sh` / `get.ps1` (agent chạy) |
| Quét mọi model sống trên các provider đang bật để rebuild 3 combo | `rebuild-9router-combos` (`inspect_models.py` + `apply_combos.py`) |

## Phải làm tay

1. **Cài 9Router** (`npm install -g 9router && 9router`) và mở `http://localhost:20128/`.
2. Trong **Providers → OpenCode Free**, bấm **Active All** (không cần API key), rồi kiểm tra **Endpoint & Key** có Default Key đang bật.
   *(Tuỳ chọn sau này: muốn tăng quota có thể kết nối thêm NVIDIA NIM / OpenRouter / Cloudflare Workers AI bất kỳ lúc nào rồi chạy lại combo).*
3. **Restart Antigravity** một lần sau khi agent sync xong.
4. **Settings → Orchestrator Settings → Executor Model → `[9Router] Vibe Coder`**.

Bước 3 và 4 không script được: Executor Model là UI state, không nằm trong file settings nào.

## 3 combo mặc định (OpenCode Free · 0 API Key)

| Combo | Dùng cho | Chuỗi fallback mặc định |
|---|---|---|
| `vibe-architect` | Suy luận sâu, lên plan, debug khó | `oc/nemotron-3.5-super-vl-free` → `oc/deepseek-v4.1-flash-free` → `oc/big-pickle` → `oc/beam-free` → `oc/iceman-free` → `oc/seaglass-alpha-free` |
| `vibe-coder` | Viết code chính, gọi tool (mặc định) | `oc/deepseek-v4.1-flash-free` → `oc/big-pickle` → `oc/mimo-v2.6-flash-free` → `oc/nemotron-3.5-super-vl-free` → `oc/beam-free` → `oc/flint-40b-free` |
| `vibe-fast` | Đọc lướt, tóm tắt, commit, sub-agent | `oc/nemotron-3.5-lightning-free` → `oc/mimo-v2.6-flash-free` → `oc/hy4-flash-free` → `oc/flint-40b-free` → `oc/deepseek-v4.1-flash-free` → `oc/big-pickle` |

Mỗi combo là một fallback chain tự nhảy sang model kế tiếp khi model trước chết hoặc nghẽn. Nếu OpenCode xoay vòng model khiến combo mặc định còn dưới 2 model sống, script tự chọn model OpenCode Free phù hợp nhất để bổ sung.

## Tái tạo / Cập nhật combo về sau (`rebuild-9router-combos`)

Khi bạn thêm API key / provider mới hoặc khi OpenCode đổi danh sách model free, chỉ cần chat với Antigravity một trong các câu sau (không cần restart Antigravity):

- **Thêm provider/API key mới:** `"Tôi vừa thêm provider/API key mới vào 9Router, tạo lại 3 combo giúp tôi"`
- **OpenCode đổi list model:** `"OpenCode vừa đổi list model free, cập nhật lại 3 combo giúp tôi"`
- **Kiểm tra & đồng bộ:** `"Kiểm tra trạng thái 9Router và đồng bộ lại 3 combo sang agy-byom"`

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
