"""The earnings calendar (IV Crush, Unusual Activity, every earnings list) must still fill while the market is open:
it asks as ESSENTIAL under its own label, one request at a time, and falls back to the last copy it held when the
provider refuses. Fakes only; no network."""
from __future__ import annotations

import socket
import threading
import time

import pytest

import unusualwhales_service as uw
import uw_earnings_calendar as cal
import uw_priority as pri

DAY = "2099-01-05"
GOOD = {"status": "OK", "data": [{"symbol": "ZZZ", "country_code": "US", "prior_close": 50, "market_cap": 1}]}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("a real network connection was attempted")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    cal._CAL_FAIL.clear()


class FakeCache:
    def __init__(self, held=None):
        self.held = dict(held or {})

    def get(self, key, ttl):
        return self.held.get(key)

    def put(self, key, value):
        self.held[key] = value


def test_it_asks_as_essential_under_its_own_label_one_at_a_time(monkeypatch):
    seen, inflight, worst = [], [0], [0]

    def fetch(key, path, params=None, ttl=0):
        seen.append(pri.current()[:2])
        inflight[0] += 1
        worst[0] = max(worst[0], inflight[0])
        time.sleep(0.02)
        inflight[0] -= 1
        return GOOD
    monkeypatch.setattr(uw, "cache", FakeCache(), raising=False)
    monkeypatch.setattr(uw, "_cached", fetch)
    threads = [threading.Thread(target=cal._for_date, args=(DAY,)) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert seen and all(s == (pri.ESSENTIAL, "earnings_calendar") for s in seen)
    assert worst[0] == 1, "never more than one calendar request in flight"


def test_a_refused_fetch_falls_back_to_the_last_copy_it_held(monkeypatch):
    key = "uwcal:/api/earnings/premarket:" + DAY
    monkeypatch.setattr(uw, "cache", FakeCache({key: GOOD}), raising=False)
    # the cache hit for the normal ttl is empty (expired) but the stale ttl still finds it
    held = uw.cache
    held.get = lambda k, ttl: held.held.get(k) if ttl >= cal._CAL_STALE_TTL else None
    monkeypatch.setattr(uw, "_cached", lambda *a, **k: {"status": "BUSY", "detail": "waited 6s for a free slot (dashboard)"})
    rows = cal._for_date(DAY)
    assert [r["symbol"] for r in rows] == ["ZZZ"]


def test_a_refusal_is_not_asked_again_for_a_minute(monkeypatch):
    calls = []
    monkeypatch.setattr(uw, "cache", FakeCache(), raising=False)
    monkeypatch.setattr(uw, "_cached", lambda *a, **k: calls.append(1) or {"status": "BUSY"})
    assert cal._for_date(DAY) == [] and len(calls) == 2          # premarket + afterhours
    assert cal._for_date(DAY) == [] and len(calls) == 2, "no hammering while the provider refuses"
