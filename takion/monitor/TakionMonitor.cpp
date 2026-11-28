// TakionMonitor: READ ONLY. Quotes for the chosen symbols, the account's order-size limits and its open positions,
// written to takion_snapshot.json next to the DLL twice a second. It has no command channel and no network, and it
// calls nothing that trades. verify_monitor.py refuses the build if a trading or network name appears.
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
MONITOR_EXPORT unsigned __int64 WINAPI GetExtensionVersion() { return U_VersionStrToNum("1.0.0.0"); }
MONITOR_EXPORT unsigned __int64 WINAPI GetExtensionBuildDateTime() { return 0; }
MONITOR_EXPORT bool WINAPI ExtensionIsDebug() { return false; }
MONITOR_EXPORT const char* WINAPI GetTakionExtensionDescription() { return "Read-only monitor: quotes, size limits, positions"; }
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
        timer = SetTimer(nullptr, 0, 500, Tick);
    } catch (...) {}
}
MONITOR_EXPORT void WINAPI ExtensionTerminate() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer) KillTimer(nullptr, timer); timer = 0;
    for (auto& f : followed) if (f->stock) { f->stock->RemoveObserver(f.get()); f->stock = nullptr; }
    followed.clear();
}
