// TakionMonitor: READ ONLY. Quotes for the chosen symbols, the account's order-size limits and its open positions,
// written to takion_snapshot.json next to the DLL twice a second. It has no command channel and no network, and it
// calls nothing that trades. verify_monitor.py refuses the build if a trading or network name appears.
// Version 1.1: it also reports the SESSION (TD_IsSimulation: LIVE or SIMULATION, the market-data masks, the user and
// extension L1 / print entitlements) in the snapshot, and appends one line to takion_session.jsonl at the first
// snapshot after logon and whenever any of those facts change. An outside process reads both files; this DLL sends
// nothing anywhere and has no order code. SDK names, all from the 1.0.8.129 headers: TD_IsSimulation (TakionDataApi.h),
// TD_GetMarketDataEntitlements, TD_GetExtMarketDataEntitlements, TD_GetAdminObservable, TM_ENTITLEMENTS_CHANGED,
// TM_EXT_ENTITLEMENTS_CHANGED; TU_IsLevel1QuotesEntitled, TU_IsPrintsEntitled, TU_IsExtensionLevel1QuotesEntitled,
// TU_IsExtensionPrintsEntitled (TakionUtilsApi.h); Security::isEntitledL1, isEntitledExtensionL1, isEntitledExtensionPrint.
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
#include <string>
#include <vector>
#include <memory>
#include <cctype>

static CWinApp app;
static const size_t kMaxChosen = 25;
static const size_t kMaxFollowed = 25;       // chosen symbols plus symbols with an open position
static std::string directory;
static UINT_PTR timer = 0;
static DWORD ownerThread = 0;

static long double Dollars(const Price& p) { return static_cast<long double>(p.GetDollars()) + static_cast<long double>(p.GetDollarFraction()) / Price::divider; }

class Followed : public Observer {
public:
    std::string symbol;
    Security* stock = nullptr;
    bool chosen = false;
    unsigned int bid = 0, ask = 0;
    ULONGLONG validTick = 0;
    void Notify(const Message* message, const Observable*, const Message*) override {
        try {
            if (GetCurrentThreadId() != ownerThread || !stock || !message || message->m_type != TM_STOCK_UPDATE_LEVEL1) return;
            if (!stock->LockInquiryLevel1()) return;
            const unsigned int b = stock->GetL1Bid(), a = stock->GetL1Ask();
            stock->UnlockInquiryLevel1();
            // Both sides present and not crossed (the same rule as QuoteRules.h, written out here).
            if (!b || !a || a < b) return;
            bid = b; ask = a; validTick = GetTickCount64();
        } catch (...) {}
    }
};
static std::vector<std::unique_ptr<Followed>> followed;

// ---- the session: what Takion says about this login, read once per change and logged (read only)
static volatile LONG entitlementsChanged = 0;        // set from any thread by the admin observer, read on the owner thread
class AdminWatch : public Observer {
public:
    void Notify(const Message* message, const Observable*, const Message*) override {
        if (message && (message->m_type == TM_ENTITLEMENTS_CHANGED || message->m_type == TM_EXT_ENTITLEMENTS_CHANGED))
            InterlockedExchange(&entitlementsChanged, message->m_type == TM_EXT_ENTITLEMENTS_CHANGED ? 2 : 1);
    }
};
static AdminWatch adminWatch;
static bool adminWatched = false;

