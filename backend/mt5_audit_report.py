"""Read-only audit of one connected MT5 account: what the broker holds now, what our order log says, and where the
two disagree.

It reads. It never places, changes or closes an order, never reconciles and never writes the order log. (Opening the
user's broker session, which the read needs, records the connection check on the account row, as every read does.)
When the broker cannot be read there are NO broker numbers and nothing is compared.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Optional
from zoneinfo import ZoneInfo

import takion_core
import user_mt5_plain as plain_text

ET = ZoneInfo("America/New_York")
QUOTE_MAX_AGE_S = takion_core.QUOTE_MAX_AGE_MS / 1000.0          # the one live-quote threshold the app has: 3 s
SWEEP_BANNER = ("MT5 safety sweep does not follow early closes (backend/mt5_autotrade.py:61 and :1093, "
                "backend/user_copy_service.py:878 and :886).")
NOT_RECORDED = "not recorded"
OUTSIDE = "opened outside Trade Go US"


def quote_label(age_s: Optional[float]) -> str:
    """'live' only for an age that can be verified: present, not in the future, at most the threshold."""
    if not isinstance(age_s, (int, float)) or isinstance(age_s, bool) or not -1.0 <= age_s <= QUOTE_MAX_AGE_S:
        return "stale"
    return "live"


def _when(value) -> Optional[datetime]:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _ticket(v) -> Optional[int]:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _side(v) -> Optional[str]:
    s = str(v or "").upper()
    return "BUY" if s in ("BUY", "LONG") else "SELL" if s in ("SELL", "SHORT") else None


def record_view(open_rows: list, today) -> list:
    """Our open rows, each marked open (filled today) or leftover (filled on an earlier New York date)."""
    out = []
    for r in open_rows:
        at = _when(r.get("at"))
        day = at.astimezone(ET).date() if at else None
        out.append({"ticket": _ticket(r.get("ticket")), "symbol": r.get("symbol"),
                    "broker_symbol": r.get("broker_symbol"), "side": _side(r.get("side")) or r.get("side"),
                    "shares": r.get("shares"), "lots": r.get("volume"), "fill_price": r.get("price"),
                    "filled_at": at.astimezone(ET).isoformat(timespec="seconds") if at else None,
                    "state": "unknown date" if day is None else "leftover" if day < today else "open"})
    return sorted(out, key=lambda x: (str(x["symbol"]), x["ticket"] or 0))


def closed_view(closed_rows: list, today) -> list:
    """CLOSED rows RECORDED today (New York). The time is when our log wrote it, not necessarily the broker's fill."""
    out = []
    for r in closed_rows:
        at = _when(r.get("at"))
        if not at or at.astimezone(ET).date() != today:
            continue
        reason = str(r.get("reason") or "")
        out.append({"recorded_at": at.astimezone(ET).isoformat(timespec="seconds"), "symbol": r.get("symbol"),
                    "ticket": _ticket(r.get("ticket")), "side": r.get("side"),
                    "reason": plain_text.strip_vendor(reason) or NOT_RECORDED,
                    "price": r.get("price"), "pnl": r.get("pnl")})
    return sorted(out, key=lambda x: x["recorded_at"], reverse=True)


def log_view(rows: list) -> list:
    """The order log, newest first: what was sent or skipped, when, at what price, and why."""
    out = []
    for r in rows:
        at = _when(r.get("at"))
        out.append({"at": at.astimezone(ET).isoformat(timespec="seconds") if at else None, "event": r.get("event"),
                    "symbol": r.get("symbol"), "side": r.get("side"), "shares": r.get("shares"), "price": r.get("price"),
                    "ticket": _ticket(r.get("ticket")),
                    "reason": plain_text.strip_vendor(str(r.get("reason") or "")) or NOT_RECORDED})
    return out


def mismatches(record: list, broker: list) -> list:
    """Every disagreement between our open rows and the broker's open positions, matched by ticket."""
    ours = {r["ticket"]: r for r in record if r["ticket"] is not None}
    theirs = {_ticket(p.get("ticket")): p for p in broker if _ticket(p.get("ticket")) is not None}
    out = []
    for r in record:
        if r["ticket"] is None or r["ticket"] not in theirs:
            out.append({"kind": "IN_LOG_NOT_IN_MT5", "ticket": r["ticket"], "symbol": r["symbol"],
                        "detail": "open in our log but not in MT5"})
    for t, p in theirs.items():
        r = ours.get(t)
        if r is None:
            out.append({"kind": "IN_MT5_NOT_IN_LOG", "ticket": t, "symbol": p.get("symbol"),
                        "detail": "open in MT5 but not in our log (placed elsewhere, or our log lost it)"})
            continue
        problems = []
        if _side(r["side"]) and _side(p.get("type")) and _side(r["side"]) != _side(p.get("type")):
            problems.append("side: log %s, MT5 %s" % (_side(r["side"]), _side(p.get("type"))))
        lots, held = r.get("lots"), p.get("volume")
        if isinstance(lots, (int, float)) and isinstance(held, (int, float)) and abs(lots - held) > 1e-6:
            problems.append("lots: log %g, MT5 %g" % (lots, held))
        if r.get("broker_symbol") and p.get("symbol") and r["broker_symbol"] != p.get("symbol"):
            problems.append("symbol: log %s, MT5 %s" % (r["broker_symbol"], p.get("symbol")))
        if problems:
            out.append({"kind": "DETAILS_DIFFER", "ticket": t, "symbol": p.get("symbol"),
                        "detail": "; ".join(problems)})
    return out


