"""Per-user Takion connections: pairing, device keys, each user's latest snapshot, the symbol map and settings.

The user logs in inside Takion on their own laptop. This server never receives a Takion password or Takion token; it
issues its OWN device key to the connector and stores only that key's SHA-256. Snapshots are held in memory, one per
user, and are shown only to that user (and, as connection status only, to an administrator).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from typing import Optional

import takion_core as core
import takion_service as svc

PAIR_TTL_S = 600
MAX_PAIR_TRIES = 20                  # wrong codes per PAIR_TTL_S window, all callers together
SYMBOL = re.compile(r"[A-Z][A-Z0-9.]{0,9}")
MAX_MAPPED = 25                      # what one monitor extension follows
LEVEL_BASIS = ("distance", "levels")
POSITION_RULE = ("one_per_symbol",)
CLOSE_ORDER = ("reprice", "market")

_lock = threading.RLock()
_codes: dict = {}                    # code -> (username, expires)
_tries: list = []
_snaps: dict = {}                    # username -> (snapshot, monotonic received, utc received)


def connector_enabled() -> bool:
    return (os.getenv("TAKION_CONNECTOR_ENABLED") or "").strip().lower() == "true"


def _path(name: str):
    return svc.STATE_DIR / name


def _load(name: str) -> dict:
    v = svc._read_json(_path(name), {})                                       # noqa: SLF001
    return v if isinstance(v, dict) else {}


def _save(name: str, data: dict) -> None:
    svc.STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = _path(name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    os.replace(tmp, _path(name))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------------------------------------ pairing
def new_pair_code(username: str) -> dict:
    with _lock:
        for c, (u, exp) in list(_codes.items()):
            if u == username or exp < time.time():
                del _codes[c]
        code = "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(10))
        _codes[code] = (username, time.time() + PAIR_TTL_S)
    return {"code": code, "expires_in_s": PAIR_TTL_S}


def pair(code: str) -> str:
    """One-time code -> a new device key (shown once). Replaces that user's earlier device."""
    with _lock:
        now = time.time()
        _tries[:] = [t for t in _tries if now - t < PAIR_TTL_S]
        if len(_tries) >= MAX_PAIR_TRIES:
            raise ValueError("too many wrong pairing codes; wait ten minutes")
        entry = _codes.pop(str(code or "").strip().upper(), None)
        if not entry or entry[1] < now:
            _tries.append(now)
            raise ValueError("pairing code is wrong or has expired")
        username, key = entry[0], secrets.token_urlsafe(32)
        all_ = _load("connectors.json")
        all_[username] = {"key_sha256": _hash(key), "paired_at": _now_iso(), "account": None, "last_data": None}
        _save("connectors.json", all_)
        _snaps.pop(username, None)
    return key


def user_of_key(key: str) -> Optional[str]:
    if not key or len(key) < 32:
        return None
    digest = _hash(key)
    for user, rec in _load("connectors.json").items():
        if secrets.compare_digest(str(rec.get("key_sha256") or ""), digest):
            return user
    return None


def disconnect(username: str) -> None:
    """Revoke the device key and forget the data. Also switches auto-trade off."""
    with _lock:
        all_ = _load("connectors.json")
        all_.pop(username, None)
        _save("connectors.json", all_)
        _snaps.pop(username, None)
        for c, (u, _e) in list(_codes.items()):
            if u == username:
                del _codes[c]
        s = settings(username)
        _save_settings(username, dict(s, auto=False))


def receive(username: str, snapshot: dict) -> None:
    if not isinstance(snapshot, dict) or snapshot.get("v") != 1 or not isinstance(snapshot.get("symbols"), list) \
            or not isinstance(snapshot.get("positions"), list):
        raise ValueError("not a Takion monitor snapshot")
    account = snapshot.get("account")
    if account is not None and not re.fullmatch(r"\*{6}[A-Za-z0-9]{0,2}", str(account)):
        raise ValueError("the account id must arrive masked")
    with _lock:
        all_ = _load("connectors.json")
        rec = all_.get(username)
        if rec is None:
            raise ValueError("not paired")
        if account:
            if rec.get("account") and rec["account"] != account:
                _snaps.pop(username, None)
                raise ValueError("a different Takion account is logged in; disconnect and pair again")
            rec["account"] = account
        rec["last_data"] = _now_iso()
        _snaps[username] = (snapshot, time.monotonic())
        _save("connectors.json", all_)


