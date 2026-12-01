---
name: 9r-setup
description: Trigger on /9r-setup or when the user says "setup 9Router", "cài 9router + agy-byom", "kết nối 9router với antigravity", "tạo combo vibe", or asks to move this setup to a new machine. Sets up a local 9Router proxy with OpenCode Free (zero API keys needed) as Antigravity's model backend through agy-byom, creating the 3 Vibe combos (vibe-architect / vibe-coder / vibe-fast) plus the matching OpenCode config, with optional expansion later via /9r-rebuild.
---

# Setup 9Router + agy-byom (`/9r-setup`)

Automates everything scriptable — including **installing and starting 9Router** (`npm install -g 9router` + background launch). By default it uses **OpenCode Free only (zero API keys required)** so new machines are ready in ~2 minutes, and you can optionally expand to extra providers anytime later with `/9r-rebuild`. Only pauses for UI steps that cannot be scripted.

Scripts live next to this file in `scripts/`. All are Python 3 stdlib only. None of them ever prints an API key.

## Runbook

Work through the steps in order. Tell the user what you are doing in their language.

### Step 1 - Preflight (auto)

```bash
python3 scripts/preflight.py
```

Read the JSON. Note `node.nodePath`, `node.npmPath`, `nineRouter.binaryPath`, `nineRouter.reachable`, `nineRouter.hasOpencodeFree`, `nineRouter.opencodeModelCount`, `nineRouter.activeProviders`, `nineRouter.hasActiveApiKey`, `agyByom.binaryPath`, `agyByom.gatewayRunning`.

### Step 2 - Install & Start 9Router (auto)

Skip if `nineRouter.reachable` is already `true`.

Otherwise, install (if `nineRouter.binaryPath` is `null`) and launch 9Router in the background automatically:

```bash
python3 scripts/ensure_9router.py
```

`ensure_9router.py`:
- Verifies Node.js 18+ and `npm` (if missing or too old, stop and guide the user to install Node.js 18+ first).
- Runs `npm install -g 9router` if the `9router` binary is not installed yet.
- Starts `9router --no-browser` fully detached in the background (logs in `~/.9router/9router.log`, cross-platform on Linux / macOS / Windows), falling back to plain `9router` if `--no-browser` is rejected.
- Waits until `http://127.0.0.1:20128/v1/models` responds and returns JSON with `reachable`, `hasOpencodeFree`, `opencodeModelCount`, and `hasActiveApiKey`.

If `ensure_9router.py` fails to install or start (for example, npm permission issue or port conflict), inspect the returned `error` / `logTail`, help resolve it, and retry before continuing.

### Step 2b - Verify OpenCode Free & Default Key (only if still inactive)

Check `hasOpencodeFree` and `hasActiveApiKey` from `ensure_9router.py` (or re-run `python3 scripts/preflight.py`).

- If **both** `hasOpencodeFree` is `true` AND `hasActiveApiKey` is `true`, **skip this step and continue directly to Step 3** (zero manual 9Router setup needed!).
- Otherwise, **9Router is already running** — stop and give the user a short checklist in their own language:
  1. Open `http://localhost:20128/` (9Router is already running in the background).
  2. *(If `hasOpencodeFree` is `false`)* Go to **Providers → OpenCode Free** and click **Active All** (zero API keys needed).
  3. *(If `hasActiveApiKey` is `false`)* Go to **Endpoint & Key** and ensure **Default Key** is enabled (or create one).
  4. *(Optional)* Extra free-tier providers (NVIDIA NIM, OpenRouter, Cloudflare Workers AI, etc.) are **not required** right now. They can add extra keys anytime later and run `/9r-rebuild`.

Then ask the user to reply when done, and re-run `python3 scripts/preflight.py` before continuing.

### Step 3 - Combos (auto)

Dry run first, show the user which models are `included`, which were `skipped`, and any auto-`supplemented` models:

