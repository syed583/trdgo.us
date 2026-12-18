"""
The earnings calendar, and a preview of what the options market expects.

Where the rows come from
------------------------
Unusual Whales publishes the day's reporters split by when they report --
before the open, after the close -- with the street's mean estimate and,
crucially, the **expected move** the options market is pricing for that
report. The calendar this replaces carried the date and the estimate; it had
no way to say how big a move was being priced, which is the first thing
anyone asks about a report they are holding into.

A date that has passed cannot change, so a settled day is fetched once and
kept for a month. Only today and the days ahead are refetched, which is what
keeps a two-week window to a handful of requests.

The preview
-----------
``preview`` answers the question the calendar raises: this company reports on
Tuesday -- what happens when it does? It carries the expected move against
what the stock has actually done after its last reports (one day, three days,
a week), the street estimate, and whether the options market has historically
been paid or run over on that straddle. Every figure is the provider's or
this app's own measurement; none of it is a forecast.
"""

from __future__ import annotations

import os
import threading
from datetime import date, datetime, timedelta
from typing import Any, Optional

import unusualwhales_service as uw

SOURCE = "UNUSUAL_WHALES"

# Low-priced names are excluded from every Earnings & news list (per product
# decision): a sub-$15 stock is usually too cheap/illiquid to trade the way the
# models assume. One threshold here covers every tab, since they all build their
# universe from calendar(). Override with EARNINGS_MIN_PRICE (0 disables it).
try:
    MIN_PRICE = float(os.getenv("EARNINGS_MIN_PRICE", "15") or 15)
except ValueError:
    MIN_PRICE = 15.0

# A finished day is immutable; today and tomorrow are not.
TTL_SETTLED = 30 * 24 * 3600.0
TTL_LIVE = 900.0              # today: report times and actuals still move
TTL_FUTURE = 6 * 3600.0         # tomorrow and later: dates change rarely; was 15 min, which re-fetched a
                                # 40-day window (80 requests) over and over

# How far a bare "upcoming" ask looks forward.
DEFAULT_FORWARD_DAYS = 14


def configured() -> bool:
    return uw.configured()


def _f(value) -> Optional[float]:
    try:
        return None if value in (None, "") else float(value)
    except (TypeError, ValueError):
        return None


def _day(value) -> str:
    return str(value or "")[:10]


def _timing(report_time: str) -> tuple:
    raw = str(report_time or "").lower()
    if "pre" in raw:
        return "BMO", "Before Open", "BMO"
    if "post" in raw or "after" in raw:
        return "AMC", "After Close", "AMC"
    return None, "Time not set", "--"


def _row(r: dict, when: str) -> dict:
    """One reporter, in the shape the calendar screen already renders."""
    code, label, short = _timing(r.get("report_time"))
    move_pct = _f(r.get("expected_move_perc"))
    if move_pct is not None and abs(move_pct) <= 1:
        move_pct *= 100  # theirs is a fraction; the screen talks in percent

    return {
        "symbol": r.get("symbol"),
        "company": r.get("full_name") or r.get("symbol"),
        "sector": r.get("sector"),
        "date": when,
        "date_label": _label(when),
        "reporting_time": code,
        "timing_label": label,
        "short_label": short,
        "report_time": r.get("report_time"),
        "time_label": label,
        "quarter_label": _day(r.get("ending_fiscal_quarter")),
        "eps_estimate": _f(r.get("street_mean_est")),
        "eps_actual": _f(r.get("actual_eps")),
        "revenue_estimate": None,
        "market_cap": _f(r.get("marketcap")),
        "importance": 5 if r.get("is_s_p_500") else 3,
        "importance_label": "S&P 500" if r.get("is_s_p_500") else "Listed",
        "has_options": bool(r.get("has_options")),
        # The part the old calendar could not say: how big a move the option
        # market is pricing into this report.
        "expected_move": _f(r.get("expected_move")),
        "expected_move_percent": round(move_pct, 2) if move_pct is not None else None,
        "prior_close": _f(r.get("pre_earnings_close")),
        # Only present once the market has answered.
        "reaction_percent": _reaction(r),
        "data_status": "OK",
        "source": SOURCE,
    }


def _reaction(r: dict) -> Optional[float]:
    value = _f(r.get("reaction"))
    if value is None:
        return None
    return round(value * 100, 2) if abs(value) <= 1 else round(value, 2)


def _label(when: str) -> str:
    try:
        return datetime.strptime(when, "%Y-%m-%d").strftime("%a %b %d")
    except (TypeError, ValueError):
        return when


