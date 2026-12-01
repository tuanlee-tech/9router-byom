#!/usr/bin/env python3
"""Read-only preflight for the 9Router + agy-byom setup. Prints JSON. Never prints secrets."""
import json
import os
import shutil
import sqlite3
import subprocess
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


def _resolve_byom_cfg():
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            cand = os.path.join(appdata, "agy-byom", "config.json")
            if os.path.exists(cand):
                return cand
    return os.path.expanduser("~/.config/agy-byom/config.json")


ROUTER = os.environ.get("NINE_ROUTER_URL", "http://127.0.0.1:20128").rstrip("/")
GATEWAY = os.environ.get("BYOM_URL", "http://127.0.0.1:24180").rstrip("/")
DB = _resolve_9router_db()
BYOM_CFG = _resolve_byom_cfg()
OC_DIR = os.path.expanduser("~/.config/opencode")
OC_CFG = os.path.join(OC_DIR, "opencode.jsonc")


def get_json(url, timeout=5):
    req = urllib.request.Request(url, headers={"Origin": GATEWAY, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def try_json(url, timeout=5):
    try:
        return get_json(url, timeout)
    except Exception as e:  # noqa: BLE001
        return {"_error": f"{type(e).__name__}: {e}"}


def db_query(sql, args=()):
    if not os.path.exists(DB):
        return None
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()
    except Exception:  # noqa: BLE001
        return None


def find_9router_binary(npm_bin=None):
    found = shutil.which("9router")
    if found:
        return found
    candidates = []
    if npm_bin:
        try:
            prefix = subprocess.check_output(
                [npm_bin, "prefix", "-g"], stderr=subprocess.DEVNULL, text=True, timeout=10
            ).strip()
            if prefix:
                if os.name == "nt":
                    candidates.extend([
                        os.path.join(prefix, "9router.cmd"),
                        os.path.join(prefix, "9router.exe"),
                    ])
                else:
                    candidates.append(os.path.join(prefix, "bin", "9router"))
        except Exception:  # noqa: BLE001
            pass
    if os.name != "nt":
        candidates.extend([
            os.path.expanduser("~/.npm-global/bin/9router"),
            "/usr/local/bin/9router",
            "/opt/homebrew/bin/9router",
        ])
    for cand in candidates:
        if cand and os.path.isfile(cand) and (os.name == "nt" or os.access(cand, os.X_OK)):
            return cand
    return None


def main():
    models = try_json(f"{ROUTER}/v1/models")
    data = models.get("data", []) if "data" in models else []
    ids = [m.get("id", "") for m in data] if data else []
    oc_ids = [i for i in ids if i.startswith("oc/")] if ids else []

    providers = db_query("SELECT provider, isActive FROM providerConnections")
    active = sorted({p for p, a in providers if a}) if providers else []

    # Live providers from /v1/models (owned_by != combo, truthy)
    live_providers = sorted({m.get("owned_by") for m in data if m.get("owned_by") and m.get("owned_by") != "combo"})

    key_rows = db_query("SELECT COUNT(*) FROM apiKeys WHERE isActive = 1")
    combos = db_query("SELECT name FROM combos ORDER BY name")

    node_bin = shutil.which("node")
    npm_bin = shutil.which("npm")
    node_version = None
    if node_bin:
        try:
            node_version = subprocess.check_output(
                [node_bin, "--version"], stderr=subprocess.STDOUT, text=True, timeout=5
            ).strip()
        except Exception:  # noqa: BLE001
            pass

    nine_router_bin = find_9router_binary(npm_bin)

    binary = shutil.which("agy-byom")
    if not binary:
        cands = ["~/.local/bin/agy-byom", "/usr/local/bin/agy-byom", "~/.agy-byom/bin/agy-byom"]
        if os.name == "nt":
            local_app = os.environ.get("LOCALAPPDATA")
            if local_app:
                cands.insert(0, os.path.join(local_app, "agy-byom", "bin", "agy-byom.exe"))
        for cand in cands:
            p = os.path.expanduser(cand)
            if os.path.isfile(p) and (os.name == "nt" or os.access(p, os.X_OK)):
                binary = p
                break

    health = try_json(f"{GATEWAY}/healthz", timeout=3)

    out = {
        "python": sys.version.split()[0],
        "node": {
            "nodePath": node_bin,
            "nodeVersion": node_version,
            "npmPath": npm_bin,
        },
        "nineRouter": {
            "binaryPath": nine_router_bin,
            "url": ROUTER,
            "reachable": "data" in models,
            "dbExists": os.path.exists(DB),
            "hasActiveApiKey": bool(key_rows and key_rows[0][0]),
            "activeProviders": active,
            "liveProviders": live_providers,
            "opencodeModelCount": len(oc_ids),
            "hasOpencodeFree": len(oc_ids) > 0,
            "existingCombos": [c[0] for c in combos] if combos else [],
            "liveModelCount": len(ids),
            "hasVibeCombos": all(x in ids for x in ("vibe-architect", "vibe-coder", "vibe-fast")),
        },
        "agyByom": {
            "binaryPath": binary,
            "gatewayUrl": GATEWAY,
            "gatewayRunning": "data" not in health and "_error" not in health,
            "configExists": os.path.exists(BYOM_CFG),
        },
        "opencode": {
            "configDirExists": os.path.isdir(OC_DIR),
            "configExists": os.path.exists(OC_CFG),
        },
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
