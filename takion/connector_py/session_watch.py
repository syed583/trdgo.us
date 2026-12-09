"""Outside-the-DLL half of the Takion session pipeline (READ ONLY; no orders, no network, no Takion password).

The monitor extension (takion/monitor, version 1.1) writes two files next to the DLL:
    takion_snapshot.json   twice a second, including "environment" ("LIVE" / "SIMULATION" / "UNKNOWN", straight from
                           TD_IsSimulation) and a "session" object with the market-data masks (decimal AND hex) and the
                           user / extension L1 and print entitlements;
    takion_session.jsonl   one line at the first snapshot after logon and whenever any of those facts change.
This process reads those files and, when given Takion's own log folder, also copies every "LOGGED to MarketData" line
with all its numbers into md_logged_lines.jsonl. The DLL stays small and can be rebuilt or swapped; nothing here depends
on it beyond the two file formats above.

    python session_watch.py status                          the latest session facts and the environment, one screen
    python session_watch.py tail --takion-log-dir <dir>      copy new "LOGGED to MarketData" lines (runs until stopped)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
MONITOR = HERE.parent / "monitor" / "bin"
SNAPSHOT_MAX_AGE_S = 5.0

# Takion's own line, as seen on 27 Nov 2026:  LOGGED to MarketData JZZZ 0 |MDServer 1.143.665.109| 192 0 0 2 ... MD No Entitlements: ...
_LOGGED = re.compile(r"LOGGED to MarketData\s+(?P<login>\S+)\s+(?P<first>\d+)\s*\|MDServer\s+(?P<server>[\d.]+)\|\s*"
                     r"(?P<a>\d+)\s+(?P<b>\d+)\s+(?P<c>\d+)\s+(?P<d>\d+)(?P<rest>.*)")


def parse_logged_line(line: str) -> Optional[dict]:
    """Every number of one "LOGGED to MarketData" line, in full. None when the line is not one. The meaning of the
    four numbers is NOT known (Takion has not answered), so they are kept as a, b, c, d and never interpreted."""
    m = _LOGGED.search(line or "")
    if not m:
        return None
    a, b, c, d = (int(m.group(k)) for k in "abcd")
    return {"login": m.group("login"), "first_number": int(m.group("first")), "md_server": m.group("server"),
            "a": a, "b": b, "c": c, "d": d, "a_hex": hex(a), "rest": m.group("rest").strip(), "raw": line.rstrip("\r\n")}


def environment_of(snapshot: Optional[dict]) -> str:
    """LIVE, SIMULATION or UNKNOWN. Unknown for no snapshot, an old monitor, or no logged-on account: never a guess."""
    if not isinstance(snapshot, dict):
        return "UNKNOWN"
    env = snapshot.get("environment")
    if env in ("LIVE", "SIMULATION", "UNKNOWN"):
        return env
    sim = snapshot.get("simulation")
    return "SIMULATION" if sim is True else "LIVE" if sim is False else "UNKNOWN"


def read_snapshot(path: Path, now_s: Optional[float] = None) -> Optional[dict]:
    """The snapshot, only while it is being written now."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if (now_s or time.time()) * 1000 - float(data.get("utc_ms", 0)) > SNAPSHOT_MAX_AGE_S * 1000:
            return None
        return data
    except (OSError, ValueError):
        return None


def last_session_line(path: Path) -> Optional[dict]:
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        return json.loads(lines[-1]) if lines else None
    except (OSError, ValueError):
        return None


def tail_logged_lines(log_dir: Path, out_path: Path, offsets: dict, login: Optional[str] = None, only_file: Optional[str] = None) -> int:
    """Append every NEW "LOGGED to MarketData" line found in the log files of `log_dir` to out_path. `offsets` remembers
    how far each file was read. `login` keeps only that login's lines and skips other logins' log files (Takion names them
    Takion_<LOGIN>_<MMDDYY>.log); `only_file` limits the read to one file name. Returns the number of lines written.
    Reads files only; never changes them."""
    written = 0
    for f in sorted(log_dir.glob("*.log")) + sorted(log_dir.glob("*.txt")):
        if only_file and f.name != only_file:
            continue
        if login and ("_%s_" % login) not in f.name:
            continue
        try:
            size = f.stat().st_size
            start = offsets.get(str(f), 0)
            if size < start:
                start = 0                                       # the file was replaced
            with f.open("r", encoding="utf-8", errors="replace") as fh:
                fh.seek(start)
                new = fh.read()
                offsets[str(f)] = fh.tell()
        except OSError:
            continue
        for line in new.splitlines():
            rec = parse_logged_line(line)
            if rec and (not login or rec["login"] == login):
                rec.update(file=f.name, read_utc_ms=int(time.time() * 1000))
                with out_path.open("a", encoding="utf-8") as out:
                    out.write(json.dumps(rec) + "\n")
                written += 1
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["status", "tail"])
    ap.add_argument("--monitor-dir", default=str(MONITOR))
    ap.add_argument("--takion-log-dir")
    ap.add_argument("--once", action="store_true", help="tail: read once and stop")
    ap.add_argument("--login", help="tail: only this login (for example JSUH); other logins' files are not read")
    ap.add_argument("--file", help="tail: only this log file name")
    a = ap.parse_args(argv)
    mon = Path(a.monitor_dir)
    if a.mode == "status":
        snap = read_snapshot(mon / "takion_snapshot.json")
        env = environment_of(snap)
        print("environment : %s%s" % (env, "" if snap else "  (no fresh snapshot: is the extension loaded and Takion logged on?)"))
        last = last_session_line(mon / "takion_session.jsonl")
        if last:
            ss = last.get("session", {})
            print("last session line #%s %s: user_md_mask=%s (%s) ext_md_mask=%s (%s)" % (
                last.get("n"), last.get("event"), ss.get("user_md_mask"), ss.get("user_md_mask_hex"), ss.get("ext_md_mask"), ss.get("ext_md_mask_hex")))
            print("  user_l1=%s extension_l1=%s extension_print=%s" % (ss.get("user_l1"), ss.get("extension_l1"), ss.get("extension_print")))
        return 0 if env == "LIVE" else 3
    if not a.takion_log_dir:
        print("tail needs --takion-log-dir (the folder where Takion writes its own log)"); return 2
    offsets: dict = {}
    out = mon / "md_logged_lines.jsonl"
    while True:
        n = tail_logged_lines(Path(a.takion_log_dir), out, offsets, a.login, a.file)
        if n:
            print("copied %d LOGGED to MarketData line(s) to %s" % (n, out))
        if a.once:
            return 0
        time.sleep(2.0)


if __name__ == "__main__":
    sys.exit(main())
