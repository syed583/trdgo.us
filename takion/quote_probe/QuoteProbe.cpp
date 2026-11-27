// TakionQuoteProbe: market data only, for a REAL account. By construction it has no configuration, no
// command channel, no network and no use of any trading object. It subscribes to ONE symbol the way the
// vendor sample does and appends one text line a second to quote_probe.txt next to the DLL.
// tests: verify_readonly.py refuses the build if a trading or network name appears here or in the imports.
#define VC_EXTRALEAN
#include <afxwin.h>
#include <afxext.h>
#include <afxcmn.h>
#include <afxdtctl.h>
#include <afxtempl.h>
#include <ConnectionApi.h>   // only for the ReceiverHeaderVersion constant the loader asks for
#include <TakionDataApi.h>
#include <TakionGui.h>
#include <fstream>
#include <sstream>
#include <iomanip>
#include "../dll_bridge/QuoteRules.h"

static CWinApp app;
static const char* const kSymbol = "AMZN";
static const ULONGLONG kMaxAgeMs = 15000;
static const unsigned int kMaxLines = 600;          // stops writing after about ten minutes
static std::string outputPath;
static UINT_PTR timer = 0;
static DWORD ownerThread = 0;
static Security* followed = nullptr;
static unsigned int bid = 0, ask = 0, last = 0, rawBid = 0, rawAsk = 0, lines = 0;
static unsigned long long messages = 0, validQuotes = 0, lockBusy = 0;
static ULONGLONG validTick = 0, messageTick = 0;

static long double Dollars(const Price& p) { return static_cast<long double>(p.GetDollars()) + static_cast<long double>(p.GetDollarFraction()) / Price::divider; }

class ProbeObserver : public Observer {
    void Notify(const Message* message, const Observable*, const Message*) override {
        try {
        if (GetCurrentThreadId() != ownerThread || !followed || !message || message->m_type != TM_STOCK_UPDATE_LEVEL1) return;
        ++messages; messageTick = GetTickCount64();
        if (!followed->LockInquiryLevel1()) { ++lockBusy; return; }
        rawBid = followed->GetL1Bid(); rawAsk = followed->GetL1Ask();
        const unsigned int print = followed->GetLastNbboPrintPrice();
        followed->UnlockInquiryLevel1();
        if (!quote::Valid(rawBid, rawAsk)) return;
        bid = rawBid; ask = rawAsk; last = print; validTick = messageTick; ++validQuotes;
        } catch (...) {}
    }
};
static ProbeObserver probeObserver;

static std::string Stamp() {
    SYSTEMTIME utc, local; GetSystemTime(&utc); GetLocalTime(&local);
    char text[80];
    sprintf_s(text, "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ local=%02u:%02u:%02u", utc.wYear, utc.wMonth, utc.wDay,
        utc.wHour, utc.wMinute, utc.wSecond, utc.wMilliseconds, local.wHour, local.wMinute, local.wSecond);
    return text;
}
static std::string Age(ULONGLONG tick) { return tick ? std::to_string(GetTickCount64() - tick) : std::string("NEVER"); }
static const char* YesNo(bool v) { return v ? "YES" : "NO"; }
static void Write(const std::string& line) { std::ofstream out(outputPath, std::ios::app); out << Stamp() << " " << line << "\n"; }

