import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from database import engine, get_db

from models import (
    Company,
    EstimateSnapshot,
    FundamentalSnapshot,
    EarningsEvent,
    PriceBar
)

# ---------------------------------------------------------
# SERVICES
# ---------------------------------------------------------

from market_data_service import get_historical_bars
from technical_service import calculate_technicals
from technical_score_service import score_technicals

from earnings_history_service import get_earnings_history
from earnings_history_score_service import score_earnings_history

from sec_fundamental_service import get_clean_fundamentals
from fundamental_score_service import score_fundamentals

from market_environment_service import score_market_environment
from trdgo_score_service import score_trdgo
from analysis_service import build_analysis
from live_score_service import get_trdgo_score
from risk_service import assess_risk
from data_validation_service import validate_symbol_data
from confidence_service import calculate_confidence
from estimate_score_service import score_estimates

from api_routes import router as api_router
import auth_service as _auth_guard
import database as _db_guard

_PLACEHOLDER_PASSWORDS = {"change-me", "changeme", "password", "admin", "secret", "123456", "trdgo"}


def _refuse_weak_production_credentials() -> None:
    """Fail closed on a production box whose ACCESS_PASSWORD is missing or a placeholder: with it empty
    the auth gate is off and every page is public; with the example value anyone is admin. Runs at
    import time, like database.py's production guard, so the service never comes up half-protected."""
    if not _db_guard.is_production():
        return
    pw = _auth_guard._password()
    if not pw or pw.strip().lower() in _PLACEHOLDER_PASSWORDS:
        raise SystemExit("REFUSING TO START: APP_ENV=production but ACCESS_PASSWORD is empty or a placeholder. "
                         "Set a real password (12+ characters) in backend/.env.")
    if len(pw) < 12:
        logging.getLogger(__name__).warning(
            "ACCESS_PASSWORD is shorter than 12 characters; rotate it to a longer one (login throttle is the only brake)")


_refuse_weak_production_credentials()


# ---------------------------------------------------------
# FASTAPI APP
# ---------------------------------------------------------

# Startup tasks register into this list and run from the lifespan handler below,
# which replaces the deprecated @_startup. Each task is a plain
# sync function that returns quickly (it kicks off its own background thread).
_startup_handlers: list = []


def _startup(fn):
    """Register an essential startup task (schema, services) to run on boot."""
    _startup_handlers.append(fn)
    return fn


@_startup
def _enforce_fifteen_minute_confirmation() -> None:
    """The 15-minute confirmation has no switch; report loudly if anyone tries to configure around it."""
    import intraday_15m
    intraday_15m.assert_enforced()
    intraday_15m.boot_self_check()              # a partly deployed build refuses every entry until it is fixed
    intraday_15m.status()                       # remember which commit THIS process started with


def _bg(fn):
    """
    Register a background warmer/scanner startup task -- unless DISABLE_WARMERS
    is set. Turning them off lets a local dev backend run lean (no background
    provider/DB load), which matters when it shares the production database and
    must stay well under the connection limit. Essential startup tasks use
    @_startup instead and always run.
    """
    import os as _os
    if (_os.getenv("DISABLE_WARMERS") or "").strip():
        return fn
    _startup_handlers.append(fn)
    return fn


@asynccontextmanager
async def _lifespan(_app):
    """Run every registered startup task once, then hand off to the server."""
    for _fn in _startup_handlers:
        try:
            _fn()
        except Exception:  # noqa: BLE001 - one bad task must not stop the boot
            logging.exception("startup task failed: %s", getattr(_fn, "__name__", _fn))
    yield


app = FastAPI(
    title="US-Stock Reader Market Intelligence API",
    description=(
        "Backend API for US-Stock Reader market analysis "
        "& Earnings Intelligence"
    ),
    version="1.0.0",
    lifespan=_lifespan,
)


# The dashboard is served by Vite on a different origin during development,
# so the browser needs an explicit CORS grant to reach these routes.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
from mt5_routes import router as _mt5_router  # noqa: E402  (operator-only MT5 auto-trading; see mt5_autotrade.py)
app.include_router(_mt5_router)

# C.1: a USER's own MT5 account - connect and read only, never an order. Separate from the operator routes
# above on purpose: these act on the signed-in user and on nobody else.
from user_mt5_routes import router as _user_mt5_router  # noqa: E402
# C.2a: the operator's copy-trading routes are a SECOND router in that module. C.2 shipped without this line,
# so /api/admin/copy-trading/* did not exist and the operator page showed an invented "worker: NOT running".
from user_mt5_routes import admin_router as _copy_admin_router  # noqa: E402
from takion_routes import router as _takion_router  # noqa: E402  (read-only Takion monitoring; no order route)
app.include_router(_user_mt5_router)
app.include_router(_copy_admin_router)
app.include_router(_takion_router)

# Smart Move Engine20 snapshot (read-only; the session gate below covers it like every /api route). Serves a file snapshot; no provider code.
from smart_move_engine20_routes import router as _sm_engine20_router  # noqa: E402
app.include_router(_sm_engine20_router)

# Automatic earnings monitor: read-only API (behind the same session gate) and a scheduler that starts ONLY when EARNINGS_MONITOR_ENABLED=1 and does nothing without a valid owner approval file.
from earnings_monitor.routes import router as _earnings_monitor_router  # noqa: E402
app.include_router(_earnings_monitor_router)


@_bg
def _earnings_monitor_boot():
    from earnings_monitor import runtime as _em_runtime
    _em_runtime.start_if_enabled()

# The app bundle is a megabyte of JavaScript and the JSON payloads are
# repetitive; over the tunnel that is most of a slow first load.
from fastapi.middleware.gzip import GZipMiddleware  # noqa: E402


class _GzipExceptStreams(GZipMiddleware):
    """
    Compress everything except the analysis stream.

    Gzip holds bytes back until it has a block worth compressing, which is
    right for a page and wrong for server-sent events: the analysis screen
    stopped at "6 of 12 sources" and sat there, because the remaining events
    were sitting in a compression buffer waiting for more data that only
    arrives when the run finishes. The same request answered in ten seconds
    from a client that did not ask for gzip.
    """

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path", "").endswith("/stream"):
            await self.app(scope, receive, send)
            return
        await super().__call__(scope, receive, send)


app.add_middleware(_GzipExceptStreams, minimum_size=1024)


