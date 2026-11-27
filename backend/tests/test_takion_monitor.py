"""Takion read-only monitor: mapping rules with fake Takion answers, freshness, P&L, the close warning and the dry
run. No Takion, no network, no database."""
import importlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import takion_core as core
import takion_service as svc

ET = ZoneInfo("America/New_York")


def snap(**kw):
    base = {"v": 1, "account": "******UH", "simulation": False, "md_connected": True, "extension_entitled": True,
            "positions_readable": True, "limits": {"max_order_size": 500},
            "symbols": [{"symbol": "AMZN", "bid": 250.10, "ask": 250.14, "quote_age_ms": 400,
                         "round_lot": 40, "round_lots_only": False}],
            "positions": []}
    base.update(kw)
    return base


def pos(shares, avg=250.00, **kw):
    return dict({"symbol": "AMZN", "shares": shares, "avg_price": avg, "bid": 250.40, "ask": 250.50, "quote_age_ms": 100}, **kw)


@pytest.fixture()
def state(monkeypatch, tmp_path):
    monkeypatch.setattr(svc, "STATE_DIR", tmp_path / "takion_state")
    monkeypatch.setattr(svc, "_snapshot", {"data": None, "received": None, "by": None})
    monkeypatch.setattr(svc, "_alerted", {"day": None})
    monkeypatch.delenv("TAKION_ORDERS_ENABLED", raising=False)
    monkeypatch.delenv("TAKION_ALERT_WEBHOOK_URL", raising=False)
    return svc


# --------------------------------------------------------------------------- mapping
def test_mapping_accepts_one_to_three_symbols_and_whole_quantities():
    assert core.clean_mapping("amzn, msft amzn", "20") == (["AMZN", "MSFT"], 20)
    for bad_symbols, bad_qty in (("", 10), ("A B C D", 10), ("AM$N", 10), ("AMZN", 0), ("AMZN", "1.5"),
                                 ("AMZN", True), ("AMZN", 10_001)):
        with pytest.raises(ValueError):
            core.clean_mapping(bad_symbols, bad_qty)


def test_a_limit_takion_does_not_give_is_unknown_never_a_number():
    row = core.mapping_view(["AMZN"], 10, snap(limits={"max_order_size": 0}), 100)[0]
    assert row["min"] == core.UNKNOWN and row["max"] == core.UNKNOWN and row["fits"] == "UNKNOWN"
    assert core.mapping_view(["AMZN"], 10, snap(limits=None), 100)[0]["max"] == core.UNKNOWN


def test_a_round_lot_is_a_minimum_only_when_takion_says_round_lots_only():
    loose = core.mapping_view(["AMZN"], 10, snap(), 100)[0]
    assert loose["min"] == core.UNKNOWN and loose["max"] == 500 and loose["fits"] == "UNKNOWN"
    strict = snap(symbols=[dict(snap()["symbols"][0], round_lots_only=True)])
    below = core.mapping_view(["AMZN"], 10, strict, 100)[0]
    assert below["min"] == 40 and below["fits"] == "NO" and "round lot of 40" in below["message"]
    assert core.mapping_view(["AMZN"], 60, strict, 100)[0]["fits"] == "NO"          # not a multiple
    assert core.mapping_view(["AMZN"], 80, strict, 100)[0]["fits"] == "YES"


def test_above_the_account_maximum_does_not_fit():
    row = core.mapping_view(["AMZN"], 600, snap(), 100)[0]
    assert row["fits"] == "NO" and "500" in row["message"]


def test_a_symbol_takion_has_not_sent_is_unknown():
    row = core.mapping_view(["NVDA"], 10, snap(), 100)[0]
    assert row["bid"] is None and row["max"] == 500 and row["fits"] == "UNKNOWN"


# --------------------------------------------------------------------------- freshness and P&L
@pytest.mark.parametrize("change,held", [({"quote_age_ms": 3001}, 100), ({"bid": 0}, 100), ({"ask": 250.00}, 100),
                                         ({"quote_age_ms": None}, 100), ({}, 2001), ({}, None)])
def test_a_stale_or_bad_quote_shows_no_price_and_no_pnl(change, held):
    s = snap(symbols=[dict(snap()["symbols"][0], **change)], positions=[pos(10, **change)])
    assert core.mapping_view(["AMZN"], 10, s, held)[0]["bid"] is None
    p = core.positions_view(s, held)[0]
    assert p["bid"] is None and p["profit"] is None and p["note"] == core.CLOSE_MANUALLY


def test_the_threshold_itself_is_fresh():
    s = snap(positions=[pos(10, quote_age_ms=3000)])
    assert core.positions_view(s, 2000)[0]["profit"] is not None


