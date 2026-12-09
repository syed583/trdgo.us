// TakionDestinations: READ ONLY. Lists the destinations and routings THIS Takion login is given by the server, with
// each destination's mnemonic flag, expiration / IOC / extended support and what GetExpirationTif turns GTD and IOC
// into, and writes takion_destinations.json next to the DLL every 30 seconds. It has no command channel, no network,
// and calls nothing that sends, changes or removes an order. verify_destinations.py refuses the build otherwise.
// SDK names, all from the 1.0.8.129 headers: TD_CreateDestinationIterator, TD_GetNextDestination,
// TD_CreateDestinationRoutingPairIterator, TD_GetNextDestinationRoutingPair, TD_GetDestinationNsdq/Nyse/Arca,
// TD_IsSimulation (TakionDataApi.h); Destination::GetMainName, GetId, isBorrow, HasMnemonic, GetSupportExpiration,
// GetSupportIoc, GetSupportTifExtended, GetExpirationTif, GetRoutingMap, GetProActiveReplacement,
// GetNoRoutingReplacement; DestinationRouting::GetName, GetId, GetSubType, GetNumericName, GetLongName (TakionUtilsApi.h).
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
#include <string>
#include <cctype>

static CWinApp app;
static std::string directory;
static UINT_PTR timer = 0;
static DWORD ownerThread = 0;

static const char* B(bool v) { return v ? "true" : "false"; }
static std::string Plain(const char* text) {
    std::string s;
    for (const char* p = text ? text : ""; *p && s.size() < 64; ++p) if (std::isprint(static_cast<unsigned char>(*p)) && *p != '"' && *p != '\\') s += *p;
    return s;
}
static std::string Tif(char t) { return std::string("\"") + (std::isprint(static_cast<unsigned char>(t)) ? std::string(1, t) : std::string("?")) + "\""; }
static unsigned long long UtcMs() {
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u; u.LowPart = ft.dwLowDateTime; u.HighPart = ft.dwHighDateTime;
    return (u.QuadPart - 116444736000000000ULL) / 10000ULL;
}
static void Way(std::ostringstream& s, const char* key, const DestinationRouting* r) {
    s << ",\"" << key << "\":";
    if (!r) { s << "null"; return; }
    s << "{\"name\":\"" << Plain(r->GetNameStr()) << "\",\"id\":" << r->GetId() << ",\"sub_type\":" << r->GetSubType()
      << ",\"numeric_name\":" << r->GetNumericName() << ",\"long_name\":\"" << Plain(r->GetLongNameStr()) << "\"}";
}
static void One(std::ostringstream& s, const Destination* d) {
    s << "{\"name\":\"" << Plain(d->GetMainName()) << "\",\"id\":" << d->GetId() << ",\"main_numeric_name\":" << d->GetMainNumericName()
      << ",\"borrow\":" << B(d->isBorrow()) << ",\"has_mnemonic\":" << static_cast<int>(d->HasMnemonic())
      << ",\"support_expiration\":" << static_cast<int>(d->GetSupportExpiration()) << ",\"support_ioc\":" << static_cast<int>(d->GetSupportIoc())
      << ",\"support_tif_extended\":" << static_cast<int>(d->GetSupportTifExtended())
      << ",\"gtd_becomes\":" << Tif(d->GetExpirationTif(TIF_GTD)) << ",\"ioc_becomes\":" << Tif(d->GetExpirationTif(TIF_IOC));
    Way(s, "proactive", d->GetProActiveReplacement());
    Way(s, "no_routing", d->GetNoRoutingReplacement());
    s << ",\"routings\":[";
    bool first = true;
    for (const auto& kv : d->GetRoutingMap()) {
        const DestinationRouting* r = kv.second;
        if (!r) continue;
        s << (first ? "" : ",") << "{\"name\":\"" << Plain(r->GetNameStr()) << "\",\"id\":" << r->GetId() << ",\"sub_type\":" << r->GetSubType()
          << ",\"numeric_name\":" << r->GetNumericName() << ",\"long_name\":\"" << Plain(r->GetLongNameStr()) << "\"}";
        first = false;
    }
    s << "]}";
}
static void Named(std::ostringstream& s, const char* key, const Destination* d) {
    s << ",\"" << key << "\":" << (d ? "\"" + Plain(d->GetMainName()) + "\"" : std::string("null"));
}