@_startup
def _create_schema() -> None:
    """
    Create any table this app expects and the database does not have.

    Each service used to create its own tables the first time it ran, which
    works on a machine that has been running for months and fails on a fresh
    one: a screen reaching for a table nobody had created yet came back as
    Internal Server Error -- "relation earnings_calendar does not exist" on a
    server whose database was two minutes old.

    Creating them all at startup is cheap (it is a no-op once they exist) and
    it means a new deployment is one command rather than a list of services
    to warm in the right order. A database that cannot be reached is logged
    and left alone: the app still serves every screen that does not need it.
    """
    from database import Base, engine

    modules = ("models", "models_calls", "models_earnings", "models_etf",
               "models_institutional", "models_nport", "models_profiles",
               "models_snapshots", "models_user")
    for name in modules:
        try:
            __import__(name)
        except Exception as exc:  # noqa: BLE001
            print(f"schema: could not import {name}: {exc}")

    try:
        Base.metadata.create_all(engine)
        try:
            from database import ensure_local_orm_tables
            ensure_local_orm_tables()
        except Exception:  # noqa: BLE001
            pass
        print(f"schema: {len(Base.metadata.tables)} tables present")
    except Exception as exc:  # noqa: BLE001
        print(f"schema: database unavailable, tables not created ({exc})")

    # create_all never alters an existing table, so a column added after the
    # table first shipped has to be added by hand. app_users predates
    # full_access; add it where missing so upgraded databases get the column.
    try:
        from sqlalchemy import inspect as _inspect, text as _text
        cols = {c["name"] for c in _inspect(engine).get_columns("app_users")}
        if "full_access" in cols:
            pass
        else:
            with engine.begin() as conn:
                conn.execute(_text(
                    "ALTER TABLE app_users ADD COLUMN full_access "
                    "BOOLEAN NOT NULL DEFAULT FALSE"))
            print("schema: added app_users.full_access")
    except Exception as exc:  # noqa: BLE001 - table may not exist yet; fine
        print(f"schema: full_access check skipped ({exc})")

    # watchlist_items predates per-user watchlists; add the owner column where
    # missing so existing databases scope lists by user (NULL = admin's list).
    try:
        from sqlalchemy import inspect as _inspect, text as _text
        cols = {c["name"] for c in _inspect(engine).get_columns("watchlist_items")}
        if "owner" not in cols:
            with engine.begin() as conn:
                conn.execute(_text(
                    "ALTER TABLE watchlist_items ADD COLUMN owner VARCHAR(40)"))
            print("schema: added watchlist_items.owner")
    except Exception as exc:  # noqa: BLE001
        print(f"schema: owner check skipped ({exc})")

    # watchlist_items used to be unique on symbol alone; per-user watchlists need
    # it unique per (owner, symbol) so two users can track the same name. Swap the
    # constraint where the old one still exists.
    try:
        from sqlalchemy import inspect as _inspect, text as _text
        insp = _inspect(engine)
        uniques = {u["name"] for u in insp.get_unique_constraints("watchlist_items")}
        if "uq_watchlist_owner_symbol" not in uniques:
            with engine.begin() as conn:
                if "uq_watchlist_symbol" in uniques:
                    conn.execute(_text(
                        "ALTER TABLE watchlist_items "
                        "DROP CONSTRAINT uq_watchlist_symbol"))
                conn.execute(_text(
                    "ALTER TABLE watchlist_items ADD CONSTRAINT "
                    "uq_watchlist_owner_symbol UNIQUE (owner, symbol)"))
            print("schema: watchlist unique constraint -> (owner, symbol)")
    except Exception as exc:  # noqa: BLE001
        print(f"schema: watchlist constraint swap skipped ({exc})")

    # app_users gained soft-delete and block-reason columns with the admin-panel
    # expansion; add them where an upgraded database is missing them.
    try:
        from sqlalchemy import inspect as _inspect, text as _text
        cols = {c["name"] for c in _inspect(engine).get_columns("app_users")}
        with engine.begin() as conn:
            if "deleted_at" not in cols:
                conn.execute(_text(
                    "ALTER TABLE app_users ADD COLUMN deleted_at "
                    "TIMESTAMPTZ"))
                print("schema: added app_users.deleted_at")
            if "blocked_reason" not in cols:
                conn.execute(_text(
                    "ALTER TABLE app_users ADD COLUMN blocked_reason "
                    "VARCHAR(200)"))
                print("schema: added app_users.blocked_reason")
    except Exception as exc:  # noqa: BLE001
        print(f"schema: app_users admin-columns check skipped ({exc})")

    # alerts / journal / strategy predate per-user accounts and were a single
    # shared dataset; add an owner column where missing so each account's rows
    # are scoped to it (NULL = the admin's legacy rows), mirroring the watchlist.
    try:
        from sqlalchemy import inspect as _inspect, text as _text
        _insp = _inspect(engine)
        for _tbl in ("alert_rules", "journal_entries", "strategy_settings"):
            try:
                _cols = {c["name"] for c in _insp.get_columns(_tbl)}
            except Exception:  # noqa: BLE001 - table may not exist yet
                continue
            if "owner" not in _cols:
                with engine.begin() as conn:
                    conn.execute(_text(
                        f"ALTER TABLE {_tbl} ADD COLUMN owner VARCHAR(40)"))
                print(f"schema: added {_tbl}.owner")
    except Exception as exc:  # noqa: BLE001
        print(f"schema: workspace owner check skipped ({exc})")

    # strategy_settings used to be unique on key alone; per-user config needs it
    # unique per (owner, key) so each user stores the same setting keys.
    try:
        from sqlalchemy import inspect as _inspect, text as _text
        insp = _inspect(engine)
        uniques = {u["name"] for u in insp.get_unique_constraints("strategy_settings")}
        if "uq_strategy_owner_key" not in uniques:
            with engine.begin() as conn:
                if "uq_strategy_key" in uniques:
                    conn.execute(_text(
                        "ALTER TABLE strategy_settings "
                        "DROP CONSTRAINT uq_strategy_key"))
                conn.execute(_text(
                    "ALTER TABLE strategy_settings ADD CONSTRAINT "
                    "uq_strategy_owner_key UNIQUE (owner, key)"))
            print("schema: strategy unique constraint -> (owner, key)")
    except Exception as exc:  # noqa: BLE001
        print(f"schema: strategy constraint swap skipped ({exc})")

    # Load any admin-set provider key override now that the settings table
    # exists, so a key replaced from the UI survives a restart.
    try:
        import unusualwhales_service as _uw
        _uw.load_key_override()
    except Exception as exc:  # noqa: BLE001
        print(f"schema: provider key override not loaded ({exc})")


@_bg
def _log_boot_cost() -> None:
    """Print how many Unusual Whales requests this process made in its first 5 minutes
    (service log: 'boot-cost: ...'), so the cost of a restart can be read off, not guessed."""
    import threading

    def report() -> None:
        try:
            import unusualwhales_service as uw
            print(f"boot-cost: {uw._spent['count']} Unusual Whales requests in the first 5 minutes "
                  f"(every loop and page view in this process counts)", flush=True)
        except Exception:  # noqa: BLE001
            pass

    t = threading.Timer(300.0, report)
    t.daemon = True
    t.start()


@_bg
def _start_edgar_watcher() -> None:
    """Watch EDGAR's live feed for filings by the companies on the board."""
    import edgar_live_service as live

    live.start()


@_bg
def _start_etf_daily_holdings() -> None:
    """
    Read the sector SPDRs' daily books.

    The only ownership data in the app that is a day old rather than a
    quarter: these funds publish their whole holdings list every evening.
    """
    import etf_daily_service as etfs

    etfs.start()


@_bg
def _start_fund_filing_watcher() -> None:
    """Read 13F filings as funds file them, rather than weeks later."""
    import funds_live_service as funds

    funds.start()


@_bg
def _start_slow_screen_warmer() -> None:
    """
    Build the slowest screens before anyone opens them, then keep them fresh.

    Each is served from its last build (see swr.py); this makes sure there is
    a last build, so no visitor is the one who waits the full minute.
    """
    import os
    import threading
    import time

    import swr

    if os.environ.get("PYTEST_CURRENT_TEST"):
        return

    def warm() -> None:
        import api_routes as r
        from concurrent.futures import ThreadPoolExecutor

        # A brief pause so the first real page requests are served before the
        # warmer competes with them for the provider's pacing. (This used to
        # be twenty seconds "to let IBKR connect" -- the broker is gone, and
        # that delay just left every screen cold for the first twenty seconds
        # after a restart.)
        time.sleep(2)

        import boot_guard
        if boot_guard.recent("slow-screens", 6 * 3600):
            # Restarted soon after the last build: the screens are rebuilt on demand
            # (the first visitor refreshes a stale one) instead of re-fetching all of
            # them at every boot.
            swr.start_warmer()
            return

        screens = (r.dashboard, r.market_pulse, r.flow_market_summary,
                   r.flow_market_tape, r.flow_market_unusual,
                   r.flow_market_intraday, r.flow_market_sectors,
                   r.flow_market_comparison, r.flow_market_expiries,
                   r.news_desk, r.earnings_calendar_context,
                   # Market Tide and the full stock list are their own screens;
                   # both are one provider call, so cheap to pre-build.
                   r.market_tide, r.stocks_all,
                   # The default symbol's own pages (Overview is the app's
                   # landing) so the first visitor does not watch them compute.
                   lambda: r.ticker_overview("NVDA"),
                   lambda: r.directional("NVDA"),
                   # The strip is on every page's top bar; pre-build it so the
                   # first visitor does not wait out its cold scoring.
                   lambda: r.ticker_strip(None))

        # Built together rather than one after another: each waits mostly on
        # the provider, so the first build of all eleven screens finishes in
        # about one screen's time instead of eleven.
        def build(fn):
            try:
                fn()
            except Exception:  # noqa: BLE001 - warming is best effort
                pass

        # Gentle concurrency on the cold build: eighteen screens each fan out to
        # several provider calls, and firing them six-wide on an empty cache was
        # enough of a burst to trip the per-minute limit at boot. Three-wide
        # still warms everything in a few seconds without the 429s.
        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="warm") as pool:
            list(pool.map(build, screens))
        boot_guard.mark("slow-screens")
        swr.start_warmer()

    threading.Thread(target=warm, daemon=True, name="slow-screen-warmer").start()


