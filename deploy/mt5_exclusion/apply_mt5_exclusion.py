"""PREPARED, NOT APPLIED. Add paper-only symbols to the MT5 exclusion list (the operator's "excluded" switch).

Run on the VPS from C:\\apps\\us-stock-reader\\backend, only after the owner's written approval:

    python ..\\deploy\\mt5_exclusion\\apply_mt5_exclusion.py --symbols HPE              (dry run: changes nothing)
    python ..\\deploy\\mt5_exclusion\\apply_mt5_exclusion.py --symbols HPE --apply      (applies)

What it does, in this order: refuses if the install rules are not met; reads the exclusion list; copies the map file
to a backup folder and records its SHA-256; calls mt5_autotrade.set_excluded(symbol, True) for each symbol (the
operator's own switch: it also drops any mapping and writes an audit line); reads the list back; prints the SHA-256
after. It never deletes a lock file, never restarts a service, never calls MT5, Takion or any provider.

This only protects the OPERATOR's own MT5 account. A copy-trading user's account is protected only by that user's
own symbol mapping (see docs/MT5_EXCLUSION_PREP_2026-12-05.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import shutil
import sys
from pathlib import Path

# VPS clock = Dubai - 3 h = New York + 6 h (the rule given by the owner). Times below are VPS clock.
COLLECTOR_MINUTES = (5, 35)                                   # the collector runs :05 to :35 of every hour: do not install then
LIVE_TRIGGERS = ((5, 45), (11, 45), (14, 35), (23, 45))        # Smart Move LIVE trigger times
TRIGGER_MARGIN_MIN = 10                                        # stay clear of a trigger by this many minutes either side


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "MISSING"


def refusal(now_vps: dt.datetime, now_et: dt.datetime | None, lock_paths: list) -> list:
    """Every reason the install rules forbid applying now. Pure: the clocks and the lock list are passed in."""
    why = []
    if COLLECTOR_MINUTES[0] <= now_vps.minute <= COLLECTOR_MINUTES[1]:
        why.append("collector window :%02d to :%02d (VPS minute %d)" % (COLLECTOR_MINUTES[0], COLLECTOR_MINUTES[1], now_vps.minute))
    mins = now_vps.hour * 60 + now_vps.minute
    for h, m in LIVE_TRIGGERS:
        if abs(mins - (h * 60 + m)) <= TRIGGER_MARGIN_MIN:
            why.append("within %d minutes of the LIVE trigger %02d:%02d VPS" % (TRIGGER_MARGIN_MIN, h, m))
    if now_et is None:
        why.append("New York time unavailable: cannot prove the market is closed")
    else:
        open_ = now_et.weekday() < 5 and (9 * 60 + 25) <= (now_et.hour * 60 + now_et.minute) < (16 * 60 + 5)
        if open_:
            why.append("market hours (New York %s)" % now_et.strftime("%a %H:%M"))
    for p in lock_paths:
        why.append("lock file present (never deleted by this script): %s" % p)
    return why


def find_locks(root: Path) -> list:
    out = []
    for pat in ("collection.lock", "*/collection.lock", "*/*/collection.lock"):
        out += [p for p in root.glob(pat) if p.is_file()]
    return sorted(set(out))


def main(argv=None, now_vps=None, now_et="auto", backend_dir=None, load_env=True) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", required=True, help="comma-separated, VERIFIED paper-only symbols")
    ap.add_argument("--apply", action="store_true", help="apply (default is a dry run that changes nothing)")
    a = ap.parse_args(argv)
    syms = sorted({s.strip().upper() for s in a.symbols.replace(";", ",").split(",") if s.strip()})
    if not syms:
        print("no symbols given"); return 2
    backend = Path(backend_dir or os.getcwd())
    sys.path.insert(0, str(backend))
    if load_env:
        try:
            from dotenv import load_dotenv
            load_dotenv(backend / ".env")
        except Exception:
            pass
    import mt5_autotrade as AT

    state = Path(AT.STATE_DIR)
    mapfile = state / AT.MAP_FILE
    now_vps = now_vps or dt.datetime.now()
    if now_et == "auto":                                       # None means: New York time unavailable -> refuse
        try:
            from zoneinfo import ZoneInfo
            now_et = dt.datetime.now(ZoneInfo("America/New_York"))
        except Exception:
            now_et = None
    locks = find_locks(backend.parent)
    why = refusal(now_vps, now_et, locks)
    before = AT.excluded_symbols()
    new = sorted(set(before) | set(syms))
    print("map file       :", mapfile)
    print("SHA-256 before :", sha256(mapfile))
    print("excluded before:", len(before), before)
    print("excluded after :", len(new), new, "(added: %s)" % [s for s in syms if s not in before])
    print("install rules  :", "OK" if not why else "REFUSED")
    for w in why:
        print("   -", w)
    if not a.apply:
        print("DRY RUN: nothing changed."); return 0
    if why:
        print("NOT APPLIED."); return 3
    stamp = now_vps.strftime("%Y%m%d_%H%M%S")
    bdir = state / ("_backup_excl_" + stamp)
    bdir.mkdir(parents=True, exist_ok=False)
    if mapfile.exists():
        shutil.copy2(mapfile, bdir / mapfile.name)
    print("backup         :", bdir / mapfile.name, "SHA-256", sha256(bdir / mapfile.name))
    for s in syms:
        r = AT.set_excluded(s, True, who="owner-approved exclusion kit")
        print("set_excluded   :", s, r)
    after = AT.excluded_symbols()
    ok = all(s in after for s in syms) and set(before) <= set(after)
    print("excluded read back:", len(after), after)
    print("SHA-256 after  :", sha256(mapfile))
    print("RESULT         :", "OK" if ok else "MISMATCH - restore the backup")
    return 0 if ok else 4


if __name__ == "__main__":
    raise SystemExit(main())
