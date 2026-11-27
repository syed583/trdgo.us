"""Show the Takion mapping and positions on this laptop, from the monitor extension's snapshot. Reads one file and
prints; sends nothing anywhere.

    python view.py --qty 10            refresh every second (Ctrl+C to stop)
    python view.py --qty 20 --once

Symbols come from bin\\monitor.ini (the same file the extension reads).
"""
from __future__ import annotations

import argparse
import configparser
import json
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "backend"))
import takion_core as core  # noqa: E402


def chosen(folder: Path) -> list[str]:
    ini = configparser.ConfigParser()
    ini.read(folder / "monitor.ini")
    raw = ini.get("monitor", "symbols", fallback="")
    return [s.strip().upper() for s in raw.replace(" ", ",").split(",") if s.strip()][: core.MAX_SYMBOLS]


def load(path: Path, now_ms: float):
    """(snapshot, held_ms) or (None, None)."""
    try:
        snap = json.loads(path.read_text(encoding="utf-8"))
        return snap, max(0.0, now_ms - float(snap["utc_ms"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None, None


def render(symbols: list[str], qty: int, snap, held) -> str:
    state, why = core.feed_state(snap, held)
    out = ["%s  Takion: %s (%s)  account %s  simulation flag %s" % (
        datetime.now().strftime("%H:%M:%S"), state, why, (snap or {}).get("account"), (snap or {}).get("simulation")),
        "limits as Takion reports them (0 = no value): %s" % json.dumps((snap or {}).get("limits"))]
    for r in core.mapping_view(symbols, qty, snap, held):
        quote = "bid %.2f ask %.2f (%.1f s)" % (r["bid"], r["ask"], r["quote_age_ms"] / 1000) if r["bid"] else r["quote_note"]
        out.append("%-6s %s | min %s | max %s | round lot %s | %d shares: %s - %s" % (
            r["symbol"], quote, r["min"], r["max"], r["round_lot"], qty, r["fits"], r["message"]))
    if state == "DOWN" or not (snap or {}).get("positions_readable"):
        out.append("positions: cannot be read - check Takion")
    else:
        rows = core.positions_view(snap, held)
        out.append("open positions: %d" % len(rows))
        for p in rows:
            out.append("  %-6s %-5s %d avg %s | P&L %s | %s" % (
                p["symbol"], p["side"], p["shares"], p["avg_price"],
                "--" if p["profit"] is None else "%+.2f (%+.2f%%)" % (p["profit"], p["profit_pct"]), p["note"]))
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--qty", type=int, default=10)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--folder", default=str(HERE / "bin"))
    a = ap.parse_args()
    folder = Path(a.folder)
    symbols = chosen(folder)
    try:
        symbols, qty = core.clean_mapping(symbols, a.qty)
    except ValueError as e:
        print("mapping problem: %s (edit %s)" % (e, folder / "monitor.ini"))
        return 2
    while True:
        snap, held = load(folder / "takion_snapshot.json", time.time() * 1000)
        print(render(symbols, qty, snap, held), flush=True)
        if a.once:
            return 0
        print("-" * 60)
        time.sleep(1)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