# A.25 (owner decision 2026-11-13): NOT registered with @_bg any more. This scanner rebuilt a full trade plan for up to
# sixty watchlist symbols every five minutes, and the page it served has left the menu. The function is kept, so turning
# it back on is one decorator.
def _start_signal_scanner() -> None:
    """Watch the watchlist for view-flips and plan hits, in the background (A.25: not started)."""
    try:
        import trade_plan_service as tp
        tp.start_scanner(every=300.0)
    except Exception:  # noqa: BLE001 - a scanner must never stop the server
        pass


@_bg
def _warm_earnings_universe() -> None:
    """
    Pre-compute the earnings decision for the upcoming-earnings universe so the
    Earnings Trade list is coloured instantly. Runs shortly after boot, then
    every ~30 min, in the background.
    """
    import threading
    import time

    # Production only: the budgeted warmer (local_warmer) refreshes the top-1000 liquid
    # names reporting in the next 10 trading days once a day, with background-work
    # limits (market-hours caps, runaway guards). It replaces the old unbounded "re-warm every 30 minutes" loop.
    # Development machines never start it automatically (warm by hand if wanted).
    import os
    if (os.environ.get("APP_ENV") or "").strip().lower() == "production":
        def start() -> None:
            time.sleep(25)
            import intraday_feed
            import local_warmer
            intraday_feed.start_background()        # fresh time-sensitive inputs for the six AI boards
            local_warmer.start_background()
        threading.Thread(target=start, name="warmer-boot", daemon=True).start()


@_bg
def _capture_earnings_signals() -> None:
    """
    Record the Earnings Trade signal (stock + options lean) for the upcoming
    universe once a session, so the Stock/Options History tabs accumulate a
    record. Reads from the warmed earnings cache, so it runs after the warmer.
    """
    import threading
    import time

    def loop() -> None:
        import boot_guard
        time.sleep(120)
        import uw_priority
        uw_priority.set_thread_default(uw_priority.WARMER, "earnings_capture")
        boot_guard.wait_until_due("earnings-capture", 12 * 3600)
        while True:
            try:
                import uw_earnings_calendar as uwcal
                import earnings_signal_history_service as esh
                import signal_history_service as sh
                import universe_service as _us
                rows = _us.restrict((uwcal.calendar(days=14) or {}).get("rows") or [])   # ~10 trading days
                syms = sorted({r.get("symbol", "").upper()
                               for r in rows if r.get("symbol")})
                # Make sure every stock's earnings decision is cached BEFORE the
                # snapshot, so the capture covers the whole universe -- not just
                # the few the warmer happened to finish first. Otherwise most
                # stocks get no baseline and never show a session-over-session
                # change. warm_earnings is cheap when the 6h cache is already warm.
                # (No paid warm_earnings here: the budgeted warmer owns refreshes, and
                # re-warming from this job could push the day past its call cap.)
                # Pre-warm the analyst (Finnhub recommendation) cache for the
                # calendar names so the All Models matrix serves grok/chatgpt
                # analyst_dispersion from cache instead of per-name live calls.
                # Runs on its OWN daemon thread so the rate-limited warm never
                # delays the critical capture + grading below; finnhub pacing is
                # central (finnhub_service._rate_gate), and a miss keeps the last
                # good value (never overwrites with None).
                try:
                    import grok_service as _gk
                    threading.Thread(target=lambda: _gk.warm_analyst(syms),
                                     daemon=True, name="analyst-warmer").start()
                    import gemini_service as _gm
                    threading.Thread(target=lambda: _gm.warm_hit_rate(syms),
                                     daemon=True, name="hit-rate-warmer").start()
                except Exception:  # noqa: BLE001
                    pass
                # Real past-earnings reactions for the Signal History grid, plus
                # today's decision snapshot for the whole universe.
                esh.warm_reactions(syms)
                esh.capture(syms)
                # Record all 10 earnings models' calls for the accuracy
                # scoreboard, then grade any whose earnings have reported. Pure
                # capture/grade -- it never touches a model or a live signal.
                try:
                    import model_prediction_service as mp
                    mp.backfill_ped()
                    mp.backfill_claude_pm()
                    mp.capture(days=21)
                    mp.grade()
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
            boot_guard.mark("earnings-capture")
            time.sleep(12 * 3600)

    threading.Thread(target=loop, name="earnings-signal-capture", daemon=True).start()


@_bg
@_startup
def _start_file_logging() -> None:
    """A.24: the service's own log in a file the operator can read: logs/app.log (root logger + uvicorn), logs/mt5.log (engine)."""
    try:
        import app_logging
        app_logging.file_logger("app")
        h = [x for x in logging.getLogger("app").handlers if hasattr(x, "baseFilename")]
        if h:
            for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi"):
                lg = logging.getLogger(name)
                if not any(getattr(x, "baseFilename", None) == h[0].baseFilename for x in lg.handlers):
                    lg.addHandler(h[0])
                if name == "" and lg.level in (logging.NOTSET, logging.WARNING):
                    lg.setLevel(logging.INFO)
        app_logging.file_logger("mt5")
        logging.getLogger("app").info("file logging active: app.log + mt5.log")
    except Exception:  # noqa: BLE001
        pass


def _start_smart_move_alert_webhook() -> None:
    """Gate-refusal webhook (owner decision 2026-11-12): OFF unless SM_ALERT_WEBHOOK_URL is set. Posts each new refusal once
    (marker file beside the refusal record), checking once a minute. Never posts on a poll without a new refusal."""
    import os
    url = (os.getenv("SM_ALERT_WEBHOOK_URL") or "").strip()
    live = os.getenv("SMART_MOVE_LIVE_DIR")
    if not url or not live:
        return

    def loop() -> None:
        import time as _t
        from datetime import datetime as _dt, timezone as _tz
        from earnings_monitor import smart_live as SL
        from earnings_monitor.routes import _schedule_log_dir
        _t.sleep(45)
        while True:
            try:
                res = SL.notify_webhook_once(live, url, _dt.now(_tz.utc), schedule_log_dir=_schedule_log_dir())
                if res.get("sent"):
                    logging.getLogger("smart_move_alerts").warning("gate-refusal alert posted to the webhook")
                elif res.get("reason") in ("POST_FAILED", "POST_REJECTED"):
                    logging.getLogger("smart_move_alerts").warning("gate-refusal webhook not delivered: %s %s", res.get("reason"), res.get("detail", ""))
            except Exception:  # noqa: BLE001 - the notifier must never die
                pass
            _t.sleep(60)

    import threading
    threading.Thread(target=loop, name="smart-move-alert-webhook", daemon=True).start()


@_startup
def _start_smart_move_alert_webhook_at_startup() -> None:
    try:
        _start_smart_move_alert_webhook()
    except Exception:  # noqa: BLE001
        pass


@_startup
def _start_mt5_autotrade() -> None:
    """Register the MT5 auto-trader on the paper tracker's events and reconnect from saved credentials when AUTO_TRADE=1.
    With the switch off it registers nothing and sends nothing."""
    try:
        import demo_trade_service as dts
        import mt5_autotrade as AT
        if AT.on_paper_event not in dts.HOOKS:
            dts.HOOKS.append(AT.on_paper_event)
        AT.startup()
    except Exception:  # noqa: BLE001
        logging.getLogger("mt5").exception("mt5 auto-trade startup failed")


