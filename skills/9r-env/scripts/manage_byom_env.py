#!/usr/bin/env python3
"""Persist (or clear) BYOM environment variables at the OS user level.

Option 2: set CLOUD_CODE_URL / GOOGLE_GEMINI_BASE_URL / AICODE_ENDPOINT_URL once
per user, so Antigravity launched from the normal icon already sees the
[9Router] models. Falls back to Option 1 (/9r-start) when it cannot verify that
the gateway is reachable.

Stdlib only. Never prints API keys.

  --status          show current state (JSON)
  --enable          verify gateway, then persist the 3 vars
  --disable         remove the 3 vars
  --gateway-url     override gateway base (default http://127.0.0.1:24180)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys

ENV_KEYS = ("CLOUD_CODE_URL", "GOOGLE_GEMINI_BASE_URL", "AICODE_ENDPOINT_URL")
DEFAULT_GATEWAY = "http://127.0.0.1:24180"

BEGIN_MARK = "# >>> 9router-byom env >>>"
END_MARK = "# <<< 9router-byom env <<<"

HERE = os.path.dirname(os.path.abspath(__file__))
START_SCRIPT = os.path.normpath(
    os.path.join(HERE, "..", "..", "9r-start", "scripts", "start_and_relaunch.py")
)


def emit(payload: dict, code: int = 0) -> int:
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return code


def find_python() -> str:
    """Interpreter used to launch the sibling 9r-start script."""
    return sys.executable or ("python" if os.name == "nt" else "python3")


# ---------------------------------------------------------------- Windows

PS_READ = (
    "$ErrorActionPreference='Stop'; "
    "$o=@{}; "
    "foreach($k in @('CLOUD_CODE_URL','GOOGLE_GEMINI_BASE_URL','AICODE_ENDPOINT_URL')){"
    "$o[$k]=[Environment]::GetEnvironmentVariable($k,'User')}; "
    "$o | ConvertTo-Json -Compress"
)

PS_WRITE = (
    "$ErrorActionPreference='Stop'; "
    "foreach($k in @('CLOUD_CODE_URL','GOOGLE_GEMINI_BASE_URL','AICODE_ENDPOINT_URL')){"
    "[Environment]::SetEnvironmentVariable($k,'__GW__','User')}; "
    "$sig='[DllImport(\"user32.dll\",SetLastError=true,CharSet=CharSet.Auto)]"
    "public static extern IntPtr SendMessageTimeout(IntPtr hWnd,uint Msg,UIntPtr wParam,"
    "string lParam,uint fuFlags,uint uTimeout,out UIntPtr lpdwResult);';"
    "Add-Type -Namespace W32 -Name Native -MemberDefinition $sig;"
    "$r=[UIntPtr]::Zero;"
    "[void][W32.Native]::SendMessageTimeout([IntPtr]0xffff,0x1A,[UIntPtr]::Zero,"
    "'Environment',2,5000,[ref]$r)"
)

PS_CLEAR = (
    "$ErrorActionPreference='Stop'; "
    "foreach($k in @('CLOUD_CODE_URL','GOOGLE_GEMINI_BASE_URL','AICODE_ENDPOINT_URL')){"
    "[Environment]::SetEnvironmentVariable($k,$null,'User')}; "
    "$sig='[DllImport(\"user32.dll\",SetLastError=true,CharSet=CharSet.Auto)]"
    "public static extern IntPtr SendMessageTimeout(IntPtr hWnd,uint Msg,UIntPtr wParam,"
    "string lParam,uint fuFlags,uint uTimeout,out UIntPtr lpdwResult);';"
    "Add-Type -Namespace W32 -Name Native -MemberDefinition $sig;"
    "$r=[UIntPtr]::Zero;"
    "[void][W32.Native]::SendMessageTimeout([IntPtr]0xffff,0x1A,[UIntPtr]::Zero,"
    "'Environment',2,5000,[ref]$r)"
)


def _powershell() -> str:
    return shutil.which("powershell") or shutil.which("pwsh") or "powershell"


def _run_ps(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [_powershell(), "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=90,
    )


def win_read() -> dict:
    proc = _run_ps(PS_READ)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "powershell failed").strip())
    data = json.loads(proc.stdout.strip() or "{}")
    return {k: (data.get(k) or None) for k in ENV_KEYS}


def win_write(gateway: str) -> None:
    proc = _run_ps(PS_WRITE.replace("__GW__", gateway.replace("'", "''")))
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "powershell failed").strip())


def win_clear() -> None:
    proc = _run_ps(PS_CLEAR)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout or "powershell failed").strip())


# ------------------------------------------------------------------ Unix

def unix_rc_files() -> list:
    home = os.path.expanduser("~")
    files = [os.path.join(home, ".profile")]
    for name in (".bashrc", ".zshrc"):
        path = os.path.join(home, name)
        if os.path.exists(path):
            files.append(path)
    return files


def _strip_block(text: str) -> str:
    if BEGIN_MARK not in text:
        return text
    out, skipping = [], False
    for line in text.splitlines(True):
        if line.strip() == BEGIN_MARK:
            skipping = True
            continue
        if line.strip() == END_MARK:
            skipping = False
            continue
        if not skipping:
            out.append(line)
    return "".join(out)


def unix_read() -> dict:
    found = {k: None for k in ENV_KEYS}
    for path in unix_rc_files():
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for line in text.splitlines():
            line = line.strip()
            if not line.startswith("export "):
                continue
            body = line[len("export "):]
            if "=" not in body:
                continue
            key, _, val = body.partition("=")
            key = key.strip()
            if key in found:
                found[key] = val.strip().strip('"').strip("'") or None
    return found


def _block(gateway: str) -> str:
    lines = [BEGIN_MARK]
    lines += ['export %s="%s"' % (k, gateway) for k in ENV_KEYS]
    lines.append(END_MARK)
    return "\n".join(lines) + "\n"


def unix_write(gateway: str) -> None:
    for path in unix_rc_files():
        existing = ""
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                existing = fh.read()
        cleaned = _strip_block(existing)
        if cleaned and not cleaned.endswith("\n"):
            cleaned += "\n"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(cleaned + _block(gateway))


def unix_clear() -> None:
    for path in unix_rc_files():
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            existing = fh.read()
        cleaned = _strip_block(existing)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(cleaned)


# ------------------------------------------------------------------ core

def read_vars() -> dict:
    return win_read() if os.name == "nt" else unix_read()


def gateway_reachable() -> tuple:
    """Delegate the health check to the /9r-start script (single source of truth)."""
    if not os.path.exists(START_SCRIPT):
        return False, "start_and_relaunch.py not found at %s" % START_SCRIPT
    try:
        proc = subprocess.run(
            [find_python(), START_SCRIPT, "--check-only"],
            capture_output=True,
            text=True,
            timeout=180,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "%s: %s" % (type(exc).__name__, exc)
    out = (proc.stdout or "").strip()
    try:
        data = json.loads(out[out.index("{"):]) if "{" in out else {}
    except ValueError:
        return False, "unparseable check output: %s" % out[:400]
    if not data:
        return False, (proc.stderr or out or "no JSON from check")[:400]
    if data.get("nineRouterReachable") and data.get("agyByomReachable"):
        return True, None
    return False, data.get("agyByomError") or data.get("nineRouterError") or "gateway unreachable"


def status(gateway: str) -> dict:
    try:
        vals = read_vars()
    except Exception as exc:  # noqa: BLE001 - surfaced to the user as JSON
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
    return {
        "ok": True,
        "os": "windows" if os.name == "nt" else "unix",
        "mode": "user-env",
        "gateway": gateway,
        "vars": vals,
        "enabled": all(vals.get(k) == gateway for k in ENV_KEYS),
        "partial": any(vals.get(k) for k in ENV_KEYS)
        and not all(vals.get(k) == gateway for k in ENV_KEYS),
    }


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description="Manage persistent BYOM env vars")
    ap.add_argument("--status", action="store_true", help="show current state")
    ap.add_argument("--enable", action="store_true", help="persist the env vars")
    ap.add_argument("--disable", action="store_true", help="remove the env vars")
    ap.add_argument("--gateway-url", default=DEFAULT_GATEWAY)
    ap.add_argument("--skip-health-check", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    gateway = args.gateway_url.rstrip("/")

    if args.disable:
        try:
            win_clear() if os.name == "nt" else unix_clear()
        except Exception as exc:  # noqa: BLE001
            return emit({"ok": False, "disabled": False,
                         "error": "%s: %s" % (type(exc).__name__, exc)}, 1)
        return emit({"ok": True, "os": "windows" if os.name == "nt" else "unix",
                     "enabled": False, "disabled": True})

    if args.enable:
        if not args.skip_health_check:
            ok, err = gateway_reachable()
            if not ok:
                return emit({
                    "ok": False,
                    "enabled": False,
                    "fallbackToOption1": True,
                    "reason": "gateway not reachable, cannot pin env vars to a dead endpoint",
                    "error": err,
                    "nextStep": "run 9r-start/scripts/start_and_relaunch.py --relaunch",
                }, 1)
        try:
            win_write(gateway) if os.name == "nt" else unix_write(gateway)
        except Exception as exc:  # noqa: BLE001
            return emit({
                "ok": False,
                "enabled": False,
                "fallbackToOption1": True,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "nextStep": "run 9r-start/scripts/start_and_relaunch.py --relaunch",
            }, 1)
        result = status(gateway)
        result["enabled"] = True if result.get("ok") else False
        result["note"] = "close and reopen Antigravity once; [9Router] models load automatically"
        return emit(result, 0 if result.get("enabled") else 1)

    return emit(status(gateway))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
