"""Refuse the monitor build if it could trade or open a connection. Unlike the quote probe it may READ the account
and its positions; everything that sends, changes or removes an order stays banned.

    python verify_monitor.py                  check the source
    python verify_monitor.py <dll> <runtime>  also name and check every import of the built DLL
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quote_probe"))
import verify_readonly as gate  # noqa: E402

# the file-replace flag of the snapshot write, nothing to do with orders
gate.ALLOWED = ["TD_IsMarketDataConnected()", "MOVEFILE_REPLACE_EXISTING"]
gate.SOURCES = [HERE / "TakionMonitor.cpp"]
gate.BANNED_SOURCE = (r"(Send\w*Order|Cancel|Replace|NewOrder|Execution\b|Destination|Routing|armed|socket|winsock|WSA|"
                      r"connect\(|CustomEntitlements|PostMessage|SendMessage|keybd_event|SendInput|CreateProcess|WinExec|"
                      r"CloseOut|Flatten|SetSymbolInCommandTool|WritePrivateProfile)")
gate.BANNED_IMPORT = (r"(Send\w*Order|Cancel|Replace|NewOrder|CustomEntitlements|SendInput|keybd_event|CreateProcess|"
                      r"WinExec|Flatten)")

if __name__ == "__main__":
    sys.exit(gate.main())