@_startup
def _start_user_copy_trading() -> None:
    """C.2: mirror our intraday trades into the accounts of users who switched Auto-copy on.

    Registered as a SECOND listener, after ours, and it only queues: the orders go out on its own thread, so a
    user's broker can never slow our book or the tracker. It is registered unconditionally - with no user
    copying it queues events and places nothing - but AUTO_COPY_USERS=0 switches it off outright.
    """
    # C.2a: log to mt5.log, not to a bare logger with no file handler. A copy engine that failed to start
    # must leave a trace in a file the operator actually reads.
    import app_logging as _al
    log = _al.file_logger("mt5")
    try:
        import os
        if (os.getenv("AUTO_COPY_USERS") or "1").strip() not in ("1", "true", "TRUE", "yes"):
            log.warning("COPY TRADING OFF: AUTO_COPY_USERS is set, no user trades will be copied")
            return
        import demo_trade_service as dts
        import user_copy_service as CP
        if CP.on_paper_event not in dts.HOOKS:
            dts.HOOKS.append(CP.on_paper_event)
        CP.start()
        CP.start_sweep()          # D: users close at 15:45 ET on OUR clock, not only when the paper book exits
        log.info("copy trading worker started (queue depth %d), end-of-day sweep %s",
                 CP.queue_depth(), CP.sweep_state()["window_et"])
    except Exception:  # noqa: BLE001
        log.exception("COPY TRADING WORKER FAILED TO START - no user trade will be copied")


@_startup
def _start_takion_monitor() -> None:
    """Takion DRY RUN: a third listener on the paper tracker's events that only writes what WOULD be sent, plus the
    close-time warning. Does nothing until the admin switches monitoring on; contains no order call."""
    try:
        import demo_trade_service as dts
        import takion_service as TS
        if TS.on_paper_event not in dts.HOOKS:
            dts.HOOKS.append(TS.on_paper_event)
        TS.start_watch()
    except Exception:  # noqa: BLE001
        logging.getLogger("takion").exception("takion monitor startup failed")


@_startup
def _start_mt5_session_watch() -> None:
    """C.2a: reconnect the OPERATOR's broker session when it drops, instead of waiting for a hand press."""
    try:
        import mt5_session_watch as SW
        SW.start()
    except Exception:  # noqa: BLE001
        import app_logging as _al
        _al.file_logger("mt5").exception("MT5 session watcher failed to start")


@_bg
def _start_demo_trade_tracker() -> None:
    """Open + track the intraday demo (paper) trades continuously. Runs a tick
    every 60s during regular hours so signals are captured even when nobody has
    the blotter open, and a final tick just after the close for the timed exits.
    Paper only; its own additive table; never touches the Earnings AI data."""
    import threading
    import time as _t

    def loop() -> None:
        import demo_trade_service as dts
        import uw_priority
        uw_priority.set_thread_default(uw_priority.ESSENTIAL, "paper_trade_tracker")   # priority 2
        while True:
            try:
                if dts.should_tick():
                    dts.tick(force=True)
            except Exception:  # noqa: BLE001
                pass
            try:
                _t.sleep(dts.sleep_seconds())       # 60 s; wakes at the official close when that is sooner (workflow v2)
            except Exception:  # noqa: BLE001
                _t.sleep(60)

    threading.Thread(target=loop, name="demo-trade-tracker", daemon=True).start()


@_bg
def _warm_default_strip() -> None:
    """
    Start scoring the default ticker basket as soon as the server is up.

    A cold composite needs one SEC fetch per symbol, so without this the first
    visitor watches the cards fill in over several refreshes. Warming happens
    on the existing background pool and never blocks startup or a request.
    """
    try:
        import boot_guard
        from api_routes import DEFAULT_STRIP
        from live_score_service import warm_scores

        if boot_guard.recent("default-strip", 3600):
            return
        warm_scores(list(DEFAULT_STRIP))
        boot_guard.mark("default-strip")
    except Exception:  # noqa: BLE001 - warming must never stop the server
        pass


@_bg
def _start_snapshot_loop() -> None:
    """
    Capture the day's scores once per session, in the background.

    The record only accumulates if it happens without anyone remembering to
    trigger it, and a validation set with gaps on the days nobody opened the
    app is a biased one -- exactly the quiet days would be missing.

    A day already captured is overwritten rather than duplicated, so restarts
    are harmless.
    """
    import threading

    def loop() -> None:
        import time
        import boot_guard

        import uw_priority
        uw_priority.set_thread_default(uw_priority.WARMER, "snapshots")
        boot_guard.wait_until_due("snapshots", 6 * 3600)
        while True:
            try:
                from api_routes import DEFAULT_STRIP
                import ai_trade_service as board
                import signal_history_service as sh
                import snapshot_service as snap
                import workspace_service as workspace

                saved = [r["symbol"] for r in
                         workspace.list_watchlist(with_quotes=False)["rows"]]
                # Snapshot the top ~100 most-active names so Signal History shows
                # the whole market the app tracks, not just a watchlist. Order:
                # the active universe first (it is what the grid lists), then any
                # saved watchlist / board / default names not already in it.
                active = sh.active_symbols(100)
                seen: set[str] = set()
                symbols: list[str] = []
                for s in [*active, *saved, *board.UNIVERSE, *DEFAULT_STRIP]:
                    u = (s or "").upper().strip()
                    if u and u not in seen:
                        seen.add(u)
                        symbols.append(u)
                snap.capture(symbols[:120])
                # Outcomes for anything now old enough to have one.
                snap.fill_forward_returns()
            except Exception:  # noqa: BLE001 - never take down the server
                pass
            boot_guard.mark("snapshots")
            # Once a day is the cadence the record needs; the score itself is
            # cached far more tightly than this.
            time.sleep(6 * 3600)

    # Daemon so it never holds the process open on shutdown. Started after a
    # delay so it does not compete with warming for providers.
    threading.Timer(180.0, lambda: threading.Thread(
        target=loop, daemon=True, name="snapshots").start()).start()


@_bg
def _start_calendar_sync() -> None:
    """
    Refresh the earnings calendar once a day, in the background.

    Companies announce their reporting dates a few weeks ahead, and the
    provider flips ``date_confirmed`` when they do. Nothing in the app was
    asking again after the first fetch, so a date that firmed up last week
    stayed marked as an estimate until somebody triggered a sync by hand --
    which meant the calendar's least certain rows were the ones least likely
    to be corrected.

    The window reaches back a fortnight as well as forward: results land after
    a report, and the same pass that confirms an upcoming date fills in the
    actual for one that has just happened.
    """
    import threading

    def loop() -> None:
        import time
        from datetime import date, timedelta
        import boot_guard

        import uw_priority
        uw_priority.set_thread_default(uw_priority.WARMER, "calendar_sync")
        boot_guard.wait_until_due("calendar-sync", 24 * 3600)
        while True:
            try:
                import uw_earnings_feed as benzinga
                import earnings_calendar_service as calendar
                import live_market_service as market

                today = date.today()
                benzinga.sync_calendar(
                    today - timedelta(days=14),
                    today + timedelta(days=200),
                    force=True,
                )
                # The calendar caches aggressively; a fresh sync behind a warm
                # cache would not reach the screen until the TTL expired.
                market.cache.clear()

                # Measure the reaction to anything that has just reported, so
                # the impact panel keeps up with the results the sync brought.
                try:
                    import earnings_impact_service as impact

                    impact.backfill()
                except Exception:  # noqa: BLE001 - optional enrichment
                    pass

                del calendar
            except Exception:  # noqa: BLE001 - never take down the server
                pass
            boot_guard.mark("calendar-sync")
            time.sleep(24 * 3600)

    # Daemon, and started after a delay so the first sync does not compete
    # with warming and the snapshot pass for the same providers.
    threading.Timer(300.0, lambda: threading.Thread(
        target=loop, daemon=True, name="calendar-sync").start()).start()