struct SessionFacts {
    bool haveAccount = false, simulation = false, mdConnected = false;
    unsigned long long userMask = 0, extMask = 0;
    bool userL1Nasdaq = false, userL1Other = false, extL1Nasdaq = false, extL1Other = false;
    bool userPrintNasdaq = false, userPrintOther = false, extPrintNasdaq = false, extPrintOther = false;
    std::string account;
    // "UNKNOWN" until an account is logged on, then exactly what TD_IsSimulation says: never a guess.
    const char* Environment() const { return !haveAccount ? "UNKNOWN" : (simulation ? "SIMULATION" : "LIVE"); }
    std::string Key() const {
        std::ostringstream k;
        k << haveAccount << simulation << mdConnected << userMask << '/' << extMask << '/' << userL1Nasdaq << userL1Other
          << extL1Nasdaq << extL1Other << userPrintNasdaq << userPrintOther << extPrintNasdaq << extPrintOther << account;
        return k.str();
    }
};
static const char* B(bool v);
static SessionFacts ReadSession(Account* account) {
    SessionFacts f;
    f.haveAccount = account != nullptr;
    if (account) { const std::string id = account->GetId(); f.account = "******" + (id.size() >= 2 ? id.substr(id.size() - 2) : std::string()); }
    f.simulation = TD_IsSimulation();
    f.mdConnected = TD_IsMarketDataConnected();
    f.userMask = TD_GetMarketDataEntitlements();
    f.extMask = TD_GetExtMarketDataEntitlements();
    f.userL1Nasdaq = TU_IsLevel1QuotesEntitled(true);          f.userL1Other = TU_IsLevel1QuotesEntitled(false);
    f.extL1Nasdaq = TU_IsExtensionLevel1QuotesEntitled(true);  f.extL1Other = TU_IsExtensionLevel1QuotesEntitled(false);
    f.userPrintNasdaq = TU_IsPrintsEntitled(true);             f.userPrintOther = TU_IsPrintsEntitled(false);
    f.extPrintNasdaq = TU_IsExtensionPrintsEntitled(true);     f.extPrintOther = TU_IsExtensionPrintsEntitled(false);
    return f;
}
static std::string Hex(unsigned long long v) { std::ostringstream h; h << "0x" << std::hex << std::uppercase << v; return h.str(); }
// The same facts, as one JSON object. Masks are written in full, as decimal numbers and as hex.
static std::string SessionJson(const SessionFacts& f) {
    std::ostringstream s;
    s << "{\"environment\":\"" << f.Environment() << "\",\"simulation\":" << (f.haveAccount ? B(f.simulation) : "null")
      << ",\"md_connected\":" << B(f.mdConnected) << ",\"account\":" << (f.haveAccount ? "\"" + f.account + "\"" : std::string("null"))
      << ",\"user_md_mask\":" << f.userMask << ",\"user_md_mask_hex\":\"" << Hex(f.userMask) << "\""
      << ",\"ext_md_mask\":" << f.extMask << ",\"ext_md_mask_hex\":\"" << Hex(f.extMask) << "\""
      << ",\"user_l1\":{\"nasdaq\":" << B(f.userL1Nasdaq) << ",\"other\":" << B(f.userL1Other) << "}"
      << ",\"extension_l1\":{\"nasdaq\":" << B(f.extL1Nasdaq) << ",\"other\":" << B(f.extL1Other) << "}"
      << ",\"user_print\":{\"nasdaq\":" << B(f.userPrintNasdaq) << ",\"other\":" << B(f.userPrintOther) << "}"
      << ",\"extension_print\":{\"nasdaq\":" << B(f.extPrintNasdaq) << ",\"other\":" << B(f.extPrintOther) << "}}";
    return s.str();
}
static std::string lastSessionKey;
static unsigned long sessionLine = 0;
static unsigned long long UtcMs();
static void LogSession(const char* event, const SessionFacts& f) {
    std::ofstream out(directory + "takion_session.jsonl", std::ios::app);
    out << "{\"v\":1,\"n\":" << ++sessionLine << ",\"utc_ms\":" << UtcMs() << ",\"event\":\"" << event << "\",\"session\":" << SessionJson(f) << "}\n";
}

static bool SymbolText(const std::string& s) {
    if (s.empty() || s.size() > 8 || !isupper((unsigned char)s[0])) return false;
    for (char c : s) if (!isupper((unsigned char)c) && !isdigit((unsigned char)c) && c != '.') return false;
    return true;
}
static Followed* Follow(const std::string& symbol, bool chosen) {
    for (auto& f : followed) if (f->symbol == symbol) return f.get();
    if (followed.size() >= kMaxFollowed || !SymbolText(symbol)) return nullptr;
    Security* stock = TD_ObtainStock(symbol.c_str(), false);
    if (!stock) return nullptr;
    followed.emplace_back(new Followed());
    Followed* f = followed.back().get();
    f->symbol = symbol; f->stock = stock; f->chosen = chosen;
    stock->AddObserver(f); stock->Subscribe(); TD_ReleaseStock(stock);
    return f;
}
static std::vector<std::string> Chosen() {
    char buffer[512] = {};
    GetPrivateProfileStringA("monitor", "symbols", "", buffer, sizeof(buffer), (directory + "monitor.ini").c_str());
    std::vector<std::string> out; std::string item;
    for (const char* p = buffer; ; ++p) {
        if (*p && *p != ',' && *p != ' ') { item += (char)toupper((unsigned char)*p); continue; }
        if (!item.empty() && out.size() < kMaxChosen && SymbolText(item)) out.push_back(item);
        item.clear();
        if (!*p) break;
    }
    return out;
}
static const char* B(bool v) { return v ? "true" : "false"; }
static unsigned long long UtcMs() {
    FILETIME ft; GetSystemTimeAsFileTime(&ft);
    return ((((unsigned long long)ft.dwHighDateTime) << 32 | ft.dwLowDateTime) - 116444736000000000ULL) / 10000ULL;
}
// Letters, digits and spaces only, so a name can never break the JSON.
static std::string Plain(const char* text) {
    std::string out;
    for (const char* p = text; p && *p && out.size() < 24; ++p) if (isalnum((unsigned char)*p) || *p == ' ') out += *p;
    return out;
}
static void WriteQuote(std::ostringstream& s, const Followed* f) {
    if (!f || !f->validTick) { s << "\"bid\":null,\"ask\":null,\"quote_age_ms\":null"; return; }
    const unsigned long long age = GetTickCount64() - f->validTick;
    s << "\"bid\":" << Dollars(Price(f->bid)) << ",\"ask\":" << Dollars(Price(f->ask)) << ",\"quote_age_ms\":" << age
      << ",\"quote_utc_ms\":" << (UtcMs() - age);
}

