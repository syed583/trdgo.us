"""Takion session pipeline, first version (READ ONLY): the environment (LIVE or SIMULATION) is detected from
TD_IsSimulation and blocks every order unless it says LIVE; the outside process parses Takion's "LOGGED to MarketData"
lines with all their numbers and reads the monitor's session files. No network, no Takion, no order."""
from __future__ import annotations

import importlib.util
import json
import re
import socket
import time
from pathlib import Path

import pytest

import takion_core as core
import takion_trading as T

ROOT = Path(__file__).resolve().parents[2]
WATCH = ROOT / "takion" / "connector_py" / "session_watch.py"
MONITOR_CPP = ROOT / "takion" / "monitor" / "TakionMonitor.cpp"


def _watch():
    spec = importlib.util.spec_from_file_location("session_watch", WATCH)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError("a real network connection was attempted")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


# ---------------------------------------------------------------- the environment gate
@pytest.mark.parametrize("snap,env", [
    ({"account": "******UH", "simulation": False}, "LIVE"),
    ({"account": "******ZZ", "simulation": True}, "SIMULATION"),
    ({"account": "******UH"}, "UNKNOWN"),                       # an old monitor, or no flag
    ({"account": None, "simulation": False}, "UNKNOWN"),        # nobody logged on
    ({"simulation": False}, "UNKNOWN"),
    (None, "UNKNOWN"),
])
def test_only_a_reported_non_simulation_session_is_live(snap, env):
    assert core.session_environment(snap)[0] == env


def test_every_order_is_blocked_unless_the_session_is_confirmed_live(monkeypatch):
    base = {"order_module_armed": True}
    monkeypatch.setattr(T.core, "orders_enabled", lambda: True)
    monkeypatch.setattr(T, "live_approved", lambda account: True)
    monkeypatch.setattr(T.connect, "status", lambda u: {"account": "******UH"})
    monkeypatch.setattr(T.connect, "settings", lambda u: {"auto": True})
    monkeypatch.setattr(T.connect, "is_data_account", lambda u: False)
    monkeypatch.setattr(T.connect, "approval_for", lambda u, d: {"symbol": "AMZN"})
    monkeypatch.setattr(T.connect, "arming_for", lambda u, d, t=None: {"ticket": "x"})
    monkeypatch.setattr(T.connect, "ticket_of", lambda a: "x")
    monkeypatch.setattr(T.core, "feed_state", lambda s, h: ("LIVE", ""))
    for snap, want_blocked in (({"account": "******UH", "simulation": False, "armed_ticket": "x", **base}, False),
                               ({"account": "******ZZ", "simulation": True, "armed_ticket": "x", **base}, True),
                               ({"account": "******UH", "armed_ticket": "x", **base}, True)):
        monkeypatch.setattr(T.connect, "latest", lambda u, s=snap: (s, 100))
        why = [w for w in T.send_blockers("u1") if "not confirmed LIVE" in w]
        assert bool(why) is want_blocked, (snap, why)


# ---------------------------------------------------------------- the outside process
LINES = [
    "12:00:01 LOGGED to MarketData JZZZ 0 |MDServer 1.143.665.109| 192 0 0 2 ... MD No Entitlements: NSDQ ARCA BATS",
    "12:05:09 LOGGED to MarketData JSUH 0 |MDServer 1.143.665.109| 73727 0 0 10 ... MD No Entitlements: none",
]


def test_logged_to_marketdata_lines_keep_every_number():
    w = _watch()
    a, b = (w.parse_logged_line(x) for x in LINES)
    assert (a["login"], a["first_number"], a["md_server"], a["a"], a["b"], a["c"], a["d"]) == ("JZZZ", 0, "1.143.665.109", 192, 0, 0, 2)
    assert (b["login"], b["a"], b["a_hex"], b["d"]) == ("JSUH", 73727, "0x11fff", 10)
    assert "MD No Entitlements" in a["rest"] and a["raw"] == LINES[0]
    assert w.parse_logged_line("an unrelated line") is None and w.parse_logged_line("") is None