static void WriteReport() {
    std::ostringstream s;
    s << "{\"v\":1,\"utc_ms\":" << UtcMs() << ",\"simulation\":" << B(TD_IsSimulation())
      << ",\"environment\":\"" << (TD_IsSimulation() ? "SIMULATION" : "LIVE") << "\"";
    Named(s, "nasdaq_default", TD_GetDestinationNsdq());
    Named(s, "nyse_default", TD_GetDestinationNyse());
    Named(s, "arca_default", TD_GetDestinationArca());
    s << ",\"destinations\":[";
    unsigned int count = 0;
    if (TakionIterator* it = TD_CreateDestinationIterator()) {
        it->Reset();
        while (const Destination* d = TD_GetNextDestination(it)) { if (count++) s << ","; One(s, d); }
        delete it;
    }
    s << "],\"destination_count\":" << count << ",\"pairs\":[";
    unsigned int pairs = 0;
    if (TakionIterator* it = TD_CreateDestinationRoutingPairIterator()) {
        it->Reset();
        while (const DestinationRoutingPair* p = TD_GetNextDestinationRoutingPair(it)) {
            const Destination* d = p->GetDestination(); const DestinationRouting* r = p->GetRouting();
            if (!d || !r) continue;
            s << (pairs++ ? "," : "") << "{\"destination\":\"" << Plain(d->GetMainName()) << "\",\"routing\":\"" << Plain(r->GetNameStr())
              << "\",\"id\":" << r->GetId() << ",\"sub_type\":" << r->GetSubType() << "}";
        }
        delete it;
    }
    s << "],\"pair_count\":" << pairs << "}";
    const std::string temp = directory + "takion_destinations.tmp", target = directory + "takion_destinations.json";
    { std::ofstream out(temp, std::ios::trunc); out << s.str(); }
    MoveFileExA(temp.c_str(), target.c_str(), MOVEFILE_REPLACE_EXISTING);
}

static void CALLBACK Tick(HWND, UINT, UINT_PTR, DWORD) {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    try { if (GetCurrentThreadId() == ownerThread) WriteReport(); } catch (...) {}
}

#define DEST_EXPORT extern "C"
DEST_EXPORT unsigned int WINAPI GetExtensionCode() { return ClientExtensionDll::validExtensionCode; }
DEST_EXPORT unsigned __int64 WINAPI GetExtensionVersion() { return U_VersionStrToNum("1.0.0.0"); }
DEST_EXPORT unsigned __int64 WINAPI GetExtensionBuildDateTime() { return 0; }
DEST_EXPORT bool WINAPI ExtensionIsDebug() { return false; }
DEST_EXPORT const char* WINAPI GetTakionExtensionDescription() { return "Read-only report: destinations and routings of this login"; }
DEST_EXPORT const char* WINAPI GetTakionExtensionProductName() { return "TakionDestinations"; }
#define VERSION_EXPORT(Name, Prefix, Header) \
DEST_EXPORT unsigned __int64 WINAPI Get##Name##Version() { return Prefix##_GetModuleVersionNum(); } \
DEST_EXPORT unsigned __int64 WINAPI Get##Name##HeaderVersion() { return U_VersionStrToNum(Header); }
VERSION_EXPORT(Utils, U, UtilsHeaderVersion)
VERSION_EXPORT(UtilsGui, UGUI, UtilsGuiHeaderVersion)
VERSION_EXPORT(TakionUtils, TU, TakionUtilsHeaderVersion)
VERSION_EXPORT(TakionGui, TGUI, TakionGuiHeaderVersion)
VERSION_EXPORT(TakionData, TD, TakionDataHeaderVersion)
VERSION_EXPORT(TakionLog, TL, TakionLogHeaderVersion)
VERSION_EXPORT(Observer, O, ObserverHeaderVersion)
DEST_EXPORT unsigned __int64 WINAPI GetReceiverHeaderVersion() { return U_VersionStrToNum(ReceiverHeaderVersion); }

DEST_EXPORT void WINAPI ExtensionInitialize() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) return;
    try {
        char path[MAX_PATH]; GetModuleFileNameA(AfxGetInstanceHandle(), path, MAX_PATH);
        directory = path; directory = directory.substr(0, directory.find_last_of("\\/") + 1);
        ownerThread = GetCurrentThreadId();
        // The headers match exactly one runtime build. Any other build: touch nothing.
        if (TD_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") || TGUI_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") ||
            TU_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.128")) return;
        timer = SetTimer(nullptr, 0, 30000, Tick);
    } catch (...) {}
}
DEST_EXPORT void WINAPI ExtensionTerminate() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) KillTimer(nullptr, timer); timer = 0;
}
