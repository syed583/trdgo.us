"""MT5 auto-trading (mt5_bridge + mt5_autotrade + mt5_routes) against a FAKE mtapi.io HTTP endpoint: no network, no broker.

Pins the owner's policy: switch default OFF, unmapped never trades, exact paper quantity converted to lots with the contract
size and rounded DOWN to the broker step (below the minimum -> skip + log), BUY/SELL market orders with server-side SL/TP,
score exits close with up to 3 attempts then a logged failure, broker-side SL/TP detected and logged, rejections (HTTP 201
ExceptionResult) logged with the full reason and never retried forever, partial fills recorded, one position per symbol/side,
operator-only routes, password and session token never in the audit log or any response."""
from __future__ import annotations

import json
import urllib.parse

import pytest

import mt5_autotrade as AT
import mt5_bridge as B

TOKEN = "sess-9f3a-TOKEN"


class FakeMtapi:
    """Answers the mtapi.io paths the bridge uses, with scripted refusals per test."""

    def __init__(self):
        self.calls = []                       # (path, params)
        self.login_ok = True
        # SymbolParams = {symbol, symbolInfo, symbolGroup} (swagger): rules in symbolGroup (minLots/maxLots/lotsStep/tradeMode), contract in symbolInfo
        self.symbols = {"AAPL": {"symbol": "AAPL", "symbolInfo": {"contractSize": 1.0, "digits": 2, "tickSize": 0.01, "description": "Apple"}, "symbolGroup": {"groupName": "Stocks", "tradeMode": 4, "minLots": 1.0, "maxLots": 10000.0, "lotsStep": 1.0, "minVolume": 10000, "maxVolume": 100000000, "volumeStep": 10000}},
                        "TSLA.NAS": {"symbol": "TSLA.NAS", "symbolInfo": {"contractSize": 100.0, "digits": 2, "tickSize": 0.01}, "symbolGroup": {"groupName": "Stocks", "tradeMode": 4, "minLots": 0.1, "maxLots": 100.0, "lotsStep": 0.1}}}
        self.quotes = {"AAPL": (100.0, 100.1), "TSLA.NAS": (200.0, 200.2)}
        self.positions = {}
        self.deals = {}
        self.next_ticket = 500
        self.send_script = []                 # list of ExceptionResult dicts or None per OrderSendSafe
        self.close_script = []
        self.fill_fraction = 1.0

    def __call__(self, url, timeout=None):
        u = urllib.parse.urlparse(url)
        path = u.path.strip("/").split("/")[-1]
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        self.calls.append((path, q))
        if path == "ConnectEx":
            assert "id" not in q and q["user"] == "123" and q["server"] == "STGlobalMarketsLtd-Live-1"
            return (200, json.dumps(TOKEN)) if self.login_ok else (201, json.dumps({"code": 65538, "message": "Invalid account", "nodeName": "mt5-1", "stackTrace": "...", "user": 123}))
        if q.get("id") != TOKEN:
            return 201, json.dumps({"code": 1, "message": "Invalid token", "nodeName": "mt5-1", "user": 0})
        if path == "Symbols":
            return 200, json.dumps({n: {"description": n} for n in self.symbols})          # swagger: a map symbol -> SymbolInfo
        if path == "AccountSummary":
            return 200, json.dumps({"balance": 10000.0, "equity": 10010.0, "currency": "USD", "freeMargin": 9000.0, "leverage": 100, "type": "Demo", "name": "Demo", "company": "ST"})
        if path == "SymbolParams":
            d = self.symbols.get(q["symbol"])
            return (200, json.dumps(d)) if d else (201, json.dumps({"code": 4301, "message": "Symbol not found: " + q["symbol"], "nodeName": "mt5-1", "user": 123}))
        if path == "GetQuote":
            t = self.quotes.get(q["symbol"])
            return (200, json.dumps({"symbol": q["symbol"], "bid": t[0], "ask": t[1], "last": t[0], "time": "2026-11-11T15:00:00", "volume": 0})) if t else (201, json.dumps({"code": 2, "message": "No quote", "nodeName": "mt5-1"}))
        if path == "OrderSendSafe":
            code = self.send_script.pop(0) if self.send_script else None
            if code:
                return 201, json.dumps(code)
            self.next_ticket += 1
            lots = float(q["volume"]) * self.fill_fraction
            px = self.quotes[q["symbol"]][1 if q["operation"] == "0" else 0]
            self.positions[self.next_ticket] = {"ticket": self.next_ticket, "symbol": q["symbol"], "orderType": "Buy" if q["operation"] == "0" else "Sell", "lots": lots, "openPrice": px,
                                                "stopLoss": float(q.get("stoploss") or 0), "takeProfit": float(q.get("takeprofit") or 0), "profit": 0.0, "expertId": int(q["expertID"]), "comment": q.get("comment"), "openTime": "2026-11-11T15:00:00"}
            return 200, json.dumps(self.positions[self.next_ticket])
        if path == "OpenedOrders":
            return 200, json.dumps(list(self.positions.values()))
        if path == "OrderCloseSafe":
            code = self.close_script.pop(0) if self.close_script else None
            if code:
                return 201, json.dumps(code)
            p = self.positions.pop(int(q["ticket"]), None)
            if not p:
                return 201, json.dumps({"code": 10036, "message": "Position not found", "nodeName": "mt5-1"})
            return 200, json.dumps({"ticket": p["ticket"], "lots": p["lots"], "closePrice": self.quotes[p["symbol"]][0]})
        if path == "HistoryDealsByPositionId":
            return 200, json.dumps(self.deals.get(int(q["ticket"]), []))
        if path == "Disconnect":
            return 200, "true"
        return 404, "no such path"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    m = FakeMtapi()
    B._reset_for_tests(m)
    monkeypatch.setattr(AT, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(AT, "CRED_FILE", tmp_path / "sec" / "mt5_credentials.json")
    monkeypatch.setenv("AUTO_TRADE", "1")
    for k in ("MT5_LOGIN", "MT5_PASSWORD", "MT5_SERVER", "MT5_BASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(AT, "_software_symbols_uncached", lambda: ["AAPL", "TSLA", "NVDA"])
    monkeypatch.setattr(AT, "_symbols_cache", {"at": 0.0, "symbols": None})
    monkeypatch.setattr(AT, "_ignore_automap_on_connect", True)
    monkeypatch.setattr(AT, "_sweeper_started", {"done": True})                       # never start the real sweeper thread from a test
    monkeypatch.setattr(AT, "_sweep_state", {"last_sweep_date": None, "last_sweep_at": None, "last_retry_at": None, "closed_today": 0, "pending_retried": 0})
    AT._automap.update(running=False, error=None)
    AT._conn.update(connected=False, account=None, since=None, last_error=None, server=None, base_url=None)
    yield m
    B._reset_for_tests(None)
    AT._conn.update(connected=False, account=None, since=None, last_error=None, server=None, base_url=None)


def _audit():
    p = AT.STATE_DIR / AT.AUDIT_FILE
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def _connected(fake):
    r = AT.connect(123, "s3cret-pass", "STGlobalMarketsLtd-Live-1", base_url="https://mt5.mtapi.io/")
    assert r["ok"] and AT.status()["connected"], r
    AT.set_mapping("AAPL", "AAPL")
    AT.set_mapping("TSLA", "TSLA.NAS")
    return r


def entry(**kw):
    e = {"type": "ENTRY", "trade_id": 1, "strategy": "grok", "symbol": "AAPL", "side": "LONG", "shares": 99, "entry": 100.05, "stop": 98.0, "target": 104.0}
    e.update(kw)
    return e


def _sent(fake):
    return [q for p, q in fake.calls if p == "OrderSendSafe"]


def _closes(fake):
    return [q for p, q in fake.calls if p == "OrderCloseSafe"]


# ---------------------------------------------------------------- switch, connection, credentials
def test_master_switch_defaults_off_and_blocks_every_order(fake, monkeypatch):
    monkeypatch.delenv("AUTO_TRADE", raising=False)
    assert AT.auto_trade_enabled() is False
    _connected(fake)
    assert AT.on_paper_event(entry()) == {"ok": False, "reason": "AUTO_TRADE_OFF"} and _sent(fake) == []


def test_connect_uses_connectex_keeps_the_token_in_memory_and_never_logs_secrets(fake):
    _connected(fake)
    assert fake.calls[0][0] == "ConnectEx" and fake.calls[1] == ("AccountSummary", {"id": TOKEN})
    raw = AT.CRED_FILE.read_text(encoding="utf-8")
    assert "s3cret-pass" not in raw and TOKEN not in raw and AT.load_credentials()["password"] == "s3cret-pass" and AT.load_credentials()["base_url"] == "https://mt5.mtapi.io/"
    aud = (AT.STATE_DIR / AT.AUDIT_FILE).read_text(encoding="utf-8")
    assert "s3cret-pass" not in aud and TOKEN not in aud
    st = AT.status()
    assert st["connected"] and st["account"]["login"] == 123 and st["account"]["account_kind"] == "DEMO" and st["account"]["balance"] == 10000.0
    assert "s3cret-pass" not in json.dumps(st) and TOKEN not in json.dumps(st) and st["base_url"] == "https://mt5.mtapi.io/"
    AT.disconnect(forget=True)
    assert not AT.CRED_FILE.exists() and AT.status()["connected"] is False and B.connected() is False


def test_a_failed_login_is_reported_with_the_api_message_and_audited(fake):
    fake.login_ok = False
    r = AT.connect(123, "x", "STGlobalMarketsLtd-Live-1")
    assert not r["ok"] and r["reason"] == "API_ERROR" and "Invalid account" in r["detail"] and r["error_code"] == 65538 and AT.status()["connected"] is False
    assert any(a["event"] == "CONNECT_FAILED" and "Invalid account" in a["detail"] for a in _audit())


def test_a_transport_error_is_a_result_not_an_exception(fake, monkeypatch):
    _connected(fake)
    monkeypatch.setattr(B, "_http_get", lambda url, timeout=None: (_ for _ in ()).throw(OSError("network down")))
    r = B.account()
    assert not r["ok"] and r["reason"] == "TRANSPORT" and "network down" in r["detail"]


# ---------------------------------------------------------------- mapping
def test_mapping_verifies_against_the_broker_and_unmapped_never_trades(fake):
    assert AT.mapping_rows()["summary"] == "0 of 3 symbols mapped (12 excluded)"
    _connected(fake)
    m = AT.mapping_rows()
    assert m["summary"] == "2 of 3 symbols mapped (12 excluded)" and {r["symbol"]: r["status"] for r in m["rows"]} == {"AAPL": "MAPPED", "TSLA": "MAPPED", "NVDA": "UNMAPPED"}
    assert AT.set_mapping("NVDA", "NVDA.XYZ")["status"] == "UNVERIFIED"
    assert AT.on_paper_event(entry(symbol="NVDA"))["reason"] == "UNMAPPED" and _sent(fake) == []
    assert any(a["event"] == "SKIPPED" and a["symbol"] == "NVDA" and a["reason"] == "UNMAPPED" for a in _audit())
    assert AT.set_mapping("TSLA", "")["status"] == "UNMAPPED" and AT.mapped("TSLA") is None


def test_automap_uses_one_symbols_call_then_verifies_only_the_matches(fake):
    AT.connect(123, "p", "STGlobalMarketsLtd-Live-1")
    n0 = len(fake.calls)
    r = AT.automap()
    assert {x["symbol"]: x["broker_symbol"] for x in r["mapped"]} == {"AAPL": "AAPL", "TSLA": "TSLA.NAS"}
    assert [x["symbol"] for x in r["unmapped"]] == ["NVDA"] and r["unmapped"][0]["note"] == "not offered by the broker" and r["summary"] == "2 of 3 symbols mapped (12 excluded)"
    paths = [pp for pp, q in fake.calls[n0:]]
    assert paths.count("Symbols") == 1 and paths.count("SymbolParams") == 2                  # never one call per candidate suffix
    st = AT.automap_state()
    assert st["running"] is False and st["done"] == 3 and st["total"] == 3 and st["broker_symbols"] == 2 and st["finished_at"]
    assert AT.mapping_rows()["automap"]["done"] == 3


def test_match_broker_symbol_handles_the_brokers_amznus_m_form():
    names = ["AMZNUS.m", "TSLAUS.m", "METAUS.m", "NVDAUS.m", "NVDAUS", "GOOGLUS.m", "GOOGUS.m", "USDJPY", "US30.m"]
    assert AT.match_broker_symbol("AMZN", names) == "AMZNUS.m" and AT.match_broker_symbol("META", names) == "METAUS.m"
    assert AT.match_broker_symbol("NVDA", names) == "NVDAUS.m"                            # configured suffix 'US.m' is tried before 'US'
    assert AT.match_broker_symbol("GOOG", names) == "GOOGUS.m" and AT.match_broker_symbol("GOOGL", names) == "GOOGLUS.m"
    assert AT.match_broker_symbol("US", names) is None                                   # 'USDJPY' / 'US30.m' are not US + a short suffix
    assert AT.match_broker_symbol("AAPL", names) is None


def test_status_and_symbol_list_do_not_hit_the_broker_or_the_database_per_poll(fake, monkeypatch):
    _connected(fake)
    n0 = [p for p, q in fake.calls].count("AccountSummary")
    for _ in range(5):
        AT.status()
    assert [p for p, q in fake.calls].count("AccountSummary") == n0                       # cached for ACCOUNT_REFRESH_S
    monkeypatch.setattr(AT, "_acct_refreshed_at", 0.0)
    AT.status()
    assert [p for p, q in fake.calls].count("AccountSummary") == n0 + 1
    calls = {"n": 0}
    monkeypatch.setattr(AT, "_software_symbols_uncached", lambda: calls.__setitem__("n", calls["n"] + 1) or ["AAPL"])
    monkeypatch.setattr(AT, "_symbols_cache", {"at": 0.0, "symbols": None})
    for _ in range(5):
        AT.software_symbols()
    assert calls["n"] == 1                                                                 # one query per SYMBOLS_CACHE_S, not per poll


def test_match_broker_symbol_rules():
    names = ["AAPL", "TSLA.NAS", "MSFT.US", "NVDA.NAS", "NVDA.NYSE", "ko"]
    assert AT.match_broker_symbol("AAPL", names) == "AAPL" and AT.match_broker_symbol("TSLA", names) == "TSLA.NAS"
    assert AT.match_broker_symbol("MSFT", names) == "MSFT.US" and AT.match_broker_symbol("KO", names) == "ko"
    assert AT.match_broker_symbol("NVDA", names) == "NVDA.NAS"                             # configured suffix order decides (.NAS before .NYSE)
    assert AT.match_broker_symbol("AMZN", names) is None and AT.match_broker_symbol("TSLA", names, previous="TSLA.NAS") == "TSLA.NAS"


def test_automap_runs_in_the_background_and_status_keeps_answering(fake):
    AT.connect(123, "p", "STGlobalMarketsLtd-Live-1")
    r = AT.start_automap()
    assert r["ok"] and r["started"] is True
    import time as _t
    for _ in range(200):
        if not AT.automap_state()["running"]:
            break
        _t.sleep(0.02)
    assert AT.automap_state()["running"] is False and AT.mapping_rows()["summary"] == "2 of 3 symbols mapped (12 excluded)"
    assert AT.status()["connected"] is True


# ---------------------------------------------------------------- entries
def test_buy_signal_sends_the_setting_s_share_count_not_the_paper_shares_with_the_model_s_magic(fake):
    """A.21: every MT5 order = shares_per_trade (default 10) regardless of the paper book's size; magic per model; slippage logged."""
    _connected(fake)
    r = AT.on_paper_event(entry(shares=99, strategy="grok"))
    assert r["ok"] and len(_sent(fake)) == 1
    q = _sent(fake)[0]
    assert q["symbol"] == "AAPL" and q["operation"] == "0" and q["volume"] == "10.0" and q["stoploss"] == "98.0" and q["takeprofit"] == "104.0"
    assert q["expertID"] == str(AT.MAGIC_BY_MODEL["grok"]) and "#1" in q["comment"] and q["id"] == TOKEN
    a = _audit()[-1]
    assert a["event"] == "FILLED" and a["quantity"] == 10.0 and a["ticket"] == r["ticket"] and a["action"] == "LONG" and a["detail"]["paper_shares"] == 99 and a["detail"]["contract_size"] == 1.0
    assert a["detail"]["shares_per_trade"] == 10 and a["detail"]["magic"] == 240911 and a["detail"]["slippage"]["requested_price"] == 100.1 and "bps" in a["detail"]["slippage"]
    assert "1" in AT.open_positions() and AT.open_positions()["1"]["magic"] == 240911 and AT.open_positions()["1"]["shares"] == 10


def test_sell_signal_uses_the_contract_size_and_an_inexact_share_count_is_skipped_not_rounded(fake):
    _connected(fake)
    r = AT.on_paper_event(entry(trade_id=2, symbol="TSLA", side="SHORT", shares=47, stop=206.0, target=190.0))
    assert r["ok"] and _sent(fake)[-1]["symbol"] == "TSLA.NAS" and _sent(fake)[-1]["operation"] == "1"
    assert _sent(fake)[-1]["volume"] == "0.1"                                         # 10 shares / contract 100 = 0.10 lots (step 0.1): exactly 10 shares
    a = _audit()[-1]
    assert a["quantity"] == 0.1 and a["detail"]["paper_shares"] == 47 and a["detail"]["lots"] == 0.1 and a["detail"]["shares_per_trade"] == 10
    # 15 shares with contract 100 and step 0.1 would be 0.15 -> 0.2 lots = 20 shares: not exact, so SKIPPED_SIZE and nothing sent
    assert AT.update_mt5_settings({"shares_per_trade": 15}, who="t")["ok"]
    r3 = AT.on_paper_event(entry(trade_id=4, symbol="TSLA", side="SHORT", shares=7))
    assert r3["reason"] == "SKIPPED_SIZE" and len(_sent(fake)) == 1
    a3 = _audit()[-1]
    assert a3["event"] == "SKIPPED" and "SKIPPED_SIZE" in a3["reason"] and "not a multiple" in a3["reason"] and a3["detail"]["shares_per_trade"] == 15
    # 5 shares with contract 100 would be 0.05 lots, below the 0.1 minimum: skipped too
    assert AT.update_mt5_settings({"shares_per_trade": 5}, who="t")["ok"]
    assert AT.on_paper_event(entry(trade_id=5, symbol="TSLA", side="SHORT"))["reason"] == "SKIPPED_SIZE" and "SKIPPED_SIZE" in _audit()[-1]["reason"]


def test_sizing_rules():
    assert AT.shares_to_lots(99, 1) == 99.0 and AT.shares_to_lots(47, 100) == 0.47 and AT.shares_to_lots(250, None) == 250.0
    assert AT.round_volume(99, 1, 1) == 99.0 and AT.round_volume(0.47, 0.1, 0.1) == 0.4 and AT.round_volume(0.07, 0.1, 0.1) is None
    assert AT.round_volume(15, 0.01, 0.01) == 15.0 and AT.round_volume(99, 1, 1, volume_max=50) == 50.0


def test_missing_volume_rules_are_a_logged_rejection_not_a_guess(fake):
    _connected(fake)
    fake.symbols["AAPL"] = {"symbol": "AAPL", "symbolInfo": {"contractSize": 1.0, "digits": 2}, "symbolGroup": {"tradeMode": 4}}
    r = AT.on_paper_event(entry())
    assert r["reason"] == "NO_VOLUME_RULES" and _sent(fake) == [] and _audit()[-1]["event"] == "REJECTED"


def test_one_order_per_model_trigger_same_side_and_opposite_sides_open_together(fake):
    """A.21: 3 models BUY the same stock = 3 BUY positions of 10 shares; 2 BUY + 1 SELL = three positions at once, each its own magic."""
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    assert AT.on_paper_event(entry(trade_id=2, strategy="meta"))["ok"]
    assert AT.on_paper_event(entry(trade_id=3, strategy="kimi", side="SHORT", stop=104.0, target=96.0))["ok"]
    assert AT.on_paper_event(entry(trade_id=4, strategy="gemini"))["ok"]
    sent = _sent(fake)
    assert len(sent) == 4 and [q["operation"] for q in sent] == ["0", "0", "1", "0"] and all(q["volume"] == "10.0" for q in sent)
    assert [q["expertID"] for q in sent] == ["240911", "240912", "240913", "240914"]
    assert sorted(AT.open_positions()) == ["1", "2", "3", "4"]
    # each closes independently by its own paper trade id
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 2, "reason": "SCORE_EXIT"})["ok"]
    assert sorted(AT.open_positions()) == ["1", "3", "4"] and _audit()[-1]["event"] == "CLOSED" and _audit()[-1]["trade_id"] == 2 and _audit()[-1]["detail"]["magic"] == 240912


