"""Symbols that exist ONLY in the paper book and the boards. They must never reach a real account.

One named set, honoured by every order path that imports it: the owner's MT5 engine, every copy-trading user's MT5
account and the users' symbol mapping. It is separate from the owner's MT5 exclusion list (mt5_autotrade.DEFAULT_EXCLUDED),
which is the owner's own list for the owner's own account; both checks stay. The paper book, the boards and the feed
do not read this set, so they keep including these symbols.

Tickers confirmed by the owner on 2026-12-07: HPE, SNDK, CRMD, RKLB, CRWV, FTNT, OZK.
"""
from __future__ import annotations

import logging
from typing import Optional

_log = logging.getLogger("paper_only")

PAPER_ONLY_SYMBOLS = frozenset({"HPE", "SNDK", "CRMD", "RKLB", "CRWV", "FTNT", "OZK"})


def is_paper_only(symbol: Optional[str]) -> bool:
    return (symbol or "").upper().strip() in PAPER_ONLY_SYMBOLS


def skip_note(symbol: Optional[str], where: str) -> str:
    """The one log line and reason text used everywhere a symbol is skipped for this reason."""
    s = (symbol or "").upper().strip()
    _log.info("paper-only symbol %s skipped at %s: it is traded in the paper book only", s, where)
    return "PAPER_ONLY: %s is traded in the paper book only" % s