```bash
python3 scripts/setup_9router_combos.py --dry-run
```

`setup_9router_combos.py` automatically registers the 10 OpenCode Free suggested models into 9Router (`kv` `customModels`), builds the 3 default OpenCode-Free combos (`DEFAULT_OC_COMBOS`), filters out dead/rotated models against live `/v1/models`, and auto-supplements if needed. On Windows, scripts automatically detect `%APPDATA%\9router\db\data.sqlite` and `%APPDATA%\agy-byom\config.json` (and `~/.9router` / `~/.config/agy-byom` on Ubuntu/Linux/macOS).

If the plan looks right, apply it. Add `--prune-fake-claude` only when the user confirms they no longer need the old duplicate Claude-named combos (they existed to spoof model IDs for Claude Desktop):

```bash
python3 scripts/setup_9router_combos.py
```

The script backs up the DB to `~/.9router/db/backups/` before writing, then upserts the three combos by name.

If the user already connected extra providers (e.g. NVIDIA NIM, OpenRouter, Cloudflare) and wants multi-provider fallback ordering across all live providers, suggest running `/9r-rebuild` after setup completes.

### Step 4 - agy-byom (auto)

If `agyByom.binaryPath` is null, install it:

```bash
# Linux / macOS
curl -fsSL https://raw.githubusercontent.com/minhdevtry/agy-byom/main/get.sh | bash
```

```powershell
# Windows (if PowerShell 5.1 treats SHA256SUMS.txt as byte[], decode as text when verifying SHA-256)
irm https://raw.githubusercontent.com/minhdevtry/agy-byom/main/get.ps1 | iex
```

Confirm the gateway answers on `http://127.0.0.1:24180/healthz` before continuing (on Windows, processes spawned from inside Antigravity belong to its Job Object and die on restart — register a user-level Scheduled Task `agy-byom-gateway` running `agy-byom.exe serve` so it survives Antigravity restarts, just like `systemd --user` on Ubuntu).

### Step 5 - Provider, routing, OpenCode (auto)

```bash
python3 scripts/setup_byom_and_opencode.py
```

This reads the 9Router key from SQLite in memory, preserves every other provider and the existing server/guardrails/antigravity blocks, writes the `9router` provider with the three models, applies the routing block, POSTs with `?sync=1` so Antigravity picks the models up, and mirrors the provider into `~/.config/opencode/opencode.jsonc`.

Then confirm health:

```bash
agy-byom doctor
```

### Step 6 - Finish (manual)

Tell the user, in their language:

1. Restart Antigravity once so the synced models load (on Windows, launch Antigravity via `%APPDATA%\agy-byom\launch-antigravity.cmd` generated by `agy-byom` so `CLOUD_CODE_URL=http://127.0.0.1:24180` is passed to `Antigravity.exe` and the `[9Router]` models appear).
2. Go to **Settings → Orchestrator Settings → mục Executor Model** and pick **`[9Router] Vibe Coder`**.

The Executor Model is UI state, not stored in any settings file, so it cannot be scripted. The Orchestrator slot cannot hold BYOM models at all; leave it on a native Gemini model.

## Combo roles

| Combo | Role |
|---|---|
| `vibe-architect` | Deep reasoning, planning, hard debugging |
| `vibe-coder` | Primary coding and tool calling (default) |
| `vibe-fast` | Skimming, summarizing, commits, sub-agents |

Each is a fallback chain. When a model dies, 9Router rolls to the next one.

## Guardrails

- Never print, echo, or log an API key. Read it from SQLite in memory only.
- Always back up the 9Router SQLite DB before writing (`sqlite3.Connection.backup()`); never `cp` a live WAL database.
- Never edit Antigravity internal UI state or its settings files by hand.
- Do not delete a combo unless the user explicitly confirms it.
- If a combo ends up with zero live models, stop and report which provider is down instead of writing a broken chain.
