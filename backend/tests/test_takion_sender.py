"""The Takion order sender with a FAKE order module: the command queue, arming, delivery, reports and failures.
Nothing here can reach Takion; any outside network connection fails the test (the ``world`` fixture)."""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import pytest

import takion_connect as C
import takion_sender as S
import takion_service as svc
import takion_trading as T
from test_takion_trading import (ACC, ET, NOON, TICKETS, approve, arm, feed, mine, only, ready, signal,  # noqa: F401
                                 world)


@pytest.fixture()
def live(world):
    """Everything on, with the real queue sender; returns a function that plays the order module."""
    ready(world)
    world.setattr(T, "BROKER", S.QueueBroker())
    world.setenv("TAKION_SENDER_ENABLED", "true")
    return world


def fetch(user="u1", now=NOON):
    return S.pull(user, now)


def answer(cmd, status, **kw):
    return S.report("u1", dict({"id": cmd["id"], "status": status}, **kw), NOON)


def opened(side="LONG"):
    T.on_paper_event(signal(side), NOON)
    (cmd,) = fetch()
    answer(cmd, "FILLED", filled=10, price=cmd["price"], protected=True)
    mine(held=10 if side == "LONG" else -10)
    return cmd


def events():
    return [r["decision"] for r in reversed(svc.read_log("u1"))]


# --------------------------------------------------------------------------- what is sent
@pytest.mark.parametrize("side,price,stop,target", [("LONG", 100.02, 99.02, 101.02), ("SHORT", 100.00, 101.00, 99.00)])
def test_the_entry_command_carries_the_shared_price_stop_and_target(live, side, price, stop, target):
    T.on_paper_event(signal(side), NOON)
    assert only()["status"] == "SENDING"
    (cmd,) = fetch()
    assert (cmd["type"], cmd["symbol"], cmd["side"], cmd["quantity"]) == ("ENTRY", "AMZN", side, 10)
    assert (cmd["price"], cmd["stop"], cmd["target"], cmd["bid"], cmd["ask"]) == (price, stop, target, 100.00, 100.02)
    assert cmd["ticket"] == TICKETS["u1"] and "user" not in cmd


def test_a_command_is_delivered_once_and_only_to_its_user(live):
    T.on_paper_event(signal(), NOON)
    assert fetch("someone-else") == [] and len(fetch()) == 1 and fetch() == []


def test_a_fill_opens_the_trade_and_every_step_is_logged_with_price_bid_and_ask(live):
    opened()
    t = only()
    assert (t["status"], t["entry_price"], t["protected"], t["warning"]) == ("OPEN", 100.02, True, None)
    rows = {r["decision"]: r for r in svc.read_log("u1")}
    for name in ("ORDER_SENT", "FILLED"):
        assert rows[name]["at"] and rows[name]["bid"] == 100.00 and rows[name]["ask"] == 100.02
    assert rows["FILLED"]["price"] == 100.02


@pytest.mark.parametrize("status,extra,final,word", [
    ("PARTIAL", {"filled": 4, "price": 100.02, "protected": True}, "OPEN", "PARTLY_FILLED"),
    ("REJECTED", {"detail": "no buying power"}, "REJECTED", "REJECTED"),
    ("UNKNOWN", {}, "UNKNOWN", "WARNING"),
    ("CANCELLED", {"detail": "cancelled in Takion"}, "CANCELLED", "CANCELLED")])
def test_each_entry_result_is_recorded(live, status, extra, final, word):
    T.on_paper_event(signal(), NOON)
    answer(fetch()[0], status, **extra)
    assert only()["status"] == final and word in events()
    if status in ("REJECTED", "UNKNOWN"):
        assert only()["warning"]
    if status == "PARTIAL":
        assert only()["shares"] == 4


def test_a_fill_without_a_confirmed_stop_and_target_is_a_red_warning(live):
    T.on_paper_event(signal(), NOON)
    answer(fetch()[0], "FILLED", filled=10, price=100.02)
    assert "did not confirm" in only()["warning"] and only()["protected"] is False