@_bg
def _start_call_scorecard() -> None:
    """
    Judge stored calls once their session has closed.

    Cheap -- one query for unjudged calls and a daily-bar lookup per symbol --
    so it runs every half hour and does nothing until a close is final.
    """
    import threading

    def loop() -> None:
        import time
        import boot_guard

        import uw_priority
        uw_priority.set_thread_default(uw_priority.WARMER, "call_scorecard")
        boot_guard.wait_until_due("call-scorecard", 1800)
        while True:
            try:
                import calls_service

                calls_service.evaluate_pending()
            except Exception:  # noqa: BLE001 - never take down the server
                pass
            boot_guard.mark("call-scorecard")
            time.sleep(1800)

    threading.Timer(60.0, lambda: threading.Thread(
        target=loop, daemon=True, name="call-scorecard").start()).start()


@_bg
def _start_market_pulse_warmer() -> None:
    """
    Keep the market overview built.

    Seventy provider round trips is not something to do on a request thread
    while someone waits. Built on a timer instead, so opening the page is a
    cache read; a visitor who arrives mid-build gets the last one and the
    page fills in.
    """
    import threading

    def loop() -> None:
        import time
        import boot_guard

        import uw_priority
        uw_priority.set_thread_default(uw_priority.DASHBOARD, "market_pulse")
        boot_guard.wait_until_due("market-pulse", 600)
        while True:
            try:
                import live_market_service as market
                import market_pulse_service as pulse

                pulse.warm()
                boot_guard.mark("market-pulse")
                pause = market.session_ttl(
                    pulse.PULSE_TTL_OPEN, pulse.PULSE_TTL_CLOSED)
            except Exception:  # noqa: BLE001 - never take down the server
                pause = 300.0
            time.sleep(max(30.0, pause))

    threading.Timer(10.0, lambda: threading.Thread(
        target=loop, daemon=True, name="market-pulse-warm").start()).start()


# ---------------------------------------------------------
# ROOT
# ---------------------------------------------------------

@app.get("/")
def root():
    """
    The dashboard when the frontend is built, otherwise a liveness payload.

    This route predates static hosting and matched ahead of the SPA catch-all,
    so opening the site returned {"status": "running"} instead of the app. The
    JSON is still available at /api/root for scripts that relied on it.
    """
    index = Path(__file__).parent.parent / "frontend" / "dist" / "index.html"
    if index.is_file():
        from fastapi.responses import FileResponse as _FileResponse

        # Same rule as the SPA catch-all: this document names the hashed
        # bundles, so caching it is what makes a browser keep asking for an
        # old build by name.
        return _FileResponse(index, headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
        })
    return {
        "service": "US-Stock Reader",
        "status": "running"
    }


@app.get("/api/root")
def api_root():
    return {
        "service": "US-Stock Reader",
        "status": "running"
    }


# ---------------------------------------------------------
# HEALTH CHECK
# ---------------------------------------------------------

@app.get("/safety")
def safety_public() -> dict:
    """Public, minimal, read-only: what the release tooling needs to confirm that the RUNNING build keeps the
    mandatory 15-minute confirmation (it has no switch) before entries are unlocked. No credential, no host, no
    data -- flags and a short commit only; the detailed view is /api/safety/status (signed-in users)."""
    import intraday_15m
    import release_check
    st = intraday_15m.status()
    build = st.get("build") or {}
    return {"confirm15_required": st["confirm15_required"], "can_be_disabled": st["can_be_disabled"],
            "static_checks": release_check.check(release_check.read_tree())["ok"],
            "unsafe_build": st.get("unsafe_build"), "entry_locked": (st.get("entry_lock") or {}).get("locked"),
            "commit": (build.get("commit") or "")[:12] or None, "uncommitted_changes": build.get("uncommitted_changes"),
            "running_matches_tree": st.get("running_matches_tree"), "environment": st.get("environment"),
            "database_dialect": (st.get("database") or {}).get("dialect")}


@app.get("/health")
def health_check():
    try:

        with engine.connect() as connection:
            connection.execute(
                text("SELECT 1")
            )

        return {
            "status": "ok",
            "service": "US-Stock Reader",
            "database": "connected"
        }

    except Exception:
        # This endpoint is public (it is in auth_service.PUBLIC_PREFIXES, so a
        # load balancer can poll it without a session). The exception string
        # from a failed DB connect names the host, port, user and database, so
        # it is logged for the operator and never returned to the caller.
        logging.getLogger(__name__).exception("health check: database unreachable")
        return {
            "status": "error",
            "service": "US-Stock Reader",
            "database": "disconnected",
        }


# ---------------------------------------------------------
# COMPANY
# ---------------------------------------------------------

# Every {symbol} route declared on the app from here on validates the ticker first (same guard as the
# /api router): a crafted path segment never reaches a provider URL or a cache key.
from api_routes import _SymbolGuardRoute as _LegacySymbolGuard
app.router.route_class = _LegacySymbolGuard


@app.get("/companies/{symbol}")
def get_company(
    symbol: str,
    db: Session = Depends(get_db)
):
    company = (
        db.query(Company)
        .filter(
            Company.symbol == symbol.upper()
        )
        .first()
    )

    if not company:
        raise HTTPException(
            status_code=404,
            detail="Company not found"
        )

    return {
        "id": company.id,
        "symbol": company.symbol,
        "company_name": company.company_name,
        "exchange": company.exchange,
        "sector": company.sector,
        "industry": company.industry,
        "currency": company.currency
    }


# ---------------------------------------------------------
# ESTIMATES
# ---------------------------------------------------------

@app.get("/companies/{symbol}/estimates")
def get_estimates(
    symbol: str,
    db: Session = Depends(get_db)
):
    company = (
        db.query(Company)
        .filter(
            Company.symbol == symbol.upper()
        )
        .first()
    )

    if not company:
        raise HTTPException(
            status_code=404,
            detail="Company not found"
        )

    estimates = (
        db.query(EstimateSnapshot)
        .filter(
            EstimateSnapshot.company_id == company.id
        )
        .order_by(
            EstimateSnapshot.snapshot_time.desc()
        )
        .all()
    )

    return {
        "symbol": company.symbol,
        "count": len(estimates),
        "estimates": estimates
    }


# ---------------------------------------------------------
# FUNDAMENTALS FROM DATABASE
# ---------------------------------------------------------

@app.get("/companies/{symbol}/fundamentals")
def get_fundamentals(
    symbol: str,
    db: Session = Depends(get_db)
):
    company = (
        db.query(Company)
        .filter(
            Company.symbol == symbol.upper()
        )
        .first()
    )

    if not company:
        raise HTTPException(
            status_code=404,
            detail="Company not found"
        )

    fundamentals = (
        db.query(FundamentalSnapshot)
        .filter(
            FundamentalSnapshot.company_id == company.id
        )
        .order_by(
            FundamentalSnapshot.snapshot_time.desc()
        )
        .all()
    )

    return {
        "symbol": company.symbol,
        "count": len(fundamentals),
        "fundamentals": fundamentals
    }


# ---------------------------------------------------------
# EARNINGS EVENTS
# ---------------------------------------------------------

@app.get("/companies/{symbol}/earnings")
def get_company_earnings(
    symbol: str,
    db: Session = Depends(get_db)
):
    company = (
        db.query(Company)
        .filter(
            Company.symbol == symbol.upper()
        )
        .first()
    )

    if not company:
        raise HTTPException(
            status_code=404,
            detail="Company not found"
        )

    events = (
        db.query(EarningsEvent)
        .filter(
            EarningsEvent.company_id == company.id
        )
        .order_by(
            EarningsEvent.earnings_date.desc()
        )
        .all()
    )

    return {
        "symbol": company.symbol,
        "count": len(events),
        "earnings": events
    }


# ---------------------------------------------------------
# PRICE BARS FROM DATABASE
# ---------------------------------------------------------

@app.get("/companies/{symbol}/prices")
def get_company_prices(
    symbol: str,
    timeframe: str = "1D",
    db: Session = Depends(get_db)
):
    company = (
        db.query(Company)
        .filter(
            Company.symbol == symbol.upper()
        )
        .first()
    )

    if not company:
        raise HTTPException(
            status_code=404,
            detail="Company not found"
        )

    bars = (
        db.query(PriceBar)
        .filter(
            PriceBar.company_id == company.id,
            PriceBar.timeframe == timeframe
        )
        .order_by(
            PriceBar.timestamp.desc()
        )
        .all()
    )

    return {
        "symbol": company.symbol,
        "timeframe": timeframe,
        "count": len(bars),
        "prices": bars
    }


