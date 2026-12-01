#!/usr/bin/env python3
"""Apply a combo plan to 9Router SQLite DB and optionally sync to agy-byom.

Never prints API keys. Supports --dry-run for validation without side effects.
"""
import argparse
import json
import os
import sqlite3
import subprocess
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
ROUTER = os.environ.get("NINE_ROUTER_URL", "http://127.0.0.1:20128").rstrip("/")
GATEWAY = os.environ.get("BYOM_URL", "http://127.0.0.1:24180").rstrip("/")

FAKE_CLAUDE = ["claude-opus-5-5", "claude-sonnet-4-6", "claude-sonnet-4-5", "claude-4-5-haiku"]
REQUIRED_COMBOS = ["vibe-architect", "vibe-coder", "vibe-fast"]


def to_live_id(combo_id):
    """Convert combo ID back to live ID for /v1/models lookup."""
    if combo_id.startswith("nvidia/nvidia/"):
        return combo_id[len("nvidia/"):]
    return combo_id


def live_ids_from_router(router_url):
    """Fetch live model IDs from 9Router /v1/models."""
    req = urllib.request.Request(
        f"{router_url.rstrip('/')}/v1/models",
        headers={"Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return {m["id"] for m in json.load(r).get("data", []) if m.get("id")}


def is_live(combo_id, live_set):
    """Check if a combo ID is live (handles nvidia/nvidia/<id> -> nvidia/<id>)."""
    return combo_id in live_set or to_live_id(combo_id) in live_set


def load_plan(a):
    """Load combo plan from inline JSON, file path, or stdin."""
    if a.plan_json:
        return json.loads(a.plan_json)
    if a.plan_file in ("-", None):
        return json.load(sys.stdin)
    if not os.path.exists(a.plan_file):
        sys.exit(f"Plan file not found: {a.plan_file}")
    with open(a.plan_file, "r", encoding="utf-8") as f:
        return json.load(f)


def backup():
    """Backup SQLite DB using sqlite3 online backup API before writing."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    dst = os.path.join(BACKUP_DIR, f"data.sqlite.pre-vibe-rebuild-{time.strftime('%Y%m%d-%H%M%S')}.bak")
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


def get_db_combos():
    """Read current combos from SQLite in read-only URI mode."""
    if not os.path.exists(DB):
        return {}
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    try:
        return {
            row[0]: json.loads(row[1]) if row[1] else []
            for row in con.execute("SELECT name, models FROM combos")
        }
    finally:
        con.close()


def dedupe_preserve_order(items):
    """Deduplicate a list of strings while preserving order."""
    seen = set()
    out = []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan-file", default="-", help="Path to JSON plan file or '-' for stdin")
    ap.add_argument("--plan-json", help="Inline JSON plan")
    ap.add_argument("--dry-run", action="store_true", help="Validate and show diff without writing to DB")
    ap.add_argument("--prune-fake-claude", action="store_true", help="Delete legacy fake Claude combos")
    ap.add_argument("--router-url", default=ROUTER)
    ap.add_argument("--gateway-url", default=GATEWAY)
    ap.add_argument("--sync-byom", action="store_true", help="Re-sync agy-byom and OpenCode via setup_byom_and_opencode.py")
    a = ap.parse_args()

    try:
        plan = load_plan(a)
    except json.JSONDecodeError as e:
        sys.exit(f"Invalid plan JSON: {e}")

    if not isinstance(plan, dict):
        sys.exit("Plan must be a JSON object with combo names as keys")

    missing = [c for c in REQUIRED_COMBOS if c not in plan or not plan[c]]
    if missing:
        sys.exit(f"Missing or empty required combo(s): {', '.join(missing)}")

    cleaned_plan = {}
    for name, chain in plan.items():
        if not isinstance(chain, list) or not chain or not all(isinstance(m, str) and m.strip() for m in chain):
            sys.exit(f"Combo '{name}' must be a non-empty list of non-empty strings")
        cleaned_plan[name] = dedupe_preserve_order([m.strip() for m in chain])

    try:
        live = live_ids_from_router(a.router_url)
    except Exception as e:  # noqa: BLE001
        sys.exit(f"Cannot reach 9Router at {a.router_url}: {type(e).__name__}: {e}")

    current = get_db_combos()
    filtered_plan = {}
    results = {"dryRun": a.dry_run, "routerUrl": a.router_url.rstrip("/"), "combos": {}}

    for name, chain in cleaned_plan.items():
        included = [m for m in chain if is_live(m, live)]
        skipped = [m for m in chain if not is_live(m, live)]
        if not included:
            sys.exit(f"Abort: combo '{name}' has no live models. Enable providers in 9Router first.")
        filtered_plan[name] = included
        before = current.get(name, [])
        results["combos"][name] = {
            "before": before,
            "included": included,
            "skipped": skipped,
            "changed": before != included,
        }

    if a.dry_run:
        json.dump(results, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return

    if not os.path.exists(DB):
        sys.exit(f"9Router DB not found: {DB}")

    results["backup"] = backup()
    results["updated"] = []
    results["created"] = []

    con = sqlite3.connect(DB)
    try:
        cur = con.cursor()
        if a.prune_fake_claude:
            q = ",".join("?" * len(FAKE_CLAUDE))
            cur.execute(f"DELETE FROM combos WHERE name IN ({q})", FAKE_CLAUDE)
            results["pruned"] = cur.rowcount

        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        for name, included in filtered_plan.items():
            payload = json.dumps(included)
            cur.execute("SELECT id, models FROM combos WHERE name = ?", (name,))
            row = cur.fetchone()
            if row:
                existing = json.loads(row[1]) if row[1] else []
                if existing == included:
                    continue
                cur.execute("UPDATE combos SET models = ?, updatedAt = ? WHERE name = ?", (payload, now, name))
                results["updated"].append(name)
            else:
                cur.execute(
                    "INSERT INTO combos (id, name, kind, models, createdAt, updatedAt) VALUES (?,?,?,?,?,?)",
                    (str(uuid.uuid4()), name, None, payload, now, now),
                )
                results["created"].append(name)
        con.commit()
        results["liveCombos"] = [r[0] for r in cur.execute("SELECT name FROM combos ORDER BY name")]
    finally:
        con.close()

    if a.sync_byom:
        sync_script = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "9r-setup", "scripts", "setup_byom_and_opencode.py")
        )
        if not os.path.exists(sync_script):
            results["byomSyncError"] = f"Sync script not found: {sync_script}"
        else:
            proc = subprocess.run(
                [
                    sys.executable,
                    sync_script,
                    "--gateway-url",
                    a.gateway_url,
                    "--router-url",
                    a.router_url,
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                try:
                    results["byomSync"] = json.loads(proc.stdout)
                except json.JSONDecodeError:
                    results["byomSync"] = {"rawOutput": proc.stdout.strip()}
            else:
                results["byomSyncError"] = (proc.stderr or proc.stdout).strip()

    json.dump(results, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
