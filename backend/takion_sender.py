"""The Takion order sender: a durable command queue between the trading rules and the ORDER MODULE on a user's PC.

    rules (takion_trading) -> a command here -> the user's connector fetches it -> order module -> reports come back

THE ORDER MODULE (the part that would call Takion) IS NOT BUILT, so a command can be fetched but nothing executes it.
Off unless TAKION_SENDER_ENABLED=true; with it off, ``takion_trading.BROKER`` stays None and nothing is even queued.

Safety rules, all here:
  * a command is written to disk before anyone can fetch it, and is delivered ONCE;
  * every gate is checked again at the moment of delivery, not only when it was queued;
  * a command not fetched within COMMAND_TTL_S is cancelled - it was never sent;
  * a fetched command with no report within REPORT_TIMEOUT_S is UNKNOWN - it is never sent again.

CONTRACT the order module must keep:
  ENTRY      limit order at ``price``; attach ``stop`` and ``target`` at the broker; report ``protected: true`` only
             when the broker accepted both.
  CLOSE      first cancel this trade's resting stop and target, WAIT for the cancel to be confirmed, then close at most
             ``quantity`` of the shares still held. Never let the position flip.
  MOVE_STOP  replace this trade's resting stop; report STOP_MOVED when the broker confirms.
"""
from __future__ import annotations

import os
import threading
import time
import uuid
from datetime import datetime
from typing import Optional

import takion_connect as connect

COMMAND_TTL_S = 10.0
REPORT_TIMEOUT_S = 15.0
KEEP = 500
REPORT_STATUSES = ("FILLED", "PARTIAL", "REJECTED", "UNKNOWN", "CANCELLED", "STOP_MOVED", "PROTECTIVE_FILLED")
_lock = threading.RLock()


def enabled() -> bool:
    return (os.getenv("TAKION_SENDER_ENABLED") or "").strip().lower() == "true"


def commands() -> list[dict]:
    return list(connect._load("commands.json").get("commands") or [])           # noqa: SLF001


def _write(rows: list[dict]) -> None:
    live = [c for c in rows if c["state"] in ("QUEUED", "DELIVERED")]
    done = [c for c in rows if c["state"] not in ("QUEUED", "DELIVERED")][-KEEP:]
    connect._save("commands.json", {"commands": done + live})                   # noqa: SLF001


def _enqueue(user: str, kind: str, trade: dict, **fields) -> str:
    cmd = dict({"id": uuid.uuid4().hex, "user": user, "type": kind, "trade_key": trade["key"],
                "symbol": trade["takion_symbol"], "side": trade["side"], "state": "QUEUED", "queued": time.time(),
                "delivered": None, "ticket": trade.get("arm_ticket")}, **fields)
    with _lock:
        _write(commands() + [cmd])
    return cmd["id"]


class QueueBroker:
    """The broker interface ``takion_trading`` calls. Every answer is "pending": results arrive as reports."""

    def place_entry(self, user: str, order: dict) -> dict:
        cid = _enqueue(user, "ENTRY", order, quantity=order["shares"], price=order["limit_price"], stop=order["stop"],
                       target=order["target"], bid=order["entry_bid"], ask=order["entry_ask"])
        return {"status": "PENDING", "command": cid}

    def close(self, user: str, order: dict) -> dict:
        cid = _enqueue(user, "CLOSE", order, quantity=order["close_quantity"], price=order["close_price"],
                       reason=order.get("close_reason"), close_order=order.get("close_order"),
                       cancel_protective_first=True)
        return {"status": "PENDING", "command": cid}

    def move_stop(self, user: str, trade: dict, price: float) -> bool:
        _enqueue(user, "MOVE_STOP", trade, stop=price)
        return False                                    # not moved until the module reports it


def pull(user: str, now: Optional[datetime] = None) -> list[dict]:
    """The user's queued commands, each handed out once, only while every gate still passes."""
    import takion_trading as trading
    out = []
    with _lock:
        rows = commands()
        for c in rows:
            if c["user"] != user or c["state"] != "QUEUED" or time.time() - c["queued"] > COMMAND_TTL_S:
                continue
            why = trading.send_blockers(user, now, None if c["type"] == "ENTRY" else c.get("ticket"))
            if why:
                c.update(state="CANCELLED", detail="; ".join(why))
                continue
            c.update(state="DELIVERED", delivered=time.time())
            out.append({k: c[k] for k in c if k not in ("user", "state", "queued", "delivered", "trade_key")})
        _write(rows)
    _settle(rows, now)
    return out


def _settle(rows: list[dict], now: Optional[datetime]) -> None:
    """Tell the rules about commands that were cancelled at delivery (exactly once)."""
    import takion_trading as trading
    for c in [c for c in rows if c["state"] == "CANCELLED" and not c.get("told")]:
        c["told"] = True
        with _lock:
            _write([c if x["id"] == c["id"] else x for x in commands()])
        trading.on_report(c, {"status": "CANCELLED", "detail": "not sent: %s" % c.get("detail")}, now)


def expire(now: Optional[datetime] = None) -> None:
    """Queued too long = never sent. Delivered and silent too long = unknown, never sent again."""
    import takion_trading as trading
    found = []
    with _lock:
        rows = commands()
        for c in rows:
            if c["state"] == "QUEUED" and time.time() - c["queued"] > COMMAND_TTL_S:
                c.update(state="CANCELLED", told=True)
                found.append((c, {"status": "CANCELLED",
                                  "detail": "not sent: the user's computer did not fetch it in time"}))
            elif c["state"] == "DELIVERED" and time.time() - c["delivered"] > REPORT_TIMEOUT_S:
                c["state"] = "SILENT"
                found.append((c, {"status": "UNKNOWN", "detail": "no result was reported"}))
        _write(rows)
    for c, report in found:
        trading.on_report(c, report, now)


def report(user: str, payload: dict, now: Optional[datetime] = None) -> bool:
    """A result from the user's own connector, matched to a command that was delivered to that user. Repeats are
    ignored. A late result for a SILENT command is accepted: it is news about what really happened."""
    import takion_trading as trading
    if not isinstance(payload, dict) or payload.get("status") not in REPORT_STATUSES:
        raise ValueError("unknown report")
    filled, price = payload.get("filled"), payload.get("price")
    if filled is not None and (isinstance(filled, bool) or not isinstance(filled, int) or filled < 0):
        raise ValueError("filled must be a whole number")
    if price is not None and (isinstance(price, bool) or not isinstance(price, (int, float)) or price <= 0):
        raise ValueError("price must be positive")
    with _lock:
        rows = commands()
        c = next((x for x in rows if x["id"] == payload.get("id") and x["user"] == user), None)
        if not c:
            raise ValueError("no such command for this user")
        if filled is not None and filled > int(c.get("quantity") or 0):
            raise ValueError("more shares reported than the command asked for")
        seen = [payload["status"], filled, price, payload.get("leg")]
        if c["state"] in ("QUEUED", "CANCELLED") or seen in c.get("seen", []):
            return False
        c.setdefault("seen", []).append(seen)
        if payload["status"] != "PROTECTIVE_FILLED":
            c["state"] = "REPORTED"
        _write(rows)
    trading.on_report(c, dict(payload, detail=str(payload.get("detail") or "")[:200]), now)
    return True
