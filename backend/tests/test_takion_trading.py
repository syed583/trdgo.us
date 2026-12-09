"""Takion per-user connection and auto-trade rules, against a FAKE Takion and a FAKE broker. Nothing here, or in the
code under test, can reach Takion: the fixture also fails the test if any network connection is attempted."""
import json
import socket
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

import takion_connect as C
import takion_service as svc
import takion_trading as T

ET = ZoneInfo("America/New_York")
NOON = datetime(2026, 11, 30, 12, 0, tzinfo=ET)              # a normal Monday
ACC = "******AB"
TICKETS: dict = {}
FEED_USER, FEED_ACC = "feed-operator", "******UH"


class FakeBroker:
    def __init__(self):
        self.entries, self.closes, self.moves = [], [], []
        self.entry_answer = lambda o: {"status": "FILLED", "filled": o["shares"], "price": o["limit_price"], "protected": True}
        self.close_answer = lambda o: {"status": "FILLED", "filled": o["close_quantity"], "price": o["close_price"]}

    def place_entry(self, user, order):
        self.entries.append((user, order))
        return self.entry_answer(order)

    def close(self, user, order):
        self.closes.append((user, order))
        return self.close_answer(order)

    def move_stop(self, user, trade, price):
        self.moves.append((user, price))
        return True


def snap(bid=100.00, ask=100.02, held=0, age=200, **kw):
    s = {"v": 1, "account": ACC, "simulation": False, "md_connected": True, "extension_entitled": True,
         "positions_readable": True, "limits": {"max_order_size": 500},
         "symbols": [{"symbol": "AMZN", "bid": bid, "ask": ask, "quote_age_ms": age, "quote_utc_ms": 1, "exchange": "NASDAQ",
                      "round_lot": 40, "round_lots_only": False}],
         "positions": [{"symbol": "AMZN", "shares": held, "avg_price": ask, "bid": bid, "ask": ask, "quote_age_ms": age}] if held else []}
    s.update(kw)
    return s


@pytest.fixture()
def world(monkeypatch, tmp_path):
    real_connect = socket.socket.connect

    def loopback_only(self, address):                       # asyncio on Windows builds its wake-up pair on 127.0.0.1
        host = address[0] if isinstance(address, tuple) else str(address)
        if host not in ("127.0.0.1", "::1") or (isinstance(address, tuple) and address[1] == 17891):
            raise AssertionError("a real network connection was attempted: %s" % (address,))
        return real_connect(self, address)

    def no_network(*a, **k):
        raise AssertionError("a real network connection was attempted")
    monkeypatch.setattr(socket.socket, "connect", loopback_only)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(svc, "STATE_DIR", tmp_path / "state")
    for d in (C._codes, C._snaps):
        d.clear()
    C._tries.clear()
    T._alerted.clear()
    TICKETS.clear()
    for name in ("TAKION_ORDERS_ENABLED", "TAKION_LIVE_APPROVED", "TAKION_LIVE_ACCOUNTS", "TAKION_CONNECTOR_ENABLED",
                 "TAKION_ALERT_WEBHOOK_URL", "TAKION_SENDER_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TAKION_SHARED_FEED_ENABLED", "true")
    monkeypatch.setenv("TAKION_ARM_KEY", "k" * 40)
    monkeypatch.setenv("TAKION_FEED_USER", FEED_USER)
    monkeypatch.setenv("TAKION_FEED_ACCOUNT", FEED_ACC)
    monkeypatch.setattr(T, "BROKER", None)
    monkeypatch.setattr(T, "CLOSE_RETRY_S", 0.0)
    monkeypatch.setattr(T, "FILL_GRACE_S", 0.0)
    return monkeypatch


def feed(bid=100.00, ask=100.02, age=200, **kw):
    """The shared data account pushes a snapshot (pairing it the first time)."""
    if FEED_USER not in C.paired_users():
        C.pair(C.new_pair_code(FEED_USER)["code"])
    C.receive(FEED_USER, snap(bid, ask, age=age, account=FEED_ACC, **kw))


def approve(user="u1", symbol="AMZN", quantity=10, day="2026-11-30"):
    return C.add_approval(user, C.status(user)["account"], symbol, quantity, day, "owner")


def arm(user="u1", day="2026-11-30"):
    ticket = C.ticket_of(C.arm(user, day, C.arming_phrase(C.approval_for(user, day)), "owner"))
    TICKETS[user] = ticket
    return ticket


