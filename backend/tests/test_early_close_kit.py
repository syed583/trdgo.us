"""The prepared early-close install kit (deploy/early_close/early_close_kit.py) against a FAKE app folder in a temp dir.
It installs three files at commit c8e52ea over the paper-only kit's (5278ef0) versions and refuses to run before the
paper-only kit. No VPS, no service, no network, no database."""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / "deploy" / "early_close" / "early_close_kit.py"
OK = ["--now-vps", "2026-12-05T20:50:00", "--now-et", "2026-12-05T14:50:00"]          # a Saturday


def _kit():
    spec = importlib.util.spec_from_file_location("early_close_kit", KIT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _git(rev, path):
    r = subprocess.run(["git", "show", "%s:%s" % (rev, path)], cwd=ROOT, capture_output=True)
    if r.returncode:
        pytest.skip("commit %s not available" % rev)
    return r.stdout


def _approval(k, universe=None):
    return k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-05").replace("<name>", "owner")


def _args(root, *extra):
    return ["--app-root", str(root), *extra]


@pytest.fixture
def vps(tmp_path):
    """A VPS folder with the paper-only kit installed (5278ef0 files) and the four paper-book files at the baseline."""
    k = _kit()
    be = tmp_path / "backend"
    be.mkdir()
    for n in list(k.FILES) + list(k.PREREQ):
        (be / n).write_bytes(_git("5278ef0", "backend/" + n))
    for n in k.BASELINE:
        (be / n).write_bytes((ROOT / "backend" / n).read_bytes())
    return k, tmp_path


def test_the_kit_payload_is_exactly_commit_c8e52ea():
    k = _kit()
    for n, (post, pre) in k.FILES.items():
        assert k.sha(k.PAYLOAD / n) == post == hashlib.sha256(_git("c8e52ea", "backend/" + n)).hexdigest(), n
        assert pre == hashlib.sha256(_git("5278ef0", "backend/" + n)).hexdigest(), "the before-hash is the paper-only version: " + n
    for n, h in k.PREREQ.items():
        assert h == hashlib.sha256(_git("5278ef0", "backend/" + n)).hexdigest(), n


def test_the_fix_is_on_top_of_the_paper_only_commit_and_does_not_touch_its_set():
    r = subprocess.run(["git", "diff", "5278ef0", "c8e52ea", "--", "backend/mt5_autotrade.py", "backend/user_copy_service.py",
                        "backend/user_mt5_routes.py"], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        pytest.skip("commits not available")
    assert "paper_only" not in r.stdout and "PAPER_ONLY" not in r.stdout


def test_precheck_passes_when_the_paper_only_kit_is_installed(vps, capsys):
    k, root = vps
    assert k.main(["precheck", *_args(root), *OK]) == 0
    out = capsys.readouterr().out
    assert out.count("paper-only version (ready)") == 3 and "PRECHECK: ALL PASS" in out


def test_precheck_stops_on_the_baseline_and_says_to_install_the_paper_only_kit_first(vps, capsys):
    k, root = vps
    for n, h in k.PRE_PAPER_ONLY.items():
        (root / "backend" / n).write_bytes(_git("5278ef0^", "backend/" + n))        # the VPS before the paper-only kit
    (root / "backend" / "paper_only.py").unlink()
    assert k.main(["precheck", *_args(root), *OK]) == 3
    out = capsys.readouterr().out
    assert "install the paper-only kit first" in out and "FAIL  paper-only file paper_only.py" in out


def test_precheck_stops_on_an_unknown_file_and_a_changed_paper_book_file(vps):
    k, root = vps
    (root / "backend" / "user_copy_service.py").write_text("# hand edited", encoding="utf-8")
    assert k.main(["precheck", *_args(root), *OK]) == 3
    (root / "backend" / "user_copy_service.py").write_bytes(_git("5278ef0", "backend/user_copy_service.py"))
    (root / "backend" / "demo_trade_service.py").write_text("# changed", encoding="utf-8")
    assert k.main(["precheck", *_args(root), *OK]) == 3


@pytest.mark.parametrize("vps_t,et_t,why", [
    ("2026-12-05T20:20:00", "2026-12-05T14:20:00", "collector"),
    ("2026-12-05T23:40:00", "2026-12-05T17:40:00", "LIVE trigger"),
    ("2026-12-04T17:10:00", "2026-12-04T11:10:00", "market hours"),
    ("2026-11-27T18:50:00", "2026-11-27T12:50:00", "early close 13:00"),               # the day after Thanksgiving, still open
    ("2030-03-01T20:50:00", "2030-03-01T14:50:00", "outside it"),                       # outside the calendar
])
def test_precheck_stops_in_the_forbidden_windows(vps, capsys, vps_t, et_t, why):
    k, root = vps
    assert k.main(["precheck", *_args(root), "--now-vps", vps_t, "--now-et", et_t]) == 3
    assert why in capsys.readouterr().out


def test_precheck_allows_the_afternoon_after_an_early_close(vps):
    k, root = vps
    assert k.main(["precheck", *_args(root), "--now-vps", "2026-11-27T20:50:00", "--now-et", "2026-11-27T14:50:00"]) == 0


def test_precheck_stops_on_a_lock_and_never_deletes_it(vps):
    k, root = vps
    (root / "collection.lock").write_text("held", encoding="utf-8")
    assert k.main(["precheck", *_args(root), *OK]) == 3
    assert (root / "collection.lock").read_text(encoding="utf-8") == "held"


def test_install_needs_the_full_approval_sentence(vps):
    k, root = vps
    before = {n: k.sha(root / "backend" / n) for n in k.FILES}
    assert k.main(["install", *_args(root), *OK, "--approval", "yes install it"]) == 3
    assert k.main(["install", *_args(root), *OK, "--approval", "I approve installing commit c8e52ea on 2026-12-05."]) == 3
    no_paper_only = _approval(k).replace("after the paper-only kit (commit 5278ef0) is installed, ", "")
    assert k.main(["install", *_args(root), *OK, "--approval", no_paper_only]) == 3
    wrong_date = _approval(k).replace("2026-12-05", "2026-12-06")
    assert k.main(["install", *_args(root), *OK, "--approval", wrong_date]) == 3
    assert {n: k.sha(root / "backend" / n) for n in k.FILES} == before and not list(root.glob("_backup_y1_*"))


def test_install_refuses_before_the_paper_only_kit(vps):
    k, root = vps
    (root / "backend" / "takion_trading.py").write_bytes(_git("5278ef0^", "backend/takion_trading.py"))
    before = {n: k.sha(root / "backend" / n) for n in k.FILES}
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    assert {n: k.sha(root / "backend" / n) for n in k.FILES} == before and not list(root.glob("_backup_y1_*"))


def test_install_postcheck_and_rollback_round_trip(vps, capsys):
    k, root = vps
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 0
    assert all(k.sha(root / "backend" / n) == k.FILES[n][0] for n in k.FILES)
    assert all(k.sha(root / "backend" / n) == h for n, h in k.PREREQ.items()), "the paper-only files were not touched"
    backups = list(root.glob("_backup_y1_*"))
    assert len(backups) == 1 and (backups[0] / "HASHES_BEFORE.txt").is_file()
    assert k.main(["postcheck", *_args(root), "--skip-import", "--skip-service"]) == 0
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(backups[0])]) == 0
    assert all(k.sha(root / "backend" / n) == k.FILES[n][1] for n in k.FILES), "back to the paper-only versions"
    assert "NOT RESTARTED" in capsys.readouterr().out