def latest(username: str) -> tuple[Optional[dict], Optional[float]]:
    with _lock:
        got = _snaps.get(username)
    return (None, None) if not got else (got[0], (time.monotonic() - got[1]) * 1000.0)


def live_accounts() -> set:
    """Masked account ids the OWNER listed as approved real accounts (env TAKION_LIVE_ACCOUNTS)."""
    return {a.strip() for a in (os.getenv("TAKION_LIVE_ACCOUNTS") or "").split(",") if a.strip()}


def status(username: str) -> dict:
    rec = _load("connectors.json").get(username)
    snap, held = latest(username)
    state, why = core.feed_state(snap, held)
    account = (rec or {}).get("account")
    return {"user": username, "paired": rec is not None, "connected": state == "LIVE", "state": state, "detail": why,
            "account": account,
            "account_type": "real (listed by the owner)" if account and account in live_accounts() else "not confirmed",
            "takion_simulation_flag": (snap or {}).get("simulation"), "last_data": (rec or {}).get("last_data")}


def paired_users() -> list[str]:
    return sorted(_load("connectors.json"))


# ------------------------------------------------------------------------------------------------ symbol map
def symbol_map() -> dict:
    return dict(_load("symbol_map.json"))


def set_mapping(symbol: str, takion_symbol: str) -> dict:
    """Owner only. An empty Takion symbol removes the row; a symbol without a row never trades."""
    sym, tk = str(symbol or "").strip().upper(), str(takion_symbol or "").strip().upper()
    if not SYMBOL.fullmatch(sym):
        raise ValueError("not a stock symbol")
    with _lock:
        m = symbol_map()
        if not tk:
            m.pop(sym, None)
        else:
            if not SYMBOL.fullmatch(tk) or len(tk) > 8:
                raise ValueError("not a Takion symbol")
            if any(v == tk and k != sym for k, v in m.items()):
                raise ValueError("%s is already mapped from another symbol" % tk)
            if sym not in m and len(m) >= MAX_MAPPED:
                raise ValueError("at most %d mapped symbols" % MAX_MAPPED)
            m[sym] = tk
        _save("symbol_map.json", m)
    return m


def follow_list(username: str) -> list[str]:
    return sorted(set(symbol_map().values()))[:MAX_MAPPED]


# ------------------------------------------------------------------------------------------------ settings
def settings(username: str) -> dict:
    s = _load("user_settings.json").get(username) or {}
    return {"auto": s.get("auto") is True, "shares": s.get("shares"), "max_positions": s.get("max_positions")}


def _save_settings(username: str, s: dict) -> None:
    all_ = _load("user_settings.json")
    all_[username] = s
    _save("user_settings.json", all_)


def _whole(v, name: str, top: int) -> Optional[int]:
    if v in (None, ""):
        return None
    if isinstance(v, bool) or not re.fullmatch(r"\d+", str(v).strip()) or not 1 <= int(v) <= top:
        raise ValueError("%s must be a whole number from 1 to %d" % (name, top))
    return int(v)


def update_settings(username: str, patch: dict) -> dict:
    with _lock:
        s = settings(username)
        if "shares" in patch:
            s["shares"] = _whole(patch["shares"], "shares", core.MAX_TEST_QUANTITY)
        if "max_positions" in patch:
            s["max_positions"] = _whole(patch["max_positions"], "position limit", 500)
        if "auto" in patch:
            if not isinstance(patch["auto"], bool):
                raise ValueError("auto must be true or false")
            if patch["auto"] and (s["shares"] is None or s["max_positions"] is None):
                raise ValueError("set shares and a position limit before switching auto-trade on")
            s["auto"] = patch["auto"]
        _save_settings(username, s)
    return s


def owner_rules() -> dict:
    r = _load("owner_rules.json")
    return {"level_basis": r.get("level_basis"), "position_rule": r.get("position_rule"),
            "close_order": r.get("close_order")}


def set_owner_rules(patch: dict) -> dict:
    """The decisions the owner has not made yet. None of them has a default."""
    allowed = {"level_basis": LEVEL_BASIS, "position_rule": POSITION_RULE, "close_order": CLOSE_ORDER}
    with _lock:
        r = owner_rules()
        for k, choices in allowed.items():
            if k in patch:
                if patch[k] not in (None, "") and patch[k] not in choices:
                    raise ValueError("%s must be one of %s" % (k, ", ".join(choices)))
                r[k] = patch[k] or None
        _save("owner_rules.json", r)
    return r