def test_repeats_and_impossible_reports_are_refused(live):
    T.on_paper_event(signal(), NOON)
    cmd = fetch()[0]
    for bad in ({"id": "nope", "status": "FILLED"}, {"id": cmd["id"], "status": "WHAT"},
                {"id": cmd["id"], "status": "FILLED", "filled": 11, "price": 1.0},
                {"id": cmd["id"], "status": "FILLED", "filled": 10, "price": -1}):
        with pytest.raises(ValueError):
            S.report("u1", bad, NOON)
    with pytest.raises(ValueError):
        S.report("someone-else", {"id": cmd["id"], "status": "FILLED"}, NOON)
    assert answer(cmd, "FILLED", filled=10, price=100.02, protected=True) is True
    assert answer(cmd, "FILLED", filled=10, price=100.02, protected=True) is False
    assert events().count("FILLED") == 1


def test_a_report_for_a_command_never_fetched_is_ignored(live):
    T.on_paper_event(signal(), NOON)
    cid = S.commands()[0]["id"]
    assert S.report("u1", {"id": cid, "status": "FILLED", "filled": 10, "price": 1.0}, NOON) is False
    assert only()["status"] == "SENDING"


# --------------------------------------------------------------------------- gates
@pytest.mark.parametrize("off", [
    lambda m: m.delenv("TAKION_ORDERS_ENABLED"),
    lambda m: C.update_settings("u1", {"auto": False}),
    lambda m: C.disarm("u1"),
    lambda m: C.remove_approval("u1"),
    lambda m: mine(armed=False),
    lambda m: mine(armed_ticket="another"),
    lambda m: C.set_mapping("AMZN", "")])
def test_a_switch_off_means_nothing_is_queued(live, off):
    off(live)
    T.on_paper_event(signal(), NOON)
    assert S.commands() == [] and fetch() == [] and T.trades() == []     # auto off: not even considered


@pytest.mark.parametrize("off", [lambda m: m.delenv("TAKION_ORDERS_ENABLED"), lambda m: C.disarm("u1"),
                                 lambda m: C.update_settings("u1", {"auto": False})])
def test_a_switch_turned_off_after_queueing_stops_delivery(live, off):
    T.on_paper_event(signal(), NOON)
    off(live)
    assert fetch() == [] and only()["status"] == "CANCELLED" and "not sent" in svc.read_log("u1")[0]["detail"]


def test_the_first_run_limit_holds_with_the_real_sender(live):
    opened()
    T.on_paper_event(signal(trade_id=2), NOON)
    assert len([c for c in S.commands() if c["type"] == "ENTRY"]) == 1
    with pytest.raises(ValueError):
        approve(quantity=11)


def test_arming_needs_the_exact_sentence_a_key_and_an_approval(live):
    approval = C.approval_for("u1", "2026-11-30")
    phrase = C.arming_phrase(approval)
    assert phrase == "ARM %s AMZN 10 2026-11-30" % ACC
    for bad in (phrase.lower(), "ARM", ""):
        with pytest.raises(ValueError, match="type exactly"):
            C.arm("u1", "2026-11-30", bad, "owner")
    with pytest.raises(ValueError):
        C.arm("u1", "2026-12-01", phrase, "owner")
    live.delenv("TAKION_ARM_KEY")
    with pytest.raises(ValueError, match="TAKION_ARM_KEY"):
        C.arm("u1", "2026-11-30", phrase, "owner")


def test_an_edited_arming_is_not_accepted(live):
    path = svc.STATE_DIR / "armings.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["armings"][0]["quantity"] = 500
    path.write_text(json.dumps(data), encoding="utf-8")
    assert C.arming_for("u1", "2026-11-30") is None
    T.on_paper_event(signal(), NOON)
    assert S.commands() == []