# ---------------------------------------------------------
# IBKR MARKET HISTORY
# ---------------------------------------------------------

@app.get("/market/history/{symbol}")
def market_history(symbol: str):
    try:

        bars = get_historical_bars(
            symbol.upper()
        )

        return {
            "symbol": symbol.upper(),
            "bars": len(bars),
            "data": bars
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Market data error."
        )


# ---------------------------------------------------------
# TECHNICAL ANALYSIS
# ---------------------------------------------------------

@app.get("/market/technicals/{symbol}")
def market_technicals(symbol: str):
    try:

        bars = get_historical_bars(
            symbol.upper()
        )

        technicals = calculate_technicals(
            bars
        )

        return {
            "symbol": symbol.upper(),
            "bars_used": len(bars),
            "technicals": technicals
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Technical analysis error."
        )


# ---------------------------------------------------------
# TECHNICAL SCORE
# ---------------------------------------------------------

@app.get("/market/technical-score/{symbol}")
def market_technical_score(symbol: str):
    try:

        bars = get_historical_bars(
            symbol.upper()
        )

        technicals = calculate_technicals(
            bars
        )

        score = score_technicals(
            technicals
        )

        return {
            "symbol": symbol.upper(),
            **score
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Technical score error."
        )


# ---------------------------------------------------------
# SEC FUNDAMENTALS
# ---------------------------------------------------------

@app.get("/market/fundamentals/{symbol}")
def market_fundamentals(symbol: str):
    try:

        fundamentals = get_clean_fundamentals(
            symbol.upper()
        )

        return fundamentals

    except ValueError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc)
        )

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="SEC fundamental data error."
        )


# ---------------------------------------------------------
# FUNDAMENTAL SCORE
# ---------------------------------------------------------

@app.get("/market/fundamental-score/{symbol}")
def market_fundamental_score(symbol: str):
    try:

        fundamentals = get_clean_fundamentals(
            symbol.upper()
        )

        score = score_fundamentals(
            fundamentals
        )

        return {
            "symbol": symbol.upper(),
            **score
        }

    except ValueError as exc:

        raise HTTPException(
            status_code=404,
            detail=str(exc)
        )

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Fundamental score error."
        )


# ---------------------------------------------------------
# EARNINGS HISTORY
# ---------------------------------------------------------

@app.get("/market/earnings-history/{symbol}")
def market_earnings_history(
    symbol: str,
    db: Session = Depends(get_db)
):
    try:

        history = get_earnings_history(
            db,
            symbol.upper()
        )

        return history

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Earnings history error."
        )


# ---------------------------------------------------------
# EARNINGS HISTORY SCORE
# ---------------------------------------------------------

@app.get("/market/earnings-history-score/{symbol}")
def market_earnings_history_score(
    symbol: str,
    db: Session = Depends(get_db)
):
    try:

        history = get_earnings_history(
            db,
            symbol.upper()
        )

        score = score_earnings_history(
            history
        )

        return {
            "symbol": symbol.upper(),
            **score
        }

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Earnings history score error."
        )


@app.get("/market/score/{symbol}")
def market_final_score(symbol: str):
    """
    Final score for one symbol.

    Delegates to live_score_service.get_trdgo_score, which is the single
    scoring path. This route used to assemble its own components, and the two
    implementations disagreed on the same symbol at the same instant: a
    component with no data (calculate_technicals returns None on empty bars,
    and score_technicals turns that into 0/20 "NO_DATA") was counted here as a
    real zero instead of being excluded, which pushed direction_score down and
    reported a confidence the gated path did not agree with. A closed TWS could
    therefore turn a BUY into a WAIT. One path means one answer.
    """
    try:
        scored = get_trdgo_score(symbol.upper())
        result = dict(scored["final"])
        result["risk"] = scored["risk"]
        result["provider_status"] = scored["providers"]
        return result

    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Score computation error.",
        )


@app.get("/market/analysis/{symbol}")
def market_analysis(symbol: str):
    """
    Full analysis payload, built from the same gated score as /market/score
    and /api/score so all three agree.
    """
    try:
        scored = get_trdgo_score(symbol.upper())
        final = scored["final"]
        components = scored["components"]

        options = components.get("options") or {}
        expected_move = {
            "dollars": options.get("expected_move_dollars"),
            "percent": options.get("expected_move_percent"),
            "range": options.get("expected_range")
                     or {"lower": None, "upper": None},
        }

        return build_analysis({
            "symbol": symbol.upper(),
            "direction_score": final.get("direction_score", 0),
            "decision": final.get("decision", "WAIT"),
            "confidence": final.get("confidence_score", 0),
            "confidence_score": final.get("confidence_score", 0),
            "risk": scored["risk"],
            "expected_move": expected_move,
            "components": components,
            "bullish_reasons": [],
            "bearish_reasons": [],
            "warnings": final.get("warnings", []),
            "data_quality": {
                "status": "PARTIAL" if final.get("missing_components") else "GOOD",
                "confidence": final.get("confidence_score", 0),
            },
            "provider_status": scored["providers"],
        })

    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Analysis error.",
        )


# ---------------------------------------------------------
# MARKET ENVIRONMENT SCORE
# ---------------------------------------------------------

@app.get("/market/environment-score")
def market_environment_score():
    try:

        result = score_market_environment()

        return result

    except Exception as exc:

        raise HTTPException(
            status_code=500,
            detail="Market environment error."
        )

# ---------------------------------------------------------------------------
# access control + single-origin hosting
# ---------------------------------------------------------------------------

import auth_service as auth
from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles


@app.middleware("http")
async def _mark_foreground(request: Request, call_next):
    """
    Record that a person is waiting, for as long as this request runs.

    Background scans stand aside while this is non-zero. Registered as
    middleware for the same reason the gate is: a new endpoint is covered
    without anyone remembering to cover it.
    """
    import foreground

    path = request.url.path
    if (not path.startswith("/api")
            or path.startswith(foreground.IGNORE_PREFIXES)):
        return await call_next(request)

    with foreground.request():
        return await call_next(request)


# Origins the browser is allowed to make state-changing requests from. Kept in
# sync with the CORS allow_origins above (the dev dashboard on :5173/:4173);
# production is same-origin, which the host check below covers.
_WRITE_ORIGINS = frozenset({
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:4173", "http://127.0.0.1:4173",
})


def _csrf_ok(request: Request) -> bool:
    """CSRF defence-in-depth beyond the SameSite=Lax session cookie.

    A browser always attaches an Origin header to a cross-site state-changing
    request, so we allow a write only when its Origin is same-origin or one of
    the known dev origins. A missing Origin (curl, server-to-server, or a
    same-origin GET that the browser chose not to label) is allowed -- a forged
    cross-site request cannot suppress its own Origin.
    """
    origin = request.headers.get("origin")
    if not origin:
        return True
    if origin in _WRITE_ORIGINS:
        return True
    try:
        from urllib.parse import urlparse
        return urlparse(origin).hostname == request.url.hostname
    except Exception:  # noqa: BLE001
        return False


