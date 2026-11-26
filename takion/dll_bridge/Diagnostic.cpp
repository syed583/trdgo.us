// READ-ONLY runtime diagnostic. Separate translation unit ON PURPOSE:
// this file contains no order, cancel or replace call of any kind, opens no socket,
// registers no observer and subscribes to no market data, UNLESS diagnosticObserver=YES is set,
// in which case it subscribes to the one symbol, attaches a counting observer, and releases both. It only reads values the
// running Takion already holds and appends them to diagnostic.txt beside the DLL.
//
// It runs only when bridge.local.ini has  diagnostic=READ-ONLY  AND the bridge is
// disarmed. If the armed value is present together with the diagnostic key, nothing
// runs at all. When it is active, Bridge.cpp returns before creating its listener
// and timer, so the order path is not reachable in the same load.
#define VC_EXTRALEAN
#include <afxwin.h>
#include <winsock2.h>
#include <afxext.h>
#include <afxcmn.h>
#include <afxdtctl.h>
#include <afxtempl.h>
#include <ConnectionApi.h>
#include <TakionDataApi.h>
#include <TakionGui.h>
#include <fstream>
#include <sstream>
#include <string>
#include <iomanip>

static std::string dDirectory, dAccount, dSymbol, dDestination, dRouting;
static UINT_PTR dTimer = 0;
static DWORD dThread = 0;
static unsigned int dTicks = 0;
static bool dStaticDone = false;
static unsigned int dSamples = 0; static bool dFollow = false;