def connect_user(user="u1", s=None):
    key = C.pair(C.new_pair_code(user)["code"])
    C.receive(user, dict(s or snap(), order_module_armed=True))
    return key


def mine(user="u1", armed=True, **kw):
    """A snapshot from a user's own connector."""
    C.receive(user, snap(order_module_armed=armed, **dict({"armed_ticket": TICKETS.get(user)}, **kw)))


def ready(world, user="u1", **settings):
    """Everything on: global switch, owner approval, user switch, decisions, mapping and a fake broker."""
    broker = FakeBroker()
    world.setattr(T, "BROKER", broker)
    world.setenv("TAKION_ORDERS_ENABLED", "true")
    world.setenv("TAKION_LIVE_APPROVED", "true")
    world.setenv("TAKION_LIVE_ACCOUNTS", ACC)
    connect_user(user)
    feed()
    C.set_mapping("AMZN", "AMZN")
    approve(user)
    arm(user)
    mine(user)
    C.set_owner_rules({"level_basis": "distance", "position_rule": "one_per_symbol", "close_order": "reprice"})
    C.update_settings(user, dict({"shares": 10, "max_positions": 3}, **settings))
    C.update_settings(user, {"auto": True})
    return broker


def signal(side="LONG", trade_id=1, **kw):
    sign = 1 if side == "LONG" else -1
    return dict({"type": "ENTRY", "trade_id": trade_id, "strategy": "grok", "symbol": "AMZN", "side": side,
                 "entry": 99.00, "stop": 99.00 - sign * 1.0, "target": 99.00 + sign * 1.0, "score": 72}, **kw)


def opened(world, side="LONG", user="u1"):
    broker = ready(world, user)
    T.on_paper_event(signal(side), NOON)
    mine(user, held=10 if side == "LONG" else -10)
    return broker


def only():
    (t,) = T.trades()
    return t


# --------------------------------------------------------------------------- connect and disconnect
def test_pairing_is_one_time_and_only_a_hash_is_stored(world):
    code = C.new_pair_code("u1")["code"]
    key = C.pair(code)
    with pytest.raises(ValueError):
        C.pair(code)
    text = (svc.STATE_DIR / "connectors.json").read_text(encoding="utf-8")
    assert key not in text and C.user_of_key(key) == "u1" and C.user_of_key("x" * 43) is None


def test_expired_codes_and_guessing_are_refused(world):
    code = C.new_pair_code("u1")["code"]
    C._codes[code] = ("u1", 0)
    with pytest.raises(ValueError):
        C.pair(code)
    for _ in range(C.MAX_PAIR_TRIES):
        with pytest.raises(ValueError):
            C.pair("WRONG")
    with pytest.raises(ValueError, match="too many"):
        C.pair(C.new_pair_code("u1")["code"])


def test_disconnect_revokes_the_key_forgets_the_data_and_switches_auto_off(world):
    ready(world)
    key = C.pair(C.new_pair_code("u1")["code"])
    C.disconnect("u1")
    assert C.user_of_key(key) is None and C.latest("u1") == (None, None)
    assert C.status("u1")["connected"] is False and C.settings("u1")["auto"] is False


def test_only_a_masked_account_is_accepted_and_it_cannot_change(world):
    connect_user()
    with pytest.raises(ValueError, match="masked"):
        C.receive("u1", snap(account="ABCD1234"))
    with pytest.raises(ValueError, match="different"):
        C.receive("u1", snap(account="******CD"))
    assert C.status("u1")["account_type"] == "not confirmed"
    world.setenv("TAKION_LIVE_ACCOUNTS", ACC)
    assert C.status("u1")["account_type"].startswith("real")


def test_one_users_positions_are_never_anothers(world):
    connect_user("u1", snap(held=10))
    connect_user("u2", snap(account="******CD"))
    C.set_mapping("AMZN", "AMZN")
    assert len(T.monitor("u1")) == 1 and T.monitor("u2") == []


