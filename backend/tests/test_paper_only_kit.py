"""The prepared paper-only install kit (deploy/paper_only/paper_only_kit.py) against a FAKE app folder in a temp dir:
PreCheck, the approval gate, install, PostCheck and rollback. No VPS, no service, no network, no database."""
from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "deploy" / "paper_only" / "paper_only_kit.py"
OK = ["--now-vps", "2026-12-05T20:50:00", "--now-et", "2026-12-05T14:50:00"]          # a Saturday


def _kit():
    spec = importlib.util.spec_from_file_location("paper_only_kit", KIT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _git(path):
    r = subprocess.run(["git", "show", "af49ac26:" + path], cwd=ROOT, capture_output=True)
    if r.returncode:
        pytest.skip("commit af49ac26 not available")
    return r.stdout


@pytest.fixture(autouse=True)
def _no_import_leaks():
    """The kits put the (fake) VPS backend folder on sys.path when they import for PostCheck. Restore sys.path and forget any
    module loaded from a temp folder so later tests import the repository's own modules."""
    saved, before = list(sys.path), set(sys.modules)
    yield
    sys.path[:] = saved
    for name in set(sys.modules) - before:
        f = str(getattr(sys.modules[name], "__file__", "") or "")
        if "pytest-of" in f or "\Temp\\" in f or "/tmp/" in f:
            sys.modules.pop(name, None)


@pytest.fixture
def vps(tmp_path):
    k = _kit()
    be = tmp_path / "backend"
    be.mkdir()
    for n, (post, pre) in k.FILES.items():
        if pre:
            (be / n).write_bytes(_git("backend/" + n))
    for n in k.BASELINE:
        (be / n).write_bytes((ROOT / "backend" / n).read_bytes())
    return k, tmp_path


def _args(root, *extra, **kw):
    return ["--app-root", str(root), *extra]


def test_precheck_passes_on_the_baseline_in_the_install_window(vps, capsys):
    k, root = vps
    assert k.main(["precheck", *_args(root), *OK]) == 0
    assert "ALL PASS" in capsys.readouterr().out


@pytest.mark.parametrize("vps_t,et_t,why", [
    ("2026-12-05T20:20:00", "2026-12-05T14:20:00", "collector"),
    ("2026-12-05T23:40:00", "2026-12-05T17:40:00", "LIVE trigger"),
    ("2026-12-04T17:10:00", "2026-12-04T11:10:00", "market hours"),
])
def test_precheck_stops_in_the_forbidden_windows(vps, capsys, vps_t, et_t, why):
    k, root = vps
    assert k.main(["precheck", *_args(root), "--now-vps", vps_t, "--now-et", et_t]) == 3
    assert why in capsys.readouterr().out


def test_precheck_stops_on_a_lock_and_never_deletes_it(vps):
    k, root = vps
    (root / "collection.lock").write_text("held", encoding="utf-8")
    assert k.main(["precheck", *_args(root), *OK]) == 3
    assert (root / "collection.lock").read_text(encoding="utf-8") == "held"


def test_precheck_stops_on_an_unknown_vps_file_and_a_changed_paper_book_file(vps):
    k, root = vps
    (root / "backend" / "user_copy_service.py").write_text("# hand edited", encoding="utf-8")
    assert k.main(["precheck", *_args(root), *OK]) == 3
    (root / "backend" / "user_copy_service.py").write_bytes(_git("backend/user_copy_service.py"))
    (root / "backend" / "demo_trade_service.py").write_text("# changed", encoding="utf-8")
    assert k.main(["precheck", *_args(root), *OK]) == 3


def test_install_needs_the_full_approval_sentence_and_says_no_universe(vps):
    k, root = vps
    before = {n: (root / "backend" / n).read_bytes() for n in k.FILES if (root / "backend" / n).exists()}
    tmpl = k.APPROVAL_TEMPLATE
    assert k.main(["install", *_args(root), *OK, "--approval", "yes install it"]) == 3
    no_files = "I approve installing the paper-only change (kit paper-only-af49ac26) on 2026-12-05. Universe change included: NO."
    assert k.main(["install", *_args(root), *OK, "--approval", no_files]) == 3
    yes_universe = tmpl.replace("<YYYY-MM-DD>", "2026-12-05").replace("<NO|YES>", "YES")
    assert k.main(["install", *_args(root), *OK, "--approval", yes_universe]) == 3
    assert {n: (root / "backend" / n).read_bytes() for n in before} == before and not (root / "backend" / "paper_only.py").exists()


def test_install_postcheck_and_rollback_round_trip(vps, capsys):
    k, root = vps
    ok = k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-05").replace("<NO|YES>", "NO")
    assert k.main(["install", *_args(root), *OK, "--approval", ok]) == 0
    assert all(k.sha(root / "backend" / n) == k.FILES[n][0] for n in k.FILES)
    backups = list(root.glob("_backup_x1_*"))
    assert len(backups) == 1 and (backups[0] / "HASHES_BEFORE.txt").is_file()
    assert k.main(["postcheck", *_args(root), "--skip-import", "--skip-service"]) == 0
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(backups[0])]) == 0
    assert all(k.sha(root / "backend" / n) == (pre or "MISSING") for n, (post, pre) in k.FILES.items())
    assert "NOT RESTARTED" in capsys.readouterr().out