def test_pnl_marks_long_at_the_bid_and_short_at_the_ask():
    assert core.pnl(10, 250.00, 250.40, 250.50) == (4.0, 0.16)
    assert core.pnl(-10, 250.00, 250.40, 250.50) == (-5.0, -0.2)


def test_flat_rows_are_not_positions():
    assert core.positions_view(snap(positions=[pos(0)]), 100) == []


# --------------------------------------------------------------------------- close warning
def at(day, hh, mm):
    return datetime(2026, 11, day, hh, mm, tzinfo=ET)


def test_the_warning_starts_14_minutes_before_a_normal_and_an_early_close():
    s = snap(positions=[pos(10)])
    assert core.close_warning(at(30, 15, 45), s, 100) is None
    assert core.close_warning(at(30, 15, 46), s, 100)["close_et"] == "16:00"
    assert core.close_warning(at(27, 12, 45), s, 100) is None
    w = core.close_warning(at(27, 12, 46), s, 100)
    assert w["close_et"] == "13:00" and w["warn_from_et"] == "12:46" and "AMZN" in w["message"]


def test_no_warning_when_positions_are_readable_and_flat_or_the_market_is_shut():
    assert core.close_warning(at(30, 15, 50), snap(), 100) is None
    assert core.close_warning(at(28, 15, 50), None, None) is None          # Saturday
    assert core.close_warning(at(26, 15, 50), None, None) is None          # Thanksgiving


@pytest.mark.parametrize("s,held", [(None, None), (snap(md_connected=False), 100), (snap(), 60_000),
                                    (snap(positions_readable=False), 100)])
def test_not_being_able_to_check_is_a_warning(s, held):
    w = core.close_warning(at(30, 15, 50), s, held)
    assert w and "cannot be checked" in w["message"]


def test_after_the_close_it_stays_only_for_a_confirmed_open_position():
    assert core.close_warning(at(30, 16, 5), snap(positions=[pos(10)]), 100)["after_close"] is True
    assert core.close_warning(at(30, 16, 5), None, None) is None


def test_the_alert_fires_once_then_again_after_the_close_and_only_when_monitoring(state):
    assert state.alert_tick(at(30, 15, 50)) is None                       # monitoring off
    state.save_mapping("owner", "AMZN", 10, True)
    state.receive_snapshot(snap(positions=[pos(10)]), "owner")
    assert "CLOSE ALERT" in state.alert_tick(at(30, 15, 50))
    assert state.alert_tick(at(30, 15, 55)) is None
    assert "after the close" in state.alert_tick(at(30, 16, 1))


# --------------------------------------------------------------------------- orders and the dry run
def test_orders_are_off_by_default_and_nothing_can_send_even_when_on(monkeypatch):
    monkeypatch.delenv("TAKION_ORDERS_ENABLED", raising=False)
    assert core.orders_enabled() is False
    with pytest.raises(core.OrdersDisabled):
        core.send_order({"symbol": "AMZN"})
    for almost in ("1", "yes", ""):
        monkeypatch.setenv("TAKION_ORDERS_ENABLED", almost)
        assert core.orders_enabled() is False
    monkeypatch.setenv("TAKION_ORDERS_ENABLED", "true")
    with pytest.raises(core.OrdersNotBuilt):
        core.send_order({"symbol": "AMZN"})


@pytest.mark.parametrize("enabled", [None, "true"])
def test_a_signal_writes_a_would_send_row_and_never_calls_the_order_function(state, monkeypatch, enabled):
    if enabled:
        monkeypatch.setenv("TAKION_ORDERS_ENABLED", enabled)
    calls = []
    monkeypatch.setattr(core, "send_order", lambda *a, **k: calls.append(a))
    state.save_mapping("owner", "AMZN", 10, True)
    state.receive_snapshot(snap(), "owner")
    state.on_paper_event({"type": "ENTRY", "trade_id": 7, "strategy": "grok", "symbol": "AMZN", "side": "LONG"})
    state.on_paper_event({"type": "EXIT", "trade_id": 7, "strategy": "grok", "symbol": "AMZN", "side": "LONG", "reason": "TARGET"})
    rows = state.read_log("owner")
    assert [r["decision"] for r in rows] == ["MONITOR", "WOULD_SEND"]
    entry = rows[1]
    assert entry["dry_run"] is True and entry["limit_price"] == 250.14 and entry["bid"] == 250.10
    assert "Nothing was sent" in entry["detail"] and core.CLOSE_MANUALLY in rows[0]["detail"]
    assert calls == []


