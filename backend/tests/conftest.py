"""
Shared test setup.

The access gate reads ACCESS_PASSWORD from the environment at request time, so
a developer's real .env would otherwise make every API test fail with 401 -
a deployment setting silently breaking the suite. Tests run unauthenticated by
default; test_auth.py sets the password explicitly to exercise the gate.

PRODUCTION ISOLATION (fail-closed): some tests build ``TestClient(main.app)``,
whose startup runs ``_create_schema`` -> ``create_all(engine)``. ``database.py``
builds that engine at import from ``DATABASE_URL`` (defaulting to the developer's
production ``.env``), so without this guard the suite would connect to
production. The block below runs at conftest import -- BEFORE any test module
imports ``database``/``main`` -- and forces a NON-production ``DATABASE_URL``.
``database.py``/``unusualwhales_service.py`` call ``load_dotenv()`` with the
default ``override=False``, so a value set here is never overwritten by the real
``.env``. The guard refuses to run if a production project ref is already in the
environment, and never loads production credentials.
"""

from __future__ import annotations

import os

# --- fail-closed production isolation (must run before app imports) --------- #
_PROD_REF = "ddetojbocaxhcfxtcopc"
_preexisting = os.environ.get("DATABASE_URL", "")
if _PROD_REF in _preexisting:
    raise RuntimeError(
        "TEST GUARD: DATABASE_URL points at the production project "
        f"({_PROD_REF}). Refusing to run the test suite against production.")
# A dedicated, non-production test URL. Override with TEST_DATABASE_URL to point
# at a real local/test Postgres; the default is an unreachable sentinel so that
# startup schema creation fails closed (logged, never connecting to production)
# and DB-independent tests (which mock their services) run normally.
# Default test DB: a local SQLite file. It is a dedicated, isolated database
# that needs no server, no credentials and -- crucially -- no network, so it can
# never reach production, while still giving DB-backed tests real tables to read
# and write (created by the _ensure_test_schema fixture below). Point
# TEST_DATABASE_URL at a local Postgres instead to exercise the production
# dialect; set it to the unreachable sentinel to test fail-closed behavior.
import tempfile as _tempfile  # noqa: E402
import pathlib as _pathlib  # noqa: E402
_DEFAULT_TEST_DB = "sqlite+pysqlite:///" + (
    _pathlib.Path(_tempfile.gettempdir()) / "trdgo_test.db").as_posix()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or _DEFAULT_TEST_DB
os.environ.setdefault("TRDGO_ENV", "test")
# Module-scoped fixtures run before any per-test fixture, so the tick log needs a temporary home from the start too.
import tempfile as _tf  # noqa: E402
os.environ["SCORE_TICK_DIR"] = _tf.mkdtemp(prefix="trdgo_score_ticks_")
# The shared broker rate gate (broker_rate.py) sleeps between orders to stay under the broker's
# 3-per-second limit. There is no broker here, and those sleeps sit inside the order path that the
# MT5 tests exercise - enough to upset the wall-clock concurrency tests. Effectively unlimited in tests.
os.environ.setdefault("MT5_MAX_ORDERS_PER_SECOND", "100000")
# The institutional dev engine must never be the production project either; if a
# dev URL is present it is validated by institutional_dashboard_service's own
# guard. Leave it unset here so institutional tests skip unless a dev DB is
# explicitly configured.

import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _ensure_test_schema():
    """Create the full schema once in the configured test database.

    When TEST_DATABASE_URL points at a real (local) test DB, DB-backed tests
    need their tables to exist -- normally ``main.py``'s startup creates them,
    but service-level tests never boot the app. This mirrors that startup for
    the test DB. Tables are created per-module so a dialect-specific type in one
    model never blocks the rest, and with the default unreachable sentinel the
    connection simply fails fast (connect_timeout) and this is a no-op.
    """
    try:
        from database import Base, engine
        for name in ("models", "models_calls", "models_earnings", "models_etf",
                     "models_institutional", "models_nport", "models_profiles",
                     "models_snapshots", "models_user"):
            try:
                __import__(name)
            except Exception:  # noqa: BLE001
                pass
        for table in list(Base.metadata.tables.values()):
            try:
                table.create(bind=engine, checkfirst=True)
            except Exception:  # noqa: BLE001 - skip tables a test dialect can't build
                pass
    except Exception:  # noqa: BLE001 - unreachable sentinel DB: no-op
        pass
    yield


@pytest.fixture(autouse=True)
def _no_access_gate(monkeypatch):
    """Run the suite with the access gate off unless a test opts in."""
    monkeypatch.delenv("ACCESS_PASSWORD", raising=False)
    # Clear the serve-stale and provider caches between tests. Routes now hold
    # their answers across calls (e.g. the ticker strip), so without this a
    # value cached by one test would be served to the next -- and a test that
    # asserts its mock was called would see it skipped.
    try:
        import swr
        swr._values.clear()
        swr._fns.clear()
        swr._asked.clear()
        swr._refreshing.clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        import live_market_service as _m
        _m.cache.clear()
    except Exception:  # noqa: BLE001
        pass
    yield


