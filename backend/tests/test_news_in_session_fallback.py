"""News & Sentiment headlines must still fill while the market is open: ask as ESSENTIAL under their own label, one at a
time, and show the last headlines held (labelled) when the provider refuses. Fakes only; no network."""
from __future__ import annotations

import socket
import threading
import time

import pytest

import uw_news_adapter as ad
import uw_priority as pri

GOOD = {"symbol": "AAA", "status": "OK", "items": [{"headline": "x beats %d" % i, "published_at": "2026-12-18T10:0%d:00Z" % i,
                                                    "sentiment_score": 0.5, "sentiment": "POSITIVE"} for i in range(3)],
        "source": "UNUSUAL_WHALES"}


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("a real network connection was attempted")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    ad._news_last.clear()


def test_it_asks_as_essential_under_its_own_label_one_at_a_time(monkeypatch):
    seen, inflight, worst = [], [0], [0]

    def fetch(symbol, limit):
        seen.append(pri.current()[:2])
        inflight[0] += 1
        worst[0] = max(worst[0], inflight[0])
        time.sleep(0.02)
        inflight[0] -= 1
        return GOOD
    monkeypatch.setattr(ad.company, "news", fetch)
    ts = [threading.Thread(target=ad.get_news, args=("AAA", 10)) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert seen and all(s == (pri.ESSENTIAL, "news_headlines") for s in seen) and worst[0] == 1


def test_a_refusal_shows_the_last_headlines_and_says_so(monkeypatch):
    monkeypatch.setattr(ad.company, "news", lambda s, l: GOOD)
    assert ad.get_news("AAA", 10)["status"] == "OK"
    monkeypatch.setattr(ad.company, "news", lambda s, l: {"symbol": "AAA", "status": "BUSY", "items": [], "detail": "waited 6s"})
    out = ad.get_news("AAA", 10)
    assert out["status"] == "OK" and out["items"] and "Earlier headlines" in out["detail"]
    sent = ad.get_sentiment("AAA", 10)
    assert sent["status"] == "OK" and sent["score"] is not None


def test_a_refusal_with_nothing_held_stays_a_refusal_and_old_copies_expire(monkeypatch):
    monkeypatch.setattr(ad.company, "news", lambda s, l: {"symbol": "ZZZ", "status": "BUSY", "items": []})
    assert ad.get_news("ZZZ", 10)["status"] == "BUSY"
    monkeypatch.setattr(ad.company, "news", lambda s, l: GOOD)
    ad.get_news("AAA", 10)
    t, payload = ad._news_last[("AAA", 10)]
    ad._news_last[("AAA", 10)] = (t - ad._NEWS_STALE_S - 1, payload)
    monkeypatch.setattr(ad.company, "news", lambda s, l: {"symbol": "AAA", "status": "BUSY", "items": []})
    assert ad.get_news("AAA", 10)["status"] == "BUSY", "six hours old is too old to show"