def test_tail_copies_new_lines_once_and_never_changes_the_takion_log(tmp_path):
    w = _watch()
    log = tmp_path / "takion"
    log.mkdir()
    f = log / "Takion.log"
    f.write_bytes(("start\n" + LINES[0] + "\nnoise\n").encode("utf-8"))      # bytes: no CRLF translation on Windows
    before = f.read_bytes()
    out, offsets = tmp_path / "out.jsonl", {}
    assert w.tail_logged_lines(log, out, offsets) == 1
    assert w.tail_logged_lines(log, out, offsets) == 0, "the same line is never copied twice"
    with f.open("a", encoding="utf-8", newline="") as fh:
        fh.write(LINES[1] + "\n")
    assert w.tail_logged_lines(log, out, offsets) == 1
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["a"] for r in rows] == [192, 73727] and all(r["file"] == "Takion.log" for r in rows)
    assert f.read_bytes() == before + (LINES[1] + "\n").encode(), "only the test's own append changed the file"


def test_tail_for_one_login_never_reads_another_logins_files(tmp_path):
    w = _watch()
    log = tmp_path / "takion"
    log.mkdir()
    (log / "Takion_JSUH_120926.log").write_bytes((LINES[1] + "\n").encode("utf-8"))
    (log / "Takion_JZZZ_112726.log").write_bytes((LINES[0] + "\n").encode("utf-8"))
    out = tmp_path / "out.jsonl"
    assert w.tail_logged_lines(log, out, {}, login="JSUH") == 1
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["login"] for r in rows] == ["JSUH"] and rows[0]["file"] == "Takion_JSUH_120926.log"
    assert w.tail_logged_lines(log, tmp_path / "o2.jsonl", {}, login="JSUH", only_file="Takion_JSUH_999999.log") == 0


def test_environment_and_the_snapshot_age(tmp_path):
    w = _watch()
    assert w.environment_of({"environment": "LIVE"}) == "LIVE" and w.environment_of({"simulation": True}) == "SIMULATION"
    assert w.environment_of({"simulation": False}) == "LIVE" and w.environment_of({}) == "UNKNOWN" and w.environment_of(None) == "UNKNOWN"
    snap = tmp_path / "takion_snapshot.json"
    snap.write_text(json.dumps({"utc_ms": int(time.time() * 1000), "environment": "LIVE"}), encoding="utf-8")
    assert w.read_snapshot(snap)["environment"] == "LIVE"
    snap.write_text(json.dumps({"utc_ms": int((time.time() - 60) * 1000), "environment": "LIVE"}), encoding="utf-8")
    assert w.read_snapshot(snap) is None, "a snapshot older than 5 s is not current"
    assert w.read_snapshot(tmp_path / "missing.json") is None


def test_status_exit_code_says_live_or_not(tmp_path, capsys):
    w = _watch()
    (tmp_path / "takion_snapshot.json").write_text(json.dumps({"utc_ms": int(time.time() * 1000), "environment": "SIMULATION"}), encoding="utf-8")
    (tmp_path / "takion_session.jsonl").write_text(json.dumps({"n": 1, "event": "first_snapshot", "session": {"user_md_mask": 192, "user_md_mask_hex": "0xC0", "ext_md_mask": 0, "ext_md_mask_hex": "0x0"}}) + "\n", encoding="utf-8")
    assert w.main(["status", "--monitor-dir", str(tmp_path)]) == 3
    out = capsys.readouterr().out
    assert "SIMULATION" in out and "user_md_mask=192 (0xC0)" in out


def test_the_outside_process_has_no_network_and_no_order_code():
    src = WATCH.read_text(encoding="utf-8")
    assert not re.search(r"\b(socket|urllib|requests|http\.client|subprocess|SendOrder|Cancel|ctypes)\b", src), "read only, no network"