static void CALLBACK Tick(HWND, UINT, UINT_PTR, DWORD) {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    try {
        if (GetCurrentThreadId() != ownerThread || lines >= kMaxLines) return;
        if (!followed) {
            Security* stock = TD_ObtainStock(kSymbol, false);
            if (!stock) { ++lines; Write("WAITING|SYMBOL_NOT_AVAILABLE"); return; }
            followed = stock; followed->AddObserver(&probeObserver); followed->Subscribe(); TD_ReleaseStock(followed);
        }
        const bool extensionL1 = followed->isEntitledExtensionL1();
        std::ostringstream s; s << std::fixed << std::setprecision(4) << "QUOTE|" << kSymbol
            << "|mode=" << (TD_IsSimulation() ? "SIMULATION" : "NOT_SIMULATION")
            << "|status=" << quote::Status(extensionL1, messages, validQuotes, validTick, GetTickCount64(), kMaxAgeMs)
            << "|bid=" << Dollars(Price(bid)) << "|ask=" << Dollars(Price(ask)) << "|last=" << Dollars(Price(last))
            << "|validAgeMs=" << Age(validTick) << "|messages=" << messages << "|messageAgeMs=" << Age(messageTick)
            << "|valid=" << validQuotes << "|lockBusy=" << lockBusy << "|rawBid=" << rawBid << "|rawAsk=" << rawAsk
            << "|userL1=" << YesNo(followed->isEntitledL1()) << "|extensionL1=" << YesNo(extensionL1)
            << "|extensionPrint=" << YesNo(followed->isEntitledExtensionPrint())
            << "|mdEntitlements=" << TD_GetMarketDataEntitlements() << "|extEntitlements=" << TD_GetExtMarketDataEntitlements()
            << "|mdConnected=" << YesNo(TD_IsMarketDataConnected()) << "|loaded=" << YesNo(followed->isLoaded());
        ++lines; Write(s.str());
        if (lines == kMaxLines) Write("DONE|line limit reached; remove the extension");
    } catch (...) { lines = kMaxLines; }
}

#define PROBE_EXPORT extern "C"
PROBE_EXPORT unsigned int WINAPI GetExtensionCode() { return ClientExtensionDll::validExtensionCode; }
PROBE_EXPORT unsigned __int64 WINAPI GetExtensionVersion() { return U_VersionStrToNum("1.0.0.0"); }
PROBE_EXPORT unsigned __int64 WINAPI GetExtensionBuildDateTime() { return 0; }
PROBE_EXPORT bool WINAPI ExtensionIsDebug() { return false; }
PROBE_EXPORT const char* WINAPI GetTakionExtensionDescription() { return "Read-only quote probe: market data only"; }
PROBE_EXPORT const char* WINAPI GetTakionExtensionProductName() { return "TakionQuoteProbe"; }
#define VERSION_EXPORT(Name, Prefix, Header) \
PROBE_EXPORT unsigned __int64 WINAPI Get##Name##Version() { return Prefix##_GetModuleVersionNum(); } \
PROBE_EXPORT unsigned __int64 WINAPI Get##Name##HeaderVersion() { return U_VersionStrToNum(Header); }
VERSION_EXPORT(Utils, U, UtilsHeaderVersion)
VERSION_EXPORT(UtilsGui, UGUI, UtilsGuiHeaderVersion)
VERSION_EXPORT(TakionUtils, TU, TakionUtilsHeaderVersion)
VERSION_EXPORT(TakionGui, TGUI, TakionGuiHeaderVersion)
VERSION_EXPORT(TakionData, TD, TakionDataHeaderVersion)
VERSION_EXPORT(TakionLog, TL, TakionLogHeaderVersion)
VERSION_EXPORT(Observer, O, ObserverHeaderVersion)
PROBE_EXPORT unsigned __int64 WINAPI GetReceiverHeaderVersion() { return U_VersionStrToNum(ReceiverHeaderVersion); }

PROBE_EXPORT void WINAPI ExtensionInitialize() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) return;
    try {
        char path[MAX_PATH]; GetModuleFileNameA(AfxGetInstanceHandle(), path, MAX_PATH);
        outputPath = path; outputPath = outputPath.substr(0, outputPath.find_last_of("\\/") + 1) + "quote_probe.txt";
        ownerThread = GetCurrentThreadId();
        // The headers match exactly one runtime build. Any other build: write why, touch nothing.
        if (TD_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") || TGUI_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") ||
            TU_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.128")) { Write("REFUSED|this Takion build is not 1.0.8.129; nothing was subscribed"); return; }
        lines = 0; messages = validQuotes = lockBusy = 0; validTick = messageTick = 0; bid = ask = last = rawBid = rawAsk = 0;
        Write("STARTED|read-only quote probe|symbol=AMZN");
        timer = SetTimer(nullptr, 0, 1000, Tick);
    } catch (...) {}
}
PROBE_EXPORT void WINAPI ExtensionTerminate() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) KillTimer(nullptr, timer); timer = 0;
    if (followed) { followed->RemoveObserver(&probeObserver); followed = nullptr; Write("STOPPED"); }
}