def test_rollback_refuses_a_wrong_or_incomplete_backup_and_changes_nothing(vps, tmp_path):
    k, root = vps
    ok = k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-05").replace("<NO|YES>", "NO")
    assert k.main(["install", *_args(root), *OK, "--approval", ok]) == 0
    state = {n: k.sha(root / "backend" / n) for n in k.FILES}
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(tmp_path / "no_such_folder")]) == 3
    bk = next(root.glob("_backup_x1_*"))
    (bk / "backend" / "user_symbol_map.py").unlink()                       # incomplete backup
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(bk)]) == 3
    (bk / "backend" / "user_symbol_map.py").write_text("# not the baseline", encoding="utf-8")   # wrong content
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(bk)]) == 3
    assert {n: k.sha(root / "backend" / n) for n in k.FILES} == state, "paper_only.py and the five files untouched"
    assert (root / "backend" / "paper_only.py").exists()


def test_install_refuses_when_already_installed_and_writes_no_second_backup(vps):
    k, root = vps
    ok = k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-05").replace("<NO|YES>", "NO")
    assert k.main(["install", *_args(root), *OK, "--approval", ok]) == 0
    assert k.main(["install", *_args(root), *OK, "--approval", ok]) == 3
    assert len(list(root.glob("_backup_x1_*"))) == 1, "no second backup holding the new code"
    assert all(k.sha(root / "backend" / n) == k.FILES[n][0] for n in k.FILES)


@pytest.mark.parametrize("vps_t,et_t", [
    ("2026-12-05T20:20:00", "2026-12-05T14:20:00"),      # collector minutes
    ("2026-12-05T23:40:00", "2026-12-05T17:40:00"),      # near the 23:45 trigger
    ("2026-12-04T17:10:00", "2026-12-04T11:10:00"),      # market hours
])
def test_rollback_follows_the_same_install_windows(vps, vps_t, et_t):
    k, root = vps
    ok = k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-05").replace("<NO|YES>", "NO")
    assert k.main(["install", *_args(root), *OK, "--approval", ok]) == 0
    state = {n: k.sha(root / "backend" / n) for n in k.FILES}
    bk = next(root.glob("_backup_x1_*"))
    assert k.main(["rollback", *_args(root), "--now-vps", vps_t, "--now-et", et_t, "--backup", str(bk)]) == 3
    assert {n: k.sha(root / "backend" / n) for n in k.FILES} == state, "nothing changed"


def _approval(k):
    return k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-05").replace("<NO|YES>", "NO")


def test_a_failure_halfway_restores_the_baseline_automatically(vps, monkeypatch, capsys):
    k, root = vps
    calls = {"n": 0}
    real = k.os.replace

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 3:
            raise OSError("disk full")
        return real(src, dst)
    monkeypatch.setattr(k.os, "replace", flaky)
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    out = capsys.readouterr().out
    assert "INSTALL FAILED" in out and "all five files are back at the baseline" in out and "NOT RESTARTED" in out
    assert all(k.sha(root / "backend" / n) == (pre or "MISSING") for n, (post, pre) in k.FILES.items())
    assert not list((root / "backend").glob("*.new")), "no half-written copy left"
    assert list(root.glob("_backup_x1_*")), "the backup stays for the record"


def test_a_hash_mismatch_after_copying_also_restores(vps, monkeypatch, capsys):
    k, root = vps
    real = k.shutil.copy2

    def corrupt(src, dst, *a, **kw):
        out = real(src, dst, *a, **kw)
        if str(dst).endswith("user_copy_service.py.new"):
            Path(dst).write_text("# corrupted in transit", encoding="utf-8")
        return out
    monkeypatch.setattr(k.shutil, "copy2", corrupt)
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    assert "hash mismatch after copying" in capsys.readouterr().out
    assert all(k.sha(root / "backend" / n) == (pre or "MISSING") for n, (post, pre) in k.FILES.items())


def test_a_lock_appearing_mid_install_does_not_stop_the_restore_and_is_not_deleted(vps, monkeypatch):
    k, root = vps
    real = k.os.replace

    def flaky(src, dst):
        if str(dst).endswith("user_copy_service.py"):
            (root / "collection.lock").write_text("held", encoding="utf-8")
            raise OSError("boom")
        return real(src, dst)
    monkeypatch.setattr(k.os, "replace", flaky)
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    assert all(k.sha(root / "backend" / n) == (pre or "MISSING") for n, (post, pre) in k.FILES.items())
    assert (root / "collection.lock").read_text(encoding="utf-8") == "held"