# --------------------------------------------------------------------------- quotes
def test_the_shared_quote_is_shown_to_every_user_then_goes_stale(world):
    feed()
    connect_user("u1")
    C.set_mapping("AMZN", "AMZN")
    for who in ("u1", "u2", "someone-not-paired"):
        row = T.board(who)[0]
        assert (row["exchange"], row["bid"], row["ask"], row["state"]) == ("NASDAQ", 100.00, 100.02, "live")
    feed(age=3001)
    row = T.board("u1")[0]
    assert row["state"] == "stale" and row["bid"] is None and row["quote_utc_ms"] is None


def test_the_total_age_counts_the_time_held_here(world):
    feed(age=2500)
    C.set_mapping("AMZN", "AMZN")
    assert T.board("u1")[0]["state"] == "live"
    snapshot, got = C._snaps[FEED_USER]
    C._snaps[FEED_USER] = (snapshot, got - 0.9)                     # 2.5 s at source + 0.9 s here
    assert T.board("u1")[0]["state"] == "stale"


@pytest.mark.parametrize("break_it", [
    lambda m: m.delenv("TAKION_SHARED_FEED_ENABLED"),
    lambda m: m.setenv("TAKION_FEED_ACCOUNT", "******ZZ"),
    lambda m: m.delenv("TAKION_FEED_USER")])
def test_without_the_configured_feed_there_is_no_quote_and_no_entry(world, break_it):
    broker = ready(world)
    break_it(world)
    assert T.board("u1")[0]["bid"] is None
    assert T.enter("u1", signal(), NOON) == "SKIPPED" and broker.entries == []


def test_a_users_own_quotes_are_dropped_and_price_nobody(world):
    broker = ready(world)
    connect_user("u2", snap(account="******CD"))
    C.update_settings("u2", {"shares": 10, "max_positions": 3, "auto": True})
    approve("u2")
    arm("u2")
    world.setenv("TAKION_LIVE_ACCOUNTS", "%s,******CD" % ACC)
    mine("u1", bid=50.00, ask=50.02)                                # a user's connector claims other prices
    C.receive("u2", snap(900.00, 900.02, account="******CD", order_module_armed=True, armed_ticket=TICKETS["u2"]))
    for user in ("u1", "u2"):
        stored = C.latest(user)[0]
        assert all("bid" not in r and "ask" not in r for r in stored["symbols"] + stored["positions"])
    T.on_paper_event(signal(), NOON)
    assert sorted((u, o["limit_price"]) for u, o in broker.entries) == [("u1", 100.02), ("u2", 100.02)]


def test_the_data_account_never_trades_and_cannot_be_approved(world):
    broker = ready(world)
    C.update_settings(FEED_USER, {"shares": 10, "max_positions": 3, "auto": True})
    with pytest.raises(ValueError, match="quotes only"):
        approve(FEED_USER)
    world.setenv("TAKION_LIVE_ACCOUNTS", "%s,%s" % (ACC, FEED_ACC))
    assert T.enter(FEED_USER, signal(), NOON) == "SKIPPED"
    assert broker.entries == [] and "never trades" in svc.read_log(FEED_USER)[0]["detail"]


def test_a_second_user_logged_in_to_the_data_account_cannot_trade_either(world):
    ready(world)
    connect_user("u3", snap(account=FEED_ACC))
    assert C.is_data_account("u3") is True


def test_only_the_data_connector_is_asked_to_follow_symbols(world):
    C.set_mapping("AMZN", "AMZN")
    assert C.follow_list(FEED_USER) == ["AMZN"] and C.follow_list("u1") == []


# --------------------------------------------------------------------------- the first live run
def test_an_approval_is_at_most_ten_shares_for_a_mapped_symbol_of_a_paired_account(world):
    ready(world)
    for bad in (("u1", ACC, "AMZN", 11, "2026-11-30"), ("u1", ACC, "AMZN", 0, "2026-11-30"),
                ("u1", "******ZZ", "AMZN", 10, "2026-11-30"), ("u1", ACC, "TSLA", 10, "2026-11-30"),
                ("u1", ACC, "AMZN", 10, "tomorrow"), ("nobody", ACC, "AMZN", 10, "2026-11-30")):
        with pytest.raises(ValueError):
            C.add_approval(*bad, "owner")


@pytest.mark.parametrize("change,word", [
    (lambda: C.remove_approval("u1"), "no written approval"),
    (lambda: approve(day="2026-12-01"), "no written approval"),
    (lambda: (C.set_mapping("MSFT", "MSFT"), approve(symbol="MSFT")), "for MSFT only"),
    (lambda: C.update_settings("u1", {"shares": 11}), "exceed the approved quantity"),
    (lambda: approve(quantity=5), "exceed the approved quantity")])