@pytest.fixture(autouse=True)
def _isolate_uw_client_state():
    """Each test starts with an empty request memo, no in-flight requests and a fresh, unpersisted
    budget controller -- the client reuses identical requests across modules (by design), and that
    must never leak from one test into the next."""
    try:
        import unusualwhales_service as uw
        import uw_budget
        uw._memo.clear()
        uw._memo_wide.clear()
        uw._req_flights.clear()
        uw_budget.reset_for_tests()
    except Exception:  # noqa: BLE001
        pass
    yield


_REAL_ENTRY_GATE_MODULES = ("intraday_15m", "release_check", "release_workflow", "entry_guard", "entry_lock")


@pytest.fixture(autouse=True)
def _entry_gate_is_real_only_in_its_own_tests(request, monkeypatch):
    """The 15-minute entry gate has NO switch in the product, so tests about something else (freshness, budgets,
    wiring) stand in for it with a permissive stub; only the modules whose subject IS the gate run the real one."""
    if any(k in request.module.__name__ for k in _REAL_ENTRY_GATE_MODULES):
        return
    import intraday_15m

    def allowed(symbol, side, phase=None, *, execution=False, now=None):
        c = {"applies": True, "status": "CONFIRMED", "confirmed": True, "side": side, "timeframe": "15m",
             "detail": "test stub"}
        return {"allowed": side in ("BUY", "SELL"), "status": "CONFIRMED", "reason": "", "confirm15": c}

    monkeypatch.setattr(intraday_15m, "entry_check", allowed)


@pytest.fixture(autouse=True, scope="session")
def _isolated_provider_ledger(tmp_path_factory):
    """The provider ledger (production A.x component) writes a small file; keep every test run's file out of the source tree."""
    os.environ.setdefault("PROVIDER_LEDGER_DIR", str(tmp_path_factory.mktemp("provider_ledger")))
    yield


_EMBEDDED = ("market_calendar", "earnings_outcomes", "earnings_scoreboard")


@pytest.fixture(autouse=True)
def _restore_embedded_modules():
    """The production diagnostic tools (backend/tools/outcome_*.py, phase2a_preview.py) load EMBEDDED copies of
    market_calendar / earnings_outcomes / earnings_scoreboard into sys.modules while they run. Their tests must not
    leave those copies behind for every later test (the intraday calendar has functions the embedded one lacks)."""
    import sys
    before = {k: sys.modules.get(k) for k in _EMBEDDED}
    yield
    for k, mod in before.items():
        if mod is None:
            sys.modules.pop(k, None) if sys.modules.get(k) is not None and getattr(sys.modules.get(k), "__file__", None) is None else None
        elif sys.modules.get(k) is not mod:
            sys.modules[k] = mod


@pytest.fixture(autouse=True)
def _short_market_filter_off_by_default():
    """A.27 added a live market gate on SHORT entries: a short opens only when SPY or QQQ is below its own day open, and
    an unreadable market refuses the short. A test harness has no SPY/QQQ quote, so with the gate on, every short in
    every unrelated test would be refused. Default it OFF here; the tests that are ABOUT the gate turn it on themselves.
    Production keeps it on (tab_settings.PAPER_EXECUTION)."""
    import tab_settings
    saved = tab_settings.PAPER_EXECUTION.get("short_market_filter")
    tab_settings.PAPER_EXECUTION["short_market_filter"] = False
    yield
    tab_settings.PAPER_EXECUTION["short_market_filter"] = saved


# --- no background work from a test that boots the app ------------------------------------------ #
# ``with TestClient(main.app)`` runs the app's startup tasks. Most of them start daemon threads (the paper-trade
# tracker, warmers, copy trading, session watch) that nothing can stop, so they kept running through every LATER test:
# the tracker held the tick lock (later exit tests saw their trade still OPEN) and the warmers called the stubbed
# provider (later request-count tests saw extra calls). Under test only the tasks that start no thread run.
_THREADLESS_STARTUP = ("_enforce_fifteen_minute_confirmation", "_create_schema")


@pytest.fixture(autouse=True, scope="session")
def _app_boot_starts_no_background_threads():
    import sys
    from fastapi.testclient import TestClient

    real_enter = TestClient.__enter__

    def enter(self):
        main = sys.modules.get("main")
        if main is None or self.app is not main.app:
            return real_enter(self)
        saved = list(main._startup_handlers)
        main._startup_handlers[:] = [f for f in saved if f.__name__ in _THREADLESS_STARTUP]
        try:
            return real_enter(self)              # the startup tasks have run when this returns
        finally:
            main._startup_handlers[:] = saved    # tests that inspect the registration see it unchanged

    TestClient.__enter__ = enter
    yield
    TestClient.__enter__ = real_enter


@pytest.fixture(autouse=True)
def _score_ticks_stay_out_of_the_source_tree(monkeypatch, tmp_path_factory):
    """The tracker appends every tick to <repo>/score_ticks (tracked files). A test run must not write there."""
    monkeypatch.setenv("SCORE_TICK_DIR", str(tmp_path_factory.getbasetemp() / "score_ticks"))