def broker_view(positions: list, quotes: dict, ours: frozenset = frozenset()) -> list:
    out = []
    for p in positions:
        q = quotes.get(p.get("symbol")) or {}
        got = q.get("ok") is True
        age = q.get("age_s") if got else None
        out.append({"ticket": _ticket(p.get("ticket")), "symbol": p.get("symbol"),
                    "side": _side(p.get("type")) or p.get("type"), "lots": p.get("volume"),
                    "open_price": p.get("price_open"), "pnl": p.get("profit"),
                    "stop": p.get("sl") or None, "target": p.get("tp") or None,
                    "origin": "Trade Go US" if _ticket(p.get("ticket")) in ours else OUTSIDE,
                    "bid": q.get("bid") if got else None, "ask": q.get("ask") if got else None,
                    "quote_age_s": round(age, 1) if isinstance(age, (int, float)) else None,
                    "quote": quote_label(age) if got else "no quote"})
    return out


def assemble(open_rows: list, closed_rows: list, broker_read: dict, quotes: dict, now: datetime) -> dict:
    """Pure: the report from the log rows and the broker's answer ({"ok", "positions"} or {"ok": False, ...})."""
    today = now.astimezone(ET).date()
    record = record_view(open_rows, today)
    ok = broker_read.get("ok") is True and isinstance(broker_read.get("positions"), list)
    report = {"status": "OK", "banner": SWEEP_BANNER, "read_at": now.astimezone(ET).isoformat(timespec="seconds"),
              "quote_max_age_s": QUOTE_MAX_AGE_S, "record": record, "closed_today": closed_view(closed_rows, today),
              "broker_ok": ok}
    if not ok:
        why = plain_text.strip_vendor(broker_read.get("detail") or broker_read.get("reason") or "no answer")
        return dict(report, broker_warning="MT5 could not be read: %s. No broker numbers are shown and nothing has "
                    "been compared." % why[:200], positions=None, mismatches=None)
    ours = frozenset(r["ticket"] for r in record if r["ticket"] is not None)
    return dict(report, broker_warning=None, positions=broker_view(broker_read["positions"], quotes, ours),
                mismatches=mismatches(record, broker_read["positions"]))


def _closed_rows(username: str) -> list:
    from sqlalchemy import text
    import user_mt5_store as store
    from database import SessionLocal
    db = SessionLocal()
    try:
        rows = db.execute(text(
            "SELECT at, symbol, side, price, pnl, ticket, reason FROM %s WHERE username = :u AND event = 'CLOSED'"
            " ORDER BY at DESC LIMIT 500" % store.ORDERS_TABLE), {"u": username}).mappings().all()
    finally:
        db.rollback()
        db.close()
    return [dict(r) for r in rows]


def accounts() -> list:
    """[(username, login)] of connected accounts. The login is shown to the operator only."""
    import user_mt5_store as store
    out = []
    for a in store.all_accounts():
        creds = store.secret_of(a["username"])
        if creds:
            out.append((a["username"], str(creds[0])))
    return out


def user_report(username: str) -> dict:
    """The same live view and log for ONE signed-in user's own account. Reasons in plain words; no code references."""
    found = dict(accounts())
    if username not in found:
        return {"status": "NO_ACCOUNT", "detail": "no MT5 account is connected"}
    out = report(found[username])
    if out.get("status") != "OK":
        return {"status": out.get("status"), "detail": "the report cannot be read"}
    import user_mt5_store as store
    for key in ("banner", "accounts"):
        out.pop(key, None)
    out["login"] = "****" + str(out["login"])[-2:]
    out["log"] = [dict(r, reason=plain_text.plain(o.get("reason"), o.get("event")) or NOT_RECORDED)
                  for r, o in zip(out["log"], store.orders_of(username, 100))]
    for c in out["closed_today"]:
        c["reason"] = plain_text.plain(c["reason"], "CLOSED") or NOT_RECORDED
    return out


def report(login: str = "") -> dict:
    found = accounts()
    logins = [l for _u, l in found]
    if not login and len(found) == 1:
        login = logins[0]
    match = [u for u, l in found if l == str(login).strip()]
    if len(match) != 1:
        return {"status": "CHOOSE_ACCOUNT", "banner": SWEEP_BANNER, "accounts": logins,
                "detail": "choose one connected account" if not login else "no single connected account %s" % login}
    username = match[0]
    import mt5_bridge as bridge
    import user_mt5_service as usvc
    import user_mt5_store as store
    quotes: dict = {}
    try:
        token, err = usvc.session_for(username)
        read = err if err else bridge.positions(token=token, strict_token=True)
        if read.get("ok"):
            deadline = time.time() + 20.0
            for sym in sorted({p.get("symbol") for p in read["positions"] if p.get("symbol")}):
                if time.time() > deadline:
                    break                                           # the rest show "no quote", never an old number
                quotes[sym] = bridge.tick(sym, token=token, strict_token=True)
    except Exception as exc:  # noqa: BLE001 - a broker fault is a warning on the page, never a blank page
        read = {"ok": False, "reason": type(exc).__name__}
    out = assemble(store.open_tickets(username), _closed_rows(username), read, quotes, datetime.now(timezone.utc))
    st = store.settings_of(username)
    switches = {k: st.get(k) for k in ("auto_copy", "enabled", "admin_paused", "shares", "max_positions", "daily_loss_pct")}
    return dict(out, login=str(login).strip(), accounts=logins, switches=switches,
                log=log_view(store.orders_of(username, 100)))
