"""Takion laptop connector: reads the monitor extension's file and sends it to the website; writes the website's
symbol list into the extension's settings. It handles NO Takion password and never talks to
Takion itself. When an ORDER MODULE (not built) is present in order_module/, it hands that module the website's
commands as files and returns the module's result files; without a fresh heartbeat from the module it fetches nothing.

    python connector.py pair --server https://your-site --code ABCDEFGHJK
    python connector.py run

The device key the website issues is stored encrypted for this Windows user (DPAPI) in connector_state/.
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / "connector_state"
MONITOR = HERE.parent / "monitor" / "bin"
INTERVAL_S = 1.0
ORDERS = HERE.parent / "order_module"


class _Blob(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    buf = ctypes.create_string_buffer(data, len(data))
    source = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    crypt = ctypes.windll.crypt32
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    if not fn(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("Windows could not %s the device key" % ("protect" if protect else "read"))
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)


def check_server(url: str) -> str:
    """HTTPS only, except this computer itself (development)."""
    p = urllib.parse.urlparse(url.strip())
    if p.scheme != "https" and not (p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost")):
        raise ValueError("the server address must start with https://")
    if not p.netloc or p.username or p.password:
        raise ValueError("not a plain server address")
    return "%s://%s" % (p.scheme, p.netloc)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):          # the device key never follows a redirect to another host
        return None


def post(url: str, body: dict, key: str | None = None, opener=None) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "takion-connector"}
    if key:
        headers["X-Takion-Device"] = key
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with (opener or urllib.request.build_opener(_NoRedirect)).open(req, timeout=10) as r:
        return json.loads(r.read().decode())


def snapshot_to_send(path: Path, now_ms: float) -> dict | None:
    """The extension's snapshot, only while it is being written now (younger than 2 s)."""
    try:
        snap = json.loads(path.read_text(encoding="utf-8"))
        return snap if now_ms - float(snap["utc_ms"]) <= 2000 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_symbols(folder: Path, symbols) -> None:
    clean = [s for s in symbols if isinstance(s, str) and s.replace(".", "").isalnum() and s == s.upper()][:25]
    text = "[monitor]\nsymbols=%s\n" % ",".join(clean)
    target = folder / "monitor.ini"
    if not target.exists() or target.read_text(encoding="ascii", errors="replace") != text:
        target.write_text(text, encoding="ascii")


def module_state(folder: Path, now_ms: float) -> dict:
    """What the order module says about itself (armed.json, rewritten every second). Stale or absent = not armed."""
    try:
        s = json.loads((folder / "armed.json").read_text(encoding="utf-8"))
        if now_ms - float(s["utc_ms"]) <= 2000 and s.get("armed") is True:
            return {"order_module_armed": True, "armed_ticket": str(s.get("ticket") or "")}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"order_module_armed": False}


def relay(server: str, key: str, folder: Path, armed: bool, send=post) -> None:
    """Results out first, then (only for an armed module) new commands in. A command file is created once."""
    for f in sorted((folder / "outbox").glob("*.json")):
        send(server + "/api/takion/connector/report", json.loads(f.read_text(encoding="utf-8")), key)
        f.unlink()
    if not armed:
        return
    inbox = folder / "inbox"
    inbox.mkdir(parents=True, exist_ok=True)
    for cmd in send(server + "/api/takion/connector/commands", {}, key).get("commands") or []:
        name = str(cmd.get("id") or "")
        if not name.isalnum() or (inbox / (name + ".json")).exists() or (inbox / (name + ".done")).exists():
            continue
        tmp = inbox / (name + ".tmp")
        tmp.write_text(json.dumps(cmd), encoding="utf-8")
        tmp.replace(inbox / (name + ".json"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pair")
    p.add_argument("--server", required=True)
    p.add_argument("--code", required=True)
    sub.add_parser("run")
    a = ap.parse_args(argv)
    key_file, server_file = STATE / "device.bin", STATE / "server.txt"
    if a.cmd == "pair":
        server = check_server(a.server)
        res = post(server + "/api/takion/connector/pair", {"code": a.code})
        STATE.mkdir(exist_ok=True)
        key_file.write_bytes(_dpapi(res["device_key"].encode(), True))
        server_file.write_text(server, encoding="utf-8")
        print("Paired. Now run: python connector.py run")
        return 0
    server = check_server(server_file.read_text(encoding="utf-8"))
    key = _dpapi(key_file.read_bytes(), False).decode()
    last = ""
    while True:
        snap = snapshot_to_send(MONITOR / "takion_snapshot.json", time.time() * 1000)
        try:
            module = module_state(ORDERS, time.time() * 1000)
            if snap is None:
                state = "waiting: Takion or the monitor extension is not writing"
            else:
                res = post(server + "/api/takion/connector/snapshot", dict(snap, **module), key)
                if ORDERS.is_dir():
                    relay(server, key, ORDERS, module["order_module_armed"])
                write_symbols(MONITOR, res.get("symbols") or [])
                state = "sending"
        except urllib.error.HTTPError as e:
            if e.code == 401:
                print("The website revoked this computer. Pair again.")
                return 1
            state = "the website refused the data (HTTP %d)" % e.code
        except OSError as e:
            state = "the website cannot be reached (%s)" % type(e).__name__
        if state != last:
            print(time.strftime("%H:%M:%S"), state, flush=True)
            last = state
        time.sleep(INTERVAL_S)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
