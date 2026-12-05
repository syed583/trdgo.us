"""The prepared MT5 exclusion kit (deploy/mt5_exclusion/apply_mt5_exclusion.py), against a temporary state folder.
No MT5 call, no network, no VPS. Pins: a dry run changes nothing; an apply adds only the named symbols, keeps every
existing one, writes a backup whose hash equals the original, refuses inside the install windows and when a lock
exists (and never deletes it), and an excluded symbol is refused by the operator's engine with EXCLUDED."""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

import mt5_autotrade as AT

KIT = Path(__file__).resolve().parents[2] / "deploy" / "mt5_exclusion" / "apply_mt5_exclusion.py"


def _kit():
    spec = importlib.util.spec_from_file_location("apply_mt5_exclusion", KIT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def state(tmp_path, monkeypatch):
    monkeypatch.setattr(AT, "STATE_DIR", tmp_path / "mt5_state")
    monkeypatch.delenv("MT5_EXCLUDED_SYMBOLS", raising=False)
    AT.save_map({"version": 1, "map": {"HPE": {"broker_symbol": "HPE", "verified": True}, "AAPL": {"broker_symbol": "AAPL", "verified": True}},
                 "excluded": sorted(AT.DEFAULT_EXCLUDED)})
    return tmp_path


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# a Saturday (market closed): VPS 20:50 = New York 14:50; minute 50 is outside :05-:35 and 20:50 is far from every trigger
OK_VPS = dt.datetime(2026, 12, 5, 20, 50)
OK_ET = dt.datetime(2026, 12, 5, 14, 50)


def test_dry_run_changes_nothing(state):
    kit = _kit()
    before = _sha(AT.STATE_DIR / AT.MAP_FILE)
    assert kit.main(["--symbols", "HPE"], now_vps=OK_VPS, now_et=OK_ET, backend_dir=Path(__file__).resolve().parents[1], load_env=False) == 0
    assert _sha(AT.STATE_DIR / AT.MAP_FILE) == before
    assert not list(AT.STATE_DIR.glob("_backup_excl_*"))


def test_apply_adds_only_the_named_symbols_and_backs_up(state):
    kit = _kit()
    mp = AT.STATE_DIR / AT.MAP_FILE
    before_hash, before_list = _sha(mp), AT.excluded_symbols()
    assert kit.main(["--symbols", "HPE", "--apply"], now_vps=OK_VPS, now_et=OK_ET, backend_dir=Path(__file__).resolve().parents[1], load_env=False) == 0
    after = AT.excluded_symbols()
    assert after == sorted(set(before_list) | {"HPE"}), "existing symbols kept, only HPE added, sorted"
    assert set(AT.DEFAULT_EXCLUDED) <= set(after)
    bk = list(AT.STATE_DIR.glob("_backup_excl_*/symbol_map.json"))
    assert len(bk) == 1 and _sha(bk[0]) == before_hash, "the backup is the file as it was"
    assert "HPE" not in json.loads(mp.read_text(encoding="utf-8"))["map"], "excluding drops the mapping (the operator's own switch)"
    assert "AAPL" in json.loads(mp.read_text(encoding="utf-8"))["map"], "other mappings untouched"


@pytest.mark.parametrize("vps,why", [
    (dt.datetime(2026, 12, 5, 23, 20), "collector"),          # minute 20: inside :05-:35
    (dt.datetime(2026, 12, 5, 23, 40), "LIVE trigger"),       # 5 minutes from 23:45
    (dt.datetime(2026, 12, 5, 11, 40), "LIVE trigger"),
])
def test_refuses_inside_the_install_windows(state, vps, why):
    kit = _kit()
    before = _sha(AT.STATE_DIR / AT.MAP_FILE)
    assert kit.main(["--symbols", "HPE", "--apply"], now_vps=vps, now_et=OK_ET, backend_dir=Path(__file__).resolve().parents[1], load_env=False) == 3
    assert _sha(AT.STATE_DIR / AT.MAP_FILE) == before


def test_refuses_while_the_market_is_open_or_the_clock_is_unknown(state):
    kit = _kit()
    bd = Path(__file__).resolve().parents[1]
    assert kit.main(["--symbols", "HPE", "--apply"], now_vps=OK_VPS, now_et=dt.datetime(2026, 12, 4, 11, 0), backend_dir=bd, load_env=False) == 3   # Friday 11:00 ET
    assert kit.main(["--symbols", "HPE", "--apply"], now_vps=OK_VPS, now_et=None, backend_dir=bd, load_env=False) == 3                              # unknown: fail closed


def test_refuses_while_a_lock_exists_and_never_deletes_it(state, tmp_path):
    kit = _kit()
    app = tmp_path / "app"
    (app / "backend").mkdir(parents=True)
    lock = app / "collection.lock"
    lock.write_text("held", encoding="utf-8")
    assert kit.main(["--symbols", "HPE", "--apply"], now_vps=OK_VPS, now_et=OK_ET, backend_dir=app / "backend", load_env=False) == 3
    assert lock.exists() and lock.read_text(encoding="utf-8") == "held"
    assert "HPE" not in AT.excluded_symbols()


def test_an_excluded_new_symbol_is_refused_by_the_engine(state, monkeypatch):
    kit = _kit()
    kit.main(["--symbols", "HPE", "--apply"], now_vps=OK_VPS, now_et=OK_ET, backend_dir=Path(__file__).resolve().parents[1], load_env=False)
    monkeypatch.setattr(AT, "auto_trade_enabled", lambda: True)
    monkeypatch.setattr(AT, "paused", lambda: False)
    monkeypatch.setattr(AT, "halted", lambda: False)
    monkeypatch.setattr(AT.B, "available", lambda: True)
    monkeypatch.setitem(AT._conn, "connected", True)
    monkeypatch.setitem(AT._conn, "account", {"margin_mode": "HEDGING"})
    assert AT._entry_allowed({"symbol": "HPE"}) == "EXCLUDED"
    assert AT._entry_allowed({"symbol": "AAPL"}) != "EXCLUDED", "an ordinary symbol is not affected"