def test_skips_are_logged_with_a_reason(state):
    state.save_mapping("owner", "AMZN", 600, True)
    ev = {"type": "ENTRY", "trade_id": 1, "symbol": "AMZN", "side": "SHORT"}
    state.on_paper_event(ev)                                              # no feed
    state.receive_snapshot(snap(), "owner")
    state.on_paper_event(ev)                                              # above the maximum
    state.on_paper_event(dict(ev, symbol="TSLA"))                         # not selected
    rows = state.read_log("owner")
    assert [r["decision"] for r in rows] == ["SKIPPED"] * 3
    assert "not selected" in rows[0]["detail"] and "maximum" in rows[1]["detail"] and "nothing has been received" in rows[2]["detail"]


def test_monitoring_off_logs_nothing_and_a_user_sees_only_their_own_rows(state):
    state.save_mapping("owner", "AMZN", 10, False)
    state.on_paper_event({"type": "ENTRY", "symbol": "AMZN", "side": "LONG"})
    assert state.read_log() == []
    state.append_log({"user": "owner", "symbol": "AMZN"})
    state.append_log({"user": "other", "symbol": "MSFT"})
    assert [r["symbol"] for r in state.read_log("other")] == ["MSFT"]


def test_a_broken_listener_never_raises_into_the_tracker(state, monkeypatch):
    monkeypatch.setattr(state, "mapping", lambda: (_ for _ in ()).throw(RuntimeError("disk")))
    state.on_paper_event({"type": "ENTRY", "symbol": "AMZN"})


def test_a_snapshot_of_the_wrong_shape_is_refused(state):
    for bad in ({}, {"v": 2, "symbols": [], "positions": []}, {"v": 1, "symbols": {}, "positions": []}, []):
        with pytest.raises(ValueError):
            state.receive_snapshot(bad, "owner")


# --------------------------------------------------------------------------- routes and structure
def test_routes_are_admin_only_and_none_of_them_trades(state, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import auth_service
    import takion_routes
    who = {"user": None}
    monkeypatch.setattr(auth_service, "current_user", lambda request: who["user"])
    app = FastAPI(); app.include_router(takion_routes.router)
    c = TestClient(app)
    assert c.get("/api/takion/admin").status_code == 401
    who["user"] = {"username": "u", "role": "user"}
    for method, path in (("get", "/api/takion/admin"), ("post", "/api/takion/admin/mapping"), ("post", "/api/takion/feed")):
        r = getattr(c, method)(path, **({"json": snap()} if method == "post" else {}))
        assert r.status_code == 403, path
    state.append_log({"user": "someone-else", "symbol": "AMZN"})
    assert c.get("/api/takion/me/log").json()["rows"] == []
    who["user"] = {"username": "boss", "role": "admin"}
    assert c.post("/api/takion/admin/mapping", json={"symbols": "A B C D", "quantity": 10}).status_code == 422
    body = c.post("/api/takion/admin/mapping", json={"symbols": "AMZN", "quantity": 10, "monitor": True}).json()
    assert body["orders_enabled"] is False and body["order_code"] == "NOT BUILT"
    assert c.post("/api/takion/feed", json=snap()).status_code == 200
    assert c.get("/api/takion/admin").json()["symbols"][0]["bid"] == 250.10
    paths = {r.path for r in takion_routes.router.routes}
    assert not [p for p in paths if re.search(r"order|close|cancel|send|replace", p)]


def test_no_takion_module_imports_a_broker_path_or_calls_send_order():
    root = Path(core.__file__).parent
    for name in ("takion_core.py", "takion_service.py", "takion_routes.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert not re.search(r"import (mt5|user_copy|user_mt5|socket)|17891", text), name
        calls = [l for l in text.splitlines() if "send_order(" in l and not l.lstrip().startswith("def ")]
        assert calls == [], name


def test_the_laptop_viewer_hides_prices_from_an_old_file(tmp_path):
    sys.path.insert(0, str(Path(core.__file__).resolve().parents[1] / "takion" / "monitor"))
    view = importlib.import_module("view")
    f = tmp_path / "takion_snapshot.json"
    f.write_text(json.dumps(dict(snap(), utc_ms=1_000_000)), encoding="utf-8")
    fresh = view.render(["AMZN"], 10, *view.load(f, 1_000_500))
    assert "bid 250.10" in fresh and core.UNKNOWN in fresh
    old = view.render(["AMZN"], 10, *view.load(f, 1_060_000))
    assert "250.10" not in old and "check Takion" in old
    assert view.load(tmp_path / "missing.json", 0) == (None, None)
