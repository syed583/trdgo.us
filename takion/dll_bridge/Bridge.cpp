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
#include <iomanip>
#include <vector>
#include <regex>
#include "QuoteRules.h"

// All Takion API operations run on the initialization thread via a Win32 timer.
// The socket is nonblocking. No network worker calls the SDK.
bool DiagnosticHandled(); void DiagnosticStop();   // Diagnostic.cpp: read-only, contains no order call
static CWinApp app;
static std::string directory, stateDirectory, token, accountId, allowedSymbol, route, key, symbol, profile, routingNameText;
static std::string status = "EMPTY", fillPrice = "0";
static unsigned int clientId = 0, executionId = 0, fillQty = 0, configuredQuantity = 1, routingName = 0, mnemonic = 0, limitTifMilliseconds = 0;
static unsigned short routingId = 0, routingSubType = 0;
static unsigned __int64 userId = 0;
static int positionSize = 0;
static Account* account = nullptr;
static SOCKET listener = INVALID_SOCKET, peer = INVALID_SOCKET;
static UINT_PTR timer = 0;
static DWORD ownerThread = 0;
static ULONGLONG peerStarted = 0;
static std::string incoming, outgoing;
static bool fatal = false, armed = false;
static HANDLE stateLock = INVALID_HANDLE_VALUE;
// Winsock is process-wide and reference counted. Takion uses it for its own connections, so this DLL may
// only call WSACleanup after ITS OWN successful WSAStartup. An unmatched WSACleanup on unload tore down
// Takion's sockets and crashed it five seconds later (five times on 2026-11-25).
static bool wsaStarted = false;
// LIMIT_EXTENDED quote, kept the way the vendor sample does it: ordinary observer + Subscribe(), values
// copied on the Level 1 update message on the main thread. Nothing waits on a lock.
static Security* quoteStock = nullptr;
static unsigned int quoteBid = 0, quoteAsk = 0, quoteLast = 0, quoteUpdates = 0;
static ULONGLONG quoteTick = 0;               // time of the last VALID quote only
// Where the data stops: messages received, lock refusals and valid quotes are counted separately.
static unsigned long long quoteLockBusy = 0, quoteValid = 0;
static ULONGLONG messageTick = 0, followTick = 0;
static unsigned int rawBid = 0, rawAsk = 0;   // exactly what the last message's read returned
static const ULONGLONG quoteMaxAgeMs = 15000;
// Optional owner-typed limit price for the single acceptance test (limitPrice=NNN.NN in the private ini).
static bool manualPriceSet = false; static unsigned int manualDollars = 0, manualCents = 0;

