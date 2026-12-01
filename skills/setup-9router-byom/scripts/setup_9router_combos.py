#!/usr/bin/env python3
"""Create/update the 3 Vibe combos in the 9Router SQLite DB.

Backs up the DB before writing. Filters each fallback chain against the models
that 9Router actually exposes on /v1/models, so dead upstreams never enter a combo.
Never prints secrets.
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.request
import uuid

DB = os.path.expanduser("~/.9router/db/data.sqlite")
BACKUP_DIR = os.path.expanduser("~/.9router/db/backups")

FAKE_CLAUDE = ["claude-opus-5-5", "claude-sonnet-4-6", "claude-sonnet-4-5", "claude-4-5-haiku"]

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


def live_models(router):
    req = urllib.request.Request(f"{router.rstrip('/')}/v1/models", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return {m["id"] for m in json.load(r).get("data", [])}


def is_live(candidate, live):
    # combo rows use nvidia/nvidia/<id>; /v1/models exposes nvidia/<id>
    if candidate in live:
        return True
    if candidate.startswith("nvidia/nvidia/"):
        return candidate[len("nvidia/"):] in live
    return False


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
    ap.add_argument("--no-filter", action="store_true")
    ap.add_argument("--router-url", default="http://127.0.0.1:20128")
    a = ap.parse_args()

    if not os.path.exists(DB):
        sys.exit(f"9Router DB not found: {DB}")

    try:
        live = live_models(a.router_url)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Cannot reach 9Router at {a.router_url}: {type(e).__name__}: {e}")

    plan = {}
    for name, chain in COMBOS.items():
        kept, dropped = [], []
        for c in chain:
            if a.no_filter or is_live(c, live):
                kept.append(c)
            else:
                dropped.append(c)
        plan[name] = (kept, dropped)

    empty = [n for n, (k, _) in plan.items() if not k]
    if empty:
        sys.exit(f"Aborting: no live models for {', '.join(empty)}. Enable providers in 9Router first.")

    report = {
        "dryRun": a.dry_run,
        "liveModelCount": len(live),
        "combos": {
            n: {"included": k, "skipped": d} for n, (k, d) in plan.items()
        },
    }

    if a.dry_run:
        json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return

    report["backup"] = backup()
    con = sqlite3.connect(DB)
    try:
        cur = con.cursor()
        if a.prune_fake_claude:
            q = ",".join("?" * len(FAKE_CLAUDE))
            cur.execute(f"DELETE FROM combos WHERE name IN ({q})", FAKE_CLAUDE)
            report["pruned"] = cur.rowcount
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for name, (kept, _) in plan.items():
            payload = json.dumps(kept)
            cur.execute("SELECT id FROM combos WHERE name = ?", (name,))
            row = cur.fetchone()
            if row:
                cur.execute(
                    "UPDATE combos SET models = ?, updatedAt = ? WHERE name = ?", (payload, now, name)
                )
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
