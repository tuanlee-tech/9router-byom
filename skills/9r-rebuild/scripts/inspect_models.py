#!/usr/bin/env python3
"""Inspect live models across all 9Router providers for combo rebuild.

Read-only: never prints API keys, reads SQLite in read-only URI mode.
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import urllib.request

def _resolve_9router_db():
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            cand = os.path.join(appdata, "9router", "db", "data.sqlite")
            if os.path.exists(cand):
                return cand
    return os.path.expanduser("~/.9router/db/data.sqlite")


DB = _resolve_9router_db()
ROUTER = os.environ.get("NINE_ROUTER_URL", "http://127.0.0.1:20128").rstrip("/")

# Patterns for non-chat/utility models
NON_CHAT_PATTERNS = re.compile(
    r"(nvclip|parakeet|asr|whisper|tts|lyria|translate|embed|rerank|diffusion|flux|dall[-]?e|imagen|moderation|reranker)",
    re.IGNORECASE
)


def fetch_models(router_url):
    """Fetch all models from 9Router /v1/models endpoint."""
    req = urllib.request.Request(f"{router_url}/v1/models", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r).get("data", [])


def db_readonly():
    """Read provider connections and combos from 9Router SQLite in read-only mode."""
    if not os.path.exists(DB):
        return [], []
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    try:
        provs = con.execute(
            "SELECT provider, name, isActive FROM providerConnections ORDER BY provider"
        ).fetchall()
        combos = con.execute(
            "SELECT name, models, updatedAt FROM combos"
        ).fetchall()
        return provs, combos
    finally:
        con.close()


def parse_combo_id(live_id, owned_by):
    """Convert live ID to combo ID format for sqlite storage."""
    if owned_by == "nvidia" and live_id.startswith("nvidia/") and live_id.count("/") == 1:
        return "nvidia/" + live_id
    return live_id


def is_live(combo_id, live_ids):
    """Check if a combo ID is live (handles nvidia/nvidia/<id> -> nvidia/<id>)."""
    if combo_id in live_ids:
        return True
    if combo_id.startswith("nvidia/nvidia/"):
        return combo_id[len("nvidia/"):] in live_ids
    return False


def classify_models(models_data):
    """Classify models into eligible and excluded with reasons."""
    eligible = {"oc": [], "nvidia": [], "openrouter": [], "cf": [], "other": [], "gemini": [], "ollama": []}
    excluded = []

    for m in models_data:
        mid = m.get("id", "")
        owned_by = m.get("owned_by", "")
        caps = m.get("capabilities") or {}
        if not mid or owned_by == "combo":
            continue

        # Build item
        item = {
            "comboId": parse_combo_id(mid, owned_by),
            "liveId": mid,
            "provider": owned_by,
            "tools": caps.get("tools"),
            "reasoning": caps.get("reasoning"),
            "vision": caps.get("vision"),
            "contextWindow": caps.get("contextWindow") or 0,
            "maxOutput": caps.get("maxOutput") or 0,
            "thinkingFormat": caps.get("thinkingFormat"),
        }

        # Classify
        if caps.get("imageOutput") or caps.get("audioOutput"):
            item["excludeReason"] = "non-chat/media model (imageOutput/audioOutput)"
            excluded.append(item)
        elif NON_CHAT_PATTERNS.search(mid):
            item["excludeReason"] = "non-chat/utility model"
            excluded.append(item)
        elif caps.get("tools") is not True:
            item["excludeReason"] = "tools not supported"
            excluded.append(item)
        else:
            key = owned_by if owned_by in eligible else "other"
            eligible[key].append(item)

    return eligible, excluded


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--router-url", default=ROUTER)
    ap.add_argument("--provider", action="append", help="Filter to specific provider(s): oc, nvidia, openrouter, cf, gemini, ollama")
    a = ap.parse_args()

    providers, db_combos = db_readonly()

    try:
        live_models = fetch_models(a.router_url)
    except Exception as e:
        sys.exit(f"Cannot reach 9Router at {a.router_url}: {type(e).__name__}: {e}")

    live_ids = {m["id"] for m in live_models}
    eligible, excluded = classify_models(live_models)

    # Filter providers if requested
    if a.provider:
        allowed = set(a.provider)
        for key in list(eligible.keys()):
            if key not in allowed:
                del eligible[key]
        excluded = [e for e in excluded if e["provider"] in allowed]

    # Current combo analysis
    combo_analysis = []
    for name, models_json, _ in db_combos:
        try:
            chain = json.loads(models_json) if models_json else []
        except json.JSONDecodeError:
            chain = []
        alive = [c for c in chain if is_live(c, live_ids)]
        dead = [c for c in chain if not is_live(c, live_ids)]
        combo_analysis.append({
            "name": name,
            "models": chain,
            "alive": alive,
            "dead": dead,
        })

    # Active connection count
    active_conns = sorted({p for p, _, act in providers if act})

    out = {
        "routerUrl": a.router_url,
        "liveModelCount": len(live_ids),
        "activeProviderConnections": [{"provider": p, "name": n, "active": a} for p, n, a in providers],
        "providerSummary": {
            "active": active_conns,
            "hasOpencodeFree": len(eligible.get("oc", [])) > 0,
            "opencodeModelCount": len(eligible.get("oc", [])),
        },
        "currentCombos": combo_analysis,
        "eligibleModels": eligible,
        "excludedModels": excluded,
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()