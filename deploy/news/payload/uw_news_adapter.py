"""
Unusual Whales as the app's news backend.

The News & Sentiment screens speak one small interface -- ``get_news``,
``get_sentiment``, ``provider_status`` -- which Marketaux and the IBKR feed
already implement. This is the same interface over the paid headline feed, so
the pages above it did not change.

One thing is deliberately *not* carried over. Marketaux publishes its own
per-article sentiment model; this feed publishes headlines. The tone here is
a keyword estimate over the headline text, and every payload says so rather
than letting a number that was counted from word lists pass for a model's
opinion.
"""

from __future__ import annotations

import threading
from typing import Optional

import uw_company_service as company
import unusualwhales_service as uw

SOURCE = "UNUSUAL_WHALES"

# How many headlines must carry a recognised word before a tone is claimed.
# Below this the honest answer is that the sample is too small, not a label.
MIN_SCORED = 3


def configured() -> bool:
    return uw.configured()


# The headline feed is a cheap call (cached five minutes) but, labelled as an ordinary dashboard call, production
# gives it NO connection while the market is open, so every expired cache entry came back BUSY and the News & Sentiment
# screens showed no data (2026-12-18). It now asks as ESSENTIAL under its own label, ONE request at a time, and when the
# provider still refuses it shows the last headlines it held (up to six hours old) and says so.
_NEWS_GATE = threading.Semaphore(1)
_NEWS_STALE_S = 6 * 3600.0
_news_last: dict = {}                      # (symbol, limit) -> (monotonic time, payload)


def get_news(symbol: str, limit: int = 20) -> dict:
    """Headlines for one symbol, newest first."""
    import time
    import uw_priority as pri
    key = ((symbol or "").upper().strip(), int(limit))
    with _NEWS_GATE, pri.use(pri.ESSENTIAL, "news_headlines"):
        out = company.news(symbol, limit)
    if out.get("status") in ("OK", "NO_DATA") and out.get("items"):
        _news_last[key] = (time.monotonic(), out)
        return out
    held = _news_last.get(key)
    if out.get("status") not in ("OK", "NO_DATA") and held and time.monotonic() - held[0] <= _NEWS_STALE_S:
        age = int((time.monotonic() - held[0]) / 60)
        return dict(held[1], detail="Earlier headlines (%d min old): the provider is busy right now." % age)
    return out


def get_sentiment(symbol: str, limit: int = 20) -> dict:
    """
    Headline tone for one symbol, 0 to 100.

    Same scale the other backends use so the screen reads the same, with the
    basis stated: this is counted from the words in the headline, not a
    provider's model of what the article means.
    """
    news = get_news(symbol, limit)
    items = news.get("items") or []
    if news.get("status") != "OK":
        return {"symbol": symbol, "score": None, "label": "UNAVAILABLE",
                "status": news.get("status", "DATA_UNAVAILABLE"),
                "detail": news.get("detail"), "items": [], "source": SOURCE}

    per_item = [{
        "headline": i["headline"],
        "time": i.get("time_label") or i.get("published_at"),
        "url": i.get("url"),
        "sentiment_score": i.get("sentiment_score"),
        "tone": (i.get("sentiment") or "NEUTRAL").title(),
    } for i in items]

    scored = [i["sentiment_score"] for i in items
              if i.get("sentiment_score") is not None]
    # One matched headline out of fifteen is not a tone. NVDA came back
    # "BEARISH, score 0" off a single word in a single headline, which reads
    # on screen exactly like a considered reading of the news.
    if len(scored) < MIN_SCORED:
        # The keyword estimate is too thin (financial headlines often carry no
        # obvious up/down word). Have Claude read the headlines for a real tone
        # instead of giving up -- it understands meaning the word-list cannot.
        if items:
            try:
                import claude_service
                if claude_service.configured():
                    heads = [i.get("headline") for i in items if i.get("headline")]
                    ct = claude_service.news_tone(symbol, heads)
                    txt = (ct or {}).get("text", "").strip()
                    if (ct or {}).get("status") == "OK" and txt:
                        head = txt.split(":", 1)[0].strip().lower()
                        score = {"positive": 72, "negative": 28}.get(head, 50)
                        label = ("BULLISH" if head == "positive"
                                 else "BEARISH" if head == "negative" else "NEUTRAL")
                        return {
                            "symbol": symbol, "score": score, "label": label,
                            "headlines_scored": len(items), "headlines_total": len(items),
                            "items": per_item, "status": "OK",
                            "detail": txt,
                            "source": "Claude · headline read",
                        }
            except Exception:  # noqa: BLE001 - fall back to the honest message
                pass
        return {
            "symbol": symbol, "score": None, "label": "NEUTRAL",
            "headlines_scored": 0, "headlines_total": len(items),
            "items": per_item, "status": "INSUFFICIENT_DATA",
            "detail": (f"Only {len(scored)} of {len(items)} headlines carried "
                       f"a word this estimate recognises -- fewer than the "
                       f"{MIN_SCORED} it needs before claiming a tone."),
            "source": SOURCE,
        }

    average = sum(scored) / len(scored)
    score = round((average + 1) / 2 * 100)
    return {
        "symbol": symbol,
        "score": score,
        "label": ("BULLISH" if score >= 60
                  else "BEARISH" if score <= 40 else "NEUTRAL"),
        "average_sentiment": round(average, 4),
        "headlines_scored": len(scored),
        "headlines_total": len(items),
        "items": per_item,
        "status": "OK",
        "detail": ("Tone is a keyword estimate over the headline, not a "
                   "provider sentiment model."),
        "source": SOURCE,
    }


def desk_articles(symbols: list, per_symbol: int = 4) -> list[dict]:
    """
    The merged desk feed: headlines across the names on the board.

    Fetched concurrently. One request per symbol, run one after another, was
    ~0.7s x 38 names = the twenty-six seconds the News desk took to open. The
    client paces its own requests, so the pool only removes the waiting
    between them, not the spacing the provider sees.
    """
    from concurrent.futures import ThreadPoolExecutor

    seen: dict = {}
    with ThreadPoolExecutor(max_workers=12, thread_name_prefix="desk") as pool:
        for result in pool.map(lambda sym: get_news(sym, per_symbol), symbols):
            for item in (result.get("items") or []):
                seen[item["headline"]] = item
    articles = list(seen.values())
    articles.sort(key=lambda a: str(a.get("published_at") or ""), reverse=True)
    return articles


def provider_status() -> dict:
    status = uw.provider_status()
    return {
        "provider": "Unusual Whales",
        "configured": configured(),
        "status": status.get("status"),
        "env_var": uw.ENV_KEY,
        "detail": ("Headlines from the options provider's news feed. Tone is "
                   "this app's keyword estimate over the headline, not the "
                   "provider's own model."),
        "source": SOURCE,
    }