def test_a_rejection_is_logged_with_the_full_api_reason_and_not_retried(fake):
    _connected(fake)
    fake.send_script = [{"code": 10019, "message": "Not enough money (margin 9000 < 9900)", "nodeName": "mt5-1", "user": 123}]
    r = AT.on_paper_event(entry())
    assert not r["ok"] and len(_sent(fake)) == 1
    a = _audit()[-1]
    assert a["event"] == "REJECTED" and "Not enough money" in a["reason"] and "(10019)" in a["reason"] and a["detail"]["request"]["symbol"] == "AAPL"
    assert AT.open_positions() == {}


def test_a_requote_is_repriced_once_then_given_up(fake):
    _connected(fake)
    fake.send_script = [{"code": 10004, "message": "Requote", "nodeName": "mt5-1"}, {"code": 10004, "message": "Requote", "nodeName": "mt5-1"}]
    r = AT.on_paper_event(entry())
    assert not r["ok"] and len(_sent(fake)) == 2
    ev = [a["event"] for a in _audit()]
    assert ev.count("REPRICE") == 1 and ev[-1] == "REJECTED"
    fake.send_script = [{"code": 10020, "message": "Price changed", "nodeName": "mt5-1"}]
    assert AT.on_paper_event(entry(trade_id=9))["ok"] and len(_sent(fake)) == 4


def test_a_partial_fill_is_recorded_with_the_filled_lots(fake):
    _connected(fake)
    fake.fill_fraction = 0.5
    r = AT.on_paper_event(entry(trade_id=7))
    assert r["ok"] and r["volume"] == 5.0
    a = _audit()[-1]
    assert a["event"] == "PARTIAL_FILL" and a["quantity"] == 5.0 and "requested 10.0 lots, filled 5.0" in a["reason"]
    assert AT.open_positions()["7"]["volume"] == 5.0


def test_the_session_token_is_never_in_an_audit_record_even_on_failure(fake):
    _connected(fake)
    fake.send_script = [{"code": 1, "message": "boom", "nodeName": "mt5-1"}]
    AT.on_paper_event(entry())
    assert TOKEN not in (AT.STATE_DIR / AT.AUDIT_FILE).read_text(encoding="utf-8")


# ---------------------------------------------------------------- exits
def test_score_exit_closes_the_position_with_ordercloasesafe_and_is_audited(fake):
    _connected(fake)
    AT.on_paper_event(entry(trade_id=1))
    ticket = AT.open_positions()["1"]["ticket"]
    r = AT.on_paper_event({"type": "EXIT", "trade_id": 1, "strategy": "grok", "symbol": "AAPL", "side": "LONG", "shares": 99, "exit_price": 101.0, "reason": "SCORE_EXIT"})
    assert r["ok"] and r["attempts"] == 1 and len(_closes(fake)) == 1 and _closes(fake)[0]["ticket"] == str(ticket)
    assert AT.open_positions() == {} and _audit()[-1]["event"] == "CLOSED" and "SCORE_EXIT" in _audit()[-1]["reason"] and _audit()[-1]["price"] == 100.0


def test_close_retries_three_times_then_logs_a_failure(fake, monkeypatch):
    monkeypatch.setattr(AT.time, "sleep", lambda s: None)
    _connected(fake)
    AT.on_paper_event(entry(trade_id=1))
    fake.close_script = [{"code": 10004, "message": "Requote"}, {"code": 10021, "message": "Off quotes"}, {"code": 10012, "message": "Timeout"}]
    r = AT.on_paper_event({"type": "EXIT", "trade_id": 1, "symbol": "AAPL", "side": "LONG", "reason": "EOD_CLOSE"})
    assert not r["ok"] and r["reason"] == "CLOSE_FAILED" and len(_closes(fake)) == 3
    ev = [a["event"] for a in _audit()]
    assert ev.count("CLOSE_RETRY") == 3 and ev[-1] == "CLOSE_FAILED" and "STILL OPEN" in _audit()[-1]["reason"]
    assert "1" in AT.open_positions()
    fake.close_script = []
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 1, "symbol": "AAPL", "side": "LONG", "reason": "EOD_CLOSE"})["ok"]


def test_a_no_retry_refusal_stops_the_close_loop_early(fake, monkeypatch):
    monkeypatch.setattr(AT.time, "sleep", lambda s: None)
    _connected(fake)
    AT.on_paper_event(entry(trade_id=1))
    fake.close_script = [{"code": 10018, "message": "Market closed"}]
    r = AT.on_paper_event({"type": "EXIT", "trade_id": 1, "symbol": "AAPL", "side": "LONG", "reason": "SCORE_EXIT"})
    assert not r["ok"] and len(_closes(fake)) == 1


def test_a_stop_loss_hit_on_the_broker_is_logged_not_closed_again(fake):
    _connected(fake)
    AT.on_paper_event(entry(trade_id=1))
    ticket = AT.open_positions()["1"]["ticket"]
    fake.positions.pop(ticket)
    fake.deals[ticket] = [{"ticketNumber": 776, "direction": 0, "type": 0, "price": 100.1, "volume": 990000, "profit": 0.0, "comment": "TRDGO grok #1"},
                          {"ticketNumber": 777, "direction": 1, "type": 1, "openTime": "2026-11-11T16:00:00", "price": 98.0, "volume": 990000, "profit": -200.0, "comment": "[sl 98.00]"}]
    r = AT.on_paper_event({"type": "EXIT", "trade_id": 1, "symbol": "AAPL", "side": "LONG", "reason": "STOP"})
    assert r == {"ok": True, "closed_by": "SL"} and _closes(fake) == []
    a = _audit()[-1]
    assert a["event"] == "CLOSED_BY_BROKER" and a["result"] == "SL" and a["price"] == 98.0 and AT.open_positions() == {}


def test_an_exit_for_a_trade_that_never_traded_is_a_no_op(fake):
    _connected(fake)
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 42, "symbol": "AAPL", "side": "LONG", "reason": "SCORE_EXIT"}) == {"ok": True, "reason": "NO_MT5_POSITION"}
    assert _closes(fake) == []


def test_reconcile_notices_positions_the_broker_closed_meanwhile(fake):
    _connected(fake)
    AT.on_paper_event(entry(trade_id=1))
    ticket = AT.open_positions()["1"]["ticket"]
    fake.positions.pop(ticket)
    fake.deals[ticket] = [{"ticketNumber": 778, "direction": 1, "type": 1, "price": 104.0, "volume": 990000, "profit": 390.0, "comment": "[tp 104.00]"}]
    r = AT.reconcile()
    assert r["ok"] and r["closed_meanwhile"] == [{"trade_id": 1, "ticket": ticket, "reason": "TP"}] and AT.open_positions() == {}


def test_pause_file_blocks_entries_but_exits_still_close(fake):
    _connected(fake)
    AT.on_paper_event(entry(trade_id=1))
    AT.set_paused(True)
    assert AT.on_paper_event(entry(trade_id=2, symbol="TSLA", side="SHORT", shares=200))["reason"] == "PAUSED"
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 1, "symbol": "AAPL", "side": "LONG", "reason": "SCORE_EXIT"})["ok"]
    AT.set_paused(False)
    assert AT.paused() is False


# ---------------------------------------------------------------- routes
def test_routes_are_operator_only_and_wired_into_the_app(fake, monkeypatch):
    from fastapi.testclient import TestClient
    import auth_service as auth
    import main
    with TestClient(main.app) as c:
        monkeypatch.setattr(auth, "current_user", lambda request: {"username": "someone", "role": "user"})
        monkeypatch.setattr(auth, "require_session", lambda request: None)
        assert c.get("/api/mt5/status").status_code == 403
        monkeypatch.setenv("MT5_OPERATOR", "someone")
        r = c.get("/api/mt5/status")
        assert r.status_code == 200 and r.json()["auto_trade"] is True and r.json()["connected"] is False and r.json()["base_url"] == "https://mt5.mtapi.io/"
        r = c.post("/api/mt5/connect", json={"login": "123", "password": "s3cret-pass", "server": "STGlobalMarketsLtd-Live-1", "base_url": "https://mt5.mtapi.io/"}, headers={"origin": "http://testserver"})
        assert r.status_code == 200 and r.json()["status"] == "OK" and "s3cret-pass" not in r.text and TOKEN not in r.text
        assert c.get("/api/mt5/symbols").json()["total"] == 3
        r = c.post("/api/mt5/symbols/map", json={"symbol": "aapl", "broker_symbol": "AAPL"}, headers={"origin": "http://testserver"})
        assert r.json()["status"] == "OK" and r.json()["map_status"] == "MAPPED"
        r = c.post("/api/mt5/symbols/automap", json={}, headers={"origin": "http://testserver"})
        assert r.status_code == 200 and r.json()["status"] == "OK" and "running" in r.json()
        assert c.get("/api/mt5/audit?limit=5").json()["rows"][0]["event"] in ("MAPPED", "CONNECTED", "AUTOMAP")
        assert c.post("/api/mt5/disconnect", json={}, headers={"origin": "http://testserver"}).json()["connected"] is False


def test_the_tracker_emits_entry_and_exit_events_to_registered_hooks(fake):
    import demo_trade_service as dts
    seen = []
    dts.HOOKS.append(seen.append)
    bad = lambda ev: (_ for _ in ()).throw(RuntimeError("boom"))  # noqa: E731
    try:
        dts._emit([{"type": "ENTRY", "trade_id": 1}])
        assert seen == [{"type": "ENTRY", "trade_id": 1}]
        dts.HOOKS.append(bad)
        dts._emit([{"type": "EXIT", "trade_id": 1}])
        assert len(seen) == 2
    finally:
        dts.HOOKS[:] = [h for h in dts.HOOKS if h is not seen.append and h is not bad]


def _offer(fake, *names):
    """The broker offers exactly these names (SymbolParams answers from the AAPL template)."""
    import copy
    tpl = fake.symbols["AAPL"]
    fake.symbols = {n: copy.deepcopy(dict(tpl, symbol=n)) for n in names}


# ------------------------------------------------------------------ A.18: the operator's exclusion list ---
def test_an_excluded_symbol_is_mapped_but_never_trades(fake, monkeypatch):
    """H: exclusion means "do not trade", not "do not map".

    Before H the two were tangled: auto-map skipped excluded symbols and set_mapping refused them, so every
    excluded symbol was also UNMAPPED and would have been refused as UNMAPPED even after un-exclusion. The
    operator could not see what a symbol WOULD map to before deciding. That is why CAT, AMD, COST, UNH,
    ADBE, ORCL and QQQ - +97,000 of paper profit between them - had never reached the broker.

    Now a symbol is mapped either way, and the exclusion still stops the order. Un-excluding a mapped symbol
    starts it trading with no second step.
    """
    monkeypatch.setattr(AT, "software_symbols", lambda: ["AAPL", "CAT", "QQQ"])
    _offer(fake, "AAPL", "CAT", "QQQ", "COP")
    assert {"CAT", "QQQ", "COP", "SPY", "LLY"} <= set(AT.excluded_symbols())             # the owner's list is the seed
    assert "ORACLE" not in AT.excluded_symbols(), "ORACLE is not a ticker and excluded nothing"
    AT.connect(123, "p", "STGlobalMarketsLtd-Live-1")

    r = AT.automap()
    assert {x["symbol"] for x in r["mapped"]} == {"AAPL", "CAT", "QQQ"}, "excluded symbols are mapped too"
    rows = {x["symbol"]: x for x in AT.mapping_rows()["rows"]}
    assert rows["CAT"]["status"] == "EXCLUDED" and rows["QQQ"]["excluded"] is True
    assert rows["CAT"]["broker_symbol"] == "CAT", "the operator must be able to SEE the mapping"

    # mapped - and still unable to trade
    n0 = [p for p, q in fake.calls].count("OrderSendSafe")
    out = AT.on_paper_event({"type": "ENTRY", "trade_id": 9001, "strategy": "grok", "symbol": "CAT",
                             "side": "LONG", "shares": 16, "entry": 600.0, "stop": 590.0, "target": 620.0})
    assert out["reason"] == "EXCLUDED" and [p for p, q in fake.calls].count("OrderSendSafe") == n0
    assert AT.audit_rows(limit=5, symbol="CAT")[0]["reason"] == "EXCLUDED"

    # mapping by hand is allowed while excluded, and still does not enable trading
    m = AT.set_mapping("CAT", "CAT", source="manual")
    assert m["status"] == "MAPPED"
    assert AT.on_paper_event({"type": "ENTRY", "trade_id": 9002, "strategy": "grok", "symbol": "CAT",
                              "side": "LONG", "shares": 16, "entry": 600.0, "stop": 590.0,
                              "target": 620.0})["reason"] == "EXCLUDED"

    # stage 2: un-exclude, and the existing mapping simply starts trading
    assert AT.set_excluded("CAT", False)["ok"] and "CAT" not in AT.excluded_symbols()
    assert AT.mapped("CAT") is not None, "the mapping must survive un-exclusion - no re-map needed"
    # and re-excluding drops it again
    assert AT.set_excluded("CAT", True)["ok"] and AT.mapped("CAT") is None


