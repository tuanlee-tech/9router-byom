#!/usr/bin/env python3
"""Ensure 9Router (:20128) and agy-byom (:24180) are running, and relaunch Antigravity
with CLOUD_CODE_URL / GOOGLE_GEMINI_BASE_URL / AICODE_ENDPOINT_URL when needed.

Cross-platform (Windows / Ubuntu / macOS), Python 3 stdlib only.
Never prints secrets.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

DEFAULT_ROUTER = os.environ.get("NINE_ROUTER_URL", "http://127.0.0.1:20128").rstrip("/")
DEFAULT_GATEWAY = os.environ.get("BYOM_URL", "http://127.0.0.1:24180").rstrip("/")


def http_ok(url, timeout=2):
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def wait_http(url, timeout_s=20):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if http_ok(url, timeout=2):
            return True
        time.sleep(1)
    return False


def find_9router_cmd():
    found = shutil.which("9router")
    if found:
        return found
    cands = []
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        appdata = os.environ.get("APPDATA", "")
        if local_app:
            cands.append(os.path.join(local_app, "Programs", "nodejs", "9router.cmd"))
        if appdata:
            cands.append(os.path.join(appdata, "npm", "9router.cmd"))
    else:
        cands.extend([
            os.path.expanduser("~/.npm-global/bin/9router"),
            "/usr/local/bin/9router",
            "/opt/homebrew/bin/9router",
        ])
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def find_agy_byom_bin():
    found = shutil.which("agy-byom")
    if found:
        return found
    cands = ["~/.local/bin/agy-byom", "/usr/local/bin/agy-byom", "~/.agy-byom/bin/agy-byom"]
    if os.name == "nt":
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            cands.insert(0, os.path.join(local_app, "agy-byom", "bin", "agy-byom.exe"))
    for cand in cands:
        p = os.path.expanduser(cand)
        if os.path.isfile(p):
            return p
    return None


def run_schtasks(args):
    return subprocess.run(
        ["schtasks"] + args,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=15,
    )


def ensure_9router_running(router_url):
    if http_ok(f"{router_url}/v1/models", timeout=3):
        return True, "already_running", None

    if os.name == "nt":
        bin_cmd = find_9router_cmd()
        if not bin_cmd:
            return False, "missing_binary", "9router.cmd not found. Run /9r-setup first."
        appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
        vbs_dir = os.path.join(appdata, "9router")
        os.makedirs(vbs_dir, exist_ok=True)
        vbs_path = os.path.join(vbs_dir, "start-9router.vbs")
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write('Set WshShell = CreateObject("WScript.Shell")\n')
            f.write(f'WshShell.Run """{bin_cmd}"" --no-browser --host 127.0.0.1", 0, False\n')
        tr = f'wscript.exe "{vbs_path}"'
        run_schtasks(["/Create", "/TN", "9router-gateway", "/TR", tr, "/SC", "ONLOGON", "/F"])
        run_schtasks(["/Run", "/TN", "9router-gateway"])
        if wait_http(f"{router_url}/v1/models", timeout_s=25):
            return True, "started_via_schtasks", None
        return False, "start_timeout", f"Timed out waiting for {router_url}/v1/models"

    # Linux / macOS
    ensure_script = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "9r-setup", "scripts", "ensure_9router.py")
    )
    if not os.path.isfile(ensure_script):
        return False, "missing_script", f"Not found: {ensure_script}"
    proc = subprocess.run(
        [sys.executable, ensure_script, "--router-url", router_url],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if proc.returncode == 0 and http_ok(f"{router_url}/v1/models", timeout=3):
        return True, "started_via_ensure_9router", None
    return False, "start_failed", (proc.stderr or proc.stdout or "").strip()[-400:]


def ensure_agy_byom_running(gateway_url):
    if http_ok(f"{gateway_url}/healthz", timeout=3):
        return True, "already_running", None

    if os.name == "nt":
        appdata = os.environ.get("APPDATA", "")
        startup_vbs = os.path.join(
            appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup", "agy-byom.vbs"
        )
        if os.path.isfile(startup_vbs):
            vbs_path = startup_vbs
        else:
            byom_bin = find_agy_byom_bin()
            if not byom_bin:
                return False, "missing_binary", "agy-byom.exe not found. Run /9r-setup first."
            byom_dir = os.path.join(appdata, "agy-byom")
            os.makedirs(byom_dir, exist_ok=True)
            vbs_path = os.path.join(byom_dir, "start-byom.vbs")
            with open(vbs_path, "w", encoding="utf-8") as f:
                f.write('Set WshShell = CreateObject("WScript.Shell")\n')
                f.write(f'WshShell.Run """{byom_bin}"" serve", 0, False\n')
        tr = f'wscript.exe "{vbs_path}"'
        run_schtasks(["/Create", "/TN", "agy-byom-gateway", "/TR", tr, "/SC", "ONLOGON", "/F"])
        run_schtasks(["/Run", "/TN", "agy-byom-gateway"])
        if wait_http(f"{gateway_url}/healthz", timeout_s=15):
            return True, "started_via_schtasks", None
        return False, "start_timeout", f"Timed out waiting for {gateway_url}/healthz"

    # Linux / macOS
    if shutil.which("systemctl"):
        try:
            subprocess.run(
                ["systemctl", "--user", "start", "agy-byom"],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=10,
            )
            if wait_http(f"{gateway_url}/healthz", timeout_s=8):
                return True, "started_via_systemd", None
        except Exception:  # noqa: BLE001
            pass

    byom_bin = find_agy_byom_bin()
    if not byom_bin:
        return False, "missing_binary", "agy-byom not found. Run /9r-setup first."
    subprocess.Popen(
        [byom_bin, "serve"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    if wait_http(f"{gateway_url}/healthz", timeout_s=15):
        return True, "started_detached", None
    return False, "start_timeout", f"Timed out waiting for {gateway_url}/healthz"


def schedule_relaunch_windows(launch_cmd):
    if not os.path.isfile(launch_cmd):
        return False, f"Launcher not found: {launch_cmd}. Run `agy-byom install --sync` or `/9r-setup` first."
    appdata = os.environ.get("APPDATA", "")
    vbs_path = os.path.join(appdata, "agy-byom", "relaunch-antigravity.vbs")
    os.makedirs(os.path.dirname(vbs_path), exist_ok=True)
    with open(vbs_path, "w", encoding="utf-8") as f:
        f.write('Set WshShell = CreateObject("WScript.Shell")\n')
        f.write("WScript.Sleep 2500\n")
        f.write('WshShell.Run "taskkill /IM Antigravity.exe", 0, True\n')
        f.write("WScript.Sleep 1500\n")
        f.write('WshShell.Run "taskkill /F /IM Antigravity.exe", 0, True\n')
        f.write("WScript.Sleep 800\n")
        f.write(f'WshShell.Run "cmd.exe /c ""{launch_cmd}""", 0, False\n')

    tr = f'wscript.exe "{vbs_path}"'
    res_create = run_schtasks(["/Create", "/TN", "agy-byom-relaunch", "/TR", tr, "/SC", "ONCE", "/ST", "00:00", "/F"])
    if res_create.returncode != 0:
        return False, (res_create.stderr or res_create.stdout or "").strip()
    res_run = run_schtasks(["/Run", "/TN", "agy-byom-relaunch"])
    if res_run.returncode != 0:
        return False, (res_run.stderr or res_run.stdout or "").strip()
    return True, None


def schedule_relaunch_unix(gateway_url):
    env_prefix = (
        f'CLOUD_CODE_URL="{gateway_url}" '
        f'GOOGLE_GEMINI_BASE_URL="{gateway_url}" '
        f'AICODE_ENDPOINT_URL="{gateway_url}"'
    )
    cmd = (
        "sleep 2.5; "
        "pkill -TERM -f Antigravity >/dev/null 2>&1 || true; "
        "sleep 1.5; "
        f"{env_prefix} nohup antigravity >/dev/null 2>&1 &"
    )
    subprocess.Popen(
        ["sh", "-c", cmd],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return True, None


def main():
    ap = argparse.ArgumentParser(description="Start 9Router + agy-byom and relaunch Antigravity with BYOM env.")
    ap.add_argument("--router-url", default=DEFAULT_ROUTER)
    ap.add_argument("--gateway-url", default=DEFAULT_GATEWAY)
    ap.add_argument("--check-only", action="store_true", help="Ensure services are up and inspect state without relaunching.")
    ap.add_argument("--relaunch", action="store_true", help="Relaunch Antigravity via launch-antigravity.cmd if env is not injected.")
    ap.add_argument("--force-relaunch", action="store_true", help="Relaunch Antigravity even if env is already injected.")
    a = ap.parse_args()

    router_url = a.router_url.rstrip("/")
    gateway_url = a.gateway_url.rstrip("/")

    nr_ok, nr_state, nr_err = ensure_9router_running(router_url)
    byom_ok, byom_state, byom_err = ensure_agy_byom_running(gateway_url)

    cloud_url = os.environ.get("CLOUD_CODE_URL", "")
    gemini_url = os.environ.get("GOOGLE_GEMINI_BASE_URL", "")
    already_injected = cloud_url.startswith(gateway_url) or gemini_url.startswith(gateway_url)
    relaunch_needed = (not already_injected) or a.force_relaunch

    launch_cmd = None
    if os.name == "nt":
        launch_cmd = os.path.join(os.environ.get("APPDATA", ""), "agy-byom", "launch-antigravity.cmd")

    relaunch_scheduled = False
    relaunch_err = None
    if a.relaunch and not a.check_only and relaunch_needed:
        if not nr_ok or not byom_ok:
            relaunch_err = "Cannot relaunch: 9Router or agy-byom failed to start."
        elif os.name == "nt":
            relaunch_scheduled, relaunch_err = schedule_relaunch_windows(launch_cmd)
        else:
            relaunch_scheduled, relaunch_err = schedule_relaunch_unix(gateway_url)

    out = {
        "os": os.name,
        "nineRouterReachable": nr_ok,
        "nineRouterState": nr_state,
        "nineRouterError": nr_err,
        "agyByomReachable": byom_ok,
        "agyByomState": byom_state,
        "agyByomError": byom_err,
        "alreadyInjected": already_injected,
        "relaunchNeeded": relaunch_needed,
        "relaunchScheduled": relaunch_scheduled,
        "relaunchError": relaunch_err,
        "launchCmdPath": launch_cmd,
    }
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False)
    print()

    if not nr_ok or not byom_ok or relaunch_err:
        sys.exit(1)


if __name__ == "__main__":
    main()