struct Held { std::string symbol; int shares; long double average; };

static void WriteSnapshot() {
    const unsigned long long utcMs = UtcMs();
    Account* account = TD_GetCurrentAccount();
    const SessionFacts session = ReadSession(account);
    // First snapshot after load or logon, any change in the facts, and every entitlement message from Takion: one log line each.
    const LONG changed = InterlockedExchange(&entitlementsChanged, 0);
    if (changed) LogSession(changed == 2 ? "ext_entitlements_changed" : "entitlements_changed", session);
    if (session.Key() != lastSessionKey) { LogSession(lastSessionKey.empty() ? "first_snapshot" : "session_changed", session); lastSessionKey = session.Key(); }
    std::vector<Held> held; bool readable = false;
    if (account && account->LockInquiry()) {
        // All three status bits (as the vendor sample builds them); flat rows are dropped by the size test below.
        const unsigned int statuses = (1u << TU_POSITION_STATUS_FLAT) | (1u << TU_POSITION_STATUS_LONG) | (1u << TU_POSITION_STATUS_SHORT);
        TakionIterator* iterator = account->CreatePositionIterator(statuses);
        if (iterator) {
            iterator->Reset();
            while (Position* position = TU_GetNextPosition(iterator)) {
                const int size = position->GetSize();
                if (size) held.push_back(Held{ position->GetSymbol(), size, Dollars(position->GetAveragePrice()) });
            }
            delete iterator; readable = true;
        }
        account->UnlockInquiry();
    }
    const std::vector<std::string> chosen = Chosen();
    for (const auto& symbol : chosen) Follow(symbol, true);
    for (const auto& h : held) Follow(h.symbol, false);

    bool entitled = true, any = false;
    std::ostringstream s; s << std::fixed << std::setprecision(4);
    std::string masked = "null";
    if (account) { const std::string id = account->GetId(); masked = "\"******" + (id.size() >= 2 ? id.substr(id.size() - 2) : std::string()) + "\""; }
    s << "{\"v\":1,\"utc_ms\":" << utcMs << ",\"account\":" << masked << ",\"simulation\":" << B(TD_IsSimulation())
      << ",\"environment\":\"" << session.Environment() << "\",\"session\":" << SessionJson(session)
      << ",\"md_connected\":" << B(TD_IsMarketDataConnected()) << ",\"positions_readable\":" << B(readable) << ",\"limits\":";
    // Exactly what Takion reports for the account; 0 means Takion gave no value.
    if (account) s << "{\"max_order_size\":" << account->GetMaxOrderSize() << ",\"max_open_positions\":" << account->GetMaxOpenPositions()
                   << ",\"max_pos_pending_orders\":" << account->GetMaxPosPendingOrder() << ",\"day_max_pos_shares\":" << account->GetDayMaxPosShares() << "}";
    else s << "null";
    s << ",\"symbols\":[";
    bool first = true;
    for (const auto& symbol : chosen) {
        Followed* f = Follow(symbol, true);
        if (!f) continue;
        any = true; if (!f->stock->isEntitledExtensionL1()) entitled = false;
        s << (first ? "" : ",") << "{\"symbol\":\"" << symbol << "\","; first = false;
        WriteQuote(s, f);
        s << ",\"exchange\":\"" << Plain(f->stock->GetPrimaryExchangeName()) << "\"";
        s << ",\"user_l1\":" << B(f->stock->isEntitledL1()) << ",\"extension_l1\":" << B(f->stock->isEntitledExtensionL1())
          << ",\"extension_print\":" << B(f->stock->isEntitledExtensionPrint());
        s << ",\"round_lot\":" << f->stock->GetRoundLot() << ",\"round_lots_only\":" << B(f->stock->isRoundLotsOnly()) << "}";
    }
    s << "],\"positions\":[";
    first = true;
    for (const auto& h : held) {
        if (!SymbolText(h.symbol)) { continue; }
        s << (first ? "" : ",") << "{\"symbol\":\"" << h.symbol << "\",\"shares\":" << h.shares << ",\"avg_price\":" << h.average << ","; first = false;
        WriteQuote(s, Follow(h.symbol, false));
        s << "}";
    }
    s << "],\"extension_entitled\":" << (any ? B(entitled) : "null") << "}";
    const std::string temp = directory + "takion_snapshot.tmp", target = directory + "takion_snapshot.json";
    { std::ofstream out(temp, std::ios::trunc); out << s.str(); }
    MoveFileExA(temp.c_str(), target.c_str(), MOVEFILE_REPLACE_EXISTING);   // a reader holding the file: next tick
}

