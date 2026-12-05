---
name: 9r-rebuild
description: Trigger on /9r-rebuild or when the user adds a new provider/API key to 9Router, when OpenCode Free rotates its free-tier models, when combos have dead models, or when the user asks to rebuild/update/refresh 9Router combos ("tạo lại combo", "cập nhật combo 9router", "rebuild combo", "thêm provider mới vào combo", "opencode đổi model"). Inspects live models across all active 9Router providers and rebuilds the 3 Vibe combos (vibe-architect / vibe-coder / vibe-fast) with an optimal fallback order.
---

# Tái tạo / Cập nhật Combo 9Router (`/9r-rebuild`)

Skill này giúp **kiểm tra toàn bộ model đang sống** trên tất cả provider đã kết nối trong 9Router và **tái cấu trúc lại 3 combo** (`vibe-architect`, `vibe-coder`, `vibe-fast`) với thứ tự fallback tối ưu nhất.

Scripts nằm trong `scripts/` cạnh file này (Python 3 stdlib only, không bao giờ in API key).

## Khi nào dùng skill này

- Vừa thêm **provider hoặc API key mới** (NVIDIA NIM, OpenRouter, Cloudflare Workers AI, Gemini CLI, Ollama...) vào 9Router
- **OpenCode Free** đổi danh sách model free (model cũ chết/rời khỏi danh sách, model mới xuất hiện)
- Phát hiện model trong combo bị lỗi hoặc chết khi chạy thực tế
- Muốn **sắp xếp lại thứ tự fallback** tối ưu theo khả năng reasoning, context window, tốc độ và đa dạng provider

> **Lưu ý:** Tên 3 combo (`vibe-architect`, `vibe-coder`, `vibe-fast`) luôn giữ nguyên. Khi chỉ cập nhật chuỗi model trong 9Router, **không cần restart Antigravity** — 9Router đọc combo mới ngay lập tức. Chỉ dùng `--sync-byom` khi bạn thực sự muốn đồng bộ/test lại qua `agy-byom`.

## Quy trình thực hiện

### Bước 1: Quét model đang sống và phân tích combo hiện tại

```bash
python3 scripts/inspect_models.py
```

Hoặc lọc theo provider cụ thể (tùy chọn):

```bash
python3 scripts/inspect_models.py --provider oc
python3 scripts/inspect_models.py --provider oc --provider nvidia --provider openrouter
```

Script đọc SQLite ở chế độ read-only và gọi `/v1/models`, trả về JSON gồm:
- `providerSummary`: các provider đang bật (`active`), trạng thái OpenCode Free (`hasOpencodeFree`, `opencodeModelCount`)
- `currentCombos`: trạng thái `alive` và `dead` của từng combo hiện tại
- `eligibleModels`: các model đủ điều kiện (`tools: true`, đã loại bỏ model media/utility như translate, embed, tts, asr, diffusion...)
- `excludedModels`: các model bị loại kèm `excludeReason`

### Bước 2: Thiết kế 3 chuỗi fallback mới & trình bày bảng đề xuất

Dựa vào `eligibleModels`, thiết kế 3 chain mới (mỗi chain ~5–7 model):

| Combo | Vai trò | Tiêu chí ưu tiên |
|---|---|---|
| `vibe-architect` | Suy luận sâu, lên plan, debug khó | `reasoning: true`, `contextWindow` lớn (>=128k–1M), `maxOutput` cao |
| `vibe-coder` | Viết code chính & gọi tool (mặc định) | Cân bằng tốc độ + tool calling chính xác + `reasoning: true` + `contextWindow >= 128k` |
| `vibe-fast` | Đọc lướt, tóm tắt, commit, sub-agent | Model tốc độ cao (`lightning`, `flash`, `bolt`, `20b`–`40b`) đứng đầu |

**Nguyên tắc khi có nhiều provider (NVIDIA NIM, OpenRouter, Cloudflare, OpenCode Free...):**
- **Đa dạng hóa provider (xen kẽ nguồn):** Không xếp toàn bộ model từ 1 provider lên đầu. Xen kẽ các provider trong cùng chain để nếu 1 provider bị rate-limit hay downtime, 9Router nhảy ngay sang provider khác.
- **Loại bỏ model EOL (`410 Gone`) & kiểm tra `reasoning_effort`:** `/v1/models` vẫn có thể liệt kê model đã hết hạn trên upstream (ví dụ `nvidia/deepseek-ai/deepseek-v4-*`, `nvidia/moonshotai/kimi-k2.6` trả về `410 Gone`). Ngoài ra, `vibe-architect` thường nhận `reasoning_effort: high` từ `agy-byom`, trong khi một số model (như `cf/@cf/openai/gpt-oss-120b`, `cf/@cf/qwen/qwen3.8-27b`) chỉ hỗ trợ `xhigh`/`medium`/`low` và sẽ trả về `400`. Luôn test thực tế nếu đổi chuỗi `vibe-architect`.
- Giữ ID đúng chuẩn SQLite của 9Router (trường `comboId` trong output của `inspect_models.py`, ví dụ `nvidia/nvidia/...` đã được chuẩn hóa sẵn).

### Bước 3: Chạy `--dry-run`, cho user xem diff và hỏi xác nhận

Luôn chạy `--dry-run` trước để lọc model chết và tạo diff `before` → `included`:

```bash
python3 scripts/apply_combos.py --dry-run --plan-json '{
  "vibe-architect": ["..."],
  "vibe-coder": ["..."],
  "vibe-fast": ["..."]
}'
```

Trình bày rõ cho user:
1. Bảng 3 combo đề xuất (`before` vs `included`) và lý do chọn thứ tự đầu bảng
2. Các model bị bỏ qua (`skipped`) nếu có
3. Hỏi user xác nhận trước khi ghi vào DB

### Bước 4: Áp dụng kế hoạch sau khi user xác nhận

Mặc định chỉ cập nhật bảng `combos` trong SQLite 9Router (tự động backup vào `~/.9router/db/backups/` trước khi ghi, không cần restart Antigravity):

```bash
python3 scripts/apply_combos.py --plan-json '<plan JSON đã xác nhận>'
```

Nếu user có thêm combo Claude giả cũ muốn xóa gọn, thêm `--prune-fake-claude`.
Nếu user yêu cầu sync/test lại qua gateway `agy-byom` và `opencode.jsonc`, thêm `--sync-byom` (script sẽ tự gọi `../9r-setup/scripts/setup_byom_and_opencode.py` để giữ nguyên API key hợp lệ):

```bash
python3 scripts/apply_combos.py --sync-byom --plan-json '<plan JSON đã xác nhận>'
```

## Bảo mật & An toàn

- Không bao giờ in, echo hay log API key.
- Đọc SQLite ở chế độ `mode=ro`; trước khi ghi luôn backup bằng `sqlite3.Connection.backup()`.
- Không bao giờ ghi combo rỗng: nếu combo không còn model sống nào sau khi lọc `/v1/models`, script sẽ dừng và báo lỗi thay vì ghi đè.