def ttl_for(when: str) -> float:
    """Cache lifetime for one date's calendar: settled (past) dates are final, today
    refreshes every 15 min, future dates every 6 h."""
    today = date.today().isoformat()
    return TTL_SETTLED if when < today else TTL_LIVE if when == today else TTL_FUTURE


# The calendar feeds IV Crush, Unusual Activity (and its news/sentiment) and every earnings list. It is a tiny load
# (about 22 requests per 6 h) but, labelled as an ordinary dashboard call, production gives it NO connection while the
# market is open (two are kept for live trading), so once its 6 h cache expired in session every one of those pages
# went empty (2026-12-18). It now asks as ESSENTIAL under its own label, ONE request at a time, and if the provider
# still refuses it falls back to the last copy it ever held: a calendar date changes rarely, an empty page is worse.
_CAL_GATE = threading.Semaphore(1)
_CAL_STALE_TTL = 30 * 24 * 3600.0
_CAL_FAIL: dict[str, float] = {}          # key -> time of the last refusal (not asked again for 60 s)


def _for_date(when: str) -> list[dict]:
    """Every company reporting on one date, both sessions."""
    import time
    import uw_priority as pri
    rows: list[dict] = []
    for path in ("/api/earnings/premarket", "/api/earnings/afterhours"):
        key = f"uwcal:{path}:{when}"
        out = uw.cache.get(key, ttl_for(when)) if hasattr(uw, "cache") else None
        if not out and time.monotonic() - _CAL_FAIL.get(key, -1e9) > 60.0:
            with _CAL_GATE, pri.use(pri.ESSENTIAL, "earnings_calendar"):
                out = uw._cached(key, path, {"date": when, "limit": 500}, ttl=ttl_for(when))
            if out.get("status") != "OK":
                _CAL_FAIL[key] = time.monotonic()
                out = None
        if not out:                                   # refused or failed: the last copy it ever held, however old
            out = uw.cache.get(key, _CAL_STALE_TTL) if hasattr(uw, "cache") else None
        if not out or out.get("status") != "OK":
            continue
        rows.extend(_row(r, when) for r in uw._rows(out) if _us_listed(r))
    return rows


def _us_listed(r: dict) -> bool:
    """
    Whether a reporting company belongs on the US earnings calendar.

    ``country_code`` is the country of *incorporation*, not of listing -- so a
    US-listed name incorporated abroad (Accenture is Irish, and many S&P 500
    members are) was wrongly dropped by a plain country_code == "US" test. Keep
    US-incorporated names, and also any name that is in the S&P 500 or carries
    US-listed options, which a foreign-exchange-only company does not.
    """
    cc = str(r.get("country_code") or "US").upper()
    if cc == "US":
        return True
    return bool(r.get("is_s_p_500") or r.get("has_options"))


