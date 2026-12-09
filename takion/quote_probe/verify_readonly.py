"""Refuse the probe build if it could trade or open a connection.

    python verify_readonly.py                  check the source
    python verify_readonly.py <dll> <runtime>  also name and check every import of the built DLL

Two checks because neither is enough alone: SendOrder is a virtual method (it would not show in the import
table), so the SOURCE is scanned; the import table shows what the linker actually pulled in.
"""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = [HERE / "QuoteProbe.cpp", HERE.parent / "dll_bridge" / "QuoteRules.h"]
BANNED_SOURCE = r"(Order|Cancel|Replace|Account|Position|Execution\b|Destination|Routing|armed|socket|winsock|WSA|" \
                r"connect\(|CustomEntitlements|PostMessage|SendMessage|keybd_event|SendInput|GetPrivateProfile|CreateProcess|WinExec)"
SANITY_IMPORT = "TD_ObtainStock"                       # an import every build must show, proving the list was read
ALLOWED = ["TD_IsMarketDataConnected()"]            # a read of the feed's state
BANNED_IMPORT = r"(Order|Cancel|Replace|Account|Position|Execution|CustomEntitlements|SendInput|keybd_event|CreateProcess|WinExec)"


def check_imports(dll: Path, runtime: Path, bad: list) -> int:
    """Resolve every import of the built DLL to a name (vendor DLLs are imported by ordinal) and judge it.
    Reads files only; loads nothing."""
    sys.path.insert(0, str(HERE.parent / "dll_bridge"))
    from verify_imports import PE
    count, resolved = 0, []
    for module, symbols in PE(dll).imports().items():
        if re.fullmatch(r"(?i)(ws2_32|wsock32|winhttp|wininet)\.dll", module):
            bad.append("imports a network library: " + module)
        vendor = runtime / module
        names = PE(vendor).ordinal_names() if vendor.exists() else {}
        for symbol in symbols:
            if symbol.startswith("#"):
                if not vendor.exists():
                    continue                                   # MFC by ordinal: a Microsoft library
                name = names.get(symbol)
                if name is None:
                    bad.append("%s %s cannot be named, so it cannot be cleared" % (module, symbol))
                    continue
            else:
                name = symbol
            if vendor.exists():
                count += 1
                resolved.append(name)
            if re.search(BANNED_IMPORT, name):
                bad.append("imports %s from %s" % (name[:110], module))
    if not any(SANITY_IMPORT in n for n in resolved):
        bad.append("imports: %s not found, so the import list was not really read" % SANITY_IMPORT)
    return count


def main() -> int:
    bad = []
    for src in SOURCES:
        code = re.sub(r"//[^\n]*", "", src.read_text(encoding="utf-8"))
        for exact in ALLOWED:                                              # exact, harmless names only
            code = code.replace(exact, "")
        for m in re.finditer(BANNED_SOURCE, code, re.IGNORECASE):
            bad.append("source %s: %r" % (src.name, m.group(0)))
    checked = 0
    if len(sys.argv) > 2:
        checked = check_imports(Path(sys.argv[1]), Path(sys.argv[2]), bad)
    for b in bad:
        print("FAIL:", b)
    if bad:
        return 1
    print("PASS: read-only probe - no trading name and no network library (%d vendor imports checked)" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
