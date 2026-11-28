"""MT5 audit report: the mismatch rules against fake gateway answers, the failure view, and that nothing here can
touch an order."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import mt5_audit_report as A
import mt5_bridge
import takion_core
import user_copy_service
import user_mt5_service
import user_mt5_store

NOW = datetime(2026, 11, 30, 15, 0, tzinfo=timezone.utc)          # 10:00 New York, Monday


def row(ticket, symbol="AAPL", side="LONG", lots=10.0, at=NOW - timedelta(minutes=20)):
    return {"ticket": ticket, "symbol": symbol, "broker_symbol": symbol, "side": side, "shares": 10, "volume": lots,
            "price": 200.0, "at": at, "admin_trade_id": str(ticket)}


def held(ticket, symbol="AAPL", type_="BUY", volume=10.0, profit=5.0):
    return {"ticket": ticket, "symbol": symbol, "type": type_, "volume": volume, "price_open": 200.0, "profit": profit}


def ok(*positions):
    return {"ok": True, "positions": list(positions)}


def test_agreement_has_no_mismatch():
    r = A.assemble([row(1)], [], ok(held(1)), {}, NOW)
    assert r["mismatches"] == [] and r["record"][0]["state"] == "open"


def test_open_in_the_log_only_and_open_at_mt5_only_are_both_flagged():
    r = A.assemble([row(1)], [], ok(held(2, "PFE", "SELL")), {}, NOW)
    assert sorted((m["kind"], m["ticket"]) for m in r["mismatches"]) == [("IN_LOG_NOT_IN_MT5", 1), ("IN_MT5_NOT_IN_LOG", 2)]


def test_a_log_row_without_a_ticket_is_flagged_not_dropped():
    r = A.assemble([row(None)], [], ok(), {}, NOW)
    assert r["mismatches"][0]["kind"] == "IN_LOG_NOT_IN_MT5"


def test_the_same_ticket_with_another_side_size_or_symbol_is_flagged():
    r = A.assemble([row(1)], [], ok(held(1, "MSFT", "SELL", 5.0)), {}, NOW)
    m = r["mismatches"][0]
    assert m["kind"] == "DETAILS_DIFFER" and all(w in m["detail"] for w in ("side", "lots", "symbol"))


def test_a_row_filled_on_an_earlier_day_is_a_leftover():
    r = A.assemble([row(1, at=NOW - timedelta(days=3))], [], ok(held(1)), {}, NOW)
    assert r["record"][0]["state"] == "leftover"


def test_only_closes_recorded_today_in_new_york_are_listed():
    def closed(at, pnl):
        return {"at": at, "symbol": "GE", "side": "LONG", "price": 1.0, "pnl": pnl, "ticket": 5, "reason": "TARGET via mtapi.io"}
    r = A.assemble([], [closed(NOW, 1.0), closed(datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc), 2.0)], ok(), {}, NOW)
    assert [c["pnl"] for c in r["closed_today"]] == [1.0]               # 03:00 UTC is still Sunday in New York
    assert "mtapi" not in r["closed_today"][0]["reason"]


@pytest.mark.parametrize("age,label", [(0.0, "live"), (3.0, "live"), (-1.0, "live"), (3.1, "stale"),
                                       (-10800.0, "stale"), (None, "stale"), (True, "stale")])
def test_only_a_verifiably_recent_quote_is_live(age, label):
    assert A.quote_label(age) == label and A.QUOTE_MAX_AGE_S == takion_core.QUOTE_MAX_AGE_MS / 1000


def test_a_missing_quote_shows_no_price():
    p = A.assemble([], [], ok(held(1)), {"AAPL": {"ok": False}}, NOW)["positions"][0]
    assert p["bid"] is None and p["ask"] is None and p["quote"] == "no quote"


@pytest.mark.parametrize("answer", [{"ok": False, "reason": "TRANSPORT", "detail": "https://mt5.mtapi.io/ timed out"},
                                    {"ok": True}, {"ok": False}])
def test_a_failed_gateway_gives_a_warning_no_numbers_and_no_comparison(answer):
    r = A.assemble([row(1)], [], answer, {"AAPL": {"ok": True, "bid": 1, "ask": 2, "age_s": 0}}, NOW)
    assert r["broker_ok"] is False and r["positions"] is None and r["mismatches"] is None
    assert "could not be read" in r["broker_warning"] and "mtapi" not in r["broker_warning"]


# --------------------------------------------------------------------------- the whole read, with a fake gateway
@pytest.fixture()
def fake(monkeypatch):
    monkeypatch.setattr(A, "accounts", lambda: [("user1", "100001")])
    monkeypatch.setattr(user_mt5_store, "open_tickets", lambda u: [row(1)])
    monkeypatch.setattr(A, "_closed_rows", lambda u: [])
    monkeypatch.setattr(user_mt5_store, "settings_of", lambda u: {"auto_copy": False, "enabled": True, "admin_paused": False})
    monkeypatch.setattr(user_mt5_store, "orders_of", lambda u, n=100: [])
    monkeypatch.setattr(user_mt5_service, "session_for", lambda u: ("tok", None))
    paths = []

    def call(path, params=None, **kw):
        paths.append(path)
        assert kw.get("token") == "tok"
        if path == "OpenedOrders":
            return {"ok": True, "data": [{"ticket": 1, "symbol": "AAPL", "orderType": "Buy", "lots": 10.0, "openPrice": 200.0, "profit": 3.0}]}
        if path == "GetQuote":
            return {"ok": True, "data": {"bid": 200.1, "ask": 200.2}}
        raise AssertionError("unexpected gateway call " + path)

    monkeypatch.setattr(mt5_bridge, "_call", call)
    return paths


def test_the_report_reads_and_never_calls_an_order_function(fake, monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("an order or write function was called")
    for module, names in ((mt5_bridge, ("market_order", "close_position")),
                          (user_mt5_store, ("log_order",)),
                          (user_copy_service, ("close_row", "reconcile_user", "settle_closed_at_broker", "fan_out", "dispatch"))):
        for n in names:
            monkeypatch.setattr(module, n, forbidden)
    r = A.report("100001")
    assert r["status"] == "OK" and r["mismatches"] == [] and r["positions"][0]["quote"] == "stale"
    assert fake == ["OpenedOrders", "GetQuote"]


def test_a_refused_session_is_the_warning_and_nothing_is_asked(fake, monkeypatch):
    monkeypatch.setattr(user_mt5_service, "session_for", lambda u: (None, {"ok": False, "reason": "NO_USER_SESSION"}))
    r = A.report()
    assert r["positions"] is None and fake == []


def test_an_unknown_account_is_not_read(fake):
    r = A.report("999")
    assert r["status"] == "CHOOSE_ACCOUNT" and fake == []


def test_the_module_names_no_order_function():
    src = Path(A.__file__).read_text(encoding="utf-8")
    assert not re.search(r"market_order|close_position|OrderSend|OrderClose|OrderModify|log_order\(|reconcile_user|settle_closed|close_row|send_order", src)
    assert not re.search(r"\b(INSERT|UPDATE|DELETE)\b", src)


def test_the_route_is_operator_only(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import auth_service
    import mt5_routes
    who = {"user": {"username": "someone", "role": "user"}}
    monkeypatch.setattr(auth_service, "current_user", lambda request: who["user"])
    monkeypatch.delenv("MT5_OPERATOR", raising=False)
    monkeypatch.setattr(A, "report", lambda login="": {"status": "OK", "login": login})
    app = FastAPI(); app.include_router(mt5_routes.router)
    c = TestClient(app)
    assert c.get("/api/mt5/audit-report?login=1").status_code == 403
    who["user"] = {"username": "boss", "role": "admin"}
    assert c.get("/api/mt5/audit-report?login=1").json() == {"status": "OK", "login": "1"}


def test_a_users_report_is_their_own_in_plain_words_without_code_references(fake, monkeypatch):
    monkeypatch.setattr(user_mt5_store, "orders_of", lambda u, n=100: [
        {"at": NOW, "event": "SKIPPED", "symbol": "AAPL", "reason": "API_ERROR via mtapi.io"}])
    assert A.user_report("someone-else")["status"] == "NO_ACCOUNT" and fake == []
    r = A.user_report("user1")
    assert r["status"] == "OK" and r["login"] == "****01" and "banner" not in r and "accounts" not in r
    assert "mtapi" not in str(r) and r["log"][0]["reason"] == "The trading connection was not answering."


# --------------------------------------------------------------------------- the Takion trade record
def test_the_takion_record_groups_a_signal_and_never_claims_an_order():
    rows = [{"at": "2026-11-30T10:00:00-05:00", "signal": "ENTRY", "trade_id": 7, "strategy": "g", "symbol": "AMZN", "side": "LONG", "decision": "WOULD_SEND", "detail": "would send"},
            {"at": "2026-11-30T11:00:00-05:00", "signal": "EXIT", "trade_id": 7, "strategy": "g", "symbol": "AMZN", "side": "LONG", "decision": "MONITOR", "reason_code": "TARGET"},
            {"at": "2026-11-30T12:00:00-05:00", "signal": "ENTRY", "trade_id": 8, "strategy": "g", "symbol": "TSLA", "side": "SHORT", "decision": "SKIPPED", "detail": "not selected"}]
    tsla, amzn = takion_core.trade_log(rows)
    assert amzn["decision"] == "accepted (dry run)" and amzn["close_reason"] == "TARGET"
    assert tsla["decision"] == "skipped" and tsla["reason"] == "not selected" and tsla["close_reason"] == "not recorded"
    for t in (amzn, tsla):
        assert {t["order_sent"], t["fill_status"], t["stop_sent"], t["target_sent"]} == {"never sent"}
    assert takion_core.trade_log([]) == []