static std::string DIni(const char* name) {
    char buffer[512] = {};
    GetPrivateProfileStringA("bridge", name, "", buffer, sizeof(buffer), (dDirectory + "bridge.local.ini").c_str());
    return buffer;
}
static void Line(const std::string& text) {
    std::ofstream out(dDirectory + "diagnostic.txt", std::ios::app);
    SYSTEMTIME now; GetLocalTime(&now);
    char stamp[40]; sprintf_s(stamp, "%04u-%02u-%02u %02u:%02u:%02u ", now.wYear, now.wMonth, now.wDay, now.wHour, now.wMinute, now.wSecond);
    out << stamp << text << "\n";
}
static std::string Version(unsigned __int64 v) {
    std::ostringstream s; s << ((v >> 48) & 0xFFFF) << "." << ((v >> 32) & 0xFFFF) << "." << ((v >> 16) & 0xFFFF) << "." << (v & 0xFFFF); return s.str();
}
static const char* MnemonicName(unsigned char type) {
    switch (type) { case MT_NONE: return "MT_NONE"; case MT_MNEMONIC: return "MT_MNEMONIC"; case MT_MM: return "MT_MM"; default: return "UNKNOWN"; }
}
static void Unfollow();
static void Finish(const char* text) {
    if (dTimer) KillTimer(nullptr, dTimer); dTimer = 0;
    Unfollow();
    Line(text);
    Line(dFollow ? "mode=READ-ONLY-DIAGNOSTIC end (no listener, no order path; symbol was subscribed and observed, then released)" : "mode=READ-ONLY-DIAGNOSTIC end (no listener, no observer, no order path in this load)");
}
static void StaticFacts() {
    Line("mode=READ-ONLY-DIAGNOSTIC start; armed=NO");
    const unsigned __int64 data = TD_GetModuleVersionNum(), gui = TGUI_GetModuleVersionNum();
    Line("TakionData.version=" + Version(data) + " TakionGui.version=" + Version(gui));
    Line(std::string("TD_IsSimulation=") + (TD_IsSimulation() ? "true" : "false") +
         " TD_IsTradingAllowed=" + (TD_IsTradingAllowed() ? "true" : "false"));
    const Account* account = dAccount.empty() ? nullptr : TD_FindAccount(dAccount.c_str());
    Line(std::string("configuredAccount.found=") + (account ? "true" : "false") +
         (account ? std::string(" account.isSimulation=") + (account->isSimulation() ? "true" : "false") : ""));
    Line("constants: TIF_GTX=" + std::to_string((int)TIF_GTX) + " TIF_DAY=" + std::to_string((int)TIF_DAY) +
         " ORDER_TYPE_LIMIT=" + std::to_string((int)ORDER_TYPE_LIMIT) + " STE_YES=" + std::to_string((int)STE_YES));

    const Destination* destination = TD_FindDestinationByName(dDestination.c_str());
    if (!destination) {
        Line("destination[" + dDestination + "].found=false");
    } else {
        std::ostringstream d;
        d << "destination[" << dDestination << "].found=true mainName=" << destination->GetMainName()
          << " id=0x" << std::hex << destination->GetId() << std::dec
          << " numericName=" << destination->GetMainNumericName()
          << " HasMnemonic=" << (int)destination->HasMnemonic() << "(" << MnemonicName(destination->HasMnemonic()) << ")"
          << " GetSupportTifExtended=" << (int)destination->GetSupportTifExtended()
          << (destination->GetSupportTifExtended() == STE_YES ? "(STE_YES)" : "(STE_NO)")
          << " GetSupportExpiration=" << (int)destination->GetSupportExpiration()
          << " GetSupportIoc=" << (int)destination->GetSupportIoc()
          << " GetSupportHidden=" << (int)destination->GetSupportHidden()
          << " isBorrow=" << (destination->isBorrow() ? "true" : "false")
          << " routingCount=" << destination->GetRoutingCount()
          << " proActiveReplacementId=" << destination->GetProActiveReplacementId()
          << " proActiveReplacementSubtype=" << destination->GetProActiveReplacementSubtype()
          << " noRoutingReplacementId=" << destination->GetNoRoutingReplacementId()
          << " noRoutingReplacementSubtype=" << destination->GetNoRoutingReplacementSubtype();
        Line(d.str());
        const DestinationRouting* routing = destination->FindRoutingByName(dRouting.c_str());
        if (!routing) Line("routing[" + dDestination + "/" + dRouting + "].found=false");
        else {
            std::ostringstream r;
            r << "routing[" << dDestination << "/" << dRouting << "].found=true name=" << routing->GetNameStr()
              << " id=" << routing->GetId() << " subType=" << routing->GetSubType()
              << " numericName=" << routing->GetNumericName() << " superId=" << routing->GetSuperId()
              << " isMinQtySupport=" << (routing->isMinQtySupport() ? "true" : "false")
              << " longName=" << routing->GetLongNameStr();
            Line(r.str());
        }
        for (const auto& entry : destination->GetRoutingMap()) {
            const DestinationRouting* each = entry.second; if (!each) continue;
            std::ostringstream r;
            r << "  routingOf[" << dDestination << "] name=" << each->GetNameStr() << " id=" << each->GetId()
              << " subType=" << each->GetSubType() << " isMinQtySupport=" << (each->isMinQtySupport() ? "true" : "false");
            Line(r.str());
        }
    }
    // Names only, so a wrong destination name is visible rather than guessed at.
    TakionIterator* iterator = TD_CreateDestinationIterator();
    if (iterator) {
        iterator->Reset();
        std::ostringstream all; all << "allDestinations:";
        while (const Destination* each = TD_GetNextDestination(iterator))
            all << " " << each->GetProperName() << "[mn=" << (int)each->HasMnemonic() << ",gtx=" << (int)each->GetSupportTifExtended() << "]";
        delete iterator;
        Line(all.str());
    }
}
static std::string Dollars(const unsigned int& compact) {
    Price price(compact);
    std::ostringstream s; s << std::fixed;
    s.precision(4);
    s << (static_cast<long double>(price.GetDollars()) + static_cast<long double>(price.GetDollarFraction()) / Price::divider)
      << (price.isZero() ? "(ZERO)" : "");
    return s.str();
}
// The same conditions the order path checks before it reserves anything - read only.
// Which class is this object really? Pure memory reads: compares the object's own virtual table with the
// base Security table exported by TakionUtils.dll. If the quote slots still point at the base stubs, the
// object does not implement quotes at all, and no amount of locking or waiting will make them non-zero.
static void ClassIdentity(const char* label, const Security* security) {
    if (!security) { Line(std::string("identity[") + label + "] NOT_FOUND"); return; }
    void** object = *(void***)security;
    HMODULE utils = GetModuleHandleA("TakionUtils.dll");
    void** base = utils ? (void**)GetProcAddress(utils, "??_7Security@@6BHTB@@@") : nullptr;
    HMODULE owner = nullptr; char name[MAX_PATH] = "?";
    if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCSTR)object, &owner) && owner)
        GetModuleFileNameA(owner, name, MAX_PATH);
    std::string file = name; file = file.substr(file.find_last_of("\/") + 1);
    std::ostringstream s; s << "identity[" << label << "] vtableModule=" << file << " baseTableFound=" << (base ? "true" : "false")
        << " sameAsBaseTable=" << (object == base ? "true" : "false");
    if (base && object != base) {
        unsigned int overridden = 0; for (unsigned int i = 0; i < 398; ++i) if (object[i] != base[i]) ++overridden;
        s << " overriddenSlots=" << overridden << "/398";
        const unsigned int slots[] = { 95, 96, 109, 87, 115, 67, 147 };
        const char* names[] = { "GetL1Bid", "GetL1Ask", "GetLastNbboPrintPrice", "GetL2Bid", "GetLastPrice", "GetVolume", "GetOpenPriceCompact" };
        for (int i = 0; i < 7; ++i) s << " " << names[i] << "[" << slots[i] << "]=" << (object[slots[i]] != base[slots[i]] ? "OVERRIDDEN" : "base-stub");
        typedef const unsigned int& (*UIntGetter)(const Security*);
        s << " explicitSlot95=" << ((UIntGetter)object[95])(security) << " compilerCall=" << security->GetL1Bid();
    }
    Line(s.str());
}
#include "UIntGetterSlots.inc"
// Calls every zero-argument "const unsigned int&" getter of the object and lists the NON-ZERO ones.
// If a live stock answers zero to all of them, the getters as a whole are dead for this caller.
static void GetterSweep(const char* label, const Security* security) {
    if (!security) return;
    void** object = *(void***)security;
    typedef const unsigned int& (*UIntGetter)(const Security*);
    std::ostringstream s; unsigned int nonZero = 0, total = 0;
    const bool locked = security->LockInquiryLevel1();
    for (const auto& getter : kUIntGetters) {
        const unsigned int value = ((UIntGetter)object[getter.slot])(security);
        ++total; if (value) { ++nonZero; s << " " << getter.name << "=" << value; }
    }
    if (locked) security->UnlockInquiryLevel1();
    Line(std::string("sweep[") + label + "] nonZero=" + std::to_string(nonZero) + "/" + std::to_string(total) + s.str());
}
// OPTIONAL, only with diagnosticObserver=YES in the ini: follows the symbol the way the vendor guide
// describes (subscribe + in-thread observer) and counts the update messages. Still no order path.
class DiagnosticObserver : public Observer {
public:
    unsigned int messages = 0; std::string types;
    void Notify(const Message* message, const Observable*, const Message*) override {
        ++messages; if (messages <= 12 && message) types += " " + std::to_string((unsigned int)message->m_type);
    }
};
static DiagnosticObserver dObserver;
static Security* dFollowed = nullptr;