static std::vector<std::string> Split(const std::string& s) {
    std::vector<std::string> v; std::istringstream in(s); std::string item;
    while (std::getline(in, item, '|')) v.push_back(item);
    return v;
}
static std::string Ini(const char* name) {
    char buffer[512] = {};
    GetPrivateProfileStringA("bridge", name, "", buffer, sizeof(buffer), (directory + "bridge.local.ini").c_str());
    return buffer;
}
static bool UInt(const std::string& text, unsigned int& value) {
    if (text.empty() || !std::regex_match(text, std::regex("[0-9]+"))) return false;
    try { unsigned long long parsed = std::stoull(text); if (parsed > 0xFFFFFFFFull) return false; value = (unsigned int)parsed; return true; }
    catch (...) { return false; }
}
static bool UShort(const std::string& text, unsigned short& value) {
    unsigned int parsed = 0; if (!UInt(text, parsed) || parsed > 0xFFFFu) return false; value = (unsigned short)parsed; return true;
}
static std::string State() {
    return key + "|" + symbol + "|" + status + "|" + std::to_string(clientId) + "|" +
        std::to_string(executionId) + "|" + std::to_string(fillQty) + "|" + fillPrice + "|" + std::to_string(positionSize);
}
static bool Durable(const std::string& path, const std::string& data, DWORD disposition) {
    HANDLE f = CreateFileA(path.c_str(), GENERIC_WRITE, 0, nullptr, disposition, FILE_ATTRIBUTE_NORMAL | FILE_FLAG_WRITE_THROUGH, nullptr);
    if (f == INVALID_HANDLE_VALUE) return false;
    DWORD written = 0;
    bool ok = WriteFile(f, data.data(), (DWORD)data.size(), &written, nullptr) && written == data.size() && FlushFileBuffers(f);
    CloseHandle(f); return ok;
}
static bool Save() {
    std::string temp = stateDirectory + "order.tmp", target = stateDirectory + "order.txt";
    bool ok = Durable(temp, State(), CREATE_ALWAYS) && MoveFileExA(temp.c_str(), target.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH);
    if (!ok) fatal = true;
    return ok;
}
static bool DemoReady() {
    return account && TD_IsSimulation() && account->isSimulation() && TD_IsTradingAllowed() &&
        account == TD_FindAccount(accountId.c_str());
}
class FillObserver : public Observer {
    void Notify(const Message* message, const Observable*, const Message*) override {
        try {
        if (GetCurrentThreadId() != ownerThread) { fatal = true; return; }
        if (!account || key.empty() || message->m_type != TM_NEW_EXECUTION) return;
        const Execution* execution = static_cast<const TMsgNewExecution*>(message)->m_execution;
        const Order* order = execution ? execution->GetOrder() : nullptr;
        if (!order || order->GetUserId() != userId || order->GetAccount() != account) return;
        if (executionId && executionId == execution->GetId()) return;
        if (executionId || execution->GetQuantity() != configuredQuantity) { status = "RECONCILE"; Save(); return; }
        clientId = order->GetClientId(); executionId = execution->GetId(); fillQty = execution->GetQuantity();
        // SDK Price uses its own divider; avoid assuming fixed decimal precision.
        std::ostringstream exact; exact << std::fixed << std::setprecision(9)
            << (static_cast<long double>(execution->GetDollars()) + static_cast<long double>(execution->GetDollarFraction()) / Price::divider);
        fillPrice = exact.str();
        // Execution contains the position snapshot from this execution.
        positionSize = execution->GetPositionSize();
        status = "FILLED"; Save();
        } catch (...) { fatal = true; }
    }
};
static FillObserver observer;
static long double Dollars(const Price& p) { return static_cast<long double>(p.GetDollars()) + static_cast<long double>(p.GetDollarFraction()) / Price::divider; }
class QuoteObserver : public Observer {
    void Notify(const Message* message, const Observable*, const Message*) override {
        try {
        if (GetCurrentThreadId() != ownerThread || !quoteStock || !message || message->m_type != TM_STOCK_UPDATE_LEVEL1) return;
        // Non-waiting lock, as in the sample: if it is busy another update follows immediately.
        ++quoteUpdates; messageTick = GetTickCount64();
        if (!quoteStock->LockInquiryLevel1()) { ++quoteLockBusy; return; }
        rawBid = quoteStock->GetL1Bid(); rawAsk = quoteStock->GetL1Ask();
        const unsigned int lastPrint = quoteStock->GetLastNbboPrintPrice();
        quoteStock->UnlockInquiryLevel1();
        // A zero or crossed read never replaces a good quote and never refreshes its age.
        if (!quote::Valid(rawBid, rawAsk)) return;
        quoteBid = rawBid; quoteAsk = rawAsk; quoteLast = lastPrint; quoteTick = messageTick; ++quoteValid;
        } catch (...) {}
    }
};
static QuoteObserver quoteObserver;
static void FollowQuote() {
    if (quoteStock || profile != "LIMIT_EXTENDED") return;
    // Vendor sample sequence (SampleDialogSettingMarketData.cpp): obtain without subscribing, add the
    // ordinary observer, Subscribe(), release the obtain reference.
    Security* stock = TD_ObtainStock(allowedSymbol.c_str(), false);
    if (!stock) return;
    followTick = GetTickCount64(); quoteStock = stock; quoteStock->AddObserver(&quoteObserver); quoteStock->Subscribe(); TD_ReleaseStock(quoteStock);
}
static std::string Age(ULONGLONG tick) { return tick ? std::to_string(GetTickCount64() - tick) : std::string("NEVER"); }
static const char* YesNo(bool v) { return v ? "YES" : "NO"; }
// Read-only. The entitlement values are Takion's own answers: market data for the user ("md") and for
// extensions ("ext") are separate. Nothing here changes an entitlement.
static std::string QuoteText() {
    if (profile != "LIMIT_EXTENDED") return "QUOTE|NOT_USED_BY_PROFILE";
    if (!quoteStock) return "QUOTE|NOT_FOLLOWED";
    const bool extL1 = quoteStock->isEntitledExtensionL1();
    std::ostringstream s; s << std::fixed << std::setprecision(4) << "QUOTE|" << allowedSymbol
        << "|status=" << quote::Status(extL1, quoteUpdates, quoteValid, quoteTick, GetTickCount64(), quoteMaxAgeMs)
        << "|bid=" << Dollars(Price(quoteBid)) << "|ask=" << Dollars(Price(quoteAsk)) << "|last=" << Dollars(Price(quoteLast))
        << "|validAgeMs=" << Age(quoteTick) << "|messages=" << quoteUpdates << "|messageAgeMs=" << Age(messageTick)
        << "|valid=" << quoteValid << "|lockBusy=" << quoteLockBusy << "|rawBid=" << rawBid << "|rawAsk=" << rawAsk
        << "|followedMs=" << Age(followTick)
        << "|userL1=" << YesNo(quoteStock->isEntitledL1()) << "|extensionL1=" << YesNo(extL1)
        << "|extensionPrint=" << YesNo(quoteStock->isEntitledExtensionPrint())
        << "|mdEntitlements=" << TD_GetMarketDataEntitlements() << "|extEntitlements=" << TD_GetExtMarketDataEntitlements()
        << "|loaded=" << (quoteStock->isLoaded() ? "true" : "false")
        << "|manualPrice=" << (manualPriceSet ? std::to_string(manualDollars) + "." + (manualCents < 10 ? "0" : "") + std::to_string(manualCents) : std::string("none"));
    return s.str();
}

