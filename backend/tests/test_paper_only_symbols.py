"""Paper-only symbols (paper_only.PAPER_ONLY_SYMBOLS) never reach a real account: the owner's MT5 engine, every
copy-trading user, the users' symbol mapping and Takion all refuse them, while the paper book and boards still
score them. Fakes only; any outside connection fails the test."""
from __future__ import annotations

import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mt5_autotrade as AT                                        # noqa: E402
import paper_only                                                 # noqa: E402
import user_copy_service as CP                                    # noqa: E402
import user_symbol_map as symmap                                  # noqa: E402
from test_c2_live_copy_trading import ENTRY, rig                  # noqa: E402,F401  (fake broker, store, map)

BACKEND = Path(__file__).resolve().parents[1]
SYM = "HPE"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def _blocked(*a, **k):
        raise AssertionError("a real network connection was attempted")
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket, "create_connection", _blocked)


def test_the_set_is_exactly_the_confirmed_names_and_the_universe_matches_the_owner_decision():
    import ai_trade_service as ats
    new = {"HPE", "SNDK", "CRMD", "RKLB", "CRWV", "FTNT", "OZK"}
    assert paper_only.PAPER_ONLY_SYMBOLS == new
    assert paper_only.is_paper_only("hpe ") and not paper_only.is_paper_only("AAPL")
    assert new - {"CRMD"} <= set(ats.UNIVERSE) and "CRMD" not in ats.UNIVERSE and "MU" in ats.UNIVERSE and "SPY" in ats.UNIVERSE and "QQQ" in ats.UNIVERSE
    assert not {"SPCX", "META", "MSFT", "MRNA", "QCOM", "COP", "AAPL", "GME", "DELL"} & set(ats.UNIVERSE)
    assert len(ats.UNIVERSE) == len(set(ats.UNIVERSE)) == 52
    assert not set(AT.DEFAULT_EXCLUDED) & paper_only.PAPER_ONLY_SYMBOLS, "the owner's list is untouched"


def test_owner_mt5_path_refuses_it(monkeypatch):
    monkeypatch.setattr(AT, "auto_trade_enabled", lambda: True)
    monkeypatch.setattr(AT, "paused", lambda: False)
    monkeypatch.setattr(AT, "halted", lambda: False)
    monkeypatch.setattr(AT.B, "available", lambda: True)
    monkeypatch.setitem(AT._conn, "connected", True)
    monkeypatch.setitem(AT._conn, "account", {"margin_mode": "HEDGING"})
    monkeypatch.setattr(AT, "is_excluded", lambda s: False)               # prove the new check stands on its own
    monkeypatch.setattr(AT, "mapped", lambda s: {"broker_symbol": s})
    monkeypatch.setattr(AT, "_positions", lambda: {"open": []})
    assert AT._entry_allowed({"symbol": SYM}) == "PAPER_ONLY"
    assert AT._entry_allowed({"symbol": "AAPL"}) != "PAPER_ONLY"


def test_the_owner_mapping_list_does_not_offer_it(monkeypatch):
    import ai_trade_service as ats
    monkeypatch.setattr(ats, "UNIVERSE", ["AAPL", SYM], raising=False)
    monkeypatch.setattr(AT, "_symbols_cache", {"at": 0.0, "symbols": None})
    assert SYM not in AT.software_symbols() and "AAPL" in AT.software_symbols()


def test_user_copy_path_refuses_it_even_when_the_user_had_mapped_it(rig):
    broker, st, smap = rig
    smap.rows[("ann", SYM)] = {"symbol": SYM, "broker_symbol": SYM, "contract_size": 100.0,
                               "volume_min": 0.01, "volume_step": 0.01, "volume_max": 50.0}
    smap.rows[("bob", SYM)] = dict(smap.rows[("ann", SYM)], broker_symbol=SYM + ".m")
    CP.dispatch(dict(ENTRY, symbol=SYM))
    assert broker.orders["tok-ann"] == [] and broker.orders["tok-bob"] == [], "no order reached any account"
    for user in ("ann", "bob"):
        rows = st.events(user, "SKIPPED")
        assert rows and "PAPER_ONLY" in rows[-1]["reason"]
    CP.dispatch(ENTRY)                                                     # an ordinary symbol still trades
    assert len(broker.orders["tok-ann"]) == 1 and len(broker.orders["tok-bob"]) == 1


def test_user_symbol_preview_and_mapping_refuse_it(monkeypatch):
    out = symmap.save("ann", SYM, SYM, {"volume_min": 0.01, "volume_step": 0.01})
    assert out["ok"] is False and out["reason"] == "PAPER_ONLY"
    import user_mt5_routes as R
    monkeypatch.setattr(R, "_me", lambda request: "ann")
    monkeypatch.setattr(R.svc, "verify_symbol", lambda *a, **k: (_ for _ in ()).throw(
        AssertionError("the user's broker must not even be asked about a paper-only symbol")))
    res = R.map_symbol(None, {"symbol": SYM, "broker_symbol": SYM})
    assert res["ok"] is False and res["reason"] == "PAPER_ONLY"


def test_takion_entry_refuses_it(monkeypatch):
    import takion_trading as TT
    from datetime import datetime, timezone
    monkeypatch.setattr(TT, "entry_blockers", lambda u, now=None: [])
    monkeypatch.setattr(TT, "trades", lambda *a, **k: [])
    monkeypatch.setattr(TT.connect, "symbol_map", lambda: {SYM: SYM})          # even a mapped symbol is refused
    out = TT.enter("ann", {"symbol": SYM, "side": "LONG", "trade_id": "T9", "strategy": "grok"},
                   datetime(2026, 12, 7, 15, 0, tzinfo=timezone.utc))
    assert out == "SKIPPED"


def test_the_paper_book_and_boards_still_score_it():
    import intraday_grok_service as grok
    eq = {"signals": {k: 1.0 for k in ("options_flow", "unusual_activity", "volume_pcr", "ema_trend", "price_action",
                                        "key_levels", "daily_oi_change", "flow_by_expiry", "implied_volatility",
                                        "expected_move", "rsi", "disparity", "event_radar")}}
    assert grok.score_one(SYM, eq)["signal"] == "BUY"
    for mod in ("intraday_grok_service.py", "meta_intraday_service.py", "kimi_intraday_service.py",
                "gemini_intraday_service.py", "demo_trade_service.py", "ai_trade_service.py"):
        assert "paper_only" not in (BACKEND / mod).read_text(encoding="utf-8"), "%s must not filter paper-only names" % mod