def test_an_entry_outside_the_written_approval_is_refused(world, change, word):
    broker = ready(world)
    change()
    assert T.enter("u1", signal(), NOON) == "SKIPPED"
    assert broker.entries == [] and word in svc.read_log("u1")[0]["detail"]


def test_the_first_run_is_one_entry_of_ten_shares(world):
    broker = ready(world)
    T.enter("u1", signal(), NOON)
    mine(held=10)
    T.evaluate("u1", datetime(2026, 11, 30, 15, 45, tzinfo=ET))
    mine(held=0)
    assert T.enter("u1", signal(trade_id=2), NOON) == "SKIPPED"
    assert [o["shares"] for _u, o in broker.entries] == [10] and "already been used" in svc.read_log("u1")[0]["detail"]


@pytest.mark.parametrize("armed", [False, None])
def test_an_unarmed_order_module_means_no_order(world, armed):
    broker = ready(world)
    mine(armed=armed)
    assert T.enter("u1", signal(), NOON) == "SKIPPED"
    assert broker.entries == [] and "not armed" in svc.read_log("u1")[0]["detail"]


def test_the_stop_and_target_go_to_the_broker_with_the_entry(world):
    broker = ready(world)
    T.enter("u1", signal(), NOON)
    order = broker.entries[0][1]
    assert order["stop"] < order["limit_price"] < order["target"] and only()["warning"] is None


# --------------------------------------------------------------------------- the switches
@pytest.mark.parametrize("off,word", [("TAKION_ORDERS_ENABLED", "global order switch"),
                                      ("TAKION_LIVE_APPROVED", "owner has not approved"),
                                      ("TAKION_LIVE_ACCOUNTS", "owner has not approved")])
def test_without_the_global_switch_or_the_owner_approval_no_order(world, off, word):
    broker = ready(world)
    world.delenv(off)
    assert T.enter("u1", signal(), NOON) == "SKIPPED"
    assert broker.entries == [] and word in svc.read_log("u1")[0]["detail"]


def test_a_user_switch_off_means_no_order_and_the_default_is_off(world):
    broker = ready(world)
    C.update_settings("u1", {"auto": False})
    T.on_paper_event(signal(), NOON)
    assert broker.entries == [] and C.settings("nobody")["auto"] is False


def test_in_this_build_there_is_no_adapter_so_nothing_is_ever_sent(world):
    ready(world)
    world.setattr(T, "BROKER", None)
    assert T.enter("u1", signal(), NOON) == "SKIPPED"
    assert "not built" in svc.read_log("u1")[0]["detail"] and T.trades() == []


def test_auto_cannot_be_switched_on_without_shares_and_a_limit(world):
    with pytest.raises(ValueError):
        C.update_settings("u9", {"auto": True})


@pytest.mark.parametrize("rule", ["level_basis", "position_rule", "close_order"])
def test_an_undecided_owner_rule_blocks_entries(world, rule):
    broker = ready(world)
    C.set_owner_rules({rule: None})
    assert T.enter("u1", signal(), NOON) == "SKIPPED" and broker.entries == []


# --------------------------------------------------------------------------- entry
@pytest.mark.parametrize("side,price,stop,target", [("LONG", 100.02, 99.02, 101.02), ("SHORT", 100.00, 101.00, 99.00)])
def test_switch_on_sends_one_order_at_ask_or_bid_with_stop_and_target(world, side, price, stop, target):
    broker = ready(world)
    T.on_paper_event(signal(side), NOON)
    T.on_paper_event(signal(side), NOON)                       # the same signal again
    ((user, order),) = broker.entries
    assert user == "u1" and order["shares"] == 10 and order["limit_price"] == price
    assert (order["stop"], order["target"]) == (stop, target)
    assert only()["status"] == "OPEN" and only()["warning"] is None


def test_the_levels_choice_keeps_the_paper_prices(world):
    broker = ready(world)
    C.set_owner_rules({"level_basis": "levels"})
    T.enter("u1", signal(entry=100.0, stop=99.0, target=101.0), NOON)
    assert (broker.entries[0][1]["stop"], broker.entries[0][1]["target"]) == (99.0, 101.0)