static std::string Quotes(const char* label, const Security* security) {
    std::ostringstream s; s << " " << label << "{";
    if (!security) { s << "NOT_FOUND}"; return s.str(); }
    s << "isLoaded=" << (security->isLoaded() ? "true" : "false");
    if (security->LockInquiryLevel1()) {
        const unsigned int bid = security->GetL1Bid(), ask = security->GetL1Ask(), nbbo = security->GetLastNbboPrintPrice(), last = security->GetLastPrice();
        security->UnlockInquiryLevel1();
        s << " L1lock=ok L1bid=" << Dollars(bid) << " L1ask=" << Dollars(ask) << " lastNbboPrint=" << Dollars(nbbo) << " lastPrice=" << Dollars(last);
    } else s << " L1lock=BUSY";
    if (security->LockInquiryLevel2()) {
        const unsigned int bid = security->GetL2Bid(), ask = security->GetL2Ask();
        security->UnlockInquiryLevel2();
        s << " L2lock=ok L2bid=" << Dollars(bid) << " L2ask=" << Dollars(ask);
    } else s << " L2lock=BUSY";
    s << "}"; return s.str();
}
// The same conditions the order path checks before it reserves anything - read only.
// Two objects can exist for one symbol: the market-data "stock" and the market-sorter "equity".
static void PreSendConditions(Security* stock) {
    std::ostringstream s;
    s << "presend[" << dSymbol << "] sample=" << dSamples
      << " mdConnected=" << (TD_IsMarketDataConnected() ? "true" : "false")
      << " sorterConnected=" << (TD_IsMarketSorterConnected() ? "true" : "false")
      << " executorConnected=" << (TD_IsExecutorConnected() ? "true" : "false");
    s << Quotes("stock", stock);
    s << Quotes("sorterEquity", TD_FindSortableEquityWithNoIncrementUnsubscribe(dSymbol.c_str()));
    Account* account = dAccount.empty() ? nullptr : TD_FindAccount(dAccount.c_str());
    if (!account) s << " account=NOT_FOUND";
    else if (!account->LockInquiry()) s << " accountLock=BUSY";
    else {
        const Position* position = account->FindPosition(stock);
        const int size = position ? position->GetSize() : 0;
        const unsigned int pendingBuy = account->GetPendingBuyShares(), pendingSell = account->GetPendingSellShares();
        account->UnlockInquiry();
        s << " accountLock=ok position=" << (position ? std::to_string(size) : std::string("NONE"))
          << " pendingBuyShares=" << pendingBuy << " pendingSellShares=" << pendingSell
          << " wouldPassCleanCheck=" << ((size == 0 && pendingBuy == 0 && pendingSell == 0) ? "true" : "false");
    }
    Line(s.str());
}
static void CALLBACK DiagnosticTick(HWND, UINT, UINT_PTR, DWORD) {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    try {
        if (GetCurrentThreadId() != dThread) { Finish("stopped: timer fired off the initialization thread"); return; }
        if (!dStaticDone) {
            dStaticDone = true;
            if (TD_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") || TGUI_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129")) {
                Line("TakionData.version=" + Version(TD_GetModuleVersionNum()) + " TakionGui.version=" + Version(TGUI_GetModuleVersionNum()));
                Finish("stopped: runtime is not 1.0.8.129; nothing else was read"); return;
            }
            StaticFacts(); return;
        }
        // Symbol: FIND only. No subscription is created by this DLL; the symbol must
        // already be open in a Takion window.
        ++dTicks;
        Security* stock = TD_FindStock(dSymbol.c_str());
        if (stock && stock->isLoaded()) {
            if (!dSamples) {
                std::ostringstream s;
                s << "symbol[" << dSymbol << "].loaded=true isRoundLotsOnly=" << (stock->isRoundLotsOnly() ? "true" : "false")
                  << " GetRoundLot=" << stock->GetRoundLot();
                Line(s.str());
            }
            if (!dSamples) {
                // Ground truth cross-check. Takion's own log prints Open / High / Low / Volume for this
                // symbol; if these read zero here while Takion shows real values, this build is reading
                // the object wrongly (build mismatch), not an empty quote.
                const Price& open = stock->GetOpenPrice(); const Price& high = stock->GetHighPrice(); const Price& low = stock->GetLowPrice();
                std::ostringstream g; g << std::fixed; g.precision(4);
                g << "groundTruth[" << dSymbol << "] openCompactRaw=" << stock->GetOpenPriceCompact()
                  << " open=" << (open.GetDollars() + (long double)open.GetDollarFraction() / Price::divider)
                  << " high=" << (high.GetDollars() + (long double)high.GetDollarFraction() / Price::divider)
                  << " low=" << (low.GetDollars() + (long double)low.GetDollarFraction() / Price::divider)
                  << " volume=" << stock->GetVolume()
                  << " L1bidRaw=" << stock->GetL1Bid() << " L1askRaw=" << stock->GetL1Ask()
                  << " L2bidRaw=" << stock->GetL2Bid() << " L2askRaw=" << stock->GetL2Ask()
                  << " symbolViaObject=" << stock->GetSymbol();
                Line(g.str());
                // Asks Takion to write ITS OWN view of this same object into the Takion log (one log entry, read-only).
                ClassIdentity("stock", stock);
                ClassIdentity("sorterEquity", TD_FindSortableEquityWithNoIncrementUnsubscribe(dSymbol.c_str()));
                GetterSweep("stock", stock);
                {
                    const Security* equity = TD_FindSortableEquityWithNoIncrementUnsubscribe(dSymbol.c_str());
                    GetterSweep("sorterEquity", equity);
                    Line(std::string("identity2 stockPointerEqualsEquityPointer=") + ((const Security*)stock == equity ? "true" : "false")
                        + " sameVirtualTable=" + ((equity && *(void***)stock == *(void***)equity) ? "true" : "false"));
                }
                if (dFollow && !dFollowed) {
                    dFollowed = TD_ObtainStock(dSymbol.c_str(), false);   // vendor sample sequence
                    if (dFollowed) { dFollowed->AddObserver(&dObserver); dFollowed->Subscribe(); Line("follow: ordinary observer added and Subscribe() called (vendor sample sequence)"); }
                    else Line("follow: TD_ObtainStock returned null");
                }
                TD_LogSecurityState(stock);
                Line("TD_LogSecurityState called: compare with the Takion log at this timestamp");
            }
            ++dSamples; PreSendConditions(stock);
            if (dFollowed) {
                Line("follow sample=" + std::to_string(dSamples) + " observerMessages=" + std::to_string(dObserver.messages) + " firstTypes:" + dObserver.types
                     + Quotes("followed", dFollowed) + " followedIsSameObject=" + (dFollowed == stock ? "true" : "false"));
                if (dSamples >= 10) { GetterSweep("followedAtEnd", dFollowed); }
            }
            TD_ReleaseStock(stock);
            if (dSamples >= 10) Finish("DIAGNOSTIC COMPLETE");   // ten samples, half a second apart
            return;
        }
        if (stock) TD_ReleaseStock(stock);
        if (dTicks == 1) Line("symbol[" + dSymbol + "] not loaded yet; open it in a Takion window. Waiting up to 120 s.");
        if (dTicks >= 240) Finish(("symbol[" + dSymbol + "].loaded=false after 120 s; round-lot values NOT read. DIAGNOSTIC INCOMPLETE").c_str());
    } catch (...) { Finish("stopped: exception while reading; DIAGNOSTIC INCOMPLETE"); }
}