def test_startup_applies_the_exclusion_list_to_existing_mappings_and_runs_once(fake, monkeypatch):
    monkeypatch.setattr(AT, "software_symbols", lambda: ["AAPL", "COST"])
    _offer(fake, "AAPL", "COST")
    AT.connect(123, "p", "STGlobalMarketsLtd-Live-1")
    with AT._map_lock:
        m = AT.load_map(); m["map"]["COST"] = {"broker_symbol": "COST", "verified": True, "source": "auto"}; AT.save_map(m)   # mapped before A.18
    assert AT.mapped("COST") is not None
    monkeypatch.setattr(AT, "_started", {"done": False})
    monkeypatch.setattr(AT, "reconnect_from_saved", lambda: {"ok": True})
    AT.startup()
    assert AT.mapped("COST") is None and AT.audit_rows(limit=3, event="EXCLUDED")[0]["symbol"] == "COST"
    n = len(AT.audit_rows(limit=50, event="STARTUP"))
    AT.startup()                                                                           # second call: nothing (the hook fired twice)
    assert len(AT.audit_rows(limit=50, event="STARTUP")) == n


def test_automap_flags_a_mapping_whose_broker_name_vanished(fake, monkeypatch):
    monkeypatch.setattr(AT, "software_symbols", lambda: ["AAPL", "MSFT"])
    _offer(fake, "AAPL", "MSFTUS.m")
    AT.connect(123, "p", "STGlobalMarketsLtd-Live-1")
    AT.automap()
    assert AT.mapped("MSFT")["broker_symbol"] == "MSFTUS.m"
    _offer(fake, "AAPL", "MSFT")                                                           # the broker renamed its list
    r = AT.automap()
    rows = {x["symbol"]: x for x in AT.mapping_rows()["rows"]}
    assert AT.audit_rows(limit=5, event="MAPPING_STALE")[0]["symbol"] == "MSFT"
    assert rows["MSFT"]["status"] == "MAPPED" and rows["MSFT"]["broker_symbol"] == "MSFT"   # re-mapped in the same pass


# ------------------------------------------------------------------ A.21: settings, sizing table, safety, margin mode, dry run
def test_settings_default_validate_persist_and_audit(fake):
    st = AT.mt5_settings()
    assert st == {"shares_per_trade": 10, "max_open_positions": 20, "daily_loss_pct": 1.0}
    r = AT.update_mt5_settings({"shares_per_trade": 25, "daily_loss_pct": 0.5, "max_open_positions": 7}, who="owner")
    assert r["ok"] and AT.mt5_settings() == {"shares_per_trade": 25, "max_open_positions": 7, "daily_loss_pct": 0.5}
    assert r["changed"]["shares_per_trade"] == {"from": 10, "to": 25} and _audit()[-1]["event"] == "SETTINGS" and _audit()[-1]["detail"]["by"] == "owner"
    bad = AT.update_mt5_settings({"shares_per_trade": 0, "daily_loss_pct": "x", "max_open_positions": 2.5}, who="owner")
    assert bad["ok"] is False and set(bad["errors"]) == {"shares_per_trade", "daily_loss_pct", "max_open_positions"} and AT.mt5_settings()["shares_per_trade"] == 25
    assert AT.update_mt5_settings({"unknown": 1}, who="owner")["ok"] and AT.update_mt5_settings({}, who="owner")["changed"] == {}


def test_sizing_rules_exact_shares_only():
    assert AT.sizing(1.0, 1.0, 1.0, 10000, 10) == {"shares": 10, "contract_size": 1.0, "volume": 10.0, "shares_sent": 10.0, "valid": True, "reason": None}
    assert AT.sizing(100.0, 0.1, 0.1, 100, 10)["volume"] == 0.1 and AT.sizing(100.0, 0.01, 0.01, 100, 10)["volume"] == 0.1
    assert AT.sizing(100.0, 0.1, 0.1, 100, 15)["valid"] is False and "not a multiple" in AT.sizing(100.0, 0.1, 0.1, 100, 15)["reason"]
    assert AT.sizing(100.0, 0.01, 0.01, 100, 15)["valid"] is True and AT.sizing(100.0, 0.01, 0.01, 100, 15)["volume"] == 0.15
    assert "below the broker minimum" in AT.sizing(100.0, 0.5, 0.1, 100, 10)["reason"]
    assert "above the broker maximum" in AT.sizing(1.0, 1.0, 1.0, 5, 10)["reason"]
    assert AT.sizing(None, 1.0, 1.0, 100, 10)["reason"] == "contract size unknown" and "volume rules unknown" in AT.sizing(1.0, None, None, 100, 10)["reason"]
    assert AT.sizing(10.0, 1.0, 1.0, 100, 10)["valid"] is True and AT.sizing(10.0, 1.0, 1.0, 100, 10)["volume"] == 1.0


def test_sizing_table_covers_every_software_symbol(fake):
    _connected(fake)
    t = AT.sizing_table()
    rows = {r["symbol"]: r for r in t["rows"]}
    assert t["shares_per_trade"] == 10 and rows["AAPL"]["valid"] and rows["AAPL"]["volume"] == 10.0 and rows["AAPL"]["shares_sent"] == 10.0 and rows["AAPL"]["contract_size"] == 1.0
    assert rows["TSLA"]["valid"] and rows["TSLA"]["volume"] == 0.1 and rows["NVDA"]["status"] == "UNMAPPED" and rows["NVDA"]["valid"] is False
    assert t["valid"] == 2 and t["total"] == 3


def test_max_open_positions_blocks_new_orders_but_never_exits(fake):
    _connected(fake)
    assert AT.update_mt5_settings({"max_open_positions": 2}, who="t")["ok"]
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"] and AT.on_paper_event(entry(trade_id=2, strategy="meta"))["ok"]
    assert AT.on_paper_event(entry(trade_id=3, strategy="kimi"))["reason"] == "MAX_OPEN_POSITIONS" and len(_sent(fake)) == 2
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 1, "reason": "SCORE_EXIT"})["ok"]
    assert AT.on_paper_event(entry(trade_id=3, strategy="kimi"))["ok"]


def test_daily_loss_limit_stops_entries_for_the_rest_of_the_day(fake, monkeypatch):
    _connected(fake)
    AT._conn["account"] = dict(AT._conn.get("account") or {}, balance=10000.0)
    assert AT.update_mt5_settings({"daily_loss_pct": 1.0}, who="t")["ok"]           # limit = $100
    assert AT.daily_loss_limit_usd() == 100.0 and AT.daily_loss_reached() is False
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    fake.quotes["AAPL"] = (88.0, 88.1)                                              # the close fills near 88: 10 shares x -12 = -120
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 1, "reason": "STOP"})["ok"]
    d = AT.daily_state()
    assert d["realized"] <= -100 and d["limit_hit_at"] and AT.daily_loss_reached() is True
    assert any(a["event"] == "DAILY_LOSS_LIMIT" for a in _audit())
    assert AT.on_paper_event(entry(trade_id=2, strategy="meta"))["reason"] == "DAILY_LOSS_LIMIT" and len(_sent(fake)) == 1
    assert AT.status(refresh=False)["daily"]["limit_reached"] is True


