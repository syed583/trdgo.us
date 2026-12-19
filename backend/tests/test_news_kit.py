"""The news install kit (deploy/news) against a fake VPS folder. No VPS, network or database."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OK = ["--now-vps", "2026-12-19T22:40:00", "--now-et", "2026-12-19T16:40:00"]


def _kit():
    spec = importlib.util.spec_from_file_location("news_kit", ROOT / "deploy" / "news" / "news_kit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _vps(k, root):
    be = root / "backend"
    be.mkdir()
    (be / "uw_news_adapter.py").write_bytes(subprocess.run(["git", "show", "af49ac26:backend/uw_news_adapter.py"], cwd=ROOT, capture_output=True).stdout)
    (be / "uw_earnings_calendar.py").write_bytes((ROOT / "deploy/calendar/payload/uw_earnings_calendar.py").read_bytes())
    for n in ("ai_trade_service.py", "paper_only.py"):
        (be / n).write_bytes((ROOT / "deploy/universe/payload" / n).read_bytes())
    for n in ("mt5_autotrade.py", "user_copy_service.py", "user_mt5_routes.py"):
        (be / n).write_bytes((ROOT / "deploy/early_close/payload" / n).read_bytes())
    (be / "user_symbol_map.py").write_bytes((ROOT / "deploy/paper_only/payload/user_symbol_map.py").read_bytes())
    for n in k.BASELINE:
        (be / n).write_bytes((ROOT / "backend" / n).read_bytes())
    return be


def test_precheck_install_postcheck_rollback(tmp_path):
    k = _kit()
    be = _vps(k, tmp_path)
    app = ["--app-root", str(tmp_path)]
    assert k.main(["precheck", *app, *OK]) == 0
    assert k.main(["install", *app, *OK, "--approval", "yes"]) == 3
    ok = k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-19")
    assert k.main(["install", *app, *OK, "--approval", ok]) == 0
    assert all(k.sha(be / n) == post for n, (post, pre) in k.FILES.items())
    assert k.main(["install", *app, *OK, "--approval", ok]) == 3, "never twice"
    assert k.main(["postcheck", *app, "--skip-service"]) == 0
    assert k.main(["rollback", *app, *OK, "--backup", str(next(tmp_path.glob("_backup_n1_*")))]) == 0
    assert all(k.sha(be / n) == pre for n, (post, pre) in k.FILES.items())


def test_precheck_stops_in_market_hours_with_a_lock_or_a_changed_file(tmp_path):
    k = _kit()
    be = _vps(k, tmp_path)
    app = ["--app-root", str(tmp_path)]
    assert k.main(["precheck", *app, "--now-vps", "2026-12-21T16:40:00", "--now-et", "2026-12-21T10:40:00"]) == 3
    (tmp_path / "collection.lock").write_text("x")
    assert k.main(["precheck", *app, *OK]) == 3
    (tmp_path / "collection.lock").unlink()
    (be / "uw_news_adapter.py").write_text("# edited on the VPS", encoding="utf-8")
    assert k.main(["precheck", *app, *OK]) == 3


def test_payload_is_the_repository_file():
    k = _kit()
    for n, (post, pre) in k.FILES.items():
        assert k.sha(k.PAYLOAD / n) == post
        assert (k.PAYLOAD / n).read_bytes() == (ROOT / "backend" / n).read_bytes().replace(b"\r\n", b"\n")