def calendar(start: Optional[str] = None, end: Optional[str] = None,
             days: int = DEFAULT_FORWARD_DAYS) -> dict:
    """
    Every scheduled report in a window, newest date first within the window.

    Weekends are skipped rather than requested: no US company reports on a
    Saturday, and asking costs a request to be told so.
    """
    first = start or date.today().isoformat()
    try:
        cursor = datetime.strptime(first, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        cursor = date.today()
    last = (datetime.strptime(end, "%Y-%m-%d").date() if end
            else cursor + timedelta(days=max(days, 1)))

    days: list[str] = []
    while cursor <= last and len(days) < 40:
        if cursor.weekday() < 5:
            days.append(cursor.isoformat())
        cursor += timedelta(days=1)

    # Fetched together, not one after another. The feed answers per date, so
    # a two-month window is forty round trips -- 48 seconds of pure latency
    # on a cold Market Overview, which is what the date strip at the top of
    # every page was waiting on. The client paces its own requests, so the
    # pool here only removes the waiting, not the spacing.
    rows: list[dict] = []
    asked = len(days)
    if days:
        from concurrent.futures import ThreadPoolExecutor

        pool = ThreadPoolExecutor(max_workers=min(8, len(days)),
                                  thread_name_prefix="cal")
        try:
            for day_rows in pool.map(_for_date, days):
                rows.extend(day_rows)
        finally:
            pool.shutdown(wait=False)

    # Drop low-priced names (prior_close below the floor). The close before the
    # report is reliably populated for scheduled names, so this is a clean cut;
    # a row with no price at all is kept rather than hidden on missing data.
    if MIN_PRICE > 0:
        rows = [r for r in rows
                if r.get("prior_close") is None or r["prior_close"] >= MIN_PRICE]

    rows.sort(key=lambda r: (r["date"], -(r["market_cap"] or 0)))
    by_day: dict[str, int] = {}
    for row in rows:
        by_day[row["date"]] = by_day.get(row["date"], 0) + 1

    return {
        "status": "OK" if rows else "NO_DATA",
        "rows": rows,
        "count": len(rows),
        "start": first,
        "end": last.isoformat(),
        "days_covered": asked,
        "by_day": by_day,
        "with_expected_move": sum(1 for r in rows
                                  if r["expected_move_percent"] is not None),
        "detail": ("Scheduled reports with the move the options market is "
                   "pricing into each one."),
        "source": SOURCE,
    }


# ---------------------------------------------------------------------------
# the preview
# ---------------------------------------------------------------------------


def preview(symbol: str) -> dict:
    """
    What the options market expects from this company's next report, against
    what its last reports actually did.

    The comparison is the point. An expected move of 7% means nothing on its
    own; it means something beside a stock that has moved 3% on each of its
    last four reports, and something else beside one that has moved 12%.
    """
    symbol = (symbol or "").upper().strip()
    out = uw.get(f"/api/earnings/{symbol}", {"limit": 24})
    if out["status"] != "OK":
        return {"symbol": symbol, "status": out["status"],
                "detail": out.get("detail"), "source": SOURCE}

    rows = uw._rows(out)
    if not rows:
        return {"symbol": symbol, "status": "NO_DATA",
                "detail": f"No earnings record for {symbol}.", "source": SOURCE}

    today = date.today().isoformat()
    upcoming = sorted((r for r in rows if _day(r.get("report_date")) >= today),
                      key=lambda r: _day(r.get("report_date")))
    reported = sorted((r for r in rows
                       if _day(r.get("report_date")) < today
                       and _f(r.get("post_earnings_move_1d")) is not None),
                      key=lambda r: _day(r.get("report_date")), reverse=True)

    next_report = upcoming[0] if upcoming else None
    expected = _f((next_report or {}).get("expected_move_perc"))
    if expected is not None and abs(expected) <= 1:
        expected *= 100

    # Their figure exists only once the report is inside the front-month
    # straddle. Beyond that, price it from the chain ourselves rather than
    # showing an empty cell.
    computed = None
    if expected is None and next_report:
        computed = implied_move(symbol, _day(next_report.get("report_date")))
        if computed:
            expected = computed["percent"]

    history = [{
        "date": _day(r.get("report_date")),
        "quarter_ending": _day(r.get("ending_fiscal_quarter")),
        "eps_actual": _f(r.get("actual_eps")),
        "eps_estimate": _f(r.get("street_mean_est")),
        "move_1d": _pct(r.get("post_earnings_move_1d")),
        "move_3d": _pct(r.get("post_earnings_move_3d")),
        "move_1w": _pct(r.get("post_earnings_move_1w")),
        "run_up_1w": _pct(r.get("pre_earnings_move_1w")),
        # What a straddle bought the day before would have returned. Their
        # figure, not a model of ours.
        "straddle_1d": _pct(r.get("long_straddle_1d")),
    } for r in reported[:8]]

    moves = [abs(h["move_1d"]) for h in history if h["move_1d"] is not None]
    typical = round(sum(moves) / len(moves), 2) if moves else None
    beats = [h for h in history
             if h["eps_actual"] is not None and h["eps_estimate"] is not None]
    beaten = sum(1 for h in beats if h["eps_actual"] > h["eps_estimate"])

    return {
        "symbol": symbol,
        "status": "OK",
        "next_report": _day((next_report or {}).get("report_date")) or None,
        "next_report_label": _label(_day((next_report or {}).get("report_date"))),
        "next_report_time": _timing((next_report or {}).get("report_time"))[1],
        "quarter_ending": _day((next_report or {}).get("ending_fiscal_quarter")),
        "street_estimate": _f((next_report or {}).get("street_mean_est")),
        "expected_move_percent": (round(expected, 2)
                                  if expected is not None else None),
        "expected_move": (_f((next_report or {}).get("expected_move"))
                          or (computed or {}).get("dollars")),
        # Said plainly: their published number, or this app's own reading of
        # the chain. Those are different claims and the screen should not
        # present them as one.
        "expected_move_source": ("PROVIDER" if not computed
                                 else "CHAIN" if expected is not None else None),
        "expected_move_basis": (computed or {}).get("basis"),
        "typical_move_percent": typical,
        # The sentence the screen is really there to let someone form.
        # The comparison is only fair on their figure. Ours is a straddle
        # bought weeks early and held past the report, so most of it is time
        # value -- calling that "more than this stock usually moves" would
        # be a false reading drawn from an upper bound.
        "expectation_vs_history": (_verdict(expected, typical) if not computed
                                   else _chain_verdict(expected, typical, computed)),
        "reports_measured": len(history),
        "beat_count": beaten,
        "beat_rate": (round(beaten / len(beats) * 100) if beats else None),
        "history": history,
        "detail": ("The move the options market is pricing, against what this "
                   "stock has actually done on its last reports."),
        "source": SOURCE,
    }


def implied_move(symbol: str, report_date: str) -> Optional[dict]:
    """
    The move the option market is pricing, computed from the chain.

    Their published figure comes from the front-month straddle and only
    exists once the report is inside it -- so a company reporting in five
    weeks shows nothing, which on screen reads as missing data rather than
    as "not priced yet".

    This computes it instead: the first expiry after the report date, the
    strike nearest spot, and the cost of owning both sides of it. A straddle
    is what someone pays to be right about the size of a move and not its
    direction, so its price *is* the move being priced.

    One honest caveat, carried in the payload rather than left for the
    reader to know: that expiry is usually days past the report, so the
    price includes time value beyond the event. It is an upper bound on the
    earnings move, not the move itself.
    """
    symbol = (symbol or "").upper().strip()
    if not symbol or not report_date:
        return None

    expiries = sorted({str(r.get("expires") or "")[:10]
                       for r in uw._rows(uw.expirations(symbol))
                       if r.get("expires")})
    after = next((e for e in expiries if e >= report_date), None)
    if not after:
        return None

    chain = uw.load_chain(symbol, after)
    spot = (chain or {}).get("spot")
    rows = (chain or {}).get("rows") or []
    if not spot or not rows:
        return None

    strikes = sorted({r["strike"] for r in rows if r.get("strike")})
    if not strikes:
        return None
    atm = min(strikes, key=lambda k: abs(k - spot))

    def side(right: str) -> Optional[float]:
        for r in rows:
            if r.get("strike") == atm and r.get("right") == right:
                return r.get("mid") or r.get("last")
        return None

    call, put = side("C"), side("P")
    if call is None or put is None:
        return None

    straddle = call + put
    return {
        "percent": round(straddle / spot * 100, 2),
        "dollars": round(straddle, 2),
        "expiry": after,
        "strike": atm,
        "spot": spot,
        "basis": ("Computed here from the "
                  f"{atm:g} straddle expiring {after} -- the first expiry "
                  "after the report. It includes time value beyond the "
                  "event, so it is an upper bound on the earnings move."),
    }


def _pct(value) -> Optional[float]:
    figure = _f(value)
    if figure is None:
        return None
    return round(figure * 100, 2) if abs(figure) <= 1 else round(figure, 2)


def _chain_verdict(expected: Optional[float], typical: Optional[float],
                   computed: dict) -> Optional[str]:
    """
    What our own straddle reading is allowed to say.

    It states the range and where it came from, and stops. The provider's
    figure isolates the event; this one cannot, so it draws no conclusion
    about whether options look expensive.
    """
    if expected is None:
        return None
    line = (f"No published expected move yet -- this report is too far out "
            f"for the front-month straddle. The {computed['expiry']} straddle "
            f"prices a {expected:.1f}% range, which includes time value "
            f"beyond the report.")
    if typical:
        line += f" This stock has typically moved {typical:.1f}% on results."
    return line


def _verdict(expected: Optional[float],
             typical: Optional[float]) -> Optional[str]:
    """
    How the priced move compares with this stock's own record.

    Deliberately three buckets and no recommendation: that options look
    expensive against history is an observation, and what to do about it is
    not this app's call.
    """
    if expected is None:
        # Their expected move comes from the front-month straddle, which does
        # not exist yet for a report two months out. Saying so is better than
        # an empty cell that reads like a missing figure.
        return ("The options market has not priced this report yet -- it is "
                "too far out for a front-month straddle."
                + (f" This stock typically moves {typical:.1f}% on results."
                   if typical else ""))
    if not typical:
        return (f"Options are pricing a {expected:.1f}% move. No measured "
                "history of this company's past reactions yet.")
    ratio = expected / typical
    if ratio >= 1.25:
        return (f"Options are pricing {expected:.1f}% against a typical "
                f"{typical:.1f}% -- more than this stock usually moves.")
    if ratio <= 0.8:
        return (f"Options are pricing {expected:.1f}% against a typical "
                f"{typical:.1f}% -- less than this stock usually moves.")
    return (f"Options are pricing {expected:.1f}%, about what this stock "
            f"usually moves ({typical:.1f}%).")