# ---------------------------------------------------------------- the DLL source (read only; it is built and gated by verify_monitor.py)
def test_the_monitor_reports_the_session_and_calls_only_header_functions():
    src = MONITOR_CPP.read_text(encoding="utf-8")
    for needed in ("TD_IsSimulation()", "TD_GetMarketDataEntitlements()", "TD_GetExtMarketDataEntitlements()",
                   "TU_IsLevel1QuotesEntitled", "TU_IsExtensionLevel1QuotesEntitled", "TU_IsExtensionPrintsEntitled", "TU_IsPrintsEntitled",
                   "isEntitledL1()", "isEntitledExtensionL1()", "isEntitledExtensionPrint()", "TD_GetAdminObservable()",
                   "TM_ENTITLEMENTS_CHANGED", "TM_EXT_ENTITLEMENTS_CHANGED", "takion_session.jsonl", "user_md_mask_hex", "ext_md_mask_hex"):
        assert needed in src, needed
    hdr = (ROOT / "takion" / "sdk" / "Api")
    headers = (hdr / "TakionDataApi.h").read_text(encoding="utf-8", errors="replace") + (hdr / "TakionUtilsApi.h").read_text(encoding="utf-8", errors="replace")
    for name in ("TD_IsSimulation", "TD_GetMarketDataEntitlements", "TD_GetExtMarketDataEntitlements", "TD_GetAdminObservable",
                 "TU_IsLevel1QuotesEntitled", "TU_IsPrintsEntitled", "TU_IsExtensionLevel1QuotesEntitled", "TU_IsExtensionPrintsEntitled",
                 "isEntitledL1", "isEntitledExtensionL1", "isEntitledExtensionPrint", "TM_ENTITLEMENTS_CHANGED", "TM_EXT_ENTITLEMENTS_CHANGED"):
        assert re.search(r"\b%s\b" % name, headers), "%s is not in the 1.0.8.129 headers" % name
    assert not re.search(r"(Send\w*Order|NewOrder|CancelOrder|armed|socket|winsock|connect\()", src), "no order or network name"


def test_setup_guide_reflects_only_what_takion_sent():
    g = core.setup_guide(False, None, None)
    assert [x["state"] for x in g] == ["TODO"] * 5
    snap = {"account": "******UH", "simulation": False, "session": {"user_md_mask": 73727}, "utc_ms": int(time.time() * 1000)}
    g = core.setup_guide(True, snap, 100)
    assert [x["state"] for x in g][:4] == ["DONE"] * 4 and g[1]["detail"] == "******UH"
    assert not any("password" in (x["how"] + x["detail"]).lower() and "never" not in x["how"].lower() for x in g)


# ---------------------------------------------------------------- the destinations report (READ ONLY)
DEST_CPP = ROOT / "takion" / "destinations" / "TakionDestinations.cpp"


def test_the_destinations_report_reads_only_header_names_and_sends_nothing():
    src = DEST_CPP.read_text(encoding="utf-8")
    hdr = ROOT / "takion" / "sdk" / "Api"
    headers = (hdr / "TakionDataApi.h").read_text(encoding="utf-8", errors="replace") + (hdr / "TakionUtilsApi.h").read_text(encoding="utf-8", errors="replace")
    for name in ("TD_CreateDestinationIterator", "TD_GetNextDestination", "TD_CreateDestinationRoutingPairIterator",
                 "TD_GetNextDestinationRoutingPair", "TD_GetDestinationNsdq", "TD_GetDestinationNyse", "TD_GetDestinationArca",
                 "HasMnemonic", "GetSupportExpiration", "GetSupportIoc", "GetSupportTifExtended", "GetExpirationTif",
                 "GetProActiveReplacement", "GetNoRoutingReplacement", "GetRoutingMap"):
        assert name in src, name
        assert re.search(r"\b%s\b" % name, headers), "%s is not in the 1.0.8.129 headers" % name
    assert not re.search(r"(Send\w*Order|NewOrder|Cancel|Account|Position|socket|winsock|connect\()", src), "no order, account or network name"
    assert "takion_destinations.json" in src