def test_only_the_users_own_account_is_traded(world):
    broker = ready(world)
    connect_user("u2", snap(account="******CD"))               # paired, auto off
    T.on_paper_event(signal(), NOON)
    assert [u for u, _ in broker.entries] == ["u1"]


@pytest.mark.parametrize("change,word", [
    (lambda: C.set_mapping("AMZN", ""), "no Takion mapping"),
    (lambda: feed(age=3001), "stale"),
    (lambda: mine(held=5), "already holds"),
    (lambda: mine(positions_readable=False), "cannot be read"),
    (lambda: mine(md_connected=False), "not live"),
    (lambda: mine(limits={"max_order_size": 5}), "maximum"),
])
def test_an_entry_is_refused_with_its_reason(world, change, word):
    broker = ready(world)
    change()
    assert T.enter("u1", signal(), NOON) == "SKIPPED"
    assert broker.entries == [] and word in svc.read_log("u1")[0]["detail"]


def test_the_position_limit_counts_outside_positions(world):
    broker = ready(world, max_positions=1)
    mine(positions=[{"symbol": "MSFT", "shares": 3, "avg_price": 1.0}])
    assert T.enter("u1", signal(), NOON) == "SKIPPED" and broker.entries == []


@pytest.mark.parametrize("answer", [{"status": "UNKNOWN"}, None])
def test_an_unknown_entry_is_never_sent_again_and_blocks_the_symbol(world, answer):
    broker = ready(world)

    def boom(order):
        if answer is None:
            raise TimeoutError()
        return answer
    broker.entry_answer = boom
    assert T.enter("u1", signal(), NOON) == "UNKNOWN"
    assert "check Takion" in only()["warning"]
    assert T.enter("u1", signal(trade_id=2), NOON) == "SKIPPED" and len(broker.entries) == 1


def test_a_fill_without_confirmed_broker_stop_and_target_is_warned(world):
    broker = ready(world)
    broker.entry_answer = lambda o: {"status": "FILLED", "filled": 10, "price": 100.05}
    T.enter("u1", signal(), NOON)
    t = only()
    assert "did not confirm" in t["warning"] and (t["stop"], t["target"]) == (99.05, 101.05)   # moved to the real fill


# --------------------------------------------------------------------------- each close rule
@pytest.mark.parametrize("side,bid,ask,reason", [
    ("LONG", 99.00, 99.02, "STOP"), ("LONG", 101.05, 101.07, "TARGET"),
    ("SHORT", 100.98, 101.00, "STOP"), ("SHORT", 98.90, 98.95, "TARGET")])
def test_stop_and_target_close_on_the_users_own_bid_or_ask(world, side, bid, ask, reason):
    broker = opened(world, side)
    feed(bid, ask)
    T.evaluate("u1", NOON)
    ((_, order),) = broker.closes
    assert order["close_reason"] == reason and order["close_price"] == (bid if side == "LONG" else ask)
    assert only()["status"] == "CLOSED"


def test_breakeven_moves_the_stop_to_the_fill_at_point_four_atr(world):
    broker = opened(world)                                      # fill 100.02, target distance 1.0 = 0.5 ATR, ATR 2.0
    feed(100.81, 100.83)              # +0.79 < 0.80
    T.evaluate("u1", NOON)
    assert only()["stop"] == 99.02 and broker.moves == []
    feed(100.82, 100.84)              # +0.80
    T.evaluate("u1", NOON)
    assert only()["stop"] == 100.02 and broker.moves == [("u1", 100.02)] and broker.closes == []


def test_the_score_exit_from_strategy_trades_closes(world):
    broker = opened(world)
    T.on_paper_event({"type": "EXIT", "trade_id": 1, "strategy": "grok", "symbol": "AMZN", "side": "LONG", "reason": "SCORE_EXIT"}, NOON)
    assert broker.closes[0][1]["close_reason"] == "SCORE_EXIT" and only()["status"] == "CLOSED"


def test_a_paper_stop_does_not_close_the_users_position(world):
    broker = opened(world)
    T.on_paper_event({"type": "EXIT", "trade_id": 1, "strategy": "grok", "symbol": "AMZN", "side": "LONG", "reason": "STOP"}, NOON)
    assert broker.closes == [] and only()["status"] == "OPEN"


