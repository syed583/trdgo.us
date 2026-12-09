"""Takion auto-trading rules: the gates, the entry, the exits, the monitor rows.

NOTHING HERE CAN REACH TAKION. Orders go through ``BROKER``, an object with ``place_entry``, ``close`` and
``move_stop``. In this build ``BROKER`` is None: no adapter that talks to Takion exists, so every signal ends as a
logged refusal. Tests put a fake in its place to prove the rules. The exit rules are Strategy Trades' own functions
(``demo_trade_service``), called and not changed.

Every price comes from the SHARED DATA FEED (takion_connect.feed_row); a user's own connector supplies positions and
limits only. Every order needs ALL of: TAKION_ORDERS_ENABLED, the owner's live approval for that account, the user's
own switch, the user's order module reporting that it is armed, and an adapter. That includes CLOSING orders (the owner's rule "trades go out only when both are on"): when a switch
is off, an exit that falls due raises a red warning to close by hand instead.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import date, datetime
from types import SimpleNamespace
from typing import Optional

import demo_trade_service as dts
import paper_only
import takion_connect as connect
import takion_core as core
import takion_sender as sender
import takion_service as svc

ET = svc.ET
# The order sender (takion_sender.QueueBroker) is attached only while TAKION_SENDER_ENABLED=true; otherwise None and
# nothing is queued. The module on the user's PC that would call Takion is not built.
BROKER = sender.QueueBroker() if sender.enabled() else None
CLOSE_RETRY_S = 5.0
OPEN_STATES = ("SENDING", "UNKNOWN", "OPEN", "CLOSING", "CLOSE_FAILED", "CLOSE_UNKNOWN")
OUTSIDE = "opened outside Trade Go US"
FILL_GRACE_S = 120.0                   # a fresh fill may not yet be in the position list
_lock = threading.RLock()
_alerted: set = set()


def live_approved(account: Optional[str]) -> bool:
    return (os.getenv("TAKION_LIVE_APPROVED") or "").strip().lower() == "true" and bool(account) \
        and account in connect.live_accounts()


def trades() -> list[dict]:
    return list(connect._load("trades.json").get("trades") or [])               # noqa: SLF001


def _put(trade: dict) -> None:
    rows = [t for t in trades() if t["key"] != trade["key"]]
    connect._save("trades.json", {"trades": rows + [trade]})                    # noqa: SLF001


def _log(username: str, event: str, trade_or_symbol, detail: str, now: datetime, **extra) -> None:
    sym = trade_or_symbol if isinstance(trade_or_symbol, str) else trade_or_symbol.get("symbol")
    svc.append_log(dict({"at": now.astimezone(ET).isoformat(timespec="seconds"), "user": username, "signal": event,
                         "symbol": sym, "decision": event, "detail": detail}, **extra))


def _warn(trade: dict, text: str, now: datetime) -> None:
    """Red warning on the trade (the user's page) and one alert per trade and text to the owner."""
    trade["warning"] = text
    key = (trade["key"], text)
    if key in _alerted:
        return
    _alerted.add(key)
    message = "TAKION %s %s (%s): %s" % (trade["user"], trade["symbol"], trade["status"], text)
    svc._log.error(message)                                                     # noqa: SLF001
    _log(trade["user"], "WARNING", trade, text, now)
    try:
        svc._notify(message)                                                    # noqa: SLF001
    except Exception:  # noqa: BLE001
        svc._log.exception("takion warning webhook failed")                     # noqa: SLF001


# ------------------------------------------------------------------------------------------------ gates
def send_blockers(username: str, now: Optional[datetime] = None, ticket: Optional[str] = None) -> list[str]:
    """Why NO order (entry or exit) may be sent for this user. Empty = allowed. ``ticket``: for a close, the signed
    arming the trade was opened under (an entry needs today's)."""
    out = []
    if not core.orders_enabled():
        out.append("the global order switch (TAKION_ORDERS_ENABLED) is off")
    if not live_approved(connect.status(username)["account"]):
        out.append("the owner has not approved live running for this account")
    if not connect.settings(username)["auto"]:
        out.append("auto-trade is off for this user")
    if connect.is_data_account(username):
        out.append("this is the shared data account: quotes only, it never trades")
    day = (now or datetime.now(ET)).astimezone(ET).date().isoformat()
    if ticket is None and not connect.approval_for(username, day):
        out.append("no written approval is recorded for this user, account and date")
    arming = connect.arming_for(username, day, ticket)
    if not arming:
        out.append("no signed arming by the owner for this run")
    own, own_held = connect.latest(username)
    if not own or own.get("order_module_armed") is not True or core.feed_state(own, own_held)[0] != "LIVE" \
            or (arming and own.get("armed_ticket") != connect.ticket_of(arming)):
        out.append("the order module on the user's computer is not armed")
    env, env_why = core.session_environment(own)
    if env != "LIVE":
        out.append("the Takion session is not confirmed LIVE (%s: %s)" % (env, env_why))
    if BROKER is None:
        out.append("order sending to Takion is not built")
    return out


def entry_blockers(username: str, now: Optional[datetime] = None) -> list[str]:
    out = send_blockers(username, now)
    rules, s = connect.owner_rules(), connect.settings(username)
    missing = [k for k, v in rules.items() if not v]
    if missing:
        out.append("owner decisions not made: %s" % ", ".join(missing))
    if not s["shares"] or not s["max_positions"]:
        out.append("shares or position limit not set")
    snap, held = connect.latest(username)
    state, why = core.feed_state(snap, held)
    if state != "LIVE":
        out.append("the user's Takion connection is not live: %s" % why)
    elif snap.get("positions_readable") is not True:
        out.append("Takion positions cannot be read")
    _snap, _held_ms, feed_why = connect.feed_snapshot()
    if feed_why:
        out.append("shared quotes unavailable: %s" % feed_why)
    return out


def _held(snapshot: Optional[dict], symbol: str) -> int:
    return sum(p["shares"] for p in core._rows(snapshot, "positions")           # noqa: SLF001
               if p.get("symbol") == symbol and isinstance(p.get("shares"), int))


# ------------------------------------------------------------------------------------------------ entry
def levels(side: str, price: float, event: dict, basis: str) -> Optional[tuple[float, float]]:
    """(stop, target) for the user's order from the paper signal's levels, or None when they cannot be used."""
    entry, stop, target = event.get("entry"), event.get("stop"), event.get("target")
    if not all(isinstance(v, (int, float)) and v > 0 for v in (entry, stop, target)):
        return None
    sign = 1 if side == "LONG" else -1
    if basis == "distance":
        stop, target = price - sign * abs(entry - stop), price + sign * abs(target - entry)
    if not (stop > 0 and (stop - price) * sign < 0 < (target - price) * sign):
        return None
    return round(stop, 4), round(target, 4)


def enter(username: str, event: dict, now: datetime) -> str:
    """Try one ENTRY signal for one user. Returns the outcome word; everything is logged."""
    symbol = str(event.get("symbol") or "").upper()
    side = "LONG" if str(event.get("side")).upper() == "LONG" else "SHORT"
    key = "%s|%s|%s" % (username, event.get("strategy"), event.get("trade_id"))

    def skip(why: str) -> str:
        _log(username, "SKIPPED", symbol, why, now, side=side, trade_id=event.get("trade_id"),
             strategy=event.get("strategy"))
        return "SKIPPED"

    with _lock:
        if any(t["key"] == key for t in trades()):
            return "DUPLICATE"
        why = entry_blockers(username, now)
        if why:
            return skip("; ".join(why))
        if paper_only.is_paper_only(symbol):
            return skip(paper_only.skip_note(symbol, "Takion entry"))
        takion_symbol = connect.symbol_map().get(symbol)
        if not takion_symbol:
            return skip("%s has no Takion mapping" % symbol)
        approval = connect.approval_for(username, now.astimezone(ET).date().isoformat())
        if not approval:
            return skip("no written approval is recorded for this user, account and date")
        if approval["symbol"] != symbol:
            return skip("the approval for today is for %s only" % approval["symbol"])
        if any(t["user"] == username and t.get("approval") == approval["recorded_at"]
               and t["status"] != "REJECTED" for t in trades()):
            return skip("the approved first run (one entry) has already been used")
        if connect.settings(username)["shares"] > min(approval["quantity"], connect.FIRST_RUN_MAX_SHARES):
            return skip("shares %d exceed the approved quantity %d" % (
                connect.settings(username)["shares"], approval["quantity"]))
        snap, _held_ms = connect.latest(username)
        row, quote = connect.feed_row(takion_symbol)
        if not quote:
            return skip("quote is stale (older than %d s) or missing" % (core.QUOTE_MAX_AGE_MS // 1000))
        mine = [t for t in trades() if t["user"] == username and t["status"] in OPEN_STATES]
        if any(t["takion_symbol"] == takion_symbol for t in mine):
            return skip("an order or position of ours is already open or unresolved in this symbol")
        if _held(snap, takion_symbol) != 0:
            return skip("Takion already holds this symbol (opened outside this trade)")
        exposed = {p.get("symbol") for p in core._rows(snap, "positions") if p.get("shares")}   # noqa: SLF001
        exposed |= {t["takion_symbol"] for t in mine}
        s = connect.settings(username)
        if len(exposed) >= s["max_positions"]:
            return skip("position limit reached (%d of %d)" % (len(exposed), s["max_positions"]))
        fit, message = core.check_quantity(s["shares"], core.size_limits(snap, row))
        if fit == "NO":
            return skip(message)
        bid, ask, _age = quote
        price = ask if side == "LONG" else bid
        lv = levels(side, price, event, connect.owner_rules()["level_basis"])
        if not lv:
            return skip("stop or target is missing or on the wrong side of the entry price")
        trade = {"key": key, "user": username, "trade_id": event.get("trade_id"), "strategy": event.get("strategy"),
                 "symbol": symbol, "takion_symbol": takion_symbol, "side": side, "shares": s["shares"],
                 "session": now.astimezone(ET).date().isoformat(), "entry_bid": bid, "entry_ask": ask,
                 "limit_price": price, "entry_price": None, "stop": lv[0], "target": lv[1],
                 "score_at_entry": event.get("score"), "status": "SENDING", "warning": None, "close_reason": None,
                 "close_try": 0.0, "approval": approval["recorded_at"], "command": None, "protected": False,
                 "exit_due": None, "arm_ticket": connect.ticket_of(
                     connect.arming_for(username, now.astimezone(ET).date().isoformat()))}
        _put(trade)                                      # durable BEFORE the broker is asked: never sent twice
        _log(username, "ORDER_SENT", trade, "%s %d at %.2f, stop %.2f, target %.2f" % (
            side, trade["shares"], price, lv[0], lv[1]), now, bid=bid, ask=ask, trade_id=trade["trade_id"])
        try:
            res = BROKER.place_entry(username, dict(trade))
        except Exception as exc:  # noqa: BLE001 - no answer is UNKNOWN, never "not sent"
            res = {"status": "UNKNOWN", "detail": type(exc).__name__}
        return _entry_result(trade, res, now)


def _entry_result(trade: dict, res: dict, now: datetime) -> str:
    status = res.get("status")
    filled = res.get("filled") or 0
    if status == "PENDING":
        trade.update(status="SENDING", command=res.get("command"))
    elif status == "CANCELLED":
        trade["status"] = "CANCELLED"
        _log(trade["user"], "CANCELLED", trade, str(res.get("detail") or "not sent"), now, **_prices(trade))
    elif status in ("FILLED", "PARTIAL") and filled > 0 and res.get("price"):
        trade.update(status="OPEN", shares=filled, entry_price=res["price"], opened_epoch=time.time(),
                     protected=res.get("protected") is True)
        if connect.owner_rules()["level_basis"] == "distance":      # the same distance from the REAL fill
            shift = res["price"] - trade["limit_price"]
            trade.update(stop=round(trade["stop"] + shift, 4), target=round(trade["target"] + shift, 4))
        _log(trade["user"], "FILLED" if status == "FILLED" else "PARTLY_FILLED", trade,
             "filled %d at %.4f" % (filled, res["price"]), now, price=res["price"], **_prices(trade))
        if res.get("protected") is not True:
            _warn(trade, "the broker did not confirm a resting stop and target: only this software watches them", now)
    elif status == "REJECTED":
        trade["status"] = "REJECTED"
        _log(trade["user"], "REJECTED", trade, str(res.get("detail") or "refused"), now, **_prices(trade))
        _warn(trade, "the entry was rejected: %s" % (res.get("detail") or "no reason given"), now)
    else:
        trade["status"] = "UNKNOWN"
        _warn(trade, "entry result unknown: check Takion. It will not be sent again", now)
    _put(trade)
    return trade["status"]


# ------------------------------------------------------------------------------------------------ exits
def close(trade: dict, reason: str, now: datetime) -> str:
    """Send (or retry) one closing order for our own shares only."""
    if trade["status"] not in ("OPEN", "CLOSE_FAILED"):
        return trade["status"]
    trade["close_reason"] = reason
    why = send_blockers(trade["user"], now, trade.get("arm_ticket"))
    snap, held_ms = connect.latest(trade["user"])
    if core.feed_state(snap, held_ms)[0] != "LIVE" or snap.get("positions_readable") is not True:
        why.append("Takion cannot be read")
    _row, quote = connect.feed_row(trade["takion_symbol"])
    if not quote:
        why.append("no fresh quote")
    sign = 1 if trade["side"] == "LONG" else -1
    held = _held(snap, trade["takion_symbol"])
    if not why and held * sign <= 0:
        why.append("Takion holds no %s position in this symbol" % trade["side"])
    if why:
        trade["status"] = "CLOSE_FAILED"
        _warn(trade, "%s due but the close cannot be sent (%s). CLOSE MANUALLY IN TAKION" % (reason, "; ".join(why)), now)
        _put(trade)
        return trade["status"]
    if time.time() - trade.get("close_try", 0.0) < CLOSE_RETRY_S:
        return trade["status"]
    quantity = min(trade["shares"], abs(held))
    price = quote[0] if sign > 0 else quote[1]
    trade.update(status="CLOSING", close_try=time.time())
    _put(trade)
    _log(trade["user"], "CLOSE_SENT", trade, "%s: %d at %.2f" % (reason, quantity, price), now,
         bid=quote[0], ask=quote[1], reason_code=reason)
    trade["close_quantity"] = quantity
    try:
        res = BROKER.close(trade["user"], dict(trade, close_quantity=quantity, close_price=price,
                                               close_order=connect.owner_rules()["close_order"]))
    except Exception as exc:  # noqa: BLE001
        res = {"status": "UNKNOWN", "detail": type(exc).__name__}
    return _close_result(trade, res, quantity, reason, now)


def _prices(trade: dict) -> dict:
    """The shared feed's bid / ask right now, for the log."""
    _row, q = connect.feed_row(trade["takion_symbol"])
    return {"bid": q[0] if q else None, "ask": q[1] if q else None}


def _close_result(trade: dict, res: dict, quantity: int, reason: str, now: datetime) -> str:
    sign = 1 if trade["side"] == "LONG" else -1
    if res.get("status") == "PENDING":
        trade.update(status="CLOSING", command=res.get("command"))
    elif res.get("status") == "FILLED" and res.get("price") and (res.get("filled") or 0) >= quantity:
        profit, pct = core.pnl(sign * quantity, trade["entry_price"], res["price"], res["price"])
        trade.update(status="CLOSED", exit_price=res["price"], profit=profit, profit_pct=pct, warning=None)
        _log(trade["user"], "CLOSED", trade, "%s at %.4f, P&L %.2f" % (reason, res["price"], profit), now,
             reason_code=reason, price=res["price"], **_prices(trade))
    elif res.get("status") in ("REJECTED", "PARTIAL", "CANCELLED"):
        if res.get("status") == "PARTIAL":
            trade["shares"] = max(0, trade["shares"] - int(res.get("filled") or 0))
        trade["status"] = "CLOSE_FAILED"
        _log(trade["user"], {"PARTIAL": "PARTLY_FILLED"}.get(res["status"], res["status"]), trade,
             "%s close: %s" % (reason, res.get("detail") or res["status"]), now, price=res.get("price"), **_prices(trade))
        _warn(trade, "%s close not completed (%s). CLOSE MANUALLY IN TAKION" % (reason, res.get("detail") or res["status"]), now)
    else:
        trade["status"] = "CLOSE_UNKNOWN"
        _warn(trade, "%s close result unknown: CHECK TAKION. It will not be sent again" % reason, now)
    _put(trade)
    return trade["status"]


def on_report(command: dict, res: dict, now: Optional[datetime] = None) -> None:
    """A result for a queued command (from the user's connector, or from the sender when it expired)."""
    now = now or datetime.now(ET)
    with _lock:
        trade = next((t for t in trades() if t["key"] == command["trade_key"] and t["user"] == command["user"]), None)
        if not trade:
            return
        status = res.get("status")
        if command["type"] == "MOVE_STOP":
            ok = status == "STOP_MOVED"
            _log(trade["user"], "STOP_MOVED" if ok else status, trade,
                 "broker stop %s" % ("moved to %.4f" % command["stop"] if ok else "NOT moved: %s" % res.get("detail")),
                 now, **_prices(trade))
            if not ok and trade["status"] in OPEN_STATES:
                _warn(trade, "the broker stop was not moved: only this software watches the new stop", now)
                _put(trade)
            return
        if status == "PROTECTIVE_FILLED":
            if trade["status"] not in OPEN_STATES or not res.get("price"):
                return
            leg = "TARGET" if res.get("leg") == "TARGET" else "STOP"
            got = int(res.get("filled") or 0)
            if got < trade["shares"]:
                trade["shares"] -= got
                _warn(trade, "the broker %s filled only %d shares: check Takion" % (leg.lower(), got), now)
            else:
                sign = 1 if trade["side"] == "LONG" else -1
                profit, pct = core.pnl(sign * got, trade["entry_price"] or trade["limit_price"], res["price"], res["price"])
                trade.update(status="CLOSED", exit_price=res["price"], profit=profit, profit_pct=pct, warning=None,
                             close_reason=leg)
                _log(trade["user"], "CLOSED", trade, "broker %s at %.4f, P&L %.2f" % (leg.lower(), res["price"], profit),
                     now, reason_code=leg, price=res["price"], **_prices(trade))
            _put(trade)
            return
        if trade.get("command") != command["id"]:
            return
        if command["type"] == "ENTRY" and trade["status"] in ("SENDING", "UNKNOWN"):
            _entry_result(trade, res, now)
        elif command["type"] == "CLOSE" and trade["status"] in ("CLOSING", "CLOSE_UNKNOWN"):
            trade["status"] = "CLOSING"
            _close_result(trade, res, int(command["quantity"]), command.get("reason") or "close", now)


def evaluate(username: str, now: datetime) -> None:
    """Run on each snapshot and each watch tick: broker-side closes, breakeven, stop, target, market close."""
    with _lock:
        for trade in [t for t in trades() if t["user"] == username
                      and t["status"] in ("OPEN", "CLOSE_FAILED", "CLOSE_UNKNOWN")]:
            snap, held_ms = connect.latest(username)
            readable = core.feed_state(snap, held_ms)[0] == "LIVE" and snap.get("positions_readable") is True
            sign = 1 if trade["side"] == "LONG" else -1
            if readable and _held(snap, trade["takion_symbol"]) * sign <= 0 \
                    and time.time() - trade.get("opened_epoch", 0.0) >= FILL_GRACE_S:
                trade.update(status="CLOSED_AT_BROKER", warning=None,
                             close_reason=trade.get("close_reason") or "closed at Takion (price not recorded)")
                _put(trade)
                _log(username, "CLOSED_AT_BROKER", trade, "Takion no longer holds this position", now)
                continue
            if trade["status"] == "CLOSE_UNKNOWN":
                continue                                  # never sent twice; it waits for Takion or for the user
            day = date.fromisoformat(trade["session"])
            local = now.astimezone(ET)
            cut = dts.eod_cutoff(day)
            due = day < local.date() or (cut is not None and local >= cut)
            quote = connect.feed_row(trade["takion_symbol"])[1] if readable else None
            reason = None
            if quote:
                mark = quote[0] if sign > 0 else quote[1]
                moved = dts.breakeven_stop(trade["side"], trade["entry_price"], trade["stop"], trade["target"], mark)
                if moved is not None:
                    trade["stop"] = moved
                reason = dts._exit_reason(SimpleNamespace(side=trade["side"], stop=trade["stop"],        # noqa: SLF001
                                          target=trade["target"], score_at_entry=None), mark, None, due)
                if moved is not None:
                    # The broker stop is moved only when the trade stays open: never alongside a closing order.
                    done = not (reason or trade.get("exit_due")) and BROKER is not None                         and not send_blockers(username, now, trade.get("arm_ticket"))                         and BROKER.move_stop(username, dict(trade), moved) is True
                    _log(username, "BREAKEVEN", trade, "stop moved to %.4f%s" % (
                        moved, "" if done else " (software only until the broker confirms)"), now)
                    _put(trade)
            elif due:
                reason = "EOD_CLOSE"
            elif dts._is_rth(local):                                            # noqa: SLF001
                _warn(trade, "no fresh quote: stop and target cannot be checked", now)
                _put(trade)
            reason = reason or trade.get("exit_due")
            if trade["status"] == "CLOSE_FAILED":
                reason = reason or trade.get("close_reason")
            if reason:
                close(trade, reason, now)


def on_paper_event(event: dict, now: Optional[datetime] = None) -> None:
    """Listener on the paper tracker. Entries for users with auto-trade on; score and market-close exits for our
    trades. Stop and target come from each user's own quotes, not from the paper book. Never raises."""
    now = now or datetime.now(ET)
    try:
        if event.get("type") == "ENTRY":
            for user in connect.paired_users():
                if connect.settings(user)["auto"]:
                    enter(user, event, now)
        elif event.get("type") == "EXIT" and event.get("reason") in ("SCORE_EXIT", "EOD_CLOSE"):
            with _lock:
                for t in trades():
                    if t.get("trade_id") != event.get("trade_id") or t.get("strategy") != event.get("strategy"):
                        continue
                    if t["status"] in ("OPEN", "CLOSE_FAILED"):
                        close(t, event["reason"], now)
                    elif t["status"] in ("SENDING", "UNKNOWN"):
                        t["exit_due"] = event["reason"]         # closed as soon as the entry is known to be open
                        _put(t)
    except Exception:  # noqa: BLE001 - the tracker must never be disturbed
        svc._log.exception("takion trading listener failed for %s", event.get("symbol"))        # noqa: SLF001


def watch_tick(now: Optional[datetime] = None) -> None:
    sender.expire(now)
    for user in connect.paired_users():
        evaluate(user, now or datetime.now(ET))


# ------------------------------------------------------------------------------------------------ views
def board(username: str) -> list[dict]:
    """The shared feed's quote for every mapped Strategy Trades symbol: the same for every user."""
    out = []
    feed_snap = connect.feed_snapshot()[0]
    for symbol, takion_symbol in sorted(connect.symbol_map().items()):
        row, q = connect.feed_row(takion_symbol)
        lim = core.size_limits(feed_snap, row or None)
        out.append({"symbol": symbol, "takion_symbol": takion_symbol, "exchange": row.get("exchange") or "not reported",
                    "bid": q[0] if q else None, "ask": q[1] if q else None, "quote_age_ms": q[2] if q else None,
                    "quote_utc_ms": row.get("quote_utc_ms") if q else None, "state": "live" if q else "stale",
                    "min": lim["min"] if lim["min"] is not None else core.UNKNOWN,
                    "max": lim["max"] if lim["max"] is not None else core.UNKNOWN})
    return out


def _priced(snapshot: Optional[dict]) -> Optional[dict]:
    """The user's own positions marked with the SHARED feed's prices (their connector sends none)."""
    if not snapshot:
        return snapshot
    rows = []
    for p in snapshot.get("positions") or []:
        _row, q = connect.feed_row(p.get("symbol"))
        rows.append(dict(p, bid=q[0] if q else None, ask=q[1] if q else None, quote_age_ms=q[2] if q else None))
    return dict(snapshot, positions=rows)


def monitor(username: str) -> list[dict]:
    """Every Takion position, ours with their levels and status, others read-only; plus ours that need attention."""
    snap, held_ms = connect.latest(username)
    mine = [t for t in trades() if t["user"] == username and t["status"] in OPEN_STATES]
    by_symbol = {t["takion_symbol"]: t for t in mine}
    out, seen = [], set()

    def ours(t: dict, row: dict) -> dict:
        return dict(row, origin="Trade Go US", entry_bid=t["entry_bid"], entry_ask=t["entry_ask"], stop=t["stop"],
                    target=t["target"], score=t.get("score_at_entry"), status=t["status"], warning=t.get("warning"),
                    close_reason=t.get("close_reason"), our_shares=t["shares"])

    for p in core.positions_view(_priced(snap), held_ms):
        seen.add(p["symbol"])
        t = by_symbol.get(p["symbol"])
        same = t and (t["side"] == p["side"])
        if same:
            row = ours(t, p)
            if p["shares"] > t["shares"]:
                row["warning"] = row["warning"] or "Takion holds more shares than this software opened; it closes only its own"
        else:
            row = dict(p, origin=OUTSIDE, entry_bid=None, entry_ask=None, stop=None, target=None, score=None,
                       status="OPEN (read only)", warning=None, close_reason=None, our_shares=None)
        out.append(row)
    for t in mine:
        if t["takion_symbol"] not in seen:
            out.append(ours(t, {"symbol": t["takion_symbol"], "side": t["side"], "shares": None, "avg_price": t["entry_price"],
                                "bid": None, "ask": None, "quote_age_ms": None, "profit": None, "profit_pct": None,
                                "note": core.CLOSE_MANUALLY}))
    return out


def my_view(username: str) -> dict:
    snap, _held_ms = connect.latest(username)
    _f, _h, feed_why = connect.feed_snapshot()
    today = datetime.now(ET).date().isoformat()
    return {"status": "OK", "shared_feed": {"enabled": connect.feed_enabled(), "available": not feed_why, "detail": feed_why},
            "approval": connect.approval_for(username, today), "connector_enabled": connect.connector_enabled(), "connection": connect.status(username),
            "settings": connect.settings(username), "blockers": entry_blockers(username),
            "setup_guide": core.setup_guide(connect.status(username)["paired"], snap, _held_ms),
            "quote_max_age_s": core.QUOTE_MAX_AGE_MS / 1000, "board": board(username),
            "positions": monitor(username),
            "positions_readable": bool(snap) and connect.status(username)["connected"] and snap.get("positions_readable") is True,
            "log": svc.read_log(username)}
