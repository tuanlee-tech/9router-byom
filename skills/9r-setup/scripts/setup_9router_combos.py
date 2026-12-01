#!/usr/bin/env python3
"""Create/update the 3 Vibe combos in the 9Router SQLite DB.

Backs up the DB before writing. Filters each fallback chain against the models
that 9Router actually exposes on /v1/models, so dead upstreams never enter a combo.
Never prints secrets.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.request
import uuid

def _resolve_9router_paths():
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            db = os.path.join(appdata, "9router", "db", "data.sqlite")
            if os.path.exists(db):
                return db, os.path.join(appdata, "9router", "db", "backups")
    return os.path.expanduser("~/.9router/db/data.sqlite"), os.path.expanduser("~/.9router/db/backups")


DB, BACKUP_DIR = _resolve_9router_paths()

DEFAULT_OC_SUGGESTED_MODELS = [
    "big-pickle",
    "mimo-v2.6-flash-free",
    "deepseek-v4.1-flash-free",
    "iceman-free",
    "beam-free",
    "flint-40b-free",
    "nemotron-3.5-super-vl-free",
    "nemotron-3.5-lightning-free",
    "hy4-flash-free",
    "seaglass-alpha-free",
]

# 9Router model ID formats: combo rows use provider/model, /v1/models exposes same
# For nvidia: combo uses "nvidia/nvidia/<id>", /v1/models shows "nvidia/<id>"
def parse_combo_id(live_id, owned_by):
    """Convert live ID to combo ID format for sqlite storage."""
    if owned_by == "nvidia" and live_id.startswith("nvidia/") and live_id.count("/") == 1:
        return "nvidia/" + live_id  # e.g., nvidia/nemotron-3-ultra-550b-a55b -> nvidia/nvidia/nemotron-3-ultra-550b-a55b
    return live_id

def to_live_id(combo_id):
    """Convert combo ID back to live ID for /v1/models lookup."""
    if combo_id.startswith("nvidia/nvidia/"):
        return combo_id[len("nvidia/"):]  # reverse of parse_combo_id
    return combo_id

FAKE_CLAUDE = ["claude-opus-5-5", "claude-sonnet-4-6", "claude-sonnet-4-5", "claude-4-5-haiku"]

# Default OpenCode-Free-only combo chains for zero-API-key-first setup
DEFAULT_OC_COMBOS = {
    "vibe-architect": [
        "oc/nemotron-3.5-super-vl-free",
        "oc/deepseek-v4.1-flash-free",
        "oc/big-pickle",
        "oc/beam-free",
        "oc/iceman-free",
        "oc/seaglass-alpha-free",
    ],
    "vibe-coder": [
        "oc/deepseek-v4.1-flash-free",
        "oc/big-pickle",
        "oc/mimo-v2.6-flash-free",
        "oc/nemotron-3.5-super-vl-free",
        "oc/beam-free",
        "oc/flint-40b-free",
    ],
    "vibe-fast": [
        "oc/nemotron-3.5-lightning-free",
        "oc/mimo-v2.6-flash-free",
        "oc/hy4-flash-free",
        "oc/flint-40b-free",
        "oc/deepseek-v4.1-flash-free",
        "oc/big-pickle",
    ],
}

# Legacy multi-provider combo chains (kept for reference / advanced users with extra keys)
COMBOS = {
    "vibe-architect": [
        "nvidia/nvidia/nemotron-3-ultra-550b-a55b",
        "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        "oc/deepseek-v4.1-flash-free",
        "oc/nemotron-3.5-super-vl-free",
        "cf/@cf/openai/gpt-oss-120b",
    ],
    "vibe-coder": [
        "oc/deepseek-v4.1-flash-free",
        "oc/big-pickle",
        "oc/mimo-v2.6-flash-free",
        "nvidia/poolside/laguna-xs-2.1",
        "openrouter/nvidia/nemotron-3.5-super-vl:free",
        "cf/@cf/qwen/qwen3.8-27b",
        "cf/@cf/qwen/qwen2.5-coder-32b-instruct",
    ],
    "vibe-fast": [
        "nvidia/nvidia/nemotron-3.5-lightning-30b-a3b",
        "oc/nemotron-3.5-lightning-free",
        "oc/mimo-v2.6-flash-free",
        "openrouter/nvidia/nemotron-3.5-lightning:free",
        "nvidia/nvidia/nemotron-3.5-bolt-e4b",
        "cf/@cf/openai/gpt-oss-20b",
        "cf/@cf/meta/llama-4-scout-17b-16e-instruct",
    ],
}

# Regex patterns for non-chat/utility models to exclude
NON_CHAT_PATTERNS = re.compile(
    r"(nvclip|parakeet|asr|whisper|tts|lyria|translate|embed|rerank|diffusion|flux|dall[-]?e|imagen|moderation|reranker)",
    re.IGNORECASE
)


def live_models(router):
    req = urllib.request.Request(f"{router.rstrip('/')}/v1/models", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r).get("data", [])  # Return full model objects

def is_live(candidate, live_set):
    """Check if a candidate model ID is live. Handles nvidia/nvidia/<id> -> nvidia/<id>."""
    if candidate in live_set:
        return True
    if candidate.startswith("nvidia/nvidia/"):
        return candidate[len("nvidia/"):] in live_set
    return False

def get_eligible_models(models_data):
    """Filter and classify models from /v1/models response."""
    eligible = {"oc": [], "nvidia": [], "openrouter": [], "cf": [], "other": []}
    for m in models_data:
        mid = m.get("id", "")
        owned_by = m.get("owned_by", "")
        caps = m.get("capabilities") or {}
        if not mid or owned_by == "combo":
            continue
        # Exclude non-chat/utility models
        if caps.get("imageOutput") or caps.get("audioOutput"):
            continue
        if NON_CHAT_PATTERNS.search(mid):
            continue
        if caps.get("tools") is not True:
            continue
        combo_id = parse_combo_id(mid, owned_by)
        item = {
            "comboId": combo_id,
            "liveId": mid,
            "provider": owned_by,
            "tools": caps.get("tools"),
            "reasoning": caps.get("reasoning"),
            "vision": caps.get("vision"),
            "contextWindow": caps.get("contextWindow") or 0,
            "maxOutput": caps.get("maxOutput") or 0,
            "thinkingFormat": caps.get("thinkingFormat"),
        }
        key = owned_by if owned_by in eligible else "other"
        eligible[key].append(item)
    return eligible


def ensure_oc_suggested_models(cur):
    """Ensure the 10 OpenCode Free suggested models are registered in 9Router's kv customModels."""
    added = []
    for mid in DEFAULT_OC_SUGGESTED_MODELS:
        key = f"oc|{mid}|llm"
        exists = cur.execute("SELECT 1 FROM kv WHERE scope = 'customModels' AND key = ?", (key,)).fetchone()
        if exists:
            continue
        val = json.dumps({"providerAlias": "oc", "id": mid, "name": mid, "type": "llm"})
        cur.execute(
            "INSERT OR IGNORE INTO kv(scope, key, value) VALUES('customModels', ?, ?)",
            (key, val),
        )
        added.append(f"oc/{mid}")
    return added