@pytest.mark.parametrize("day,hh,mm,closes", [(30, 15, 44, 0), (30, 15, 45, 1), (27, 12, 44, 0), (27, 12, 45, 1)])
def test_the_market_close_exit_follows_early_close_days(world, day, hh, mm, closes):
    broker = ready(world)
    approve(day="2026-11-%02d" % day)
    arm(day="2026-11-%02d" % day)
    mine()
    T.enter("u1", signal(), datetime(2026, 11, day, 11, 0, tzinfo=ET))
    mine(held=10)
    T.evaluate("u1", datetime(2026, 11, day, hh, mm, tzinfo=ET))
    assert len(broker.closes) == closes
    if closes:
        assert broker.closes[0][1]["close_reason"] == "EOD_CLOSE"


def test_a_leftover_from_an_earlier_day_is_closed(world):
    broker = opened(world)
    T.evaluate("u1", datetime(2026, 12, 1, 10, 0, tzinfo=ET))
    assert broker.closes[0][1]["close_reason"] == "EOD_CLOSE"


# --------------------------------------------------------------------------- close failures
def eod():
    return datetime(2026, 11, 30, 15, 46, tzinfo=ET)


@pytest.mark.parametrize("break_it,word", [
    (lambda m: m.delenv("TAKION_ORDERS_ENABLED"), "global order switch"),
    (lambda m: C.update_settings("u1", {"auto": False}), "auto-trade is off"),
    (lambda m: feed(age=9000), "no fresh quote"),
    (lambda m: mine(held=10, md_connected=False), "cannot be read"),
    (lambda m: mine(held=10, armed=False), "not armed")])
def test_a_close_that_cannot_be_sent_is_a_red_warning_and_an_alert(world, break_it, word):
    broker = opened(world)
    alerts = []
    world.setattr(svc, "_notify", alerts.append)
    break_it(world)
    T.evaluate("u1", eod())
    T.evaluate("u1", eod())
    t = only()
    assert broker.closes == [] and t["status"] == "CLOSE_FAILED" and "CLOSE MANUALLY" in t["warning"] and word in t["warning"]
    assert len([a for a in alerts if "CLOSE MANUALLY" in a]) == 1
    assert T.monitor("u1")[0]["warning"] == t["warning"]


def test_a_rejected_close_is_retried_and_an_unknown_one_never(world):
    broker = opened(world)
    broker.close_answer = lambda o: {"status": "REJECTED", "detail": "route closed"}
    T.evaluate("u1", eod())
    T.evaluate("u1", eod())
    assert len(broker.closes) == 2 and only()["status"] == "CLOSE_FAILED"
    broker.close_answer = lambda o: {"status": "UNKNOWN"}
    T.evaluate("u1", eod())
    T.evaluate("u1", eod())
    assert len(broker.closes) == 3 and only()["status"] == "CLOSE_UNKNOWN" and "CHECK TAKION" in only()["warning"]


def test_a_partial_close_keeps_the_rest_open_and_warned(world):
    broker = opened(world)
    broker.close_answer = lambda o: {"status": "PARTIAL", "filled": 4}
    T.evaluate("u1", eod())
    assert only()["shares"] == 6 and only()["status"] == "CLOSE_FAILED"


def test_a_position_gone_at_takion_is_recorded_and_not_closed_again(world):
    broker = opened(world)
    mine(held=0)
    T.evaluate("u1", NOON)
    assert only()["status"] == "CLOSED_AT_BROKER" and broker.closes == []


# --------------------------------------------------------------------------- positions opened elsewhere
def test_outside_positions_are_read_only_and_never_closed(world):
    broker = ready(world)
    mine(held=25)
    row = T.monitor("u1")[0]
    assert row["origin"] == "opened outside Trade Go US" and row["stop"] is None
    T.evaluate("u1", eod())
    assert broker.closes == []


def test_only_our_own_shares_are_closed(world):
    broker = opened(world)
    mine(held=35)
    T.evaluate("u1", eod())
    assert broker.closes[0][1]["close_quantity"] == 10


