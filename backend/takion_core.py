"""Takion monitoring, pure rules: symbol mapping, quote freshness, P&L, the close-time warning and the DRY RUN.

No network, no database, no broker call. A "snapshot" is what the read-only Takion extension wrote:

    {"v": 1, "account": "******UH", "simulation": false, "md_connected": true, "extension_entitled": true,
     "positions_readable": true, "limits": {"max_order_size": 500, ...},
     "symbols": [{"symbol": "AMZN", "bid": 250.1, "ask": 250.14, "quote_age_ms": 400,
                  "round_lot": 40, "round_lots_only": false}],
     "positions": [{"symbol": "AMZN", "shares": 10, "avg_price": 250.15, "bid": ..., "ask": ..., "quote_age_ms": ...}]}

Nothing here invents a number: a limit Takion does not give is "unknown from Takion", and a stale quote shows no
bid, ask or P&L at all.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from typing import Optional

QUOTE_MAX_AGE_MS = 3000          # a quote older than this on the laptop is not used (owner threshold until measured)
RELAY_MAX_MS = 2000              # a snapshot held longer than this before display is not used either
MAX_SYMBOLS = 3
MAX_TEST_QUANTITY = 10_000
ALERT_LEAD_MIN = 14              # red warning and alert from this many minutes before the official close
UNKNOWN = "unknown from Takion"
CLOSE_MANUALLY = "close manually in Takion"


class OrdersDisabled(RuntimeError):
    """TAKION_ORDERS_ENABLED is not true."""


class OrdersNotBuilt(RuntimeError):
    """The switch is on, but no code that reaches Takion exists."""


def orders_enabled() -> bool:
    return (os.getenv("TAKION_ORDERS_ENABLED") or "").strip().lower() == "true"


def send_order(intent: dict):
    """The only door an order would ever go through. It cannot send: it refuses while the switch is off, and
    refuses again when it is on because nothing that talks to Takion has been written or approved."""
    if not orders_enabled():
        raise OrdersDisabled("TAKION_ORDERS_ENABLED is false: no order can be sent")
    raise OrdersNotBuilt("order sending to Takion is not built")


def clean_mapping(symbols, quantity) -> tuple[list[str], int]:
    """1-3 distinct stock symbols and a whole test quantity. Raises ValueError with a plain reason."""
    if isinstance(symbols, str):
        symbols = re.split(r"[\s,;]+", symbols)
    out: list[str] = []
    for s in symbols or []:
        s = str(s).strip().upper()
        if not s:
            continue
        if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", s):
            raise ValueError("'%s' is not a stock symbol" % s[:12])
        if s not in out:
            out.append(s)
    if not out:
        raise ValueError("choose at least one symbol")
    if len(out) > MAX_SYMBOLS:
        raise ValueError("at most %d symbols at this stage" % MAX_SYMBOLS)
    if isinstance(quantity, bool) or not re.fullmatch(r"\d+", str(quantity).strip()):
        raise ValueError("quantity must be a whole number of shares")
    qty = int(str(quantity).strip())
    if not 1 <= qty <= MAX_TEST_QUANTITY:
        raise ValueError("quantity must be between 1 and %d" % MAX_TEST_QUANTITY)
    return out, qty


def _positive_int(v) -> Optional[int]:
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else None


def _price(v) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else None


def fresh_quote(row: Optional[dict], held_ms: Optional[float]) -> Optional[tuple[float, float, int]]:
    """(bid, ask, age_ms) only when the quote is valid and fresh, else None."""
    if not row or held_ms is None or held_ms < 0 or held_ms > RELAY_MAX_MS:
        return None
    bid, ask, age = _price(row.get("bid")), _price(row.get("ask")), row.get("quote_age_ms")
    if bid is None or ask is None or ask < bid:
        return None
    if not isinstance(age, (int, float)) or isinstance(age, bool) or age < 0 or age > QUOTE_MAX_AGE_MS:
        return None
    return bid, ask, int(age)


def _rows(snapshot: Optional[dict], key: str) -> list[dict]:
    v = (snapshot or {}).get(key)
    return [r for r in v if isinstance(r, dict)] if isinstance(v, list) else []


def symbol_row(snapshot: Optional[dict], symbol: str) -> Optional[dict]:
    return next((r for r in _rows(snapshot, "symbols") if r.get("symbol") == symbol), None)


def size_limits(snapshot: Optional[dict], row: Optional[dict]) -> dict:
    """Order-size limits as Takion reports them. Maximum: the account's MaxOrderSize. Minimum: the round lot, only
    when Takion marks the symbol round-lots-only. Anything else is unknown (a route may still refuse a size)."""
    limits = (snapshot or {}).get("limits") or {}
    maximum = _positive_int(limits.get("max_order_size"))
    minimum = None
    if row and row.get("round_lots_only") is True:
        minimum = _positive_int(row.get("round_lot"))
    return {"min": minimum, "max": maximum, "round_lot": _positive_int((row or {}).get("round_lot")),
            "round_lots_only": (row or {}).get("round_lots_only")}


def check_quantity(qty: int, limits: dict) -> tuple[str, str]:
    """('NO' | 'UNKNOWN' | 'YES', message)."""
    mn, mx = limits.get("min"), limits.get("max")
    if mx is not None and qty > mx:
        return "NO", "%d shares is above the account's maximum order size of %d" % (qty, mx)
    if mn is not None and qty < mn:
        return "NO", "%d shares is below the round lot of %d for this symbol" % (qty, mn)
    if mn is not None and limits.get("round_lots_only") and qty % mn:
        return "NO", "%d shares is not a multiple of the round lot %d" % (qty, mn)
    if mx is None or mn is None:
        missing = " and ".join(n for n, v in (("minimum", mn), ("maximum", mx)) if v is None)
        return "UNKNOWN", "cannot confirm: the %s size is %s (a route may still refuse it)" % (missing, UNKNOWN)
    return "YES", "%d shares is within the limits Takion reports (a route may still refuse it)" % qty


def mapping_view(symbols: list[str], qty: int, snapshot: Optional[dict], held_ms: Optional[float]) -> list[dict]:
    out = []
    for sym in symbols:
        row = symbol_row(snapshot, sym)
        q = fresh_quote(row, held_ms)
        lim = size_limits(snapshot, row)
        fit, message = check_quantity(qty, lim) if row else ("UNKNOWN", "Takion has sent nothing for this symbol")
        out.append({"symbol": sym, "quantity": qty,
                    "bid": q[0] if q else None, "ask": q[1] if q else None, "quote_age_ms": q[2] if q else None,
                    "quote_note": None if q else "no quote younger than %d s" % (QUOTE_MAX_AGE_MS // 1000),
                    "min": lim["min"] if lim["min"] is not None else UNKNOWN,
                    "max": lim["max"] if lim["max"] is not None else UNKNOWN,
                    "round_lot": lim["round_lot"], "fits": fit, "message": message})
    return out


def pnl(shares: int, avg_price: float, bid: float, ask: float) -> tuple[float, float]:
    """Strategy Trades formula on a real position: LONG marked at the bid, SHORT (negative shares) at the ask."""
    mark = bid if shares > 0 else ask
    per_share = (mark - avg_price) if shares > 0 else (avg_price - mark)
    return round(per_share * abs(shares), 2), round(per_share / avg_price * 100, 2)


def positions_view(snapshot: Optional[dict], held_ms: Optional[float]) -> list[dict]:
    out = []
    for p in _rows(snapshot, "positions"):
        shares, avg = p.get("shares"), _price(p.get("avg_price"))
        if not isinstance(shares, int) or isinstance(shares, bool) or shares == 0:
            continue
        q = fresh_quote(p, held_ms)
        profit = pct = None
        if q and avg:
            profit, pct = pnl(shares, avg, q[0], q[1])
        out.append({"symbol": p.get("symbol"), "side": "LONG" if shares > 0 else "SHORT", "shares": abs(shares),
                    "avg_price": avg, "bid": q[0] if q else None, "ask": q[1] if q else None,
                    "quote_age_ms": q[2] if q else None, "profit": profit, "profit_pct": pct,
                    "note": CLOSE_MANUALLY})
    return out


def session_environment(snapshot: Optional[dict]) -> tuple[str, str]:
    """("LIVE", "") only when the user's own Takion says the session is NOT a simulation (TD_IsSimulation false) and a
    logged-on account is reported. Anything else - simulation, unknown, an old monitor with no flag, no data - is not
    LIVE. No order of any kind may be sent unless this says LIVE."""
    if not isinstance(snapshot, dict):
        return "UNKNOWN", "nothing has been received from Takion"
    if snapshot.get("account") is None:
        return "UNKNOWN", "no account is logged on in Takion"
    sim = snapshot.get("simulation")
    if sim is True:
        return "SIMULATION", "Takion reports a simulation session"
    if sim is False:
        return "LIVE", ""
    return "UNKNOWN", "Takion did not report whether the session is a simulation"


def feed_state(snapshot: Optional[dict], held_ms: Optional[float]) -> tuple[str, str]:
    if not snapshot or held_ms is None:
        return "DOWN", "nothing has been received from Takion"
    if held_ms > 15_000:
        return "DOWN", "no data from Takion for %d s" % int(held_ms / 1000)
    if snapshot.get("md_connected") is not True:
        return "DOWN", "Takion market data is not connected"
    if snapshot.get("extension_entitled") is False:
        return "DOWN", "the extension is not entitled to market data on this account"
    if held_ms > RELAY_MAX_MS:
        return "DELAYED", "last data %d s ago" % int(held_ms / 1000)
    return "LIVE", "receiving"


def close_warning(now_et: datetime, snapshot: Optional[dict], held_ms: Optional[float]) -> Optional[dict]:
    """The red warning around the official close, or None. From ``ALERT_LEAD_MIN`` before the close: raised when a
    position is open, or when we cannot know (feed down or positions unreadable). After the close it stays only while
    Takion still reports an open position. It closes nothing."""
    import market_calendar as mc
    d = now_et.date()
    if not mc.is_trading_day(d):
        return None
    close = mc.close_datetime(d)
    start = close - timedelta(minutes=ALERT_LEAD_MIN)
    if now_et < start:
        return None
    state, why = feed_state(snapshot, held_ms)
    open_rows = positions_view(snapshot, held_ms)
    readable = bool(snapshot) and snapshot.get("positions_readable") is True and state != "DOWN"
    after = now_et >= close
    if after and not (readable and open_rows):
        return None
    if readable and not open_rows:
        return None
    if not readable:
        text = "Takion cannot be checked (%s). Check Takion now and close any open position manually." % (
            why if state == "DOWN" else "positions cannot be read")
    else:
        names = ", ".join("%s %s %d" % (r["symbol"], r["side"], r["shares"]) for r in open_rows[:6])
        text = "Open in Takion %s: %s. Close manually in Takion%s." % (
            "after the close" if after else "before the close", names, "" if after else " NOW")
    return {"level": "RED", "day": d.isoformat(), "close_et": close.strftime("%H:%M"),
            "warn_from_et": start.strftime("%H:%M"), "after_close": after, "message": text}


NOT_SENT = "never sent"


def trade_log(rows: list[dict]) -> list[dict]:
    """The recorded dry-run rows grouped per signal: what was decided, what (never) went to the broker, how the paper
    trade closed. Reads only what is recorded; there is no order, fill, stop or target to report because none is sent."""
    trades: dict = {}
    for i, r in enumerate(sorted(rows, key=lambda x: str(x.get("at") or ""))):
        key = (r.get("strategy"), r.get("trade_id")) if r.get("trade_id") is not None else ("row", i)
        t = trades.setdefault(key, {"signal_at": None, "symbol": r.get("symbol"), "side": r.get("side"),
                                    "decision": "not recorded", "reason": "not recorded", "order_sent": NOT_SENT,
                                    "fill_status": NOT_SENT, "stop_sent": NOT_SENT, "target_sent": NOT_SENT,
                                    "close_signal_at": None, "close_reason": "not recorded"})
        if r.get("signal") == "ENTRY":
            t.update(signal_at=r.get("at"), reason=r.get("detail") or "not recorded",
                     decision={"WOULD_SEND": "accepted (dry run)", "SKIPPED": "skipped"}.get(r.get("decision"), "not recorded"))
        elif r.get("signal") == "EXIT":
            t.update(close_signal_at=r.get("at"), close_reason=r.get("reason_code") or "not recorded")
    return sorted(trades.values(), key=lambda t: str(t["signal_at"] or t["close_signal_at"] or ""), reverse=True)


def dry_run_entry(event: dict, symbols: list[str], qty: int, snapshot: Optional[dict], held_ms: Optional[float],
                  at: str) -> dict:
    """What WOULD happen to one Strategy Trades signal. Never calls ``send_order``."""
    sym = str(event.get("symbol") or "").upper()
    kind = "EXIT" if event.get("type") == "EXIT" else "ENTRY"
    long = str(event.get("side") or "").upper() == "LONG"
    action = ("BUY" if long else "SELL SHORT") if kind == "ENTRY" else ("SELL" if long else "BUY TO COVER")
    row = symbol_row(snapshot, sym)
    q = fresh_quote(row, held_ms)
    out = {"at": at, "signal": kind, "symbol": sym, "side": event.get("side"), "strategy": event.get("strategy"),
           "trade_id": event.get("trade_id"), "action": action, "shares": qty, "reason_code": event.get("reason"),
           "bid": q[0] if q else None, "ask": q[1] if q else None, "quote_age_ms": q[2] if q else None,
           "dry_run": True}

    def done(decision: str, why: str) -> dict:
        return dict(out, decision=decision, detail=why)

    if sym not in symbols:
        return done("SKIPPED", "symbol is not selected in the Takion mapping")
    if kind == "EXIT":
        return done("MONITOR", "exit signal: %s (no close order exists)" % CLOSE_MANUALLY)
    state, why = feed_state(snapshot, held_ms)
    if state == "DOWN":
        return done("SKIPPED", why)
    if not q:
        return done("SKIPPED", "no quote younger than %d s" % (QUOTE_MAX_AGE_MS // 1000))
    fit, message = check_quantity(qty, size_limits(snapshot, row))
    if fit == "NO":
        return done("SKIPPED", message)
    price = q[1] if long else q[0]
    note = "would send %s %d %s limit %.2f. Nothing was sent. Not applied yet: position limit, lock, daily loss." % (
        action, qty, sym, price)
    if fit == "UNKNOWN":
        note += " Size " + message + "."
    return dict(done("WOULD_SEND", note), limit_price=price)

def setup_guide(paired: bool, snapshot: Optional[dict], held_ms: Optional[float]) -> list[dict]:
    """Read-only DLL setup guide for ONE user's Takion login (the masked account Takion reports). Each step says
    DONE, TODO or WAITING from what Takion has actually sent; nothing here asks for or stores a Takion password."""
    snap = snapshot if isinstance(snapshot, dict) else None
    state, why = feed_state(snap, held_ms)
    env, env_why = session_environment(snap)
    has_session = bool(snap) and isinstance(snap.get("session"), dict)

    def step(n, title, done, how, detail=""):
        return {"n": n, "title": title, "state": "DONE" if done else "TODO", "how": how, "detail": detail}
    return [
        step(1, "Pair this Takion login", paired,
             "Create a pairing code on this page and type it into the connector on your own computer. Never enter your Takion password here."),
        step(2, "Log in to Takion", bool(snap) and snap.get("account") is not None,
             "Open Takion and log in as usual. The account is shown masked.", (snap or {}).get("account") or ""),
        step(3, "Load the read-only monitor DLL", has_session,
             "In Takion: right-click the main bar, New Extension, then in the extension window right-click, Add, pick TakionMonitor.dll. Keep Make Auto OFF.",
             "" if has_session else "no session data received yet"),
        step(4, "Session environment confirmed", env in ("LIVE", "SIMULATION"),
             "Nothing to do: the monitor reports it. Orders are only ever possible when it says LIVE.", env + (" - " + env_why if env_why else "")),
        step(5, "Data flowing", state == "LIVE", "Wait a few seconds after loading the DLL.", why or state),
    ]