def test_halt_file_blocks_entries_until_removed_by_hand(fake):
    _connected(fake)
    (AT.STATE_DIR / AT.HALT_FILE).write_text("halt", encoding="utf-8")
    assert AT.halted() and AT.on_paper_event(entry(trade_id=1))["reason"] == "HALTED" and _sent(fake) == []
    AT.set_paused(False)                                                            # resume never clears a HALT
    assert AT.halted()
    (AT.STATE_DIR / AT.HALT_FILE).unlink()
    assert AT.on_paper_event(entry(trade_id=1))["ok"]


def test_netting_account_is_refused_hedging_required(fake):
    _connected(fake)
    AT._conn["account"] = dict(AT._conn.get("account") or {}, margin_mode="NETTING")
    assert AT.on_paper_event(entry(trade_id=1))["reason"] == "MARGIN_MODE_NETTING" and _sent(fake) == []
    assert AT.status(refresh=False)["margin_mode"] == "NETTING"
    AT._conn["account"]["margin_mode"] = "HEDGING"
    assert AT.on_paper_event(entry(trade_id=1))["ok"]


def test_dry_run_sends_nothing_and_logs_order_dry_and_close_dry(fake, monkeypatch):
    monkeypatch.setenv("MT5_DRY_RUN", "1")
    _connected(fake)
    r = AT.on_paper_event(entry(trade_id=1, strategy="grok", shares=99))
    assert r == {"ok": True, "dry": True, "volume": 10.0} and _sent(fake) == []
    a = _audit()[-1]
    assert a["event"] == "ORDER_DRY" and a["result"] == "NOT_SENT" and a["quantity"] == 10.0 and a["detail"]["magic"] == 240911 and a["detail"]["ask"] == 100.1
    assert AT.open_positions()["1"]["dry"] is True and AT.open_positions()["1"]["ticket"] is None
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 1, "reason": "EOD_CLOSE"})["dry"] is True and _sent(fake) == []
    assert _audit()[-1]["event"] == "CLOSE_DRY" and AT.open_positions() == {}
    assert AT.status(refresh=False)["dry_run"] is True
    rec = AT.reconcile()
    assert rec["ok"] and rec["closed_meanwhile"] == []


def test_close_slippage_is_logged(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    assert AT.on_paper_event({"type": "EXIT", "trade_id": 1, "reason": "TARGET"})["ok"]
    a = _audit()[-1]
    assert a["event"] == "CLOSED" and a["detail"]["slippage"]["requested_price"] == 100.0 and "bps" in a["detail"]["slippage"] and a["detail"]["realized_usd"] is not None


# ------------------------------------------------------------------ A.22: EOD sweep on our own clock, pending-close queue, close-all, loss basis, rules refresh
from datetime import datetime as _dt
from zoneinfo import ZoneInfo as _ZI
_ET = _ZI("America/New_York")


def _et(h, m, day=12):
    return _dt(2026, 11, day, h, m, tzinfo=_ET)                                       # a Thursday


def test_eod_sweep_closes_every_open_position_at_1545_et_independent_of_the_paper_book(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"] and AT.on_paper_event(entry(trade_id=2, strategy="meta"))["ok"]
    assert AT.sweeper_tick(_et(15, 44)) is None and len(_closes(fake)) == 0                   # not yet
    assert AT.sweeper_tick(_et(15, 45)) == "sweep"
    assert len(_closes(fake)) == 2 and AT.open_positions() == {} and fake.positions == {}
    ev = [a["event"] for a in _audit()]
    assert ev.count("CLOSED") == 2 and ev[-1] == "EOD_SWEEP" and _audit()[-1]["detail"]["closed"] == ["1", "2"]
    assert AT.sweeper_tick(_et(15, 50)) is None                                            # nothing left: no second sweep
    assert AT.sweeper_tick(_et(15, 59)) is None


def test_market_closed_refusal_is_queued_and_retried_from_0931_next_session(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    fake.close_script = [{"code": 10018, "message": "Market is closed", "nodeName": "mt5-1"}]
    assert AT.sweeper_tick(_et(15, 46)) == "sweep"
    st = AT.status(refresh=False)
    assert AT.open_positions() == {} and [p["trade_id"] for p in st["pending_close"]] == [1] and _audit()[-2]["event"] == "CLOSE_PENDING"
    assert fake.positions, "the broker still holds it"
    assert AT.sweeper_tick(_et(9, 30, day=13)) is None                                      # before 09:31: no retry
    assert AT.sweeper_tick(_et(9, 31, day=13)) == "retry"
    assert AT.status(refresh=False)["pending_close"] == [] and fake.positions == {} and any(a["event"] == "CLOSED" and "PENDING_CLOSE_RETRY" in a["reason"] for a in _audit())
    assert AT.sweeper_tick(_et(9, 32, day=13)) is None


def test_pending_retry_keeps_trying_and_logs_each_attempt(fake, monkeypatch):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="kimi"))["ok"]
    fake.close_script = [{"code": 10018, "message": "Market is closed", "nodeName": "mt5-1"}, {"code": 10018, "message": "Market is closed", "nodeName": "mt5-1"}]
    AT.sweeper_tick(_et(15, 47))
    monkeypatch.setattr(AT, "_sweep_state", dict(AT._sweep_state, last_retry_at=None))
    assert AT.sweeper_tick(_et(9, 35, day=13)) == "retry"                                   # still closed -> stays pending, attempt logged
    assert AT.status(refresh=False)["pending_close"][0]["attempts"] == 2 and _audit()[-1]["event"] == "CLOSE_RETRY_PENDING"
    monkeypatch.setattr(AT, "_sweep_state", dict(AT._sweep_state, last_retry_at=None))
    assert AT.sweeper_tick(_et(9, 37, day=13)) == "retry" and AT.status(refresh=False)["pending_close"] == []


def test_sweeper_does_nothing_on_weekends_or_when_disconnected(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1))["ok"]
    assert AT.sweeper_tick(_dt(2026, 11, 14, 15, 50, tzinfo=_ET)) is None                  # Saturday
    AT._conn["connected"] = False
    assert AT.sweeper_tick(_et(15, 50)) is None and len(_closes(fake)) == 0