# --------------------------------------------------------------------------- routes and the connector
def test_connector_routes_need_the_switch_and_the_device_key_and_return_no_order(world):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import auth_service
    import takion_routes
    assert auth_service.is_public_path("/api/takion/connector/snapshot") is False
    app = FastAPI()
    app.include_router(takion_routes.router)
    c = TestClient(app)
    assert c.post("/api/takion/connector/snapshot", json=snap()).status_code == 404
    world.setenv("TAKION_CONNECTOR_ENABLED", "true")
    assert auth_service.is_public_path("/api/takion/connector/pair") is True
    assert auth_service.is_public_path("/api/takion/me") is False and auth_service.is_public_path("/api/takion/admin") is False
    assert c.post("/api/takion/connector/snapshot", json=snap(), headers={"X-Takion-Device": "x" * 43}).status_code == 401
    key = c.post("/api/takion/connector/pair", json={"code": C.new_pair_code("u1")["code"]}).json()["device_key"]
    C.set_mapping("AMZN", "AMZN")
    r = c.post("/api/takion/connector/snapshot", json=snap(), headers={"X-Takion-Device": key})
    assert r.status_code == 200 and r.json() == {"status": "OK", "symbols": []}      # not the data account


def test_a_user_sees_only_their_own_and_owner_routes_are_admin_only(world):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import auth_service
    import takion_routes
    who = {"user": {"username": "u2", "role": "user"}}
    world.setattr(auth_service, "current_user", lambda request: who["user"])
    connect_user("u1", snap(held=10))
    app = FastAPI()
    app.include_router(takion_routes.router)
    c = TestClient(app)
    me = c.get("/api/takion/me").json()
    assert me["positions"] == [] and me["connection"]["paired"] is False
    assert c.get("/api/takion/admin/users").status_code == 403
    assert c.post("/api/takion/admin/map", json={"symbol": "A", "takion_symbol": "A"}).status_code == 403
    assert c.post("/api/takion/admin/rules", json={}).status_code == 403
    assert c.post("/api/takion/admin/approval", json={}).status_code == 403
    who["user"] = {"username": "boss", "role": "admin"}
    users = c.get("/api/takion/admin/users").json()["users"]
    assert users[0]["user"] == "u1" and "positions" not in users[0]
    assert c.get("/api/takion/me").json()["positions"] == []


def test_the_mapping_is_explicit(world):
    assert C.symbol_map() == {}
    C.set_mapping("BRK.B", "BRK.B")
    with pytest.raises(ValueError):
        C.set_mapping("OTHER", "BRK.B")
    with pytest.raises(ValueError):
        C.set_mapping("AMZN", "am zn")


def test_the_connector_reads_a_fresh_file_only_requires_https_and_writes_symbols(tmp_path):
    sys.path.insert(0, str(Path(T.__file__).resolve().parents[1] / "takion" / "connector_py"))
    import connector
    f = tmp_path / "takion_snapshot.json"
    f.write_text(json.dumps(dict(snap(), utc_ms=10_000)), encoding="utf-8")
    assert connector.snapshot_to_send(f, 11_000)["account"] == ACC and connector.snapshot_to_send(f, 13_000) is None
    assert connector.check_server("https://example.test/x") == "https://example.test"
    for bad in ("http://example.test", "https://u:p@example.test", "ftp://x"):
        with pytest.raises(ValueError):
            connector.check_server(bad)
    connector.write_symbols(tmp_path, ["AMZN", "bad;rm", "MSFT"])
    assert (tmp_path / "monitor.ini").read_text() == "[monitor]\nsymbols=AMZN,MSFT\n"
    src = Path(connector.__file__).read_text(encoding="utf-8").lower()
    assert not any(w in src for w in ("getpass", "input(", "--password", '"password"')) and "17891" not in src


def test_the_network_guard_itself_works(world):
    with pytest.raises(AssertionError, match="real network"):
        socket.socket().connect(("203.0.113.9", 443))
    with pytest.raises(AssertionError, match="real network"):
        socket.create_connection(("mt5.mtapi.io", 443))


def test_no_takion_module_can_reach_a_broker():
    root = Path(T.__file__).parent
    for name in ("takion_connect.py", "takion_trading.py"):
        text = (root / name).read_text(encoding="utf-8")
        assert "import socket" not in text and "urllib" not in text and "mt5_bridge" not in text, name
    assert T.BROKER is None                                       # the sender is off unless TAKION_SENDER_ENABLED


def test_the_board_shows_min_and_max_quantity_from_the_same_feed(world):
    feed()
    C.set_mapping("AMZN", "AMZN")
    row = T.board("u1")[0]
    assert "min" in row and "max" in row and (row["bid"], row["ask"]) == (100.00, 100.02)