@app.middleware("http")
async def _gate(request: Request, call_next):
    """
    Require a session for everything once ACCESS_PASSWORD is set.

    Applied as middleware rather than per-route so a newly added endpoint is
    protected by default -- forgetting a dependency is exactly how these things
    leak.
    """
    # Block cross-site writes before anything else touches them.
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and (
            request.url.path.startswith("/api")
            or request.url.path.startswith("/market")
            or request.url.path.startswith("/auth")):
        if not _csrf_ok(request):
            return JSONResponse({"detail": "Cross-site request blocked."},
                                status_code=403)

    if auth.enabled() and not auth.is_public_path(request.url.path):
        path = request.url.path
        # Demo mode is a no-account preview built entirely from bundled sample
        # data -- it never calls a data endpoint. So let the app SHELL (any
        # non-API GET) load unauthenticated when ?demo=1 is present, while the
        # real /api and /market data stay behind the login. This is what makes
        # the "Try demo" button on the login page work.
        demo_shell = (request.method == "GET"
                      and request.query_params.get("demo") == "1"
                      and not path.startswith("/api")
                      and not path.startswith("/market"))
        if request.method != "OPTIONS" and not demo_shell:
            try:
                auth.require_session(request)
            except HTTPException:
                if path.startswith("/api") or path.startswith("/market"):
                    return JSONResponse({"detail": "Authentication required"},
                                        status_code=401)
                # Serve the SPA so its own (phone-OTP) login page handles
                # sign-in -- the app routes a signed-out visitor to /login.
                # GET navigations only; fall back to the static login.html if
                # the build is missing or for non-GET verbs.
                if request.method == "GET":
                    spa = (Path(__file__).parent.parent
                           / "frontend" / "dist" / "index.html")
                    if spa.is_file():
                        return FileResponse(spa, headers={
                            "Cache-Control": "no-cache, no-store, must-revalidate",
                        })
                return FileResponse(_LOGIN_PAGE, status_code=401)

            # A non-admin user is view-only until the admin grants full access.
            # Only actions are gated (writes and the AI analysis stream), so
            # ordinary viewing never pays for the access lookup; the lookup runs
            # only on the rare state-changing call.
            writes = request.method in ("POST", "PUT", "PATCH", "DELETE")
            runs_ai = path.startswith("/api/analyze")
            is_data = path.startswith("/api") or path.startswith("/market")
            # The watchlist is personal per-user state, not a shared or
            # API-costly action, so every signed-in user manages their own --
            # even a view-only account. Everything else stays gated.
            personal = path.startswith("/api/watchlist")
            if is_data and (writes or runs_ai) and not personal:
                user = auth.current_user(request)
                if user and not auth.is_staff(user.get("role")):
                    try:
                        import user_service
                        full = user_service.has_full_access(user["username"])
                    except Exception:  # noqa: BLE001
                        full = False
                    if not full:
                        return JSONResponse(
                            {"detail": "This account is view-only. Ask the "
                                       "administrator to grant full access."},
                            status_code=403)
    response = await call_next(request)
    _set_security_headers(request, response)
    return response


def _set_security_headers(request: Request, response) -> None:
    """Browser-side hardening that cannot break the SPA: no MIME sniffing, no framing (clickjacking),
    no plugin objects, no <base> hijack, referrer trimmed, HSTS only once the request already came over
    HTTPS. script-src/style-src are deliberately NOT restricted: index.html carries an inline theme
    bootstrap and the built assets are hashed; a strict CSP is a separate, tested change."""
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("X-Frame-Options", "DENY")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Content-Security-Policy", "frame-ancestors 'none'; object-src 'none'; base-uri 'self'")
    forwarded = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    if forwarded == "https" or request.url.scheme == "https":
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")


@app.get("/auth/status")
def auth_status() -> dict:
    return {"required": auth.enabled()}


@app.get("/auth/me")
def auth_me(request: Request) -> dict:
    """Who is logged in and whether they are the admin. For the frontend nav."""
    user = auth.current_user(request)
    if not user:
        return {"authenticated": False}
    role = user["role"]
    # Any staff tier (admin / super_admin / operations / …) sees an admin
    # console and has full access to the data pages; a plain 'user' does not.
    is_staff = auth.is_staff(role)
    full_access = is_staff
    display_name = None
    if not is_staff:
        try:
            import user_service
            full_access = user_service.has_full_access(user["username"])
            display_name = user_service.display_name_for(user["username"])
        except Exception:  # noqa: BLE001
            full_access = False
    else:
        try:
            import user_service
            display_name = user_service.display_name_for(user["username"])
        except Exception:  # noqa: BLE001
            display_name = None
    return {"authenticated": True, "username": user["username"],
            "display_name": display_name,
            "role": role, "is_admin": is_staff,
            "mt5_operator": __import__("mt5_routes").is_operator(user),
            "permissions": auth.permissions_for(role),
            "full_access": full_access,
            # Stage 1 of the redesign: which shell this account is served. Fails closed to the existing
            # interface - see ui_flags.py. Not a permission: it changes nothing about what the account
            # may see or do, only how it is drawn.
            "new_ui": _new_ui(user["username"])}


def _new_ui(username) -> bool:
    """Whether this account sees the redesigned shell. Any failure means the existing one."""
    try:
        import ui_flags
        return ui_flags.new_ui_for(username)
    except Exception:  # noqa: BLE001 - a flag must never be able to break sign-in
        return False


def _client_key(request: Request) -> str:
    """Client identity for the login throttle.

    X-Forwarded-For is honoured only when the direct peer is a proxy listed in
    TRUSTED_PROXIES (comma-separated addresses). A caller that reaches uvicorn
    directly could otherwise rotate the header and get a fresh throttle bucket
    per guess; with no proxy configured the socket peer is the identity."""
    import os as _os
    peer = request.client.host if request.client else "unknown"
    trusted = {x.strip() for x in (_os.getenv("TRUSTED_PROXIES") or "").split(",") if x.strip()}
    if peer in trusted:
        fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
        if fwd:
            return fwd
    return peer


@app.post("/auth/login")
async def auth_login(request: Request):
    # Rate-limit before doing any work: one shared password is only as safe as
    # the number of guesses an attacker is allowed.
    client = _client_key(request)
    wait = auth.login_blocked(client)
    if wait:
        return JSONResponse(
            {"detail": f"Too many attempts. Try again in {wait}s."},
            status_code=429)

    # The login page posts JSON. A form post is accepted too, but only if
    # the multipart parser is installed -- and when it is not, an unparseable
    # body used to raise inside the fallback and surface as a 500. A wrong or
    # malformed password is a 401 and a 400; neither is a server fault, and a
    # stack trace on the login screen tells nobody which of twelve settings
    # is at fault.
    body = {}
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 - form posts and empty bodies land here
        try:
            body = dict(await request.form())
        except Exception:  # noqa: BLE001
            return JSONResponse(
                {"detail": "Send the password as JSON: {\"password\": \"...\"}"},
                status_code=400)

    username = str(body.get("username") or "").strip().lower()
    password = str(body.get("password") or "")
    account = username or "admin"
    # Per-account lockout on top of the per-client one: a guess spread over many
    # addresses still locks the account it targets (same 8 fails / 5 min rule).
    wait = auth.account_blocked(account)
    if wait:
        return JSONResponse(
            {"detail": f"Too many attempts. Try again in {wait}s."},
            status_code=429)
    user = auth.authenticate(username, password)
    ua = request.headers.get("user-agent", "")[:256]
    if not user:
        auth.note_login_failure(client)
        auth.note_account_failure(account)
        try:
            import user_service
            user_service.record_login(username or "admin", False, client, ua)
        except Exception:  # noqa: BLE001
            pass
        return JSONResponse({"detail": "Incorrect username or password"},
                            status_code=401)

    auth.note_login_success(client)
    if user["role"] != "admin":
        try:
            import user_service
            user_service.record_login(user["username"], True, client, ua)
        except Exception:  # noqa: BLE001
            pass

        # MFA on login is OFF by default: a returning user signs in with phone +
        # password only (OTP is for sign-up). Set LOGIN_MFA=1 in the env to bring
        # back the new-device WhatsApp code (trusted-device cookie skips it 30d).
        import os as _os
        _login_mfa = (_os.getenv("LOGIN_MFA") or "").strip().lower() in (
            "1", "true", "yes", "on")
        # Staff tiers (super_admin/operations/finance/marketing/support) are
        # never exempt: an admin console behind a phone+password only is one
        # phished password away from every user's data.
        if (_login_mfa or auth.is_staff(user["role"])) and not auth.trust_valid(
                request.cookies.get(auth.TRUST_COOKIE), user["username"]):
            import otp_service
            sent = otp_service.request_code(user["username"])  # username == phone
            detail = (sent.get("detail") if sent.get("status") != "SENT"
                      else "Enter the code sent to your WhatsApp.")
            forwarded = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
            over_https = forwarded == "https" or request.url.scheme == "https"
            resp = JSONResponse({"status": "MFA_REQUIRED",
                                 "detail": detail or "Enter the code sent to your WhatsApp."})
            # Short-lived proof the password already passed, so step two cannot
            # be reached with an OTP alone.
            resp.set_cookie(auth.PENDING_COOKIE,
                            auth.issue_pending(user["username"], user["role"]),
                            max_age=auth.PENDING_TTL, httponly=True,
                            samesite="lax", secure=over_https, path="/")
            return resp

    return _login_response(request, user["username"], user["role"])