def test_a_new_approval_needs_a_new_arming(live):
    time.sleep(1.1)                                           # the approval is identified by the second it was recorded
    approve()
    T.on_paper_event(signal(), NOON)
    assert S.commands() == []


# --------------------------------------------------------------------------- silence
def test_a_command_nobody_fetches_is_cancelled_and_never_sent(live):
    T.on_paper_event(signal(), NOON)
    live.setattr(S, "COMMAND_TTL_S", -1)
    assert fetch() == []
    S.expire(NOON)
    assert only()["status"] == "CANCELLED" and "did not fetch" in svc.read_log("u1")[0]["detail"]


def test_a_fetched_command_with_no_result_is_unknown_never_resent_and_a_late_result_counts(live):
    T.on_paper_event(signal(), NOON)
    cmd = fetch()[0]
    live.setattr(S, "REPORT_TIMEOUT_S", -1)
    S.expire(NOON)
    assert only()["status"] == "UNKNOWN" and "check Takion" in only()["warning"] and fetch() == []
    assert answer(cmd, "FILLED", filled=10, price=100.02, protected=True) is True
    assert only()["status"] == "OPEN"


# --------------------------------------------------------------------------- closes
@pytest.mark.parametrize("bid,ask,reason", [(99.00, 99.02, "STOP"), (101.05, 101.07, "TARGET")])
def test_stop_and_target_send_a_close_that_cancels_the_resting_orders_first(live, bid, ask, reason):
    opened()
    feed(bid, ask)
    T.evaluate("u1", NOON)
    (cmd,) = fetch()
    assert (cmd["type"], cmd["reason"], cmd["quantity"], cmd["price"]) == ("CLOSE", reason, 10, bid)
    assert cmd["cancel_protective_first"] is True and only()["status"] == "CLOSING"
    T.evaluate("u1", NOON)
    assert fetch() == []                                       # one close in flight, not two
    answer(cmd, "FILLED", filled=10, price=bid)
    assert only()["status"] == "CLOSED" and only()["close_reason"] == reason


@pytest.mark.parametrize("leg,price,profit", [("STOP", 99.00, -10.2), ("TARGET", 101.02, 10.0)])
def test_a_fill_of_the_resting_stop_or_target_closes_the_trade(live, leg, price, profit):
    entry = opened()
    assert S.report("u1", {"id": entry["id"], "status": "PROTECTIVE_FILLED", "leg": leg, "filled": 10, "price": price}, NOON)
    t = only()
    assert (t["status"], t["close_reason"], t["profit"]) == ("CLOSED", leg, profit)
    mine(held=0)
    T.evaluate("u1", NOON)
    assert fetch() == []


def test_the_score_exit_and_the_market_close_send_a_close(live):
    opened()
    T.on_paper_event({"type": "EXIT", "trade_id": 1, "strategy": "grok", "symbol": "AMZN", "side": "LONG",
                      "reason": "SCORE_EXIT"}, NOON)
    assert fetch()[0]["reason"] == "SCORE_EXIT"


def test_a_score_exit_that_arrives_before_the_fill_is_not_lost(live):
    T.on_paper_event(signal(), NOON)
    entry = fetch()[0]
    T.on_paper_event({"type": "EXIT", "trade_id": 1, "strategy": "grok", "symbol": "AMZN", "side": "LONG",
                      "reason": "SCORE_EXIT"}, NOON)
    answer(entry, "FILLED", filled=10, price=100.02, protected=True)
    mine(held=10)
    T.evaluate("u1", NOON)
    assert fetch()[0]["reason"] == "SCORE_EXIT"


def test_the_market_close_sends_a_close(live):
    opened()
    T.evaluate("u1", datetime(2026, 11, 30, 15, 45, tzinfo=ET))
    assert S.pull("u1", datetime(2026, 11, 30, 15, 45, tzinfo=ET))[0]["reason"] == "EOD_CLOSE"


