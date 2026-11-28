"""Takion monitoring state: the mapping, the latest snapshot, the dry-run log and the close-time alert.

Files live in ``backend/takion_state/`` (not the database): mapping.json and dryrun.jsonl. The latest snapshot is
kept in memory only. There is no order code here; see ``takion_core.send_order``.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import takion_core as core

ET = ZoneInfo("America/New_York")
STATE_DIR = Path(__file__).resolve().parent / "takion_state"
LOG_LIMIT = 500
WATCH_POLL_S = 5.0

_lock = threading.RLock()
_snapshot: dict = {"data": None, "received": None, "by": None}
_alerted: dict = {"day": None}
_watch: Optional[threading.Thread] = None

try:
    import app_logging as _al
    _log = _al.file_logger("takion")
except Exception:  # noqa: BLE001
    import logging
    _log = logging.getLogger("takion")


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def mapping() -> dict:
    m = _read_json(STATE_DIR / "mapping.json", {})
    return {"owner": m.get("owner"), "symbols": m.get("symbols") or [], "quantity": m.get("quantity") or 10,
            "monitor": bool(m.get("monitor"))}


def save_mapping(owner: str, symbols, quantity, monitor: bool) -> dict:
    syms, qty = core.clean_mapping(symbols, quantity)
    with _lock:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = STATE_DIR / "mapping.json.tmp"
        tmp.write_text(json.dumps({"owner": owner, "symbols": syms, "quantity": qty, "monitor": bool(monitor)}),
                       encoding="utf-8")
        os.replace(tmp, STATE_DIR / "mapping.json")
    return mapping()


def receive_snapshot(data: dict, by: str) -> None:
    if not isinstance(data, dict) or data.get("v") != 1 or not isinstance(data.get("symbols"), list) \
            or not isinstance(data.get("positions"), list):
        raise ValueError("not a Takion monitor snapshot")
    with _lock:
        _snapshot.update(data=data, received=time.monotonic(), by=by)


def latest() -> tuple[Optional[dict], Optional[float]]:
    """(snapshot, milliseconds since the server received it)."""
    with _lock:
        if _snapshot["data"] is None:
            return None, None
        return _snapshot["data"], (time.monotonic() - _snapshot["received"]) * 1000.0


def append_log(row: dict) -> None:
    with _lock:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        with open(STATE_DIR / "dryrun.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")


def read_log(user: Optional[str] = None, limit: int = 100) -> list[dict]:
    """Newest first. ``user`` restricts to that user's own rows."""
    try:
        lines = (STATE_DIR / "dryrun.jsonl").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in reversed(lines):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if user is None or r.get("user") == user:
            out.append(r)
        if len(out) >= min(limit, LOG_LIMIT):
            break
    return out


def on_paper_event(ev: dict) -> None:
    """Listener on the paper tracker's ENTRY / EXIT events. Writes a DRY RUN row; sends nothing. Never raises."""
    try:
        import takion_trading                       # per-user rules; refuses every order while no adapter exists
        takion_trading.on_paper_event(ev)
    except Exception:  # noqa: BLE001
        _log.exception("takion trading hook failed")
    try:
        m = mapping()
        if not m["monitor"] or not m["owner"] or not m["symbols"]:
            return
        snap, held = latest()
        row = core.dry_run_entry(ev, m["symbols"], m["quantity"], snap, held,
                                 datetime.now(ET).isoformat(timespec="seconds"))
        append_log(dict(row, user=m["owner"]))
    except Exception:  # noqa: BLE001 - monitoring must never disturb the tracker
        _log.exception("takion dry run failed for %s", ev.get("symbol"))


def view(username: str) -> dict:
    m = mapping()
    snap, held = latest()
    state, why = core.feed_state(snap, held)
    return {"status": "OK", "orders_enabled": core.orders_enabled(), "order_code": "NOT BUILT",
            "quote_max_age_s": core.QUOTE_MAX_AGE_MS / 1000, "relay_max_s": core.RELAY_MAX_MS / 1000,
            "alert_lead_min": core.ALERT_LEAD_MIN, "mapping": m,
            "feed": {"state": state, "detail": why, "held_ms": None if held is None else int(held),
                     "account": (snap or {}).get("account"), "simulation": (snap or {}).get("simulation")},
            "limits": (snap or {}).get("limits"),
            "symbols": core.mapping_view(m["symbols"], m["quantity"], snap, held),
            "positions": core.positions_view(snap, held),
            "positions_readable": bool(snap) and snap.get("positions_readable") is True and state != "DOWN",
            "warning": core.close_warning(datetime.now(ET), snap, held) if m["monitor"] else None,
            "close_button": "not built: " + core.CLOSE_MANUALLY,
            "log": read_log(username),
            "trades": core.trade_log(read_log(None, LOG_LIMIT))}


def _notify(text: str) -> None:
    url = (os.getenv("TAKION_ALERT_WEBHOOK_URL") or "").strip()
    if not url:
        return
    req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "monitor"})
    with urllib.request.urlopen(req, timeout=10):
        pass


def alert_tick(now_et: Optional[datetime] = None) -> Optional[str]:
    """Raise the close-time alert once per day (again after the close if still open). It closes nothing."""
    if not mapping()["monitor"]:
        return None
    snap, held = latest()
    w = core.close_warning(now_et or datetime.now(ET), snap, held)
    if not w:
        return None
    key = (w["day"], w["after_close"])
    if _alerted["day"] == key:
        return None
    text = "TAKION CLOSE ALERT %s (close %s ET): %s" % (w["day"], w["close_et"], w["message"])
    _log.error(text)
    _alerted["day"] = key                      # logged; a webhook failure is reported but not repeated every 30 s
    try:
        _notify(text)
    except Exception:  # noqa: BLE001
        _log.exception("takion alert webhook failed")
    return text


def _loop() -> None:
    while True:
        try:
            alert_tick()
        except Exception:  # noqa: BLE001
            _log.exception("takion alert check failed")
        try:
            import takion_trading
            takion_trading.watch_tick()
        except Exception:  # noqa: BLE001
            _log.exception("takion position watch failed")
        time.sleep(WATCH_POLL_S)


def start_watch() -> None:
    global _watch
    if _watch and _watch.is_alive():
        return
    _watch = threading.Thread(target=_loop, name="takion-close-watch", daemon=True)
    _watch.start()