@app.post("/auth/login/verify")
async def auth_login_verify(request: Request):
    """Step two of a new-device login: verify the WhatsApp OTP, sign in, and
    trust this browser for 30 days so the code is not asked again."""
    client = _client_key(request)
    wait = auth.login_blocked(client)
    if wait:
        return JSONResponse({"detail": f"Too many attempts. Try again in {wait}s."},
                            status_code=429)
    claims = auth.pending_claims(request.cookies.get(auth.PENDING_COOKIE))
    if not claims:
        return JSONResponse({"detail": "Your login timed out. Please start again."},
                            status_code=401)
    body = await _json_body(request)
    code = str(body.get("code") or "")
    import otp_service
    if not otp_service.verify_code(claims["username"], code):
        auth.note_login_failure(client)
        return JSONResponse({"detail": "Incorrect or expired code."}, status_code=401)
    auth.note_login_success(client)
    forwarded = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    over_https = forwarded == "https" or request.url.scheme == "https"
    resp = _login_response(request, claims["username"], claims["role"])
    resp.set_cookie(auth.TRUST_COOKIE, auth.issue_trust(claims["username"]),
                    max_age=auth.TRUST_TTL, httponly=True, samesite="lax",
                    secure=over_https, path="/")
    resp.delete_cookie(auth.PENDING_COOKIE, path="/")
    return resp


async def _json_body(request: Request) -> dict:
    try:
        return await request.json()
    except Exception:  # noqa: BLE001
        try:
            return dict(await request.form())
        except Exception:  # noqa: BLE001
            return {}


def _login_response(request: Request, username: str, role: str,
                    extra: dict | None = None) -> JSONResponse:
    forwarded = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip()
    over_https = forwarded == "https" or request.url.scheme == "https"
    response = JSONResponse({"status": "OK", "role": role, "username": username,
                             **(extra or {})})
    response.set_cookie(
        auth.COOKIE_NAME, auth.issue_token(username, role),
        max_age=auth.SESSION_TTL, httponly=True, samesite="lax",
        secure=over_https, path="/")
    return response


@app.post("/auth/otp/request")
async def auth_otp_request(request: Request):
    """Send a WhatsApp OTP for a NEW phone signup. Existing numbers sign in."""
    import otp_service
    import user_service
    client = _client_key(request)
    wait = auth.login_blocked(client)
    if wait:
        return JSONResponse({"detail": f"Too many attempts. Try again in {wait}s."},
                            status_code=429)
    body = await _json_body(request)
    phone = str(body.get("phone") or "")
    if user_service.phone_exists(phone):
        auth.note_login_failure(client)   # probing which numbers exist costs the same as a wrong password
        return JSONResponse(
            {"detail": "This number already has an account — sign in with your password."},
            status_code=409)
    res = otp_service.request_code(phone)
    if res.get("status") == "SENT":
        return {"status": "SENT"}
    status = 429 if res.get("status") == "RATE_LIMITED" else 400
    return JSONResponse({"detail": res.get("detail") or "Could not send the code."},
                        status_code=status)


@app.post("/auth/register")
async def auth_register(request: Request):
    """Verify the OTP, create the account (full access), and sign them in."""
    import otp_service
    import user_service
    client = _client_key(request)
    wait = auth.login_blocked(client)
    if wait:
        return JSONResponse({"detail": f"Too many attempts. Try again in {wait}s."},
                            status_code=429)
    body = await _json_body(request)
    phone = str(body.get("phone") or "")
    code = str(body.get("code") or "")
    name = str(body.get("name") or "")
    password = str(body.get("password") or "")
    age = body.get("age")
    if not otp_service.verify_code(phone, code):
        auth.note_login_failure(client)
        return JSONResponse({"detail": "Invalid or expired code. Request a new one."},
                            status_code=400)
    res = user_service.create_phone_user(phone, name, password, age)
    if res.get("status") != "OK":
        status = 409 if res.get("status") == "EXISTS" else 400
        return JSONResponse({"detail": res.get("detail") or "Could not create the account."},
                            status_code=status)
    try:
        user_service.record_login(res["username"], True, _client_key(request),
                                  request.headers.get("user-agent", "")[:256])
    except Exception:  # noqa: BLE001
        pass
    return _login_response(request, res["username"], "user",
                           {"display_name": res.get("display_name")})


@app.post("/auth/reset/request")
async def auth_reset_request(request: Request):
    """Send a WhatsApp OTP to reset the password of an EXISTING phone account."""
    import otp_service
    import user_service
    client = _client_key(request)
    wait = auth.login_blocked(client)
    if wait:
        return JSONResponse({"detail": f"Too many attempts. Try again in {wait}s."},
                            status_code=429)
    body = await _json_body(request)
    phone = str(body.get("phone") or "")
    if not user_service.phone_exists(phone):
        auth.note_login_failure(client)   # enumeration attempts count as failures
        return JSONResponse(
            {"detail": "No account found for this number. Create one instead."},
            status_code=404)
    res = otp_service.request_code(phone)
    if res.get("status") == "SENT":
        return {"status": "SENT"}
    status = 429 if res.get("status") == "RATE_LIMITED" else 400
    return JSONResponse({"detail": res.get("detail") or "Could not send the code."},
                        status_code=status)


@app.post("/auth/reset")
async def auth_reset(request: Request):
    """Verify the OTP and set a new password, then sign the user in."""
    import otp_service
    import user_service
    client = _client_key(request)
    wait = auth.login_blocked(client)
    if wait:
        return JSONResponse({"detail": f"Too many attempts. Try again in {wait}s."},
                            status_code=429)
    body = await _json_body(request)
    phone = str(body.get("phone") or "")
    code = str(body.get("code") or "")
    password = str(body.get("password") or "")
    import whatsapp_service as wa
    username = wa.normalize_phone(phone)
    if not otp_service.verify_code(phone, code):
        auth.note_login_failure(client)
        return JSONResponse({"detail": "Invalid or expired code. Request a new one."},
                            status_code=400)
    res = user_service.reset_password(username, password)
    if res.get("status") != "OK":
        return JSONResponse({"detail": res.get("detail") or "Could not reset the password."},
                            status_code=400)
    return _login_response(request, username, "user")


@app.post("/auth/logout")
def auth_logout():
    response = JSONResponse({"status": "OK"})
    response.delete_cookie(auth.COOKIE_NAME, path="/")
    return response


# Serve the built frontend from the same origin, so one shared URL is enough
# and the browser's /api calls come straight back here.
_DIST = Path(__file__).parent.parent / "frontend" / "dist"
_LOGIN_PAGE = Path(__file__).parent / "login.html"

class _HashedAssets(StaticFiles):
    """
    Static files with the caching a hashed build actually wants.

    Vite stamps a content hash into every asset filename, so a given URL can
    never change contents -- it is safe to cache for a year. Serving them with
    no Cache-Control at all was the cause of a recurring and genuinely
    confusing failure: a rebuilt frontend would be on the server while the
    browser kept replaying an older bundle, so fixes looked like they had not
    been applied.
    """

    async def get_response(self, path: str, scope):  # type: ignore[override]
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


if _DIST.is_dir():
    app.mount("/assets", _HashedAssets(directory=_DIST / "assets"),
              name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        """Hand every unmatched path to the SPA, which owns its own routing."""
        index = _DIST / "index.html"
        if not index.is_file():
            raise HTTPException(status_code=404, detail="Frontend not built")
        # The entry document names the hashed bundles, so it is the one file
        # that must never be cached -- cache it and the browser keeps asking
        # for last week's assets by name.
        return FileResponse(index, headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
        })

