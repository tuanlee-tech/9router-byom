#!/usr/bin/env python3
"""Register 9Router as an agy-byom provider, sync to Antigravity, and mirror into OpenCode.

Reads the 9Router API key from SQLite in memory only. Never prints it.
Preserves every non-9router provider and the existing server/guardrails/antigravity blocks.
"""
import argparse
import json
import os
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


def _resolve_byom_cfg():
    if os.name == "nt":
        appdata = os.environ.get("APPDATA")
        if appdata:
            cand = os.path.join(appdata, "agy-byom", "config.json")
            if os.path.exists(cand):
                return cand
    return os.path.expanduser("~/.config/agy-byom/config.json")


DB = _resolve_9router_db()
BYOM_CFG = _resolve_byom_cfg()
OC_CFG = os.path.expanduser("~/.config/opencode/opencode.jsonc")

MODELS = [
    {
        "id": "vibe-architect",
        "alias": "9r-vibe-architect",
        "name": "[9Router] Vibe Architect",
        "enabled": True,
        "inputs": ["text", "image"],
        "reasoning": True,
        "thinking": {"mode": "enabled", "efforts": ["low", "medium", "high"], "defaultLevel": "high"},
        "contextWindow": 128000,
        "maxTokens": 64000,
        "defaultMaxOut": 16384,
        "supportsTools": True,
        "priority": 1,
        "tags": ["combo", "reasoning"],
    },
    {
        "id": "vibe-coder",
        "alias": "9r-vibe-coder",
        "name": "[9Router] Vibe Coder",
        "enabled": True,
        "inputs": ["text", "image"],
        "reasoning": True,
        "thinking": {"mode": "enabled", "efforts": ["low", "medium", "high"], "defaultLevel": "high"},
        "contextWindow": 200000,
        "maxTokens": 64000,
        "defaultMaxOut": 16384,
        "supportsTools": True,
        "priority": 2,
        "tags": ["combo", "coding"],
    },
    {
        "id": "vibe-fast",
        "alias": "9r-vibe-fast",
        "name": "[9Router] Vibe Fast",
        "enabled": True,
        "inputs": ["text", "image"],
        "reasoning": True,
        "thinking": {"mode": "off", "efforts": ["low", "medium", "high"], "defaultLevel": "low"},
        "contextWindow": 128000,
        "maxTokens": 64000,
        "defaultMaxOut": 8192,
        "supportsTools": True,
        "priority": 3,
        "tags": ["combo", "fast"],
    },
]

ROUTING = {
    "defaultModel": "9router/vibe-coder",
    "tierMap": {
        "pro": "9router/vibe-architect",
        "flash": "9router/vibe-coder",
        "flash_lite": "9router/vibe-fast",
    },
    "backgroundGuard": True,
    "backgroundModel": "9router/vibe-fast",
    "backgroundEffort": "minimal",
    "multimodalAutoRoute": True,
    "multimodalModel": "9router/vibe-coder",
    "fallbackEnabled": True,
    "fallbackOrder": ["9router/vibe-coder", "9router/vibe-architect", "9router/vibe-fast"],
    "promptCacheControl": True,
}


def read_key():
    if not os.path.exists(DB):
        sys.exit(f"9Router DB not found: {DB}")
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=5)
    try:
        row = con.execute("SELECT key FROM apiKeys WHERE isActive = 1 LIMIT 1").fetchone()
    finally:
        con.close()
    if not row or not row[0]:
        sys.exit("No active API key in 9Router. Create one under Endpoint & Key first.")
    return row[0]


def call(url, method="GET", body=None, origin=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data:
        req.add_header("Content-Type", "application/json")
    if origin:
        req.add_header("Origin", origin)
        req.add_header("Host", origin.split("://", 1)[-1])
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


def load_byom(gateway):
    try:
        cfg = call(f"{gateway}/api/v1/config", origin=gateway)
        if isinstance(cfg, dict) and "providers" in cfg:
            return cfg
    except Exception:  # noqa: BLE001
        pass
    if os.path.exists(BYOM_CFG):
        with open(BYOM_CFG, encoding="utf-8") as f:
            return json.load(f)
    return {"schemaVersion": 1, "providers": [], "routing": {}}


def strip_jsonc(text):
    out, i, n, in_str, esc = [], 0, len(text), False, False
    while i < n:
        ch = text[i]
        if in_str:
            out.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
            continue
        if text.startswith("/*", i):
            j = text.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def load_opencode():
    if os.path.exists(OC_CFG):
        try:
            with open(OC_CFG, encoding="utf-8") as f:
                return json.loads(strip_jsonc(f.read()))
        except Exception:  # noqa: BLE001
            pass
    return {"$schema": "https://opencode.ai", "provider": {}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway-url", default="http://127.0.0.1:24180")
    ap.add_argument("--router-url", default="http://127.0.0.1:20128")
    ap.add_argument("--sync-opencode", choices=["auto", "yes", "no"], default="auto")
    ap.add_argument("--skip-test", action="store_true")
    a = ap.parse_args()

    gw = a.gateway_url.rstrip("/")
    key = read_key()

    cfg = load_byom(gw)
    others = [p for p in cfg.get("providers", []) if p.get("id") != "9router"]
    cfg["providers"] = others + [
        {
            "id": "9router",
            "name": "9Router",
            "enabled": True,
            "api": "openai-compatible",
            "baseUrl": f"{a.router_url.rstrip('/')}/v1",
            "auth": "bearer",
            "apiKey": key,
            "source": "manual",
            "models": MODELS,
        }
    ]
    cfg.setdefault("schemaVersion", 1)
    cfg["routing"] = {**cfg.get("routing", {}), **ROUTING}

    saved = call(f"{gw}/api/v1/config?sync=1", method="POST", body=cfg, origin=gw)

    report = {"byom": {"saved": True, "sync": saved.get("sync") if isinstance(saved, dict) else None}}

    if a.sync_opencode != "no":
        oc = load_opencode()
        oc.setdefault("provider", {})["9router"] = {
            "name": "9Router",
            "npm": "@ai-sdk/openai-compatible",
            "options": {"baseURL": f"{a.router_url.rstrip('/')}/v1", "apiKey": key},
            "models": {
                "vibe-architect": {"name": "Vibe Architect — Suy luận sâu, Lên Plan & Debug khó"},
                "vibe-coder": {"name": "Vibe Coder — Viết code chính & gọi Tool"},
                "vibe-fast": {"name": "Vibe Fast — Đọc lướt, Tóm tắt, Commit & Sub-agent"},
            },
        }
        os.makedirs(os.path.dirname(OC_CFG), exist_ok=True)
        with open(OC_CFG, "w", encoding="utf-8") as f:
            json.dump(oc, f, indent=2, ensure_ascii=False)
            f.write("\n")
        report["opencode"] = {"written": OC_CFG}

    if not a.skip_test:
        results = []
        for m in MODELS:
            try:
                r = call(
                    f"{gw}/api/v1/providers/test",
                    method="POST",
                    body={"providerId": "9router", "model": m["id"]},
                    origin=gw,
                )
                results.append({"model": m["id"], "ok": r.get("ok", True), "ms": r.get("latencyMs") or r.get("durationMs")})
            except Exception as e:  # noqa: BLE001
                results.append({"model": m["id"], "ok": False, "error": f"{type(e).__name__}: {e}"})
        report["tests"] = results

    json.dump(report, sys.stdout, indent=2, ensure_ascii=False)
    print()


if __name__ == "__main__":
    main()
