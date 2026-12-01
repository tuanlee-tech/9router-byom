#!/usr/bin/env python3
"""Ensure 9Router is installed and running locally in the background.

Cross-platform (Linux / macOS / Windows), Python 3 stdlib only.
Installs 9router globally via npm if missing, launches it detached with logs in
~/.9router/9router.log, waits until /v1/models responds, and prints JSON.
Never prints secrets.
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request

def _resolve_9router_db():
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            cand = os.path.join(appdata, "9router", "db", "data.sqlite")
            if os.path.exists(cand):
                return cand
    return os.path.expanduser("~/.9router/db/data.sqlite")


DEFAULT_ROUTER = os.environ.get("NINE_ROUTER_URL", "http://127.0.0.1:20128").rstrip("/")
HOME_DIR = os.path.expanduser("~/.9router")
DB = _resolve_9router_db()
LOG_FILE = os.path.join(HOME_DIR, "9router.log")
MIN_NODE_MAJOR = 18


def fetch_models(router_url, timeout=3):
    try:
        req = urllib.request.Request(
            f"{router_url.rstrip('/')}/v1/models",
            headers={"Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = json.load(r)
            if isinstance(body, dict) and "data" in body:
                return body.get("data", [])
    except Exception:  # noqa: BLE001
        return None
    return None


def db_has_active_key():
    if not os.path.exists(DB):
        return False
    try:
        con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
        try:
            row = con.execute("SELECT COUNT(*) FROM apiKeys WHERE isActive = 1").fetchone()
            return bool(row and row[0])
        finally:
            con.close()
    except Exception:  # noqa: BLE001
        return False


def detect_node():
    node_bin = shutil.which("node")
    npm_bin = shutil.which("npm")
    version_str = None
    major = None
    if node_bin:
        try:
            out = subprocess.check_output(
                [node_bin, "--version"], stderr=subprocess.STDOUT, text=True, timeout=5
            ).strip()
            version_str = out
            m = re.match(r"v?(\d+)", out)
            if m:
                major = int(m.group(1))
        except Exception:  # noqa: BLE001
            pass
    return {
        "nodePath": node_bin,
        "nodeVersion": version_str,
        "nodeMajor": major,
        "npmPath": npm_bin,
    }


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
                        os.path.join(prefix, "9router"),
                    ])
                else:
                    candidates.append(os.path.join(prefix, "bin", "9router"))
        except Exception:  # noqa: BLE001
            pass

    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            candidates.append(os.path.join(appdata, "npm", "9router.cmd"))
    else:
        candidates.extend([
            os.path.expanduser("~/.npm-global/bin/9router"),
            "/usr/local/bin/9router",
            "/opt/homebrew/bin/9router",
        ])

    for path in candidates:
        if path and os.path.isfile(path) and (os.name == "nt" or os.access(path, os.X_OK)):
            return path
    return None


def install_9router(npm_bin):
    cmd = [npm_bin, "install", "-g", "9router"]
    if os.name == "nt" and npm_bin.lower().endswith((".cmd", ".bat")):
        cmd = ["cmd", "/c"] + cmd
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        err_tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-15:]
        return False, "\n".join(err_tail)

    fix_paths = shutil.which("agy-fix-paths")
    if fix_paths:
        try:
            subprocess.run([fix_paths], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        except Exception:  # noqa: BLE001
            pass
    return True, None


def build_launch_cmd(binary, port, no_browser=True):
    args = []
    if no_browser:
        args.append("--no-browser")
    if port and port != 20128:
        args.extend(["--port", str(port)])
    if os.name == "nt" and binary.lower().endswith((".cmd", ".bat")):
        return ["cmd", "/c", binary] + args
    return [binary] + args


def spawn_detached(cmd, log_path):
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    logf = open(log_path, "ab")
    try:
        kwargs = {
            "stdin": subprocess.DEVNULL,
            "stdout": logf,
            "stderr": subprocess.STDOUT,
            "close_fds": True,
        }
        if os.name == "nt":
            flags = 0
            for attr in ("DETACHED_PROCESS", "CREATE_NEW_PROCESS_GROUP", "CREATE_NO_WINDOW"):
                flags |= getattr(subprocess, attr, 0)
            kwargs["creationflags"] = flags
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kwargs)
    finally:
        logf.close()
    return proc


def tail_log(log_path, lines=20):
    if not os.path.exists(log_path):
        return ""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            return "\n".join(f.read().splitlines()[-lines:])
    except Exception:  # noqa: BLE001
        return ""


def wait_until_ready(router_url, proc, timeout):
    deadline = time.time() + timeout
    while time.time() < deadline:
        models = fetch_models(router_url, timeout=2)
        if models is not None:
            return models, None
        if proc.poll() is not None:
            return None, f"9router exited early with code {proc.returncode}"
        time.sleep(1)
    return None, f"Timed out after {timeout}s waiting for {router_url}/v1/models"


def summarize_models(models):
    ids = [m.get("id", "") for m in models]
    oc_ids = [i for i in ids if i.startswith("oc/")]
    return {
        "liveModelCount": len(ids),
        "opencodeModelCount": len(oc_ids),
        "hasOpencodeFree": len(oc_ids) > 0,
        "hasActiveApiKey": db_has_active_key(),
    }


def main():
    ap = argparse.ArgumentParser(description="Install (if missing) and start 9Router in the background.")
    ap.add_argument("--router-url", default=DEFAULT_ROUTER)
    ap.add_argument("--timeout", type=int, default=35, help="Seconds to wait for 9Router to respond")
    ap.add_argument("--no-install", action="store_true", help="Do not run npm install -g 9router if missing")
    ap.add_argument("--open-browser", action="store_true", help="Allow 9Router to open a browser tab on launch")
    a = ap.parse_args()

    router_url = a.router_url.rstrip("/")
    parsed = urllib.parse.urlparse(router_url)
    port = parsed.port or (443 if parsed.scheme == "https" else 80)

    node_info = detect_node()
    binary = find_9router_binary(node_info["npmPath"])

    # 1. Already running?
    existing = fetch_models(router_url, timeout=3)
    if existing is not None:
        out = {
            "status": "already_running",
            "url": router_url,
            "binaryPath": binary,
            "installedNow": False,
            "startedNow": False,
            "reachable": True,
            **summarize_models(existing),
        }
        json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return

    # 2. Install if missing
    installed_now = False
    if not binary:
        if a.no_install:
            out = {
                "status": "missing_binary",
                "reachable": False,
                "error": "9router binary not found and --no-install was passed.",
                "node": node_info,
            }
            json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
            print()
            sys.exit(1)

        if not node_info["nodePath"] or not node_info["npmPath"]:
            out = {
                "status": "need_node",
                "reachable": False,
                "error": "Node.js 18+ and npm are required to install 9router.",
                "node": node_info,
            }
            json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
            print()
            sys.exit(1)

        if node_info["nodeMajor"] is not None and node_info["nodeMajor"] < MIN_NODE_MAJOR:
            out = {
                "status": "node_too_old",
                "reachable": False,
                "error": f"Node.js {node_info['nodeVersion']} found; Node.js {MIN_NODE_MAJOR}+ is required.",
                "node": node_info,
            }
            json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
            print()
            sys.exit(1)

        ok, err = install_9router(node_info["npmPath"])
        if not ok:
            out = {
                "status": "install_failed",
                "reachable": False,
                "error": err or "npm install -g 9router failed",
            }
            json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
            print()
            sys.exit(1)

        installed_now = True
        binary = find_9router_binary(node_info["npmPath"])
        if not binary:
            out = {
                "status": "binary_not_found_after_install",
                "reachable": False,
                "installedNow": True,
                "error": "npm install -g 9router succeeded, but the 9router binary was not found in PATH or npm global prefix.",
            }
            json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
            print()
            sys.exit(1)

    # 3. Launch detached (try --no-browser first unless --open-browser is requested)
    use_no_browser = not a.open_browser
    cmd = build_launch_cmd(binary, port, no_browser=use_no_browser)
    proc = spawn_detached(cmd, LOG_FILE)
    models, wait_err = wait_until_ready(router_url, proc, a.timeout)

    # Fallback: if --no-browser caused an immediate CLI flag exit, retry without it
    if models is None and use_no_browser and proc.poll() is not None:
        log_snippet = tail_log(LOG_FILE, lines=15)
        if re.search(r"unknown option|no-browser|invalid option", log_snippet, re.IGNORECASE):
            cmd = build_launch_cmd(binary, port, no_browser=False)
            proc = spawn_detached(cmd, LOG_FILE)
            models, wait_err = wait_until_ready(router_url, proc, a.timeout)

    if models is None:
        out = {
            "status": "start_failed",
            "url": router_url,
            "binaryPath": binary,
            "installedNow": installed_now,
            "startedNow": False,
            "reachable": False,
            "pid": proc.pid,
            "logFile": LOG_FILE,
            "error": wait_err,
            "logTail": tail_log(LOG_FILE, lines=20),
        }
        json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
        print()
        sys.exit(1)

    out = {
        "status": "started",
        "url": router_url,
        "binaryPath": binary,
        "installedNow": installed_now,
        "startedNow": True,
        "reachable": True,
        "pid": proc.pid,
        "logFile": LOG_FILE,
        **summarize_models(models),
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
