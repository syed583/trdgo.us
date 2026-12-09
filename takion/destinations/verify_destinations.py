"""Refuse the destinations report build if it could trade or open a connection. It may READ destinations and
routings (names the monitor gate bans); everything that sends, changes or removes an order stays banned.

    python verify_destinations.py                  check the source
    python verify_destinations.py <dll> <runtime>  also name and check every import of the built DLL
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quote_probe"))
import verify_readonly as gate  # noqa: E402

# GetProActiveReplacement / GetNoRoutingReplacement are getters of a routing, not an order replace
gate.ALLOWED = ["MOVEFILE_REPLACE_EXISTING", "GetProActiveReplacement", "GetNoRoutingReplacement"]
gate.SANITY_IMPORT = "TD_GetNextDestination"
gate.SOURCES = [HERE / "TakionDestinations.cpp"]
gate.BANNED_SOURCE = (r"(Send\w*Order|Cancel|Replace|NewOrder|Execution\b|Position|Account|armed|socket|winsock|WSA|"
                      r"connect\(|CustomEntitlements|PostMessage|SendMessage|keybd_event|SendInput|CreateProcess|WinExec|"
                      r"CloseOut|Flatten|SetSymbolInCommandTool|WritePrivateProfile|Mnemonic\s*=)")
gate.BANNED_IMPORT = (r"(Send\w*Order|Cancel|Replace|NewOrder|CustomEntitlements|SendInput|keybd_event|CreateProcess|"
                      r"WinExec|Flatten)")

if __name__ == "__main__":
    sys.exit(gate.main())