def test_postcheck_proves_the_new_windows_by_importing_the_real_backend(capsys):
    """The kit's own functional check, run against this repository's backend (its three files equal the payload)."""
    k = _kit()
    if any(k.sha(ROOT / "backend" / n) != k.FILES[n][0] for n in k.FILES):
        pytest.skip("the working copy has moved on from c8e52ea")
    assert k.main(["postcheck", "--app-root", str(ROOT), "--skip-service"]) == 0
    out = capsys.readouterr().out
    assert "PASS  eod_window 2026-11-27 (13:00 close)" in out and "PASS  eod_window 2026-12-08 (regular day)" in out
    assert "PASS  paper_only set still enforced" in out


def test_install_refuses_when_already_installed_and_writes_no_second_backup(vps):
    k, root = vps
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 0
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    assert len(list(root.glob("_backup_y1_*"))) == 1


def test_a_failure_halfway_restores_the_paper_only_versions_automatically(vps, monkeypatch, capsys):
    k, root = vps
    calls = {"n": 0}
    real = k.os.replace

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("disk full")
        return real(src, dst)
    monkeypatch.setattr(k.os, "replace", flaky)
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    out = capsys.readouterr().out
    assert "INSTALL FAILED" in out and "back at the paper-only version" in out and "NOT RESTARTED" in out
    assert all(k.sha(root / "backend" / n) == k.FILES[n][1] for n in k.FILES)
    assert not list((root / "backend").glob("*.new"))


