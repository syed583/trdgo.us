"""Per-user Takion connections: pairing, device keys, each user's latest snapshot, the symbol map and settings.

The user logs in inside Takion on their own laptop. This server never receives a Takion password or Takion token; it
issues its OWN device key to the connector and stores only that key's SHA-256. Snapshots are held in memory, one per
user.

QUOTES come from exactly one place, the SHARED DATA ACCOUNT (the connector of the user named in TAKION_FEED_USER,
logged in to the masked account TAKION_FEED_ACCOUNT, only while TAKION_SHARED_FEED_ENABLED=true). That feed is shown
to every signed-in user and prices every order. Every OTHER connector's quotes are dropped on arrival, so a user's own
data can never price or be shown to anyone. A user's account data (positions, limits) is shown only to that user.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from datetime import date, datetime, timezone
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
        if username != feed_user():
            snapshot = _without_quotes(snapshot)             # only the shared data account may supply a price
        rec["last_data"] = _now_iso()
        _snaps[username] = (snapshot, time.monotonic())
        _save("connectors.json", all_)


def latest(username: str) -> tuple[Optional[dict], Optional[float]]:
    with _lock:
        got = _snaps.get(username)
    return (None, None) if not got else (got[0], (time.monotonic() - got[1]) * 1000.0)


# ------------------------------------------------------------------------------------------------ the shared feed
FEED_MAX_AGE_MS = core.QUOTE_MAX_AGE_MS            # TOTAL age: at the data laptop plus the time held here
QUOTE_FIELDS = ("bid", "ask", "quote_age_ms", "quote_utc_ms")


def _without_quotes(snapshot: dict) -> dict:
    def strip(rows):
        return [{k: v for k, v in r.items() if k not in QUOTE_FIELDS} for r in rows if isinstance(r, dict)]
    return dict(snapshot, symbols=strip(snapshot["symbols"]), positions=strip(snapshot["positions"]))


def feed_enabled() -> bool:
    return (os.getenv("TAKION_SHARED_FEED_ENABLED") or "").strip().lower() == "true"


def feed_user() -> Optional[str]:
    return (os.getenv("TAKION_FEED_USER") or "").strip() or None


def feed_account() -> Optional[str]:
    return (os.getenv("TAKION_FEED_ACCOUNT") or "").strip() or None


def feed_snapshot() -> tuple[Optional[dict], Optional[float], str]:
    """(snapshot, held_ms, "") from the shared data account, or (None, None, why)."""
    if not feed_enabled():
        return None, None, "the shared data feed is switched off"
    user, account = feed_user(), feed_account()
    if not user or not account:
        return None, None, "the shared data account is not configured"
    snap, held = latest(user)
    if snap is None:
        return None, None, "nothing has been received from the shared data account"
    if snap.get("account") != account:
        return None, None, "the data connector is logged in to a different account"
    state, why = core.feed_state(snap, held)
    if state == "DOWN":
        return None, None, why
    return snap, held, ""


def feed_row(symbol: str) -> tuple[dict, Optional[tuple]]:
    """(the feed's row for a Takion symbol, (bid, ask, total_age_ms) when it is fresh else None)."""
    snap, held, _why = feed_snapshot()
    row = core.symbol_row(snap, symbol) or {}
    q = core.fresh_quote(row, held)
    if not q or q[2] + held > FEED_MAX_AGE_MS:
        return row, None
    return row, (q[0], q[1], int(q[2] + held))


def is_data_account(username: str) -> bool:
    """The shared data account supplies quotes only; neither its user nor its account may ever trade."""
    account = (_load("connectors.json").get(username) or {}).get("account")
    return username == feed_user() or (account is not None and account == feed_account())


# ------------------------------------------------------------------------------------------------ live approvals
FIRST_RUN_MAX_SHARES = 10


def approvals() -> list[dict]:
    return list(_load("approvals.json").get("approvals") or [])


def add_approval(user: str, account: str, symbol: str, quantity, day: str, by: str) -> dict:
    """The owner's written approval of a live run, recorded: account, symbol, quantity and date. First run only:
    at most 10 shares, one symbol, one day, one entry."""
    rec = _load("connectors.json").get(str(user or ""))
    sym = str(symbol or "").strip().upper()
    if not rec or not rec.get("account") or rec["account"] != account:
        raise ValueError("that user is not paired with that account")
    if is_data_account(user):
        raise ValueError("the shared data account is for quotes only and cannot be approved to trade")
    if not SYMBOL.fullmatch(sym) or sym not in symbol_map():
        raise ValueError("the symbol must be mapped first")
    qty = _whole(quantity, "quantity", FIRST_RUN_MAX_SHARES)
    if qty is None:
        raise ValueError("quantity is required")
    try:
        date.fromisoformat(str(day))
    except ValueError:
        raise ValueError("date must be YYYY-MM-DD")
    row = {"user": user, "account": account, "symbol": sym, "quantity": qty, "date": str(day), "recorded_by": by,
           "recorded_at": _now_iso()}
    with _lock:
        _save("approvals.json", {"approvals": [a for a in approvals() if a["user"] != user] + [row]})
    return row


def remove_approval(user: str) -> None:
    with _lock:
        _save("approvals.json", {"approvals": [a for a in approvals() if a["user"] != user]})


def approval_for(user: str, day: str) -> Optional[dict]:
    account = (_load("connectors.json").get(user) or {}).get("account")
    return next((a for a in approvals() if a["user"] == user and a["account"] == account and a["date"] == day), None)


# ------------------------------------------------------------------------------------------------ signed arming
def _arm_key() -> Optional[bytes]:
    k = (os.getenv("TAKION_ARM_KEY") or "").strip()
    return k.encode("utf-8") if len(k) >= 32 else None


def _signature(row: dict, key: bytes) -> str:
    body = json.dumps({k: row[k] for k in ("user", "account", "symbol", "quantity", "date", "approval", "armed_by", "armed_at")},
                      sort_keys=True, separators=(",", ":"))
    return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()


def arming_phrase(approval: dict) -> str:
    return "ARM %s %s %d %s" % (approval["account"], approval["symbol"], approval["quantity"], approval["date"])


def armings() -> list[dict]:
    return list(_load("armings.json").get("armings") or [])


def arm(user: str, day: str, phrase: str, by: str) -> dict:
    """The owner's signed arming of one approved run. The exact sentence naming account, symbol, quantity and date
    must be typed. Signed with TAKION_ARM_KEY, so a row edited on disk is not accepted."""
    key = _arm_key()
    if not key:
        raise ValueError("TAKION_ARM_KEY is not set (32 characters or more)")
    approval = approval_for(user, day)
    if not approval:
        raise ValueError("no written approval is recorded for this user and date")
    if str(phrase or "").strip() != arming_phrase(approval):
        raise ValueError("type exactly: %s" % arming_phrase(approval))
    row = {k: approval[k] for k in ("user", "account", "symbol", "quantity", "date")}
    row.update(approval=approval["recorded_at"], armed_by=by, armed_at=_now_iso())
    row["signature"] = _signature(row, key)
    with _lock:
        _save("armings.json", {"armings": [a for a in armings() if a["user"] != user] + [row]})
    return row


def disarm(user: str) -> None:
    with _lock:
        _save("armings.json", {"armings": [a for a in armings() if a["user"] != user]})


def ticket_of(row: dict) -> str:
    return str(row.get("signature") or "")[:16]


def arming_for(user: str, day: Optional[str] = None, ticket: Optional[str] = None) -> Optional[dict]:
    """A valid signed arming: for a NEW entry the one for ``day`` that still matches the recorded approval; for a close,
    the one (``ticket``) the trade was opened under, as long as the owner has not withdrawn it."""
    key = _arm_key()
    if not key:
        return None
    for a in armings():
        try:
            if a["user"] != user or not hmac.compare_digest(a["signature"], _signature(a, key)):
                continue
        except (KeyError, TypeError):
            continue
        if a["account"] != (_load("connectors.json").get(user) or {}).get("account"):
            continue
        if ticket is not None:
            if ticket_of(a) == ticket:
                return a
            continue
        ap = approval_for(user, day or "")
        if ap and a["date"] == day and a["approval"] == ap["recorded_at"]:
            return a
    return None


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
            "takion_simulation_flag": (snap or {}).get("simulation"), "last_data": (rec or {}).get("last_data"),
            "setup_guide": core.setup_guide(rec is not None, snap, held)}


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
    """Only the data connector is asked to follow the mapped symbols; the others supply no quotes."""
    return sorted(set(symbol_map().values()))[:MAX_MAPPED] if username == feed_user() else []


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