def backup():
    os.makedirs(BACKUP_DIR, exist_ok=True)
    dst = os.path.join(BACKUP_DIR, f"data.sqlite.pre-vibe-setup-{time.strftime('%Y%m%d-%H%M%S')}.bak")
    src = sqlite3.connect(DB)
    try:
        out = sqlite3.connect(dst)
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--prune-fake-claude", action="store_true")
    ap.add_argument("--no-filter", action="store_true", help="Use default combo chains without checking /v1/models live status")
    ap.add_argument("--router-url", default="http://127.0.0.1:20128")
    a = ap.parse_args()

    if not os.path.exists(DB):
        sys.exit(f"9Router DB not found: {DB}")

    try:
        models_data = live_models(a.router_url)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Cannot reach 9Router at {a.router_url}: {type(e).__name__}: {e}")

    live_set = {m["id"] for m in models_data} | {f"oc/{m}" for m in DEFAULT_OC_SUGGESTED_MODELS}
    eligible = get_eligible_models(models_data) if not a.no_filter else {"oc": [], "nvidia": [], "openrouter": [], "cf": [], "other": []}

    auto_supplemented = {}
    plan = {}
    combo_details = {}
    for name, default_chain in DEFAULT_OC_COMBOS.items():
        skipped = []
        supplemented = []
        if a.no_filter:
            chain = list(default_chain)  # copy
        else:
            # Filter default chain against live models
            chain = [c for c in default_chain if is_live(c, live_set)]
            skipped = [c for c in default_chain if not is_live(c, live_set)]
            # Check for auto-supplementation needed
            if len(chain) < 2:
                # Need to supplement from eligible OC models
                all_oc = [m for m in eligible.get("oc", []) if m["comboId"] not in chain]
                # Sort by relevance for this combo role
                if name == "vibe-architect":
                    all_oc = sorted(all_oc, key=lambda x: (-int(bool(x["reasoning"])), -x["contextWindow"], -x["maxOutput"]))
                elif name == "vibe-coder":
                    all_oc = sorted(all_oc, key=lambda x: (-int(bool(x["reasoning"])), -int(x["contextWindow"] >= 128000), -x["maxOutput"]))
                else:  # vibe-fast
                    fast_kw = ["lightning", "flash", "bolt", "mini", "nano", "fast", "40b", "20b"]
                    all_oc = sorted(all_oc, key=lambda x: (not any(k in x["comboId"].lower() for k in fast_kw), -x["maxOutput"]))
                for item in all_oc:
                    if len(chain) >= 5:
                        break
                    if item["comboId"] not in chain:
                        chain.append(item["comboId"])
                        supplemented.append(item["comboId"])
        auto_supplemented[name] = bool(supplemented)
        plan[name] = chain
        combo_details[name] = {"included": chain, "skipped": skipped, "supplemented": supplemented}

    # Check for combos that would have zero models even after supplement
    empty = [n for n, chain in plan.items() if not chain]
    if empty:
        sys.exit(f"Aborting: no live models for {', '.join(empty)}. Enable providers in 9Router first.")

    # Build report
    report = {
        "dryRun": a.dry_run,
        "liveModelCount": len(live_set),
        "autoSupplemented": {k: v for k, v in auto_supplemented.items() if v},
        "note": "Auto-supplement triggered for combos with insufficient live OC models. Use /9r-rebuild for refined multi-provider ordering." if any(auto_supplemented.values()) else None,
        "combos": combo_details,
    }

    if a.dry_run:
        json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return

    report["backup"] = backup()
    con = sqlite3.connect(DB)
    try:
        cur = con.cursor()
        added_oc = ensure_oc_suggested_models(cur)
        if added_oc:
            report["addedOcModels"] = added_oc
        if a.prune_fake_claude:
            q = ",".join("?" * len(FAKE_CLAUDE))
            cur.execute(f"DELETE FROM combos WHERE name IN ({q})", FAKE_CLAUDE)
            report["pruned"] = cur.rowcount
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for name, chain in plan.items():
            payload = json.dumps(chain)
            cur.execute("SELECT id, models FROM combos WHERE name = ?", (name,))
            row = cur.fetchone()
            if row:
                if json.loads(row[1]) == chain:
                    continue  # No change needed
                cur.execute("UPDATE combos SET models = ?, updatedAt = ? WHERE name = ?", (payload, now, name))
                report.setdefault("updated", []).append(name)
            else:
                cur.execute(
                    "INSERT INTO combos (id, name, kind, models, createdAt, updatedAt) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), name, None, payload, now, now),
                )
                report.setdefault("created", []).append(name)
        con.commit()
        report["liveCombos"] = [r[0] for r in cur.execute("SELECT name FROM combos ORDER BY name")]
    finally:
        con.close()

    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
