---
name: setup-9router-byom
description: Set up a local 9Router proxy (4 free-tier providers) as Antigravity's model backend through agy-byom, creating the 3 Vibe combos (vibe-architect / vibe-coder / vibe-fast) plus the matching OpenCode config. Use when the user says "setup 9Router", "cài 9router + agy-byom", "kết nối 9router với antigravity", "tạo combo vibe", or asks to move this whole setup to a new machine.
---

# Setup 9Router + agy-byom

Automates everything scriptable. Stops and asks the user for the two steps that cannot be scripted.

Scripts live next to this file in `scripts/`. All are Python 3 stdlib only. None of them ever prints an API key.

## Runbook

Work through the steps in order. Tell the user what you are doing in their language.

### Step 1 - Preflight (auto)

```bash
python3 scripts/preflight.py
```

Read the JSON. Note `nineRouter.reachable`, `nineRouter.activeProviders`, `nineRouter.hasActiveApiKey`, `agyByom.binaryPath`, `agyByom.gatewayRunning`.

### Step 2 - 9Router providers (manual, only if needed)

Skip entirely when `nineRouter.reachable` is true AND `hasActiveApiKey` is true AND `activeProviders` already covers the four expected providers (`nvidia`, `openrouter`, `cloudflare-ai`, plus the built-in OpenCode Free).

Otherwise **stop and guide the user**. Give them this checklist in their own language:

1. Install and start 9Router, then open `http://localhost:20128/`:
   - `npm install -g 9router && 9router`
   - or Docker per the project README
2. In **Providers**, connect these four free-tier providers with their own free keys. Do not ask the user to share keys with you.
   - **OpenCode Free** - no key needed
   - **NVIDIA NIM** - free key at `https://build.nvidia.com`
   - **OpenRouter** - free key at `https://openrouter.ai/keys`
   - **Cloudflare Workers AI** - free token plus Account ID at `https://dash.cloudflare.com`
3. Enable the models each provider offers (the "Active All" button per provider is fine).
4. Confirm **Endpoint & Key** shows an active Default Key.

Then ask the user to reply when done, and re-run `preflight.py` before continuing.

### Step 3 - Combos (auto)

Dry run first, show the user which models are included and which were skipped because the upstream is not live:

```bash
python3 scripts/setup_9router_combos.py --dry-run
```

If the plan looks right, apply it. Add `--prune-fake-claude` only when the user confirms they no longer need the old duplicate Claude-named combos (they existed to spoof model IDs for Claude Desktop):

```bash
python3 scripts/setup_9router_combos.py
```

The script backs up the DB to `~/.9router/db/backups/` before writing, then upserts the three combos by name.

### Step 4 - agy-byom (auto)

If `agyByom.binaryPath` is null, install it:

```bash
# Linux / macOS
curl -fsSL https://raw.githubusercontent.com/minhdevtry/agy-byom/main/get.sh | bash
```

```powershell
# Windows
irm https://raw.githubusercontent.com/minhdevtry/agy-byom/main/get.ps1 | iex
```

Confirm the gateway answers on `http://127.0.0.1:24180/healthz` before continuing.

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

1. Restart Antigravity once so the synced models load.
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
