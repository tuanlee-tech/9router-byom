---
name: setup-9router-byom
description: Set up a local 9Router proxy with OpenCode Free (zero API keys needed) as Antigravity's model backend through agy-byom, creating the 3 Vibe combos (vibe-architect / vibe-coder / vibe-fast) plus the matching OpenCode config, with optional expansion later via rebuild-9router-combos. Use when the user says "setup 9Router", "cài 9router + agy-byom", "kết nối 9router với antigravity", "tạo combo vibe", or asks to move this whole setup to a new machine.
---

# Setup 9Router + agy-byom

Automates everything scriptable. By default it uses **OpenCode Free only (zero API keys required)** so new machines are ready in minutes, and you can optionally expand to extra providers anytime later with `rebuild-9router-combos`. Stops and asks the user for the two steps that cannot be scripted.

Scripts live next to this file in `scripts/`. All are Python 3 stdlib only. None of them ever prints an API key.

## Runbook

Work through the steps in order. Tell the user what you are doing in their language.

### Step 1 - Preflight (auto)

```bash
python3 scripts/preflight.py
```

Read the JSON. Note `nineRouter.reachable`, `nineRouter.hasOpencodeFree`, `nineRouter.opencodeModelCount`, `nineRouter.activeProviders`, `nineRouter.hasActiveApiKey`, `agyByom.binaryPath`, `agyByom.gatewayRunning`.

### Step 2 - 9Router + OpenCode Free (manual, only if needed)

Skip entirely when `nineRouter.reachable` is true AND `nineRouter.hasActiveApiKey` is true AND `nineRouter.hasOpencodeFree` is true.

Otherwise **stop and guide the user**. Give them this checklist in their own language:

1. Install and start 9Router, then open `http://localhost:20128/`:
   - `npm install -g 9router && 9router`
   - or Docker per the project README
2. In **Providers → OpenCode Free**, click **Active All** (zero API keys needed).
3. Confirm **Endpoint & Key** shows an active Default Key.
4. *(Optional)* Extra free-tier providers (NVIDIA NIM, OpenRouter, Cloudflare Workers AI, etc.) are **not required** right now. They can add extra keys anytime later and ask the agent to rebuild the 3 combos with the `rebuild-9router-combos` skill.

Then ask the user to reply when done, and re-run `preflight.py` before continuing.

### Step 3 - Combos (auto)

Dry run first, show the user which models are `included`, which were `skipped`, and any auto-`supplemented` models:

```bash
python3 scripts/setup_9router_combos.py --dry-run
```

`setup_9router_combos.py` builds the 3 default OpenCode-Free combos (`DEFAULT_OC_COMBOS`), automatically filters out dead/rotated models against live `/v1/models`, and auto-supplements from live eligible OpenCode Free models if OpenCode rotated its free list so a combo drops below 2 live models.

If the plan looks right, apply it. Add `--prune-fake-claude` only when the user confirms they no longer need the old duplicate Claude-named combos (they existed to spoof model IDs for Claude Desktop):

```bash
python3 scripts/setup_9router_combos.py
```

The script backs up the DB to `~/.9router/db/backups/` before writing, then upserts the three combos by name.

If the user already connected extra providers (e.g. NVIDIA NIM, OpenRouter, Cloudflare) and wants multi-provider fallback ordering across all live providers, suggest running the `rebuild-9router-combos` skill after setup completes.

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