static void Unfollow() {
    if (!dFollowed) return;
    dFollowed->RemoveObserver(&dObserver); TD_ReleaseStock(dFollowed); dFollowed = nullptr;
    Line("follow: observer removed and stock released");
}
// Returns true when the diagnostic key is present: the caller must then do nothing else.
bool DiagnosticHandled() {
    char path[MAX_PATH]; GetModuleFileNameA(AfxGetInstanceHandle(), path, MAX_PATH);
    dDirectory = path; dDirectory = dDirectory.substr(0, dDirectory.find_last_of("\\/") + 1);
    if (DIni("diagnostic") != "READ-ONLY") return false;
    if (dTimer) return true;
    if (DIni("armed") != "NO") { Line("diagnostic refused: armed is not NO. Nothing was read and nothing else was started."); return true; }
    dAccount = DIni("account"); dSymbol = DIni("symbol");
    dDestination = DIni("diagnosticDestination"); if (dDestination.empty()) dDestination = "NSDQ";
    dRouting = DIni("diagnosticRouting"); if (dRouting.empty()) dRouting = "ProA";
    if (dSymbol.empty() || dSymbol.size() > 10) { Line("diagnostic refused: symbol missing in bridge.local.ini"); return true; }
    dThread = GetCurrentThreadId(); dTicks = 0; dSamples = 0; dStaticDone = false;
    dFollow = DIni("diagnosticObserver") == "YES"; dObserver.messages = 0; dObserver.types.clear();
    dTimer = SetTimer(nullptr, 0, 500, DiagnosticTick);
    if (!dTimer) Line("diagnostic refused: timer could not be created");
    return true;
}
void DiagnosticStop() { if (dTimer) KillTimer(nullptr, dTimer); dTimer = 0; Unfollow(); }