def test_postcheck_warns_about_a_stale_score_log_only_while_the_market_is_open(vps, capsys):
    import os
    import time
    k, root = vps
    ok = _approval(k)
    assert k.main(["install", *_args(root), *OK, "--approval", ok]) == 0
    tick = root / "score_ticks"
    tick.mkdir()
    f = tick / "2026-12-04.jsonl"
    f.write_text("{}", encoding="utf-8")
    os.utime(f, (time.time() - 3600, time.time() - 3600))                    # an hour old
    k.main(["postcheck", *_args(root), "--skip-import", "--skip-service", "--now-et", "2026-12-04T11:00:00"])
    assert "WARN  paper book score log" in capsys.readouterr().out            # market open: warned
    k.main(["postcheck", *_args(root), "--skip-import", "--skip-service", "--now-et", "2026-12-05T14:00:00"])
    assert "INFO  paper book score log" in capsys.readouterr().out            # Saturday: only information


def test_the_kit_calendar_equals_the_backend_calendar():
    import datetime as dt
    import market_calendar as mc
    k = _kit()
    hol, early = set(), set()
    for y in k.CALENDAR_YEARS:
        d = dt.date(y, 1, 1)
        while d.year == y:
            if d.weekday() < 5 and not mc.is_trading_day(d):
                hol.add(d.isoformat())
            if mc.is_trading_day(d) and mc.is_early_close(d):
                early.add(d.isoformat())
            d += dt.timedelta(days=1)
    assert hol == k.NYSE_HOLIDAYS and early == k.NYSE_EARLY_CLOSES


@pytest.mark.parametrize("et,blocked", [
    ("2026-11-26T11:00:00", False),     # Thanksgiving: closed all day, so an install slot
    ("2026-12-25T11:00:00", False),     # Christmas
    ("2026-11-27T11:00:00", True),      # early-close day, before 13:00
    ("2026-11-27T13:10:00", False),     # early-close day, after 13:05: closed
    ("2026-11-27T12:59:00", True),
    ("2026-12-04T15:30:00", True),      # an ordinary Friday afternoon
    ("2026-12-04T16:10:00", False),
    ("2030-03-01T11:00:00", True),      # outside the calendar: refused, never assumed closed
])
def test_market_hours_know_holidays_and_early_closes(et, blocked):
    import datetime as dt
    k = _kit()
    why = [w for w in k.window_problems(dt.datetime(2026, 12, 5, 20, 50), dt.datetime.fromisoformat(et))
           if "market" in w]
    assert bool(why) is blocked, why


def _apply(rev, patch_args, path, tmp_path):
    """The file at `rev` with only the hunks of `git diff <patch_args>` applied (what the payload must equal)."""
    base = subprocess.run(["git", "show", "%s:%s" % (rev, path)], cwd=ROOT, capture_output=True)
    patch = subprocess.run(["git", "diff", *patch_args, "--", path], cwd=ROOT, capture_output=True)
    if base.returncode or patch.returncode:
        pytest.skip("commits not available")
    work = tmp_path / "derive"
    (work / "backend").mkdir(parents=True, exist_ok=True)
    (work / path).write_bytes(base.stdout)
    (work / "p.patch").write_bytes(patch.stdout)
    r = subprocess.run(["git", "apply", "p.patch"], cwd=work, capture_output=True)
    assert r.returncode == 0, r.stderr
    return (work / path).read_bytes().replace(b"\r\n", b"\n")      # git apply may write CRLF on Windows; the hunks are what matters


def test_the_payload_is_the_vps_release_line_plus_only_the_paper_only_hunks(tmp_path):
    """af49ac26 (the VPS) + the paper-only commit's own hunks = the payload. Nothing else can be in it."""
    k = _kit()
    for n, (post, pre) in k.FILES.items():
        if n == "paper_only.py":
            head = subprocess.run(["git", "show", "d0b71e11:backend/paper_only.py"], cwd=ROOT, capture_output=True)
            assert head.returncode == 0 and (k.PAYLOAD / n).read_bytes() == head.stdout, "the new file is the repository's own"
            continue
        derived = _apply("af49ac26", ["5278ef0^", "5278ef0"], "backend/" + n, tmp_path)
        assert (k.PAYLOAD / n).read_bytes() == derived, n
        assert k.sha(k.PAYLOAD / n) == post, n


def test_no_payload_file_can_carry_takion_or_the_report_route():
    k = _kit()
    for f in sorted(k.PAYLOAD.iterdir()):
        text = f.read_text(encoding="utf-8").lower()
        for word in ("takion", "/report", "mt5_audit_report"):
            assert word not in text, "%s contains %r" % (f.name, word)
    assert sorted(p.name for p in k.PAYLOAD.iterdir()) == sorted(k.FILES), "the payload folder holds exactly the manifest files"