def test_close_all_button_closes_ours_including_unknown_tickets_with_our_magic(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    fake.positions[999] = {"ticket": 999, "symbol": "AAPL", "orderType": "Buy", "lots": 0.1, "openPrice": 100.0, "stopLoss": 0, "takeProfit": 0, "profit": 0.0, "expertId": 240912, "comment": "TRDGO meta #77"}
    fake.positions[1000] = {"ticket": 1000, "symbol": "AAPL", "orderType": "Buy", "lots": 0.1, "openPrice": 100.0, "stopLoss": 0, "takeProfit": 0, "profit": 0.0, "expertId": 555, "comment": "someone else"}
    r = AT.close_all(who="owner")
    assert r["ok"] and r["closed"] == ["1"] and r["unknown_tickets_closed"] == [999] and sorted(fake.positions) == [1000]   # a foreign magic is never touched
    assert _audit()[-1]["event"] == "CLOSE_ALL" and _audit()[-1]["detail"]["by"] == "close-all:owner"


def test_daily_loss_basis_is_equity_when_the_balance_is_not_positive(fake):
    _connected(fake)
    AT._conn["account"] = dict(AT._conn.get("account") or {}, balance=-1491.57, equity=98141.28)
    assert AT.update_mt5_settings({"daily_loss_pct": 1.0}, who="t")["ok"]
    assert AT.daily_loss_basis() == ("equity", 98141.28) and AT.daily_loss_limit_usd() == 981.41 and AT.daily_loss_reached() is False
    st = AT.status(refresh=False)["daily"]
    assert st["loss_basis"] == "equity" and st["limit_reached"] is False and st["loss_limit_usd"] == 981.41
    AT._conn["account"]["balance"] = 5000.0
    assert AT.daily_loss_basis() == ("balance", 5000.0) and AT.daily_loss_limit_usd() == 50.0
    AT._conn["account"].update(balance=0, equity=None)
    assert AT.daily_loss_basis() == ("none", None) and AT.daily_loss_limit_usd() is None and AT.daily_loss_reached() is False


def test_refresh_broker_rules_fills_contract_sizes_with_the_100_fallback(fake):
    _connected(fake)
    m = AT.load_map()
    for s in ("AAPL", "TSLA"):
        m["map"][s].pop("contract_size", None)                                             # mapped before A.21: no contract size stored
    AT.save_map(m)
    assert AT.sizing_table()["valid"] == 0
    fake.symbols["AAPL"]["symbolInfo"].pop("contractSize")                                  # the broker answers no contract size -> fallback 100
    fake.symbols["AAPL"]["symbolGroup"].update(minLots=0.1, lotsStep=0.1)
    r = AT.refresh_broker_rules()
    assert r["ok"] and sorted(r["refreshed"]) == ["AAPL", "TSLA"] and r["failed"] == []
    rows = {x["symbol"]: x for x in r["sizing"]["rows"]}
    assert rows["AAPL"]["contract_size"] == 100.0 and rows["AAPL"]["volume"] == 0.1 and rows["AAPL"]["valid"] is True
    assert rows["TSLA"]["contract_size"] == 100.0 and rows["TSLA"]["volume"] == 0.1 and rows["TSLA"]["valid"] is True
    assert AT.load_map()["map"]["AAPL"]["contract_size_source"] == "fallback-100" and AT.load_map()["map"]["TSLA"]["contract_size_source"] == "broker"
    assert _audit()[-1]["event"] == "RULES_REFRESHED" and _audit()[-1]["detail"]["refreshed"] == 2


# ------------------------------------------------------------------ A.24: refresh always audited, raw symbol params, fallback marked
def test_refresh_is_audited_even_when_refused_and_raw_params_route_reads_the_broker(fake):
    r = AT.refresh_broker_rules(who="owner")                                               # not connected yet
    assert r["ok"] is False and r["reason"] == "NOT_CONNECTED"
    ev = [a["event"] for a in _audit()]
    assert ev[-2:] == ["RULES_REFRESH_REQUESTED", "ERROR"] and _audit()[-1]["detail"]["by"] == "owner"
    _connected(fake)
    r2 = AT.refresh_broker_rules(who="owner")
    assert r2["ok"] and _audit()[-1]["event"] == "RULES_REFRESHED" and _audit()[-1]["detail"]["by"] == "owner" and _audit()[-1]["detail"]["sizing_valid"] == 2
    raw = AT.raw_symbol_params("AAPL")
    assert raw["ok"] and raw["broker_symbol"] == "AAPL" and raw["raw"]["symbolInfo"]["contractSize"] == 1.0 and raw["parsed"]["contract_size"] == 1.0 and raw["stored"]["contract_size_source"] == "broker"
    fake.symbols["AAPL"]["symbolInfo"].pop("contractSize")
    fake.symbols["AAPL"]["symbolGroup"].update(minLots=0.1, lotsStep=0.1)
    AT.refresh_broker_rules(who="owner")
    rows = {x["symbol"]: x for x in AT.sizing_table()["rows"]}
    assert rows["AAPL"]["contract_size"] == 100.0 and rows["AAPL"]["contract_size_source"] == "fallback-100" and rows["AAPL"]["valid"] is True
    assert AT.raw_symbol_params("ZZZZ")["ok"] is False and AT.raw_symbol_params("")["reason"] == "NO_SYMBOL"


# ------------------------------------------------------------------ early-close days: the sweep follows the 13:00 close (27 Nov 2026 is the day after Thanksgiving)
def test_eod_window_follows_the_session_close():
    assert AT.eod_window(_et(10, 0)) == (AT.EOD_SWEEP_START, AT.EOD_SWEEP_END) == ((15, 45), (15, 58))       # an ordinary Thursday
    assert AT.eod_window(_et(10, 0, day=27)) == ((12, 45), (12, 58))                                        # 13:00 close
    assert AT.eod_window(_dt(2026, 12, 24, 10, 0, tzinfo=_ET)) == ((12, 45), (12, 58))                       # Christmas Eve


def test_early_close_sweep_closes_at_1245_not_at_1545(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    assert AT.sweeper_tick(_et(12, 44, day=27)) is None and len(_closes(fake)) == 0
    assert AT.sweeper_tick(_et(12, 45, day=27)) == "sweep"
    assert len(_closes(fake)) == 1 and AT.open_positions() == {}
    assert AT.sweeper_tick(_et(12, 50, day=27)) is None


def test_on_an_early_close_day_1545_is_no_longer_a_sweep_time(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    assert AT.sweeper_tick(_et(15, 45, day=27)) is None and len(_closes(fake)) == 0, "the window moved to 12:45-12:58"


def test_the_pending_retry_still_runs_before_the_early_close_window(fake):
    _connected(fake)
    assert AT.on_paper_event(entry(trade_id=1, strategy="grok"))["ok"]
    fake.close_script = [{"code": 10018, "message": "Market is closed", "nodeName": "mt5-1"}]
    assert AT.sweeper_tick(_et(15, 46, day=26)) == "sweep"                                                  # Thanksgiving Eve's regular day
    assert AT.sweeper_tick(_et(9, 31, day=27)) == "retry" and fake.positions == {}


def test_if_the_calendar_cannot_be_read_the_regular_window_is_used(monkeypatch):
    import market_calendar as mc
    monkeypatch.setattr(mc, "close_time", lambda d: (_ for _ in ()).throw(RuntimeError("no calendar")))
    assert AT.eod_window(_et(10, 0, day=27)) == ((15, 45), (15, 58))