static std::string Submit(const std::vector<std::string>& fields) {
    if (fields.size() != 4 || !std::regex_match(fields[2], std::regex("[a-f0-9]{32}")) || fields[3] != allowedSymbol) return "ERROR|INVALID_ORDER";
    if (!key.empty()) return fields[2] == key && fields[3] == symbol ? State() : "ERROR|ONE_ORDER_LIMIT";
    if (!armed || fatal || !DemoReady()) return "ERROR|DEMO_NOT_READY";
    const Destination* destination = TD_FindDestinationByName(route.c_str());
    if (!destination) return "ERROR|UNKNOWN_ROUTE";
    if (profile == "LIMIT_EXTENDED" && destination->GetSupportTifExtended() != STE_YES) return "ERROR|EXTENDED_TIF_UNSUPPORTED";
    if (profile == "LIMIT_EXTENDED" && destination->HasMnemonic() != MT_NONE && mnemonic == 0) return "ERROR|MNEMONIC_REQUIRED";
    Security* stock = TD_ObtainStock(allowedSymbol.c_str(), true);
    if (!stock) return "ERROR|SYMBOL_UNAVAILABLE";
    if (!stock->isLoaded()) { TD_ReleaseStock(stock); return "ERROR|WAIT_FOR_SYMBOL"; }
    if (profile == "LIMIT_EXTENDED" && stock->isRoundLotsOnly() && configuredQuantity < stock->GetRoundLot()) {
        TD_ReleaseStock(stock); return "ERROR|ODD_LOT_NOT_ALLOWED";
    }
    if (!account->LockInquiry()) { TD_ReleaseStock(stock); return "ERROR|ACCOUNT_BUSY"; }
    const Position* existing = account->FindPosition(stock);
    bool clean = (!existing || existing->GetSize() == 0) && account->GetPendingBuyShares() == 0 && account->GetPendingSellShares() == 0;
    account->UnlockInquiry();
    if (!clean) { TD_ReleaseStock(stock); return "ERROR|EXISTING_POSITION_OR_PENDING_ORDER"; }
    // L1 is read BEFORE the reservation: a busy lock or a missing bid is transient and must not
    // consume the one-order allowance. MARKET_DAY reads nothing here, exactly as before.
    Price zero, bid, ask, last, limitPrice; SignedPrice offset;
    if (profile == "LIMIT_EXTENDED") {
        // Values come from the Level 1 update messages (see QuoteObserver); nothing is read or waited for here.
        bid = Price(quoteBid); ask = Price(quoteAsk); last = Price(quoteLast);
        const bool fresh = quote::Valid(quoteBid, quoteAsk) && quote::Fresh(quoteTick, GetTickCount64(), quoteMaxAgeMs);
        if (manualPriceSet) {
            // Owner-typed price. Typo guard against data this DLL can read on this login: the latest close.
            const unsigned int closeCompact = stock->GetLatestClosePriceCompact();
            if (!closeCompact) { TD_ReleaseStock(stock); return "ERROR|NO_REFERENCE_CLOSE"; }
            const long double reference = Dollars(Price(closeCompact)), typed = manualDollars + manualCents / 100.0L;
            if (typed < reference * 0.90L || typed > reference * 1.10L) { TD_ReleaseStock(stock); return "ERROR|MANUAL_PRICE_OUTSIDE_10_PERCENT_OF_CLOSE"; }
            // A BUY limit above the ask would trade like a market order. Refuse when a live ask is known.
            if (fresh && quoteAsk && typed > Dollars(ask)) { TD_ReleaseStock(stock); return "ERROR|MANUAL_PRICE_ABOVE_ASK"; }
            limitPrice = Price(manualDollars, manualCents * (Price::divider / 100));
        } else {
            // The verified BUY command is BidBoxClose. Never send a zero-price or stale-priced limit order.
            if (!quoteTick || !quoteBid) { TD_ReleaseStock(stock); return "ERROR|NO_BID"; }
            if (!fresh) { TD_ReleaseStock(stock); return "ERROR|STALE_QUOTE"; }
            limitPrice = bid;
        }
        if (limitPrice.isZero()) { TD_ReleaseStock(stock); return "ERROR|ZERO_PRICE"; }
    }
    // Durable reservation BEFORE calling SendOrder. Any crash after this point
    // permanently consumes the one-order allowance; never automatically resend.
    key = fields[2]; symbol = fields[3]; status = "RECONCILE";
    userId = std::stoull(key.substr(0, 16), nullptr, 16);
    if (!userId) { TD_ReleaseStock(stock); fatal = true; return "ERROR|INVALID_KEY"; }
    if (!Durable(stateDirectory + "reserved.txt", key + "|" + symbol, CREATE_NEW) || !Save()) {
        fatal = true; TD_ReleaseStock(stock); return "ERROR|RESERVATION_FAILED";
    }
    unsigned char result = account->SendOrder(
#include "SendOrderArguments.inc"
    );
    TD_ReleaseStock(stock);
    // A synchronous fill callback may have already made the state FILLED.
    if (status != "FILLED") status = result ? "REJECTED" : "SUBMITTED";
    Save(); return State();
}
static std::string Request(const std::string& request) {
    auto fields = Split(request);
    if (fields.size() < 2 || fields[0] != token) return "ERROR|UNAUTHORIZED";
    if (fields[1] == "POSITION") {
        if (!DemoReady()) return "POSITION|NOT_READY";
        Security* stock = TD_FindStock(allowedSymbol.c_str());
        if (!stock) return "POSITION|NO_DATA";
        if (!account->LockInquiry()) { TD_ReleaseStock(stock); return "POSITION|BUSY"; }
        const Position* position = account->FindPosition(stock);
        std::string value = position ? std::to_string(position->GetSize()) : "NO_POSITION";
        account->UnlockInquiry(); TD_ReleaseStock(stock);
        return "POSITION|" + allowedSymbol + "|" + value;
    }
    if (fields[1] == "STATUS") return key.empty() ? (DemoReady() ? "READY" : "NOT_READY") : State();
    if (fields[1] == "QUOTE") return QuoteText();
    if (fields[1] == "ORDER") return Submit(fields);
    return "ERROR|UNKNOWN_COMMAND";
}
static void ClosePeer() { if (peer != INVALID_SOCKET) closesocket(peer); peer = INVALID_SOCKET; incoming.clear(); outgoing.clear(); }
static void CALLBACK Tick(HWND, UINT, UINT_PTR, DWORD) {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    try {
        if (GetCurrentThreadId() != ownerThread || fatal) return;
        Account* current = TD_FindAccount(accountId.c_str());
        if (current != account) {
            // Account replacement/disconnection needs a reload; avoid stale pointer use.
            if (account) { fatal = true; return; }
            account = current;
            if (account) account->AddObserver(&observer);
        }
        FollowQuote();
        if (peer == INVALID_SOCKET) {
            peer = accept(listener, nullptr, nullptr);
            if (peer == INVALID_SOCKET) return;
            u_long nonblocking = 1; ioctlsocket(peer, FIONBIO, &nonblocking); peerStarted = GetTickCount64();
        }
        if (GetTickCount64() - peerStarted > 5000) { ClosePeer(); return; }
        if (!outgoing.empty()) {
            int sent = send(peer, outgoing.data(), (int)outgoing.size(), 0);
            if (sent > 0) { outgoing.erase(0, sent); if (outgoing.empty()) ClosePeer(); }
            else if (WSAGetLastError() != WSAEWOULDBLOCK) ClosePeer();
            return;
        }
        char buffer[1024]; int count = recv(peer, buffer, sizeof(buffer), 0);
        if (count == 0) { ClosePeer(); return; }
        if (count < 0) { if (WSAGetLastError() != WSAEWOULDBLOCK) ClosePeer(); return; }
        incoming.append(buffer, count);
        if (incoming.size() > 2048) { ClosePeer(); return; }
        auto newline = incoming.find('\n');
        if (newline != std::string::npos) outgoing = Request(incoming.substr(0, newline)) + "\n";
    } catch (...) { fatal = true; ClosePeer(); }
}