@pytest.mark.parametrize("status,final", [("REJECTED", "CLOSE_FAILED"), ("CANCELLED", "CLOSE_FAILED"),
                                          ("PARTIAL", "CLOSE_FAILED"), ("UNKNOWN", "CLOSE_UNKNOWN")])
def test_a_failed_close_is_a_red_warning_and_an_alert(live, status, final):
    alerts = []
    live.setattr(svc, "_notify", alerts.append)
    opened()
    feed(99.00, 99.02)
    T.evaluate("u1", NOON)
    answer(fetch()[0], status, filled=4 if status == "PARTIAL" else 0)
    t = only()
    assert t["status"] == final and ("TAKION" in t["warning"]) and any("TAKION" in a for a in alerts)
    assert t["shares"] == (6 if status == "PARTIAL" else 10)


def test_a_broker_stop_move_that_is_not_confirmed_is_warned(live):
    opened()
    feed(100.82, 100.84)
    T.evaluate("u1", NOON)
    (cmd,) = fetch()
    assert cmd["type"] == "MOVE_STOP" and cmd["stop"] == 100.02
    answer(cmd, "REJECTED", detail="no")
    assert "not moved" in only()["warning"]


# --------------------------------------------------------------------------- off by default, routes, relay
def test_the_sender_is_off_by_default(world):
    assert S.enabled() is False and T.BROKER is None


def test_sender_routes_exist_only_with_both_switches_and_the_device_key(live):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import auth_service
    import takion_routes
    app = FastAPI()
    app.include_router(takion_routes.router)
    c = TestClient(app)
    for path in ("/api/takion/connector/commands", "/api/takion/connector/report"):
        assert auth_service.is_public_path(path) is False and c.post(path, json={}).status_code == 404
    live.setenv("TAKION_CONNECTOR_ENABLED", "true")
    live.delenv("TAKION_SENDER_ENABLED")
    assert c.post("/api/takion/connector/commands", json={}).status_code == 404
    live.setenv("TAKION_SENDER_ENABLED", "true")
    assert c.post("/api/takion/connector/commands", json={}).status_code == 401


def test_arming_is_an_admin_action(live):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import auth_service
    import takion_routes
    live.setattr(auth_service, "current_user", lambda request: {"username": "u1", "role": "user"})
    app = FastAPI()
    app.include_router(takion_routes.router)
    assert TestClient(app).post("/api/takion/admin/arm", json={"user": "u1"}).status_code == 403


def test_the_connector_fetches_only_for_an_armed_module_and_returns_results(tmp_path):
    sys.path.insert(0, str(Path(T.__file__).resolve().parents[1] / "takion" / "connector_py"))
    import connector
    folder = tmp_path / "order_module"
    (folder / "outbox").mkdir(parents=True)
    assert connector.module_state(folder, 10_000) == {"order_module_armed": False}
    (folder / "armed.json").write_text(json.dumps({"armed": True, "ticket": "abc", "utc_ms": 10_000}), encoding="utf-8")
    assert connector.module_state(folder, 11_000) == {"order_module_armed": True, "armed_ticket": "abc"}
    assert connector.module_state(folder, 13_000) == {"order_module_armed": False}
    (folder / "outbox" / "1.json").write_text(json.dumps({"id": "a1", "status": "FILLED"}), encoding="utf-8")
    calls = []

    def send(url, body, key=None):
        calls.append(url.rsplit("/", 1)[1])
        return {"commands": [{"id": "a2", "type": "ENTRY"}, {"id": "../bad"}]}

    connector.relay("https://x", "k", folder, False, send)
    assert calls == ["report"] and not list((folder / "outbox").glob("*.json"))
    connector.relay("https://x", "k", folder, True, send)
    assert [p.name for p in (folder / "inbox").glob("*")] == ["a2.json"]


def test_no_order_module_exists_in_the_repository():
    root = Path(T.__file__).resolve().parents[1] / "takion"
    assert not (root / "order_module").exists()
    text = (Path(S.__file__)).read_text(encoding="utf-8")
    assert "import socket" not in text and "urllib" not in text
