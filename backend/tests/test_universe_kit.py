"""The stock list install kit (deploy/universe) against a fake VPS folder. No VPS, network or database."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OK = ["--now-vps", "2026-12-07T20:50:00", "--now-et", "2026-12-06T14:50:00"]


def _kit():
    spec = importlib.util.spec_from_file_location("universe_kit", ROOT / "deploy" / "universe" / "universe_kit.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _vps(k, root):
    be = root / "backend"
    be.mkdir()
    (be / "ai_trade_service.py").write_bytes(subprocess.run(["git", "show", "af49ac26:backend/ai_trade_service.py"], cwd=ROOT, capture_output=True).stdout)
    (be / "paper_only.py").write_bytes((ROOT / "deploy/paper_only/payload/paper_only.py").read_bytes())
    for n in ("mt5_autotrade.py", "user_copy_service.py", "user_mt5_routes.py"):
        (be / n).write_bytes((ROOT / "deploy/early_close/payload" / n).read_bytes())
    (be / "user_symbol_map.py").write_bytes((ROOT / "deploy/paper_only/payload/user_symbol_map.py").read_bytes())
    for n in k.BASELINE:
        (be / n).write_bytes((ROOT / "backend" / n).read_bytes())
    return be


def test_precheck_install_rollback(tmp_path):
    k = _kit()
    be = _vps(k, tmp_path)
    app = ["--app-root", str(tmp_path)]
    assert k.main(["precheck", *app, *OK]) == 0
    assert k.main(["install", *app, *OK, "--approval", "yes"]) == 3
    ok = k.APPROVAL_TEMPLATE.replace("<YYYY-MM-DD>", "2026-12-07")
    assert k.main(["install", *app, *OK, "--approval", ok]) == 0
    assert all(k.sha(be / n) == post for n, (post, pre) in k.FILES.items())
    assert k.main(["install", *app, *OK, "--approval", ok]) == 3, "never twice"
    assert k.main(["postcheck", *app, "--skip-import", "--skip-service"]) == 0
    assert k.main(["rollback", *app, *OK, "--backup", str(next(tmp_path.glob("_backup_z1_*")))]) == 0
    assert all(k.sha(be / n) == pre for n, (post, pre) in k.FILES.items())


def test_precheck_stops_in_market_hours_and_without_the_earlier_kits(tmp_path):
    k = _kit()
    be = _vps(k, tmp_path)
    app = ["--app-root", str(tmp_path)]
    assert k.main(["precheck", *app, "--now-vps", "2026-12-07T20:50:00", "--now-et", "2026-12-07T11:00:00"]) == 3
    (be / "mt5_autotrade.py").write_text("# older", encoding="utf-8")
    assert k.main(["precheck", *app, *OK]) == 3


def test_payload_is_the_repository_file_and_changes_only_the_list():
    k = _kit()
    for n, (post, pre) in k.FILES.items():
        assert k.sha(k.PAYLOAD / n) == post
        assert (k.PAYLOAD / n).read_bytes() == (ROOT / "backend" / n).read_bytes().replace(b"\r\n", b"\n")