#define BRIDGE_EXPORT extern "C"
BRIDGE_EXPORT unsigned int WINAPI GetExtensionCode() { return ClientExtensionDll::validExtensionCode; }
BRIDGE_EXPORT unsigned __int64 WINAPI GetExtensionVersion() { return U_VersionStrToNum("1.0.0.0"); }
BRIDGE_EXPORT unsigned __int64 WINAPI GetExtensionBuildDateTime() { return 0; }
BRIDGE_EXPORT bool WINAPI ExtensionIsDebug() { return false; }
BRIDGE_EXPORT const char* WINAPI GetTakionExtensionDescription() { return "Trade Go demo bridge: one BUY, one share"; }
BRIDGE_EXPORT const char* WINAPI GetTakionExtensionProductName() { return "TakionBridge"; }
#define VERSION_EXPORT(Name, Prefix, Header) \
BRIDGE_EXPORT unsigned __int64 WINAPI Get##Name##Version() { return Prefix##_GetModuleVersionNum(); } \
BRIDGE_EXPORT unsigned __int64 WINAPI Get##Name##HeaderVersion() { return U_VersionStrToNum(Header); }
VERSION_EXPORT(Utils, U, UtilsHeaderVersion)
VERSION_EXPORT(UtilsGui, UGUI, UtilsGuiHeaderVersion)
VERSION_EXPORT(TakionUtils, TU, TakionUtilsHeaderVersion)
VERSION_EXPORT(TakionGui, TGUI, TakionGuiHeaderVersion)
VERSION_EXPORT(TakionData, TD, TakionDataHeaderVersion)
VERSION_EXPORT(TakionLog, TL, TakionLogHeaderVersion)
VERSION_EXPORT(Observer, O, ObserverHeaderVersion)
BRIDGE_EXPORT unsigned __int64 WINAPI GetReceiverHeaderVersion() { return U_VersionStrToNum(ReceiverHeaderVersion); }
BRIDGE_EXPORT void WINAPI ExtensionInitialize() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    if (timer || listener != INVALID_SOCKET) return;
    try {
        // diagnostic=READ-ONLY: nothing below runs - no listener, no timer, no observer, no order path.
        if (DiagnosticHandled()) return;
        ownerThread = GetCurrentThreadId();
        if (TD_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129") || TGUI_GetModuleVersionNum() != U_VersionStrToNum("1.0.8.129")) { fatal=true; return; }
        char path[MAX_PATH]; GetModuleFileNameA(AfxGetInstanceHandle(), path, MAX_PATH);
        directory = path; directory = directory.substr(0, directory.find_last_of("\\/") + 1);
        token = Ini("token"); accountId = Ini("account"); allowedSymbol = Ini("symbol"); route = Ini("route"); armed = Ini("armed") == "DEMO-ONE-SHARE";
        profile = Ini("profile"); if (profile.empty()) profile = "MARKET_DAY";
        if (!std::regex_match(token, std::regex("[a-f0-9]{64}")) || accountId.empty() || route.empty() || !std::regex_match(allowedSymbol, std::regex("[A-Z][A-Z0-9.]{0,9}"))) return;
        if (profile == "MARKET_DAY") {
            if (!Ini("quantity").empty() && (!UInt(Ini("quantity"), configuredQuantity) || configuredQuantity != 1)) return;
        } else if (profile == "LIMIT_EXTENDED") {
            routingNameText = Ini("routingName");
            if (!UInt(Ini("quantity"), configuredQuantity) || configuredQuantity == 0 || configuredQuantity > 10 ||
                !UShort(Ini("routingId"), routingId) || !UShort(Ini("routingSubType"), routingSubType) ||
                routingNameText.empty() || !UInt(Ini("mnemonic"), mnemonic) ||
                !UInt(Ini("limitTifMilliseconds"), limitTifMilliseconds) || limitTifMilliseconds != 20000) return;
            routingName = U_RepresentStringAsUnsignedNumber<unsigned int>(routingNameText.c_str());
            if (!routingName) return;
            const std::string manual = Ini("limitPrice");
            if (!manual.empty()) {
                std::smatch parts;
                if (!std::regex_match(manual, parts, std::regex("([0-9]{1,5})\\.([0-9]{2})"))) return;   // refuse to start on a malformed price
                manualDollars = (unsigned int)std::stoul(parts[1].str()); manualCents = (unsigned int)std::stoul(parts[2].str());
                if (!manualDollars && !manualCents) return;
                manualPriceSet = true;
            }
        } else return;
        stateDirectory = directory + (profile == "LIMIT_EXTENDED" ? "state-limit-extended/" : "state/");
        CreateDirectoryA(stateDirectory.c_str(), nullptr);
        stateLock = CreateFileA((stateDirectory + "bridge.lock").c_str(), GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (stateLock == INVALID_HANDLE_VALUE) { fatal = true; return; }
        std::ifstream saved(stateDirectory + "order.txt"); std::string value; std::getline(saved, value);
        if (!value.empty()) {
            auto f = Split(value); if (f.size() != 8) { fatal = true; return; }
            key=f[0]; symbol=f[1]; status=f[2]; clientId=std::stoul(f[3]); executionId=std::stoul(f[4]); fillQty=std::stoul(f[5]); fillPrice=f[6]; positionSize=std::stoi(f[7]);
            userId=std::stoull(key.substr(0,16),nullptr,16);
            if (status != "FILLED" && status != "REJECTED") status="RECONCILE";
        } else if (GetFileAttributesA((stateDirectory + "reserved.txt").c_str()) != INVALID_FILE_ATTRIBUTES) { fatal = true; return; }
        WSADATA data; if (WSAStartup(MAKEWORD(2,2), &data)) return;
        wsaStarted = true;
        listener = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
        BOOL exclusive=TRUE; setsockopt(listener,SOL_SOCKET,SO_EXCLUSIVEADDRUSE,(char*)&exclusive,sizeof(exclusive));
        sockaddr_in address = {}; address.sin_family=AF_INET; address.sin_port=htons(17891); address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
        if (bind(listener,(sockaddr*)&address,sizeof(address)) || listen(listener,1)) { closesocket(listener); listener=INVALID_SOCKET; return; }
        u_long nonblocking=1; ioctlsocket(listener,FIONBIO,&nonblocking);
        timer=SetTimer(nullptr,0,50,Tick);
    } catch (...) { fatal=true; }
}
BRIDGE_EXPORT void WINAPI ExtensionTerminate() {
    AFX_MANAGE_STATE(AfxGetStaticModuleState());
    DiagnosticStop();
    if (timer) KillTimer(nullptr,timer); timer=0;
    if (account && TD_FindAccount(accountId.c_str()) == account) account->RemoveObserver(&observer);
    account=nullptr; ClosePeer(); if (listener!=INVALID_SOCKET) closesocket(listener); listener=INVALID_SOCKET;
    if (stateLock!=INVALID_HANDLE_VALUE) CloseHandle(stateLock); stateLock=INVALID_HANDLE_VALUE;
    if (quoteStock) { quoteStock->RemoveObserver(&quoteObserver); quoteStock = nullptr; }
    if (wsaStarted) { WSACleanup(); wsaStarted = false; }
}
