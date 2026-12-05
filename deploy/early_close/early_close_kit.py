"""PREPARED, NOT INSTALLED. Install kit for commit c8e52ea (the end-of-day MT5 sweep follows early-close days: 12:45-12:58 New
York on a 13:00 close, for the owner's engine and for every copy-trading user). It installs AFTER the paper-only kit
(commit 5278ef0) and refuses to run before it. Run on the VPS from C:\\apps\\us-stock-reader with the backend venv python:

    python deploy\\early_close\\early_close_kit.py precheck          read-only
    python deploy\\early_close\\early_close_kit.py postcheck         read-only (after an install AND a restart)
    python deploy\\early_close\\early_close_kit.py template          prints the approval sentence to fill in
    python deploy\\early_close\\early_close_kit.py install --approval "<filled sentence>"
    python deploy\\early_close\\early_close_kit.py rollback --backup <_backup_y1_... folder>

It never restarts a service, never deletes a lock file, never calls MT5, Takion, a provider or the database. Exit codes:
0 OK, 3 refused / check failed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

COMMIT = "c8e52ea"
PAPER_ONLY_COMMIT = "5278ef0"
KIT_DIR = Path(__file__).resolve().parent
PAYLOAD = KIT_DIR / "payload"

# name -> (sha256 AFTER install = payload at c8e52ea, sha256 BEFORE = the file as the paper-only kit (5278ef0) leaves it)
FILES = {
    "mt5_autotrade.py":     ("9e3de33d10ff387aaadd71152616797635ff4474bb9e532f4c8e90e7f5ffafd6", "4b09d028f461c910ab66050081691f89d1acdaedb6d461b110ce9d951059c375"),
    "user_copy_service.py": ("0349e8a2c633bba6bef102706b4a1775c403d6b34b06895452e9d3bd94babbbe", "9a776a5a81d344c37e0c3784fed1007aaa4bc5ba6f7402c0c7bab61a79af08d6"),
    "user_mt5_routes.py":   ("e3347b6dcc21bd871bce4358102b5922fba45bf258ba72fd89386512984dc076", "50d64ca13645a80f4d6bced6ced7c6987afa32244a2d2469d6cc62f35caa244d"),
}
# The other three files of the paper-only kit: this kit does not touch them but needs them installed.
PREREQ = {
    "paper_only.py": "444489808b3a4fb57258df592fc62bdc06f41899c2f480a0c40e9c9876bc58a7",
    "takion_trading.py": "25e2cd3879c82ce2bb31108a2a53cf2cd2eec4adbc3db61d5a66ae74dd485aec",
    "user_symbol_map.py": "a31321293456ca97a5c825ff97c31b173dc3bf4161566e2856f0eca9e3d1ad32",
}
# What the VPS files were before the paper-only kit (docs/EARLY_CLOSE_INSTALL_ORDER_2026-12-05.md): seeing one of these means
# "install the paper-only kit first".
PRE_PAPER_ONLY = {
    "mt5_autotrade.py": "f4b45345567bdf77fe9c7acf33b43f36a751e8b03e5dcc1a84da0e463dab2878",
    "user_copy_service.py": "168f20763bde632495571347972a1a2b35def68d617a2e238529c7b38af2321b",
    "user_mt5_routes.py": "3b8882997e6f57fe1782219bdee811f1861ed509f14a7915a7a554824241c47a",
}
# docs/LIVE_BASELINE_2026-12-05.md: the four paper-book files. This install must not change them.
BASELINE = {
    "demo_trade_service.py": "b58cee7f648571d7f57d4324b8a804836b7ec02f6254fc140fc797a446761c6d",
    "tab_settings.py": "82beb391ab12a1f5b575262efd2d4840701c45fc0d47a19c65c2d2e8cbf87ea6",
    "paper_fills.py": "efd292010b3e0696957209b2a19cae36ca05ae5de22c16788da6a71f80c9c180",
    "models_demo_trades.py": "a4f60f2da9d98f56cf4a4b74545e9bc67a1ff8c04285c8c2732effd1faad6c5d",
}
# VPS clock = Dubai - 3 h = New York + 6 h
COLLECTOR_MINUTES = (5, 35)
LIVE_TRIGGERS = ((5, 45), (11, 45), (14, 35), (23, 45))
TRIGGER_MARGIN_MIN = 10
SERVICE = "USStockReader"
SCORE_LOG_MAX_AGE_MIN = 15      # a WARN only: the log may be quiet when no trade is open
# NYSE calendar, 2026 to 2029 only (same dates as backend/market_calendar.py, pinned by a test). A weekday holiday is a
# closed market; an early-close day closes at 13:00. A date outside these years is refused (fail closed).
CALENDAR_YEARS = (2026, 2027, 2028, 2029)
NYSE_HOLIDAYS = {"2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
                 "2026-09-07", "2026-11-26", "2026-12-25",
                 "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05",
                 "2027-09-06", "2027-11-25", "2027-12-24",
                 "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19", "2028-07-04", "2028-09-04",
                 "2028-11-23", "2028-12-25",
                 "2029-01-01", "2029-01-15", "2029-02-19", "2029-03-30", "2029-05-28", "2029-06-19", "2029-07-04",
                 "2029-09-03", "2029-11-22", "2029-12-25"}
NYSE_EARLY_CLOSES = {"2026-11-27", "2026-12-24", "2027-11-26", "2028-07-03", "2028-11-24", "2029-07-03", "2029-11-23",
                     "2029-12-24"}


APPROVAL_TEMPLATE = ("I approve installing commit c8e52ea on the VPS on <YYYY-MM-DD>, after the paper-only kit (commit 5278ef0) "
                     "is installed, with exactly these files: " + ", ".join("backend/" + n for n in FILES) + ". Signed: <name>.")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "MISSING"


def find_locks(root: Path) -> list:
    out = []
    for pat in ("collection.lock", "*/collection.lock", "*/*/collection.lock"):
        out += [p for p in root.glob(pat) if p.is_file()]
    return sorted(set(out))


def market_open(now_et) -> bool:
    """True from 09:25 to 5 minutes after the close of a NYSE trading day inside the calendar table; holidays are closed."""
    d = now_et.date().isoformat()
    if now_et.year not in CALENDAR_YEARS or now_et.weekday() >= 5 or d in NYSE_HOLIDAYS:
        return False
    close = (13 if d in NYSE_EARLY_CLOSES else 16) * 60 + 5
    return 9 * 60 + 25 <= now_et.hour * 60 + now_et.minute < close


def window_problems(now_vps: dt.datetime, now_et) -> list:
    why = []
    if COLLECTOR_MINUTES[0] <= now_vps.minute <= COLLECTOR_MINUTES[1]:
        why.append("collector window :%02d to :%02d (VPS minute %d)" % (*COLLECTOR_MINUTES, now_vps.minute))
    mins = now_vps.hour * 60 + now_vps.minute
    for h, m in LIVE_TRIGGERS:
        if abs(mins - (h * 60 + m)) <= TRIGGER_MARGIN_MIN:
            why.append("within %d minutes of the LIVE trigger %02d:%02d VPS" % (TRIGGER_MARGIN_MIN, h, m))
    if now_et is None:
        why.append("New York time unavailable: cannot prove the market is closed")
    elif now_et.year not in CALENDAR_YEARS:
        why.append("market calendar covers %s only; New York date %s is outside it, cannot prove the market is closed"
                   % (" and ".join(map(str, CALENDAR_YEARS)), now_et.date()))
    elif market_open(now_et):
        why.append("market hours (New York %s%s)" % (now_et.strftime("%a %H:%M"),
                   ", early close 13:00" if now_et.date().isoformat() in NYSE_EARLY_CLOSES else ""))
    return why


def _clocks(a):
    now_vps = dt.datetime.fromisoformat(a.now_vps) if a.now_vps else dt.datetime.now()
    if a.now_et:
        return now_vps, dt.datetime.fromisoformat(a.now_et)
    try:
        from zoneinfo import ZoneInfo
        return now_vps, dt.datetime.now(ZoneInfo("America/New_York")).replace(tzinfo=None)
    except Exception:
        return now_vps, None


def _line(ok: bool, name: str, detail: str = "") -> bool:
    print("%-5s %-34s %s" % ("PASS" if ok else "FAIL", name, detail))
    return ok


def precheck(a) -> bool:
    root = Path(a.app_root)
    be = root / "backend"
    now_vps, now_et = _clocks(a)
    res = [_line(be.is_dir(), "backend folder", str(be))]
    payload_ok = all(sha(PAYLOAD / n) == FILES[n][0] for n in FILES)
    res.append(_line(payload_ok, "kit payload hashes", "3 of 3 match the manifest" if payload_ok else "PAYLOAD CORRUPT"))
    for n, (post, pre) in FILES.items():
        cur = sha(be / n)
        if cur == pre:
            state, ok = "paper-only version (ready)", True
        elif cur == post:
            state, ok = "ALREADY INSTALLED", True
        elif cur == PRE_PAPER_ONLY[n]:
            state, ok = "BASELINE: install the paper-only kit first", False
        else:
            state, ok = "UNKNOWN VERSION", False
        res.append(_line(ok, "VPS " + n, "%s %s" % (state, cur[:12])))
    for n, h in PREREQ.items():
        res.append(_line(sha(be / n) == h, "paper-only file " + n, sha(be / n)[:12]))
    for n, h in BASELINE.items():
        res.append(_line(sha(be / n) == h, "paper book " + n, sha(be / n)[:12]))
    locks = find_locks(root)
    res.append(_line(not locks, "no *.lock file", "none" if not locks else "FOUND (never deleted): %s" % locks))
    why = window_problems(now_vps, now_et)
    res.append(_line(not why, "install window", "VPS %s | NY %s | ok" % (now_vps.strftime("%a %H:%M"), now_et.strftime("%a %H:%M") if now_et else "?") if not why else "; ".join(why)))
    ok = all(res)
    print("PRECHECK:", "ALL PASS" if ok else "STOP - do not install")
    return ok


def _restore(bdir: Path, be: Path) -> list:
    """Put the three paper-only versions back from a backup folder, remove any half-written *.new copy of ours, then return
    the names whose hash is not the paper-only version. Never touches a lock or a service."""
    for n, (post, pre) in FILES.items():
        try:
            (be / (n + ".new")).unlink(missing_ok=True)
        except OSError:
            pass
        if pre and (bdir / "backend" / n).is_file():
            shutil.copy2(bdir / "backend" / n, be / n)
    for n, (post, pre) in FILES.items():
        if pre is None and (be / n).is_file():
            (be / n).unlink()                     # the one file this kit created, removed only after the restores
    return [n for n, (post, pre) in FILES.items()
            if (sha(be / n) if pre else ("MISSING" if not (be / n).exists() else "x")) != (pre or "MISSING")]


def install(a) -> int:
    need = [COMMIT, *("backend/" + n for n in FILES)]
    s = a.approval or ""
    if not all(x in s for x in need) or dt.date.today().isoformat() not in s and not a.now_vps:
        print("REFUSED: the approval sentence must name the commit, today's date and every file. Run `template`."); return 3
    if a.now_vps and a.now_vps[:10] not in s:
        print("REFUSED: the approval sentence must name the date %s." % a.now_vps[:10]); return 3
    if PAPER_ONLY_COMMIT not in s or "paper-only kit" not in s:
        print("REFUSED: the approval sentence must say this goes in after the paper-only kit (%s)." % PAPER_ONLY_COMMIT); return 3
    if not precheck(a):
        return 3
    root = Path(a.app_root); be = root / "backend"
    done = [n for n, (post, pre) in FILES.items() if sha(be / n) == post]
    if done:                                   # PreCheck calls this a pass; installing again would back up NEW code as "before"
        print("REFUSED: already installed (%s). Nothing to install, nothing written. To go back, use rollback with the "
              "backup folder of this kit." % ", ".join(done)); return 3
    now_vps, _ = _clocks(a)
    bdir = root / ("_backup_y1_" + now_vps.strftime("%Y%m%d_%H%M%S"))
    (bdir / "backend").mkdir(parents=True, exist_ok=False)
    lines = []
    for n, (post, pre) in FILES.items():
        if (be / n).is_file():
            shutil.copy2(be / n, bdir / "backend" / n)
        lines.append("%s  %s" % (sha(be / n), n))
    (bdir / "HASHES_BEFORE.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("backup :", bdir)
    problem = None
    try:
        for n in FILES:
            tmp = be / (n + ".new")
            shutil.copy2(PAYLOAD / n, tmp)
            os.replace(tmp, be / n)
        bad = [n for n in FILES if sha(be / n) != FILES[n][0]]
        if bad:
            problem = "hash mismatch after copying: %s" % bad
    except Exception as e:  # noqa: BLE001
        problem = "%s: %s" % (type(e).__name__, e)
    if problem:
        # Automatic restore. It runs even if a lock has appeared since the PreCheck: this run wrote the files, and a
        # mixed set of old and new files is worse than any lock. Nothing else is touched.
        print("INSTALL FAILED (%s). Restoring the backup now." % problem)
        left = _restore(bdir, be)
        print("restore:", "OK, all three files are back at the paper-only version" if not left else
              "INCOMPLETE %s - run rollback --backup %s" % (left, bdir))
        print("NOT RESTARTED. Nothing was loaded.")
        return 3
    print("installed: OK 3 of 3 match")
    print("NOT RESTARTED. The running service still holds the old code until it is restarted by the owner.")
    return 0


def rollback(a) -> int:
    root = Path(a.app_root); be = root / "backend"; bdir = Path(a.backup)
    locks = find_locks(root)
    if locks:
        print("REFUSED: lock present (never deleted):", locks); return 3
    now_vps, now_et = _clocks(a)               # the same install rules as install: collector, LIVE triggers, market closed
    why = window_problems(now_vps, now_et)
    if why:
        print("REFUSED: not an allowed slot (%s). Nothing was changed." % "; ".join(why)); return 3
    # a backup is valid only if it holds every file AND its hash list, and each file is the paper-only version
    need = [n for n, (post, pre) in FILES.items() if pre]
    missing = [n for n in need if not (bdir / "backend" / n).is_file()]
    if not (bdir / "HASHES_BEFORE.txt").is_file() or missing:
        print("REFUSED: %s is not a complete backup (missing %s). Nothing was changed." % (bdir, missing or "HASHES_BEFORE.txt")); return 3
    wrong = [n for n in need if sha(bdir / "backend" / n) != FILES[n][1]]
    if wrong:
        print("REFUSED: backup files are not the paper-only version: %s. Nothing was changed." % wrong); return 3
    bad = _restore(bdir, be)
    print("rollback:", "OK all three are back at the paper-only version" if not bad else "MISMATCH %s" % bad)
    print("NOT RESTARTED. Restart the service yourself to load the old code.")
    return 0 if not bad else 3


def postcheck(a) -> bool:
    be = Path(a.app_root) / "backend"
    res = [_line(sha(be / n) == FILES[n][0], "installed " + n, sha(be / n)[:12]) for n in FILES]
    res += [_line(sha(be / n) == h, "paper-only file " + n, sha(be / n)[:12]) for n, h in PREREQ.items()]
    res += [_line(sha(be / n) == h, "unchanged " + n, sha(be / n)[:12]) for n, h in BASELINE.items()]
    src = (be / "user_copy_service.py").read_text(encoding="utf-8")
    res.append(_line("AT.eod_window(now)" in src, "users' sweep uses eod_window"))
    src = (be / "user_mt5_routes.py").read_text(encoding="utf-8")
    res.append(_line("12:45 on early-close days" in src, "user notice mentions 12:45"))
    sys.path.insert(0, str(be))
    if not a.skip_import:                        # pure: reads the calendar only; no database query, no broker call
        try:
            import paper_only
            res.append(_line(paper_only.is_paper_only("HPE") and not paper_only.is_paper_only("AAPL"), "paper_only set still enforced", "HPE refused, AAPL not"))
            import mt5_autotrade as AT
            early, regular = AT.eod_window(dt.datetime(2026, 11, 27, 10, 0)), AT.eod_window(dt.datetime(2026, 12, 8, 10, 0))
            res.append(_line(early == ((12, 45), (12, 58)), "eod_window 2026-11-27 (13:00 close)", str(early)))
            res.append(_line(regular == ((15, 45), (15, 58)), "eod_window 2026-12-08 (regular day)", str(regular)))
        except Exception as e:  # noqa: BLE001
            res.append(_line(False, "import check", "%s: %s" % (type(e).__name__, e)))
    tick_dir = Path(a.app_root) / "score_ticks"
    files = sorted(tick_dir.glob("*.jsonl")) if tick_dir.is_dir() else []
    _, now_et = _clocks(a)
    live = now_et is not None and market_open(now_et)
    if files:
        age = (dt.datetime.now() - dt.datetime.fromtimestamp(files[-1].stat().st_mtime)).total_seconds() / 60
        stale = live and age > SCORE_LOG_MAX_AGE_MIN
        print("%-5s paper book score log newest file %s, %.0f min old%s" % (
            "WARN" if stale else "INFO", files[-1].name, age,
            " - the market is open and the log is older than %d min: look at Strategy Trades before leaving it" % SCORE_LOG_MAX_AGE_MIN
            if stale else " (fresh only while the market is open; not proof either way when it is closed)"))
    else:
        print("%-5s no score_ticks folder here%s" % ("WARN" if live else "INFO", " while the market is open: check on the VPS" if live else " (a local copy or the market is closed) - check on the VPS"))
    if not a.skip_service:
        try:
            out = subprocess.run(["sc", "query", SERVICE], capture_output=True, text=True, timeout=20).stdout
            res.append(_line("RUNNING" in out, "service " + SERVICE, "RUNNING" if "RUNNING" in out else out.strip()[:80]))
        except Exception as e:  # noqa: BLE001
            res.append(_line(False, "service " + SERVICE, str(e)))
    ok = all(res)
    print("POSTCHECK:", "ALL PASS" if ok else "FAILED")
    return ok


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["precheck", "postcheck", "install", "rollback", "template"])
    ap.add_argument("--app-root", default=os.getcwd())
    ap.add_argument("--approval"); ap.add_argument("--backup")
    ap.add_argument("--now-vps"); ap.add_argument("--now-et")
    ap.add_argument("--skip-import", action="store_true"); ap.add_argument("--skip-service", action="store_true")
    a = ap.parse_args(argv)
    if a.mode == "template":
        print(APPROVAL_TEMPLATE); return 0
    if a.mode == "precheck":
        return 0 if precheck(a) else 3
    if a.mode == "postcheck":
        return 0 if postcheck(a) else 3
    if a.mode == "install":
        return install(a)
    return rollback(a)


if __name__ == "__main__":
    raise SystemExit(main())