def test_a_corrupted_copy_also_restores(vps, monkeypatch, capsys):
    k, root = vps
    real = k.shutil.copy2

    def corrupt(src, dst, *a, **kw):
        out = real(src, dst, *a, **kw)
        if str(dst).endswith("user_mt5_routes.py.new"):
            Path(dst).write_text("# corrupted in transit", encoding="utf-8")
        return out
    monkeypatch.setattr(k.shutil, "copy2", corrupt)
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 3
    assert "hash mismatch after copying" in capsys.readouterr().out
    assert all(k.sha(root / "backend" / n) == k.FILES[n][1] for n in k.FILES)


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
    assert all(k.sha(root / "backend" / n) == k.FILES[n][1] for n in k.FILES)
    assert (root / "collection.lock").read_text(encoding="utf-8") == "held"


def test_rollback_refuses_a_wrong_or_incomplete_backup_and_changes_nothing(vps, tmp_path):
    k, root = vps
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 0
    state = {n: k.sha(root / "backend" / n) for n in k.FILES}
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(tmp_path / "no_such_folder")]) == 3
    bk = next(root.glob("_backup_y1_*"))
    (bk / "backend" / "user_mt5_routes.py").unlink()
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(bk)]) == 3
    (bk / "backend" / "user_mt5_routes.py").write_text("# not the paper-only version", encoding="utf-8")
    assert k.main(["rollback", *_args(root), *OK, "--backup", str(bk)]) == 3
    assert {n: k.sha(root / "backend" / n) for n in k.FILES} == state


@pytest.mark.parametrize("vps_t,et_t", [
    ("2026-12-05T20:20:00", "2026-12-05T14:20:00"),
    ("2026-12-05T23:40:00", "2026-12-05T17:40:00"),
    ("2026-12-04T17:10:00", "2026-12-04T11:10:00"),
])
def test_rollback_follows_the_same_install_windows(vps, vps_t, et_t):
    k, root = vps
    assert k.main(["install", *_args(root), *OK, "--approval", _approval(k)]) == 0
    state = {n: k.sha(root / "backend" / n) for n in k.FILES}
    bk = next(root.glob("_backup_y1_*"))
    assert k.main(["rollback", *_args(root), "--now-vps", vps_t, "--now-et", et_t, "--backup", str(bk)]) == 3
    assert {n: k.sha(root / "backend" / n) for n in k.FILES} == state


def test_the_kit_calendar_equals_the_backend_calendar():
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


@pytest.mark.parametrize("day,expected", [
    ("2026-11-27", ((12, 45), (12, 58))), ("2026-12-24", ((12, 45), (12, 58))),
    ("2027-07-02", ((15, 45), (15, 58))),      # July 4 2027 is a Sunday: no July 3 early close, and July 2 is a normal day
    ("2027-11-26", ((12, 45), (12, 58))), ("2026-12-08", ((15, 45), (15, 58))),
])
def test_eod_window_for_the_dates_the_owner_named(day, expected):
    import mt5_autotrade as AT
    y, m, d = map(int, day.split("-"))
    assert AT.eod_window(dt.datetime(y, m, d, 10, 0)) == expected