static void CALLBACK Tick(HWND, UINT, UINT_PTR, DWORD) {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    try { if (GetCurrentThreadId() == ownerThread) WriteSnapshot(); } catch (...) {}
}

#define MONITOR_EXPORT extern "C"
MONITOR_EXPORT unsigned int WINAPI GetExtensionCode() { return ClientExtensionDll::validExtensionCode; }
MONITOR_EXPORT unsigned __int64 WINAPI GetExtensionVersion() { return U_VersionStrToNum("1.1.0.0"); }
MONITOR_EXPORT unsigned __int64 WINAPI GetExtensionBuildDateTime() { return 0; }
MONITOR_EXPORT bool WINAPI ExtensionIsDebug() { return false; }
MONITOR_EXPORT const char* WINAPI GetTakionExtensionDescription() { return "Read-only monitor: quotes, size limits, positions, session and entitlements"; }
MONITOR_EXPORT const char* WINAPI GetTakionExtensionProductName() { return "TakionMonitor"; }
#define VERSION_EXPORT(Name, Prefix, Header) \
MONITOR_EXPORT unsigned __int64 WINAPI Get##Name##Version() { return Prefix##_GetModuleVersionNum(); } \
MONITOR_EXPORT unsigned __int64 WINAPI Get##Name##HeaderVersion() { return U_VersionStrToNum(Header); }
VERSION_EXPORT(Utils, U, UtilsHeaderVersion)
VERSION_EXPORT(UtilsGui, UGUI, UtilsGuiHeaderVersion)
VERSION_EXPORT(TakionUtils, TU, TakionUtilsHeaderVersion)
VERSION_EXPORT(TakionGui, TGUI, TakionGuiHeaderVersion)
VERSION_EXPORT(TakionData, TD, TakionDataHeaderVersion)
VERSION_EXPORT(TakionLog, TL, TakionLogHeaderVersion)
VERSION_EXPORT(Observer, O, ObserverHeaderVersion)
MONITOR_EXPORT unsigned __int64 WINAPI GetReceiverHeaderVersion() { return U_VersionStrToNum(ReceiverHeaderVersion); }

MONITOR_EXPORT void WINAPI ExtensionInitialize() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) return;
    try {
        char path[MAX_PATH]; GetModuleFileNameA(AfxGetInstanceHandle(), path, MAX_PATH);
        directory = path; directory = directory.substr(0, directory.find_last_of("\\/") + 1);
        ownerThread = GetCurrentThreadId();
        // The headers match exactly one runtime build. Any other build: touch nothing.
        if (TD_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") || TGUI_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") ||
            TU_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.128")) return;
        TD_GetAdminObservable().AddObserver(&adminWatch); adminWatched = true;
        timer = SetTimer(nullptr, 0, 500, Tick);
    } catch (...) {}
}
MONITOR_EXPORT void WINAPI ExtensionTerminate() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) KillTimer(nullptr, timer); timer = 0;
    if (adminWatched) { TD_GetAdminObservable().RemoveObserver(&adminWatch); adminWatched = false; }
    for (auto& f : followed) if (f->stock) { f->stock->RemoveObserver(f.get()); f->stock = nullptr; }
    followed.clear();
}
