# Takion phase 1 progress

## Probe run 2026-11-27 14:15:21-14:19:17 UTC (18:15-18:19 Dubai): DEMO account, LIVE, mode=SIMULATION

- ACCOUNT: DEMO. Source: the owner's statement (2026-11-27). Logs were not used to decide it.
- CORRECTION: an earlier version of this entry said "apparently on login JSUH". That was my inference from log
  file names and times; it is withdrawn. The extension session was on the DEMO account, not JSUH.
- 235 lines: 232 LIVE, 3 NO_LEVEL1_MESSAGES at start; userL1/extensionL1/extensionPrint YES; md = ext
  entitlements = 73727; 138 messages all valid; 14 distinct bid/ask; max silence 12.5 s; lockBusy 0; STOPPED.
  Offline re-check: consistent; raw compact values decode to the prices.
- Differs from the DEMO result at 10:07 UTC the same day (192 / 0, NOT_ENTITLED_FOR_EXTENSIONS). Cause unknown.
- NOT done: prices not compared with the screen at the same moment. No JSUH run is recorded.
- OPEN (to Takion): what TD_IsSimulation() reports and how an extension can tell that orders would be real.
- JSUH: owner says Takion confirmed in writing that read-only checks are allowed; orders NOT approved.

## Read-only quote probe for the REAL account - built 2026-11-27, NOT loaded anywhere

- Owner asks to test extension market data on a REAL account (read-only; supersedes "DEMO only" for this test
  alone; no order, armed stays NO). TakionBridge.dll and ExtensionSample.dll must NOT be loaded on REAL.
- `quote_probe/`: separate DLL, no config, no commands, no network, no account/position/order use. AMZN only,
  one line a second to `quote_probe/bin/quote_probe.txt`, stops after 600 lines. Refuses any build other than
  Data/Gui 1.0.8.129 + Utils 1.0.8.128.
- `verify_readonly.py` (in build.ps1): banned names in source AND in the resolved imports (22 vendor imports
  checked); a failing check deletes the DLL. Negative control: it rejects TakionBridge.dll.
- SHA-256 `60a99bf009db5e6d4bcda53cca487a83b001199d931c40121e047f6f771e372b`.
- OPEN BLOCKER: `C:\Program Files\Takion` and `Takion_Upgrade_x64` are 1.0.8.193; this SDK must never be
  loaded there. The REAL test is possible only if the real login works in the 1.0.8.129 folder.
- Proposed order: run the probe on DEMO first (expect NOT_ENTITLED_FOR_EXTENSIONS), then REAL.

## CONFIRMED in Takion DEMO: extensions have no market-data entitlement - 2026-11-27 10:07 UTC

Owner loaded DLL c9bf9e64... disarmed and ran the connector. Five QUOTE lines, identical apart from ages:
`status=NOT_ENTITLED_FOR_EXTENSIONS bid/ask/last=0 messages=18 valid=0 lockBusy=0 rawBid=0 rawAsk=0
userL1=YES extensionL1=NO extensionPrint=NO mdEntitlements=192 extEntitlements=0 loaded=true`.
Root cause of the zero quotes: the demo login is entitled to L1 as a USER, not for EXTENSIONS. Only the vendor
can grant it. Not fixable in our code; we do not use TD_Set*CustomEntitlements. Connector, position query OK.

## Zero quotes: entitlement evidence, diagnostics added - 2026-11-27 14:04 Dubai

Today's tests (owner): vendor sample Level1/Level2 blank while the native window showed a quote; our bridge
READY, NO_POSITION, 16 Level 1 messages then none, bid/ask/last 0; two load/unload cycles, no crash.

Evidence (Takion_JZZZ_112726.log, 04:21:08 ET, same shape on earlier logins):
`LOGGED to MarketData JZZZ 0 |...| 192 0 0 2 ... MD No Entitlements: NSDQ ARCA BATS BATY EDGA EDGX CQS CTS
NYSE AMEX OPRA XCME OTCB OTC2 BLUE  Ext No Entitlements: NSDQ ARCA BATS BATY EDGA EDGX UQDF UTDF CQS CTS ...`
- The first list OMITS UQDF and UTDF; the Ext list CONTAINS them. 192 = 0xC0 = UQDF(0x40)+UTDF(0x80) in the
  header's (commented-out) MdEntitlements enum.
- The SDK keeps two entitlement sets: Security::isEntitledL1() and isEntitledExtensionL1();
  TD_GetMarketDataEntitlements() and TD_GetExtMarketDataEntitlements().
Inference (strong, to be confirmed by the new QUOTE line): "Ext" = extensions; this demo login may show Nasdaq
quotes on screen but gives extensions none, so the quote getters answer zero. This also explains the vendor
sample's blank fields.
NOT established: the meaning of "Ext" from vendor documentation (it could mean "extended"); why exactly
messages stop after the first minute.

Changes: QUOTE now reports status, valid/raw values, message vs valid-quote counters, lock refusals,
userL1 / extensionL1 / extensionPrint and both entitlement masks. A zero or crossed read no longer replaces a
good quote or refreshes its age; "fresh" needs a valid bid AND ask. New dll_bridge/QuoteRules.h with offline
tests (tests/quote_rules_test.cpp), run by build.ps1. No order-path argument changed; no entitlement is set
or altered (the SDK's TD_Set*CustomEntitlements calls are deliberately NOT used).
Checks: quote tests PASS, stub self-test PASS, import check PASS, armed=NO.
TakionBridge.dll `c9bf9e647376461219def2731bda6670c6360b79074765dacf8b64aea04d9b28`. NOT yet loaded.

## Rebuild before the Friday pre-market test - 2026-11-27 11:56 Dubai

- Rebuilt all three from f8735829 (no source change). Stub self-test PASS; import check PASS against the
  running Takion folder (Takion2015_1_0_8_129_x64); connector with no flag: connection refused
  (DLL not loaded) = expected, nothing sent.
- The DLL was recompiled, so its hash CHANGED (same source, new build stamp):
  TakionBridge.dll `17d723988ff20e0e24e4a3a5ebf2789bbf1e59209c3447c3d49b88bbecd9bfc5`
  (was fbd64613...d80b). ExtensionSample.dll unchanged `2cca23807e70f7c6eeb40d2f7570e786d4061bee5df9276d32a059e0dbaf75d6`.
- `armed=NO`, no diagnostic line, no limitPrice line. Takion process running since 2026-11-25 22:03 local.
- Still NOT proven: crash fix (needs two load/unload cycles), quotes via the sample sequence.

## Takion crashes on 2026-11-25: caused by OUR bridge (root cause found and fixed) - 2026-11-26

Owner reported: Takion often freezes and closes after adding the DLL. Read-only investigation.

Evidence:
- Windows Application log: five `Takion.exe` crashes on 2026-11-25 at 16:35:33, 19:18:49,
  21:29:25, 21:42:39, 22:03:21 local. Faulting module `ucrtbase.dll`, exception `0xc0000409`,
  fast-fail code 7 (= `abort()`), called from Takion.exe's own code. Five dumps in
  `%LOCALAPPDATA%\CrashDumps` (`Takion.exe.31420/19316/19904/2844/36628.dmp`).
- In every dump `TakionBridge.dll` is NOT loaded and appears in the unloaded-module list.
  `ExtensionSample.dll` is in none of them: it was loaded once (13:18 ET) and did not crash.
- Takion's log for each of the five: in the same millisecond as
  `Unloaded Takion Extension ...TakionBridge.dll`, Takion logs `DisconnectedFrom` /
  `OnSocketReleased` for its MarketData, MarketSorter and HistoricalPrint connections, and five
  seconds later `Crash in MainThread ... ExceptionCode 3765269347` (0xE06D7363, a C++ exception).
- The five other unloads that day that did NOT crash have no socket-release line at all.
- It was always the SECOND diagnostic-mode unload within one Takion session.

Root cause (in our code): `ExtensionTerminate` called `WSACleanup()` unconditionally. In
diagnostic mode (and on any early return from initialisation) the bridge never called
`WSAStartup()`. Winsock is reference-counted per PROCESS, so each such unload removed one of
TAKION's references; the second one shut Winsock down for the whole process, Takion's sockets
died, and it aborted. The unconditional cleanup was in the original bridge; my diagnostic mode,
which returns before `WSAStartup`, is what triggered it. Fixed: cleanup only after our own
successful startup (`wsaStarted`).

CORRECTIONS to earlier entries, which blamed the network:
- The market-data/market-sorter disconnect at 07:35:28 ET and the "market sorter dropped at
  12:42:33, feeds reconnected 12:46:23" were NOT a VPN drop or an unstable connection. They
  were this bug (our unload) followed by the owner restarting Takion.
- "A stalled feed" as an explanation for the 07:33 zero quote was already ruled out later; it
  is doubly withdrawn now. (The HistoricalPrint failures from 07:24:15 are separate and
  unexplained.)

## Bridge changes after the crash analysis (2026-11-26)

1. Main-thread blocking review. Sockets were already non-blocking and polled from a 50 ms
   timer; the diagnostic uses timers, never sleeps. The one wait was `LockInquiryWaitLevel1()`
   (added 2026-11-25). It is removed: no waiting lock, no sleep and no blocking socket call
   remains in `Bridge.cpp` or `Diagnostic.cpp`. SDK calls stay on the main thread, as the SDK
   requires.
2. Quote sequence = the vendor sample's (LIMIT_EXTENDED only; MARKET_DAY untouched):
   `TD_ObtainStock(symbol, false)` -> `AddObserver` (ordinary) -> `Subscribe()` ->
   `TD_ReleaseStock`; bid / ask / last are copied on `TM_STOCK_UPDATE_LEVEL1` inside the
   non-waiting Level1 lock, on the main thread. The order path only uses those cached values
   and refuses with `NO_BID` (never received) or `STALE_QUOTE` (older than 15 s).
   New read-only command `QUOTE`; `connector.exe` with no flag now prints it five times.
   The diagnostic's optional observer probe uses the same sequence.
3. Manual price (single acceptance test): optional `limitPrice=NNN.NN` in the private ini.
   When set, that price is sent instead of the API bid. Guards kept and added: must be within
   10% of the latest close (a value this login can read), refused if above a known live ask,
   malformed value = the bridge does not start. All other guards (demo, armed, one order,
   clean account, reservation) unchanged. NOT set in the config.
4. Rebuilt. Stub self-test PASS, import check PASS, connector config check reaches
   "connection refused" (DLL not loaded) as expected. `armed=NO`.

NOT verified: that the crash is gone (needs two load/unload cycles in one Takion session), and
that the sample sequence delivers quotes on this login (needs the Friday test).


## Vendor sample built; how the sample reads quotes and sends orders (2026-11-25)

Owner: Takion's answers will take 1-2 weeks; find out ourselves. DEMO only, armed=NO.

### Step 1 - Takion's own ExtensionSample, unmodified, Release x64
- Built from `sdk/Extension/ExtensionSample` with no vendor file edited. Output (gitignored):
  `sdk/ExtensionOutput/ExtensionSample/x64/Release/ExtensionSample.dll`,
  SHA-256 `2cca23807e70f7c6eeb40d2f7570e786d4061bee5df9276d32a059e0dbaf75d6`.
- Two build-only deviations, both outside the vendor tree, in `vendor_sample_build/compat.props`:
  toolset v142 instead of the project's v140 (v140 is not installed), and one macro the v140
  STL used to define (`_HASH_SEED`, value 0xdeadbeef as in v140's `<xhash>`); warnings are not
  treated as errors. So "unmodified source", not "unmodified build environment".
- Its 2,576 vendor imports all resolve against the running 1.0.8.129 runtime (0 missing).
- The sample's headers and import libraries (`sdk/Extension/...`) are byte-identical to the
  ones the bridge uses (`sdk/Api/...`). Its Release settings differ from the bridge's only in
  `WIN32` being defined (no vendor header tests it) and whole-program optimisation.
- NOT loaded yet. The owner loads it.

### Step 2 - what the sample does (read from its source)
Quotes - tab "Level1, Level2" (`SampleDialogSettingMarketData.cpp`):
  `TD_ObtainStock(symbol, false)` -> `security->AddObserver(this)` (the ordinary observer, NOT
  the in-thread one) -> `security->Subscribe()` -> `TD_ReleaseStock(security)`; then on
  `TM_STOCK_UPDATE_LEVEL1` it reads `GetL1Bid()` / `GetL1Ask()` inside
  `LockInquiryLevel1()` / `UnlockInquiryLevel1()`, and on `TM_STOCK_UPDATE_LEVEL2` reads
  `GetL2Bid()` / `GetL2Ask()` inside the Level2 lock. All on the main (GUI) thread.
Differences from what our probes did: we used `TD_ObtainStock(symbol, true)` and
  `AddInThreadObserver`, and never called `Subscribe()`. The getters and locks are the same.
  Whether those differences matter is exactly what loading the sample will show.
Orders - `SampleDialogSettingVenue.cpp`: `account->SendOrder(...)` from a button handler on the
  main thread, same argument list as `dll_bridge/SendOrderArguments.inc`. The sample passes
  `maxPositionSize 0`, `noRedirect false`, wash policy `WOP_CANCEL`, oversell `OOP_SPLIT`,
  round-lot `RLP_ROUND_DOWN`; the bridge is deliberately stricter (`WOP_KEEP`, `OOP_REJECT`,
  `RLP_REJECT`, `noRedirect true`, position cap = quantity). The mnemonic is set only when
  `destination->HasMnemonic()`. The symbol is found with `TD_FindStock`, else
  `TD_FindSortableEquity`, else `TD_ObtainStock(symbol, false)`, and the order waits for
  `isLoaded()`. No init or "request" call that the bridge lacks was found for orders.
"Load Custom Extensions" (logon dialog): the headers expose it only as
  `autoLoadCustomExtensions` - whether extensions marked Auto are loaded at login. Our manual
  loads succeed either way (Takion logs "Loaded Takion Extension ... Release"). No evidence it
  affects data. Not verified beyond that.

SAFETY when the sample is loaded: it has tabs that SEND ORDERS (Order group: Venue, Swipe,
Borrow, Command, Cancel) and tabs that INJECT SIMULATED quotes, prints, snapshots and messages
into the running Takion (every "Simulate..." tab). Only the "Level1, Level2" tab is to be used.


## Observer probe result: NOT the answer (2026-11-25 22:02 and 22:05 local = 13:02 / 13:05 ET)

Owner approved the probe. Two disarmed loads, regular hours, feeds connected. No order.
Output kept as `dll_bridge/bin/diagnostic.seventh-20261125.txt`.

Verified:
- `TD_ObtainStock("AMZN", true)` returned the SAME object as `TD_FindStock`
  (`followedIsSameObject=true`); an in-thread observer was attached for five seconds.
- `observerMessages=0` in all ten samples, on both loads. Not one update reached the observer.
- Quote getters stayed zero throughout; the sweep at the end is unchanged (11/117, static
  values only, close 252.29).
- Observer removed and stock released cleanly on both loads.
- Takion's own print of the object at those instants again shows a live quote (see the log).

So following the symbol the way the 2015 guide describes changes nothing. Ruled out so far:
stalled feed, busy lock, wrong object of the two, header/vtable mismatch, compiler
mis-dispatch, missing subscription, missing in-thread observer.

NOT established: why an extension gets static data but no live quote and no update messages
from an object for which Takion itself prints a live quote. This cannot be settled from the
SDK, the samples, the guide or the logs. It is a vendor question (possibly an API market-data
entitlement on the demo login - a guess, flagged as such). Further progress by inspection
would mean reverse-engineering the vendor binaries, which is not being done.

Consequences for the LIMIT_EXTENDED test:
- The bridge prices the order from `GetL1Bid()`. That read is zero here, so the bridge will
  always refuse with NO_BID. That refusal is correct and stays.
- `executorConnected=false` on every load is also unexplained and must be asked.
- Option for the owner (NOT built): let the owner type the limit price into the private config
  for the single acceptance test, so the open TIF_GTX question can be tested without the
  quote API. It changes how the order is priced, so it needs an explicit decision.

Private config returned to its resting state: `armed=NO`, diagnostic keys removed,
LIMIT_EXTENDED block (NSDQ / ProA / 1 / 0 / mnemonic 0 / 20000 ms / quantity 10) unchanged.


## Getter sweep result (2026-11-25 21:41 and 21:48 local = 12:41 / 12:48 ET)

No order. Observer probe NOT run (not yet approved). Output in `dll_bridge/bin/diagnostic.txt`.

Verified:
- 11 of 117 simple getters are non-zero, identically on both objects (which are two different
  objects with two different virtual tables): tier size 100, contract size 1, entitlement and
  filter masks, and `GetLatestClosePriceCompact=4131668`, which decodes to **252.29** - exactly
  the `YClose=252.29` Takion logs for AMZN. So the getters DO work, for static data.
- `GetLastNbboPrintOrClosePrice`, `GetTCloseOrLastNbboPrintOrClosePrice` and
  `GetMidPointOrLastOrClosePrice` all return that same close price: every one of them fell
  back to the close, i.e. to this caller the object has no last print and no bid/ask midpoint.
- At the same instants Takion's own print of the object shows a live quote:
  12:41:07 `L1 243.46 40 / 243.51 240`, 12:48:53 `L1 244.03 40 / 244.12 120`.

Conclusion supported by the evidence: nothing is wrong with the build or the pointer. The
object holds static data we can read and live data we cannot see through the getters.
Leading explanation, NOT yet verified: the values the getters return are only maintained for a
caller that follows the security in-thread (the vendor guide's AddInThreadObserver point).
The observer probe is the test for exactly that.
Also seen in the Takion log: market sorter dropped at 12:42:33 and all feeds reconnected at
12:46:23 - the connection is unstable today (relevant to the price-node design).


## Sixth diagnostic: class identity (2026-11-25 21:19 and 21:34 local) - and a flawed test of mine

No order. Output kept as `dll_bridge/bin/diagnostic.fifth-20261125.txt`.

Verified:
- Both AMZN objects have their virtual table in the running `TakionData.dll`, i.e. they are a
  derived class from that DLL, not a bare base object.
- Calling slot 95 (`GetL1Bid`) explicitly returns 0, the same as the compiler's own call - so
  the compiler is not mis-dispatching; the function that lives in that slot returns zero.
- Still zero: open, high, low, volume, L1/L2 raw.

MY TEST WAS PARTLY INVALID: "overriddenSlots=398/398" and "GetL1Bid=OVERRIDDEN" prove nothing.
Inline virtual functions from the header are compiled separately into every DLL, so a derived
class's table differs from the base table in every slot whether or not the function is really
overridden. Do not read those words as evidence.

Runtime/SDK versions rechecked: Takion.exe, TakionData.dll, TakionGui.dll 1.0.8.129;
TakionUtils.dll 1.0.8.128; Utils.dll 1.0.8.119; header versions TakionUtils 1.0.8.128,
TakionGui 1.0.8.129, Utils 1.0.8.119, TakionData 1.0.8.127 (the loader accepted the set).

Still NOT established: why quote getters answer zero for an object Takion prints with a live
quote. Two probes added:
1. Getter sweep (read-only): calls all 117 zero-argument `const unsigned int&` getters of the
   object (slot list generated from the compiler's class-layout report into
   `dll_bridge/UIntGetterSlots.inc`) and lists the non-zero ones.
2. OPTIONAL, OFF unless `diagnosticObserver=YES`: subscribes to the one symbol with
   `TD_ObtainStock(symbol, true)`, attaches a counting in-thread observer (the vendor guide's
   point), samples the quote ten times, then removes the observer and releases the stock.
   This is a market-data subscription and an observer - more than the earlier "reads only"
   loads - so it needs the owner's explicit OK. Still no listener and no order path.
Rebuilt; stub self-test PASS, import check PASS. `armed=NO`, `diagnostic=READ-ONLY`,
`diagnosticObserver` not set.


## Fourth/fifth diagnostic: Takion sees the quote, our getters do not (2026-11-25 19:17 and 19:33 local)

Two more disarmed loads, output kept as `dll_bridge/bin/diagnostic.fourth-20261125.txt`. No order.

Verified:
- Our reads for AMZN, regular hours, feed connected: open, high, low, volume, L1 and L2
  bid/ask (raw values) are ALL zero, on both loads.
- `TD_LogSecurityState()` on the SAME pointer made Takion write, at 10:17:12-248 ET:
  `L1 240.13 80  240.18 120  240.17 240.17  MD`, followed by a full L2 book; and at
  10:33:13-889 ET: `L1 237.61 80  237.67 80`. So the object Takion holds has a live quote.
- Build mismatch on the base class is RULED OUT by two offline checks:
  the `Security` virtual table has 398 entries in our build (compiler class-layout report) and
  398 in the running `TakionUtils.dll`; and the kind of default value returned by each slot in
  the running DLL matches the header's declared order (113 of 114 "zero unsigned int" slots,
  including slots 93-102 and 109 around `GetL1Bid` = slot 95).
  (The other Takion builds on this PC - Program Files and Takion_Upgrade_x64 - have 410
  entries: this SDK must never be used with them.)

NOT established: why the virtual getters return the base default (zero) for an object Takion
itself can print. Next read-only check added to the diagnostic: the object's real class - which
module owns its virtual table, how many of the 398 slots it overrides, whether the quote slots
(GetL1Bid 95, GetL1Ask 96, GetLastNbboPrintPrice 109, GetL2Bid 87, GetLastPrice 115,
GetVolume 67, GetOpenPriceCompact 147) are overridden or still the base stubs, and the value
from calling slot 95 explicitly versus the compiler's call.
Rebuilt; stub self-test PASS, import check PASS. `armed=NO`, `diagnostic=READ-ONLY`.


## Third diagnostic: quote reads zero while the screen shows a live quote (2026-11-25 19:08 local)

Third disarmed load during regular hours, output kept as
`dll_bridge/bin/diagnostic.third-20261125.txt`. Owner read the screen at load time:
AMZN bid 241.70, ask 241.80. No order.

Verified:
- `mdConnected=true sorterConnected=true executorConnected=false`.
- BOTH objects (market-data stock and market-sorter equity): `isLoaded=true`, locks ok, and
  L1 bid/ask, last NBBO print, last price, L2 bid/ask all ZERO in all ten samples.
- Account: lock ok, position NONE, pending 0, clean check would pass.

What this rules out: a stalled feed / VPN drop (the feed was connected and the screen was live),
a busy lock, and "wrong one of the two objects".
What it does NOT settle: why the API getters return zero. Two candidates remain:
(a) this build reads the object wrongly (compile-flag or header mismatch with the running
binary - the quote getters are virtual functions), or (b) the fields really are empty for an
object nobody "follows" (the guide's AddInThreadObserver point).
`GetRoundLot=40` is plausible for AMZN (a 40-share round lot applies to stocks priced
$250.01-$1,000), so plain data members appear to be read correctly; that does not prove the
virtual-function table matches.
`executorConnected=false` is recorded but NOT understood: yesterday's manual demo orders were
accepted (`MRef=Simu...`), so the simulator may not use that connection. To be asked/verified
before any order.

Diagnostic extended (read-only, own file): raw compact L1/L2 values, and a ground-truth
cross-check against values Takion prints itself - open, high, low, volume - plus one
`TD_LogSecurityState()` call, which makes Takion write ITS OWN view of the same object into the
Takion log. If Takion logs a real bid for the object while our getters read zero, the build is
mismatched; if Takion logs zero too, the object is genuinely empty.
Rebuilt; stub self-test PASS, import check PASS. `armed=NO`, `diagnostic=READ-ONLY`.


## Second diagnostic: the API read a ZERO quote; vendor guide review (2026-11-25)

Second disarmed load, 16:33:55 local (07:33:55 ET), output kept as
`dll_bridge/bin/diagnostic.second-20261125.txt`. No order.

Verified:
- Ten samples over five seconds, all identical: `isLoaded=true`, Level1 lock ok,
  **bid 0, ask 0, last NBBO print 0**; account lock ok, position 0, pending buy/sell 0,
  clean-account check would pass.
- So the only pre-send check that fails is the bid. The 12:24 UTC refusal was therefore almost
  certainly `ERROR|NO_BID` (the connector of that run did not print it, so not proven).
- Takion log, same day (log clock = ET): MarketData and MarketSorter connected 03:23 / 03:27,
  both `DisconnectedFrom` at 07:35:28, reconnected 09:53:21. HistoricalPrint started failing at
  07:24:15, right after a `SystemTimeChange` at 07:24:12. AMZN's subscription snapshot at
  03:23:31 (before pre-market) was `Bid=0.00 Ask=0.00 Last=0.00`; the snapshot after the
  reconnect at 09:55:40 was `Bid=239.02 Ask=239.05`.
- NOT established: why the API value was zero at 07:33 while the feed still showed as connected.
  Candidates: the feed had already stalled at 07:24 (VPN idle drop, detected 07:35); or the
  object returned by `TD_FindStock` is not the one carrying the quote the window shows (a
  symbol can have a market-data "stock" and a market-sorter "equity").
- Yesterday's manual `BidBoxClose` orders were priced at the **L2** bid, not the L1 bid:
  `L2=255.32x255.84 L1=255.50x255.84`, order price 255.32. The bridge uses the L1 bid. Which
  one the test should use is the owner's decision; nothing changed.

Vendor "Starters Guide" (R2, 2015) checked against the bridge:
1. Locking - the bridge used the NON-waiting `LockInquiryLevel1()` and returned
   `LEVEL1_BUSY` on failure. The guide and the sample use the waiting form for a one-off read.
   Changed to `LockInquiryWaitLevel1()` (LIMIT profile only). The lock was NOT the cause today:
   it succeeded in all ten samples.
2. Observer / subscription - the order path calls `TD_ObtainStock(symbol, true)` and reads the
   bid in the same call if `isLoaded()`; it adds no in-thread observer to the security and does
   not wait for a first quote. It CAN read a zero bid, and today it did (refused safely as
   NO_BID). Whether following the security with `AddInThreadObserver` is required for the L1
   fields to fill is not verified.
3. The guide says API trades do not appear in the Takion application. Evidence for any order
   is therefore the Takion log file and the bridge's own execution callback, never the windows.
4. VPN drops after 30 minutes of inactivity - recorded for the price-node design: a feed can
   look connected while stale or empty, so any price source needs its own freshness check and
   reconnect handling, and an order must never be priced from an unverified quote.

Diagnostic extended again (read-only, own file): connection flags (market data, market sorter,
executor) and, for BOTH the stock object and the market-sorter equity object, L1 bid/ask, last
NBBO print, last price, L2 bid/ask. Rebuilt; stub self-test PASS, import check PASS.
`armed=NO`, `diagnostic=READ-ONLY`.


## Second attempt refused by the bridge before any order (2026-11-25 12:24 UTC)

- After the stub fix: armed, DLL loaded, `READY`, `POSITION|AMZN|0`, signal seeded 12:24:00,
  `connector.exe --execute-demo-limit` -> `STOP: Bridge rejected request or returned unmatched
  state`. NO ORDER WAS SENT: zero ORDER_SENT / ORDER UPDATE lines in `Takion_JZZZ_112526.log`,
  and the bridge LIMIT state folder still holds only `bridge.lock` (no reservation).
- Which pre-reservation check refused is NOT known - the connector did not print the bridge's
  text. The owner did not report a bid for this attempt and Takion's log shows its
  HistoricalPrint connection failing around that minute; a missing bid is a guess only.
- The owner's order approval is treated as USED. A fresh approval is required for any attempt.
- Config back to `armed=NO`; stub stopped and extension removed by the owner.
- With the owner's approval, renamed (not deleted), suffix `20261125-refused-nothing-sent`:
  connector `intent.json` and `submission-attempt.json`, stub `signal.json`.
- Connector now prints the bridge's exact refusal (`Bridge refused: ERROR|...`).
- Diagnostic extended (still its own file, no order path): ten samples half a second apart of
  the pre-send conditions - isLoaded, L1 lock, bid / ask / last NBBO print, account lock,
  position, pending buy and sell shares, and whether the clean-account check would pass.
- Rebuilt; stub self-test PASS, import check PASS. `diagnostic=READ-ONLY` re-added with
  `armed=NO`. First diagnostic output kept as `diagnostic.first-20261125.txt`.


## First order attempt aborted before any order: stub TLS bug (2026-11-25 12:14 UTC)

- Owner approved one 10-share BUY LIMIT demo order. Bid read by the owner (244.50 x 244.99),
  position 0, no pending orders. Bridge armed, DLL loaded, read-only check `READY`,
  `POSITION|AMZN|0`. One signal seeded 12:10:49 UTC, stub started.
- `connector.exe --execute-demo-limit` printed only "HTTPS unavailable" for 80 s. NO ORDER WAS
  SENT: no connector state folder was created (no intent, no attempt), and the bridge LIMIT
  state folder held only `bridge.lock` (no reservation, no order record).
- Cause, proven: the stub loaded its PFX with `X509KeyStorageFlags.EphemeralKeySet`, which
  Windows TLS cannot serve from, so every handshake was dropped. The self-test never opens a
  socket, so this path had never run. Changed to `DefaultKeySet` (no Windows store is touched).
  After the rebuild: TLS 1.2 handshake OK, certificate pin equals the configured pin,
  authenticated `GET /signals` returns 200 `null`.
- Config set back to `armed=NO` during the fix; extension unloaded by the owner.
- With the owner's approval the expired, never-used signal was RENAMED (not deleted) to
  `server_stub/state-limit-extended/signal.expired-unused-20261125.json`.
- Rebuilt all three (DLL hash unchanged). Stub self-test PASS, import check PASS.


## Disarmed diagnostic result: runtime-verified values (2026-11-25 14:01 local)

Owner loaded the DLL disarmed with `diagnostic=READ-ONLY`, removed it, no Takion error.
Full output kept in [DIAGNOSTIC_2026-11-25.txt](DIAGNOSTIC_2026-11-25.txt). No order was sent.

Verified from the running 1.0.8.129 demo:
- `TD_IsSimulation=true`, `TD_IsTradingAllowed=true`, configured account found, `isSimulation=true`.
- Destination `NSDQ`: found, id `0x1`. **`HasMnemonic=0 (MT_NONE)`** - NSDQ takes no mnemonic,
  so `mnemonic=0` is the correct value, not a guess. (AMEX, NYSE, LEVL and SOR do report one.)
- **`GetSupportTifExtended=1 (STE_YES)`** - NSDQ supports the Extended TIF.
- Routing `ProA`: found, **id 1, subtype 0**, long name `RI_PROACTIVE`, `isMinQtySupport=false`.
  These equal the values in the manual-order log lines.
- AMZN: loaded, **`isRoundLotsOnly=false`, `GetRoundLot=40`**. The runtime does not flag AMZN as
  round-lots-only; the 10-share minimum is the vendor's statement, not something this API shows.

Still NOT verified: that the route accepts LIMIT + TIF_GTX + tifMillisecond=20000 when sent
through the API. Support for Extended is proven; acceptance of this exact encoding needs the
one approved demo order (or Takion's answer).

Private config updated, still `armed=NO`: route `NSDQ`, profile `LIMIT_EXTENDED`, quantity 10,
routingName `ProA`, routingId 1, routingSubType 0, mnemonic 0, limitTifMilliseconds 20000, in
both `bridge.local.ini` and `local_secrets.json`. `diagnostic=READ-ONLY` removed. File
permissions unchanged (current user only). Connector config now validates and stops at
"connection refused" because the DLL is not loaded - expected. Stub self-test PASS.


## Vendor answer, log evidence, read-only diagnostic (2026-11-25)

### Vendor-confirmed
- **Takion confirmed: AMZN cannot be 1 share on this demo route; the minimum is 10 shares.**
  The LIMIT_EXTENDED test quantity is therefore 10. MARKET_DAY (one BUY MARKET/DAY share) is
  left exactly as it was and is NOT evidenced as accepted by this route.
- Still open with Takion: the mnemonic for NSDQ/ProA, and acceptance of
  ORDER_TYPE_LIMIT + TIF_GTX + tifMillisecond=20000 through the API.

### Read-only evidence (no order, no keystroke, no DLL load)
- `Takion_JZZZ_112426.log` holds every manual order of the three log files: 5 BUY orders
  (2 RIBB, 3 AMZN). All five: quantity 10, `TYPE=Limit`, `Dest=NSDQ (0x1)`,
  `RoutingName=ProA RoutingId=1 RoutingSubType=0`, `TIF=Extended@00:00:20-000`,
  `Com=BidBoxClose`. One RIBB sell ticket is `TIF=Extended` with no duration.
- All three AMZN orders reached `OnMarket` (`MRef=Simu4..6`) and were then cancelled by hand
  (`CancelAck` -> `DEAD ... Canceled`). So the route ACCEPTS a 10-share AMZN limit/extended order
  entered from the Takion window. None filled. No order of any other size exists in the logs,
  and there is no rejection line for an order.
- The logs contain the word "mnemonic" zero times. The order line reads
  `RTE=ProA (1)  40000 ClId=...` with TWO spaces before `40000`. That is consistent with an empty
  field in front of it, but the field is unlabelled, so this is NOT taken as proof of "no
  mnemonic", and `40000` is still not treated as one.
- `Takion.ini` (514 bytes) has no destination, routing, mnemonic or TIF entry.
- SDK: `enum MnemonicType { MT_NONE = 0, MT_MNEMONIC, MT_MM }`, `Destination::HasMnemonic()`,
  `enum SupportTifExtended { STE_NO = 0, STE_YES = 1 }`, `Destination::GetSupportTifExtended()`,
  `Destination::FindRoutingByName()`, `DestinationRouting::GetId()/GetSubType()/isMinQtySupport()`,
  `Security::isRoundLotsOnly()/GetRoundLot()`. The vendor sample sets the mnemonic ONLY when
  `destination->HasMnemonic()` is non-zero, otherwise 0, and builds it from a text box of up to
  4 letters/digits with `U_RepresentStringAsUnsignedNumber` - i.e. a mnemonic is TEXT packed into
  a number, not a decimal number.

### Phase 1 completeness
- Present and building: bridge DLL, connector, local stub, both profiles (MARKET_DAY,
  LIMIT_EXTENDED), the guards, the offline tests.
- Not done / not provable offline: nothing has ever been loaded into Takion, so loading,
  demo-flag behaviour, callbacks, route acceptance and fills are all unverified.
- Known limits: a partial fill is not accumulated - any execution whose size differs from the
  configured quantity stops in RECONCILE (safe, but a 10-share order filled in pieces needs a
  manual check). The bridge parses `mnemonic` as a decimal number while the SDK sample packs
  text; harmless if the destination reports MT_NONE, must be changed before use otherwise.

### Bugs fixed (LIMIT_EXTENDED only; MARKET_DAY values are identical because its quantity is 1)
1. `maxPositionSize` was the literal 1 while the profile allows up to 10 shares. Now the
   configured quantity.
2. The fill check compared the execution size with the literal 1, so a correct 10-share fill
   would have been recorded as RECONCILE. Now the configured quantity.
3. `LEVEL1_BUSY` / `NO_BID` were returned AFTER the durable reservation, so a transient quote
   condition permanently consumed the one-order allowance without sending anything. The L1 read
   now happens before the reservation.

### Read-only diagnostic added
- New file `dll_bridge/Diagnostic.cpp`, a separate translation unit with no order, cancel or
  replace call, no socket, no observer and no market-data subscription.
- Runs only with `diagnostic=READ-ONLY` in `bridge.local.ini` AND `armed=NO`. With the key
  present and armed set to anything else it refuses and starts nothing. When it runs, the
  bridge returns before creating its listener and timer, so the order path is not reachable in
  that load.
- Writes `dll_bridge/bin/diagnostic.txt`: runtime versions, simulation flags, whether the
  configured account is found, and for NSDQ/ProA: HasMnemonic and its type,
  GetSupportTifExtended, destination id, routing id / subtype / isMinQtySupport, every routing
  of the destination, every destination name; for the configured symbol: isRoundLotsOnly and
  GetRoundLot. The symbol is only FOUND, never subscribed - it must be open in a Takion window.
- `diagnostic=READ-ONLY` appended to the private ini (armed verified NO, route still empty,
  file permissions unchanged; no value printed).
- Rebuilt all three components. Stub `--self-test` PASS, `verify_imports.py` PASS against the
  .129 runtime. The DLL has NOT been loaded; the owner approved a disarmed load for this
  diagnostic only, and no order.


## Read-only hotkey and route audit (2026-11-24)

- Inspected the active 1.0.8.129 x64 demo runtime, `Takion.ini`, supplied SDK
  headers, and current `Takion_JZZZ_112426.log` without sending a keystroke,
  loading the bridge, or changing Takion configuration.
- The log records the configured buy command as `BidBoxClose` and the sell
  command as `OfferBoxClose`. Completed simulated AMZN buy entries use
  destination `NSDQ` (id logged as `0x1`), routing name `ProA`, routing ID `1`,
  routing subtype `0`, quantity `10`, order type `Limit`, and `Extended` TIF.
  The log does not print a mnemonic; no nonzero mnemonic evidence was found.
- `Escape` is logged as `CXL_ALL`, followed by `CANCEL SENT`, `CancelAck`, and
  canceled/dead updates for each pending order. It cancels pending orders; it
  does not merely clear the ticket or close a position.
- The log encoding confirms the sell shortcut command (`S___N___L`), but does
  not expose a readable `Shift+1` label for the buy binding (`S___N___A`). A
  non-executing inspection of the UI key-map remains necessary to confirm that
  label exactly.
- These observed orders are LIMIT/Extended and are not evidence that a one-share
  MARKET/DAY order is accepted by the same route. Therefore private bridge and
  connector configuration remains `route` empty, `destinationStatus=pending`,
  and `armed=NO`; no route was guessed or promoted.
- Rebuilt all three components and reran the offline stub safety suite. Both
  completed successfully. Nothing was loaded into Takion or submitted.

## Separate LIMIT/Extended acceptance preparation (2026-11-24)

- Added a second `LIMIT_EXTENDED` bridge profile without changing the existing
  `MARKET_DAY` behavior. The profile accepts configurable quantity 1 through
  10, obtains a nonzero L1 bid while holding the SDK inquiry lock, uses
  `ORDER_TYPE_LIMIT`, `TIF_GTX`, and the explicitly configured route fields.
- The profile rejects initialization unless the private configuration explicitly
  supplies destination, routing name/ID/subtype, numeric mnemonic, and the
  observed 20,000 ms extended duration. Before reservation it also rejects a
  route without Extended-TIF support, a missing mnemonic when the runtime
  destination requires one, or an odd-lot amount for a round-lots-only stock.
  The route's mnemonic and one-share acceptance remain unverified, so existing
  private config is intentionally unchanged: route empty and `armed=NO`.
- Connector/stub support matching `--seed-limit` and `--execute-demo-limit`
  commands and use isolated `state-limit-extended` directories. They validate
  the configured quantity and LIMIT signal type, preserve create-only intent,
  attempt, reservation and fill records, and stop for rejection/cancellation or
  reconciliation. No sell/short or cancellation command is exposed by this
  test profile.
- Runtime instructions and remaining support questions are recorded in
  [DEMO_TEST_PLAN.md](DEMO_TEST_PLAN.md). Rebuild, profile-gate safety tests,
  and vendor import-resolution checks pass; no DLL has been loaded and no order
  submitted.

## LIMIT_EXTENDED evidence resolution (2026-11-24)

- SDK evidence: `TIF_GTX` is the documented Good Till Crossing value, and the
  destination API exposes Extended support through `GetSupportTifExtended()`.
  `Account::SendOrder` takes a separate `tifMillisecond` argument; the observed
  `Extended@00:00:20-000` records supply the 20,000-ms test value. Acceptance of
  that encoding by the configured demo route remains runtime/vendor evidence,
  not an offline proof.
- SDK evidence: `Destination::HasMnemonic()` distinguishes `MT_NONE` from a
  mnemonic-required destination. Consequently zero/default mnemonic is an API
  possibility only when the loaded destination reports `MT_NONE`. No supplied
  header, sample, configuration file, or historical log identifies the numeric
  mnemonic for `NSDQ`/`ProA`; the repeated unlabelled `40000` token cannot be
  safely classified as one.
- SDK evidence: stocks expose `GetRoundLot()` and `isRoundLotsOnly()`, while
  `SendOrder` carries a round-lot policy. This establishes API-level odd-lot
  handling but does not establish that JZZZ's NSDQ/ProA demo route accepts an
  AMZN one-share limit order. The only observed accepted manual size is 10.
- Bridge now checks Extended support, required mnemonic, and round-lots-only
  status before taking its durable reservation. It returns a refusal rather
  than changing quantity, routing, or TIF. Existing private configuration and
  all prior state remain untouched and disarmed.
- Rebuilt bridge, connector, and stub; profile-gate self-test and static vendor
  import resolution pass. The DLL was not loaded, and no hotkey or order was
  triggered.

## Local configuration completed with destination pending (2026-11-24)

- Owner supplied demo account and test symbol and authorized automatic local setup,
  including pending destination if no authoritative route could be found.
- Stopped only prior interactive setup process 14724, after confirming its command
  referenced this worktree's setup script, to avoid concurrent setup. No Takion
  process stopped or modified.
- Inspected runtime directory/configuration key names and log destination/routing
  fields without printing login values. No destination entries were found. SDK
  exposes TD_CreateDestinationIterator, TD_GetNextDestination and
  TD_FindDestinationByName, but these require the in-process runtime. They were
  not called, and no code was loaded into Takion. Simulation-named local account
  files are evidence of local demo usage, not evidence of venue eligibility.
- Updated prepare-local.ps1 with optional account/symbol/destination parameters
  and DestinationPending. Pending mode stores an EMPTY route, not a guessed name.
  Existing trading/startup guards remain unchanged.
- Setup script completed successfully. Created ignored connector/local_secrets.json,
  server_stub/local_certificate.pfx and dll_bridge/bin/bridge.local.ini. Account
  and symbol stay local; destinationStatus=pending, route empty, armed=NO.
- Verified separate 256-bit authentication tokens, consistent bridge token,
  certificate pin, localhost identity, validity period and RSA private-key
  signing/verification. Certificate is a local PFX; no Windows trust-store change.
- All three private files have inheritance disabled and access limited to the
  current Windows user. git check-ignore confirms exclusion; git ls-files lists
  none of the private files. No private values printed or committed.
- No reservation, duplicate-protection or reconciliation files removed. No order,
  signal, DLL load, production access or existing trading-logic modification.
- Support must confirm the exact destination name and market-order availability
  for the configured demo account, AMZN, BUY 1 share, MARKET/DAY, including any
  required routing ID/name/subtype/mnemonic and whether default routing is valid.
- Setup readiness remains blocked on destination confirmation; owner approval is
  still required before DLL loading and demo acceptance.
- Final checks pass: six offline safety cases, vendor import resolution, running
  .129/x64, and absence of TakionBridge.dll in the running process. Connector
  intentionally exits with Invalid local configuration for the empty route
  before opening a socket; this is the expected fail-closed result, not a setup
  failure. No setup errors occurred. Git status remains only new takion/ files.

## Phase 1 implementation and build (2026-11-24)

Owner confirmed DEMO login, connected VPN, and running .129 from Downloads, then
explicitly authorized building Phase 1 and required a stop before DLL loading.

### Step 1 prerequisites resolved

- Latest read-only process inspection found .129 executable and data/GUI DLLs,
  bundled TakionUtils .128, and system CRT/MFC 14.52.37029.0. Earlier .193 and
  app-local-runtime observations are superseded for this running instance.
- Standard .129 package uses Release. ReleaseD is NOT interchangeable: the vendor
  sample defines T_RELEASED and iterator level 1 for ReleaseD. Built standard
  Release with iterator level 0, x64, v142, /MD, dynamic MFC, C++14 (the old headers
  use std::binary_function removed in C++17). Vendor headers were not edited.
- Extracted supplied SDK/sample into ignored sdk/ under takion; no other workspace
  files or application installation files were changed.

### Step 2 implemented and compiled

- DLL: [Bridge.cpp](../dll_bridge/Bridge.cpp), [project](../dll_bridge/TakionBridge.vcxproj).
  Authenticated nonblocking loopback socket on 17891, main-thread timer for SDK
  calls, version checks, simulation/account checks, configured symbol/destination,
  one BUY MARKET share, existing-position/pending-order checks, execution observer,
  position snapshots. No automatic signal exists on DLL load.
- Durable reservation precedes SendOrder. One order allowance per state directory;
  fresh keys cannot bypass it. Uncertain restart state becomes RECONCILE and never
  auto-resubmits. Native state and connector intent must not be deleted to retry.
- C# console connector polls HTTPS with per-user bearer token and pinned TLS cert,
  writes intent/attempt before submission, queries status after failures, logs
  positions, and reports actual fill idempotently. Installed .NET Framework compiler
  was used; no new SDK or dependency was installed.
- C# local stub provides GET /signals and POST /fills on loopback HTTPS 18443,
  manual one-signal seeding, ten-minute signal expiry enforced by connector, and
  persistent duplicate/conflicting fill handling. No real backend integration.
- Built artifacts: dll_bridge/bin/TakionBridge.dll, connector/bin/connector.exe,
  server_stub/bin/server_stub.exe (all ignored build outputs).
- [build.ps1](../build.ps1) builds all three. PowerShell's execution policy required
  process-local -ExecutionPolicy Bypass; no system policy was changed.

### Validation completed

- All three builds pass.
- Stub --self-test passes: duplicate fills, conflicting fills, key isolation,
  create-only persistence, one-share validation, and crash/retry submission gate.
- Read-only PE inspection verifies x64, 23 extension exports, and all imported
  vendor symbols/ordinals resolve against the provided .129 runtime. It does NOT
  execute LoadLibrary or certify callback/runtime behavior.
- Setup PowerShell syntax parsed; required certificate APIs present. Setup itself
  has not run. No real secrets, private certificate or bridge configuration created.
- git status shows only new takion/; existing tracked files unchanged. No commit,
  push, deployment, production database access, Takion load, or order submitted.

### Step 3 owner checkpoint — not yet executed

- [prepare-local.ps1](../prepare-local.ps1) prompts locally for demo account,
  symbol and destination; generates restricted local secrets and an untrusted
  localhost certificate file, without touching Windows certificate stores.
- Planned secrets remain connector/local_secrets.json (gitignored). No Takion
  password or VPN password is required by the connector.
- Bridge setup defaults armed=NO. Follow [DEMO_TEST_PLAN.md](DEMO_TEST_PLAN.md),
  first local configuration, then separately load disarmed DLL, then separately
  arm/seed the one-share demo test. Agent stopped before all these operations.
- Demo flag semantics, destination acceptance, extension loading, callbacks,
  actual fill and live retry/restart acceptance remain unverified. No claim that
  Phase 1 works end-to-end yet. Production merge proposal waits for demo success.

## Running Takion inspected (2026-11-23)

- Owner reports Takion running and authorizes inspection. Read-only process/module inspection finds PID 19252 at C:/Program Files/Takion/Takion.exe.
- Running executable is x64, file/product version 1.0.8.193, NOT the inspected .129 archive version. Loaded TakionData, TakionGui and TakionUtils are also 1.0.8.193.
- Loaded app-local runtimes: mfc140.dll 14.0.24215.1; MSVCP140.dll and VCRUNTIME140.dll 14.13.26118.0. These predate v142; installed system redistributables alone will not resolve the app-local runtime issue. Vendor-supported runtime update or matching older build toolchain must be settled before v142 DLL loading.
- SDK remains 1.0.8.129; version matching is still unresolved for the running app. Request matching .193 SDK/sample/x64 libraries or vendor instructions to run the supplied .129 demo.
- No app interaction, credential inspection, orders, builds, runtime replacement or installation performed. Demo login/account status not established by process inspection.

## New runtime archive inspected (2026-11-23)

- Owner provided C:/Users/initi/Downloads/Takion2015_1_0_8_129_x64.zip. Read directly in memory; ZIP CRC integrity passes.
- Contains Takion.exe and 17 DLLs; no installer or setup instructions included.
- PE machine fields confirm x64 for Takion.exe, TakionData.dll and TakionGui.dll. Each has file/product version 1.0.8.129.
- These three binaries import release mfc140.dll, MSVCP140.dll and VCRUNTIME140.dll. This is a matching-version runtime candidate; final extension configuration and loading remain to be verified.
- Takion.exe SHA256: a62239f3b742088d7208b979050ef4b18662d5a58afee90499335881cba21075 (local fingerprint, not vendor authenticity verification).
- Nothing extracted, installed, launched or built. Wait for owner before PC installation/build steps. Existing .73 installation is not modified.

## Toolchain installed and verified (2026-11-23)

- Read-only vswhere/file inspection confirms Visual Studio Community 2026 version 18.12.12412.261, complete installation, no reboot required.
- v142 toolset directory 14.29.30133 contains x64 compiler 19.29.30159.0 and linker 14.29.30159.0.
- Verified C++ headers and x64 CRT import library, ATL/MFC headers, x64 mfc140.lib, mfc140u.lib and atls.lib, and MSBuild executable are present.
- No compiler, linker, build or runtime launch performed; verification establishes installed files, not a successful build.
- Owner has requested Takion demo upgrade to 1.0.8.129. Explicit hold: build nothing until Takion supplies the matching version.
- Branch remains codex/takion-phase1.

## Demo version mismatch (2026-11-23)

- Owner reports installed demo version 1.0.8.73; supplied SDK/sample package is 1.0.8.129. Build remains paused.
- Rechecked R2 guide: extensions must use the same API version as the running application; cross-build loading must be avoided.
- Supplied TakionUtilsApi.h UpdateHeaderCompatible (line 26108) compares exported component header versions for equality with loader versions. Sample exports these version functions, including TakionDataHeaderVersion and TakionGuiHeaderVersion. Component versions are independently numbered.
- Cannot certify .129 extension loading in .73; .73 loader implementation was not inspected. Treat the pair as unsupported/incompatible for phase 1. MSVC toolset compatibility does not remove Takion API matching requirements.
- Preferred request to Takion: supported demo upgrade to 1.0.8.129 x64 with matching extension-enabled runtime/configuration and installation instructions. If demo must remain .73, request complete .73 SDK headers, x64 import libraries and matching extension sample instead. Do not replace individual runtime DLLs or falsify exported versions.
- No build, load or installation performed by agent.

## Toolset decision (2026-11-23)

- Owner sees no v140 option in Community 2026; desktop C++ selection currently shows 11.89 GB (not established as download bytes).
- Correct earlier wording: v140 is the supplied project's selected toolset, not proof that later toolsets are incompatible.
- Microsoft documents v140/v141/v142 binary compatibility, subject to newer-or-equal linker and redistributable and no cross-version LTCG object mixing: https://learn.microsoft.com/en-us/cpp/porting/binary-compat-2015-2017
- Parsed PE import tables in memory: supplied ReleaseD Takion.exe, TakionData.dll, TakionGui.dll and UtilsGui.dll import mfc140.dll, MSVCP140.dll and VCRUNTIME140.dll. Supplied ReleaseD SDK libraries contain import records.
- Select v142 14.29 with matching v142 x86/x64 MFC and ATL in Community 2026. Plan x64 ReleaseD with dynamic release CRT/MFC and unchanged vendor headers/configuration macros. Ensure loaded runtime is new enough; do not mix old app-local runtime files or Debug libraries. Actual Takion extension loading remains untested, not vendor-certified by this investigation.
- Owner to select components and report resulting size before installation. No build or installation performed.

## PC prerequisite inspection (2026-11-23)

- Owner authorizes read-only PC inspection and confirms Takion and VPN are not installed.
- vswhere and uninstall registry show Visual Studio Build Tools 2026 18.5.2 only; no Visual Studio IDE found.
- Installed compiler directory is 14.50.35717 with x64 compiler present; MFC header absent. vswhere v140 component query returned no installation, and standard VS14 compiler, libraries and MFC paths are absent.
- No software installed or launched by the agent.
- DOCX hyperlink relationships point to ftp://ftp.takiontechnologies.com/ and ftp://ftp.takion.com; access/current availability not verified. Use vendor-provided access locally only.
- Guide describes Cisco VPN 5.0.07.0440 (appendix inconsistently says 5.0.07.0410), IPsec. This old guide does not establish a current supported Windows VPN package; obtain Takion's current client/profile before installing VPN.
- Next owner step: open official Visual Studio Community installer to workload selection, then pause. Exact payload size is installer-dependent; no measured download size yet. Component selection and matching v140 MFC verification follow before DLL build.

## Step 1 — SDK inspection (2026-11-23)

- Created local branch `codex/takion-phase1` from `release/kit-n`; initial working tree clean.
- Owner confirms written trading permission, demo account, and SDK are available.
- Read supplied `C:/Users/initi/Downloads/API 1 (2).zip` in memory; no vendor executables run or SDK files installed.
- Archive contains API, extension source, Excel extension source/binaries, x64 Debug and ReleaseD runtime packages, and the R2 DOCX starter guide.
- Package version: 1.0.8.129. Component header versions differ: TakionData 1.0.8.127, TakionGui 1.0.8.129, TakionUtils 1.0.8.128. Preserve supplied component versions; do not rewrite them to match the package label.
- Extension sample project explicitly selects v140 (Visual Studio 2015 C++ toolset) and dynamic MFC. Supplied libraries/runtimes are x64. The 2015 starter guide's VS2010 SP1 instructions predate this project and must not drive toolchain selection.
- Documented DLL loading: main bar > New Extension; extension window > Add > select DLL. Optional auto-load uses Selected > Make Auto plus Load Custom Extensions at login. Keep auto-load off during initial demo testing.
- DLL exports include ExtensionInitialize, ExtensionTerminate, version/header compatibility accessors, and main-thread callbacks. Match Takion version, architecture and build configuration.
- Order enums include market, limit, stop, stop-limit and pegged, plus specialized/legacy variants. Deprecated close-order types direct callers to market/limit with TIF_ATC. Enum presence does not establish demo route availability.
- Observer callbacks deliver TM_NEW_EXECUTION with Execution data; order status/error messages and TM_NEW_POSITION, TM_UPDATED_POSITION, TM_POSITION_DELETE support tracking. Samples include execution reports and account recovery. Respect account/security inquiry locks and thread ownership; socket workers must not call trading APIs arbitrarily.
- Order API exposes client/user identifiers; SDK inspection has not established broker-enforced idempotency. Implementation must persist deduplication before submission and stop for reconciliation on ambiguous outcomes rather than blindly resubmit.

## Missing / next checkpoint

- Confirm installed Visual Studio toolset/MFC availability and matching Takion demo executable version/configuration.
- Confirm provider-approved current VPN client/profile and available demo route for a one-share market order; never infer these from the old guide.
- Confirm demo simulation detection and account allowlist before any submission.
- Guide contains old claims about API trades not appearing in the GUI; actual demo order/execution visibility must be verified in the acceptance test.
- No application code, compilation, installation, VPN connection, Takion launch, orders, commits, pushes, deployment, or production access performed.
- Stop before PC setup/build/runtime actions and wait for the owner's result, per safety rule 6.
- Planned secret file: `takion/connector/local_secrets.json` (ignored by `takion/.gitignore`). Owner alone supplies secrets locally; never include them in chat or logs. Takion credentials should remain in the Takion login flow unless an actual integration need is established.
- Step 2 pending: loopback DLL bridge, C# connector with visible log, HTTPS local stub, durable idempotency and fill reporting. All code confined to `takion/`.
- Step 3 pending: owner-operated build/load/VPN/demo test, exactly one one-share signal, execution confirmed in Takion and stub, then retry/restart duplicate checks.

## 2026-11-28 - vendor confirmations recorded, bridge DLL identified (documents only)
- TakionBridge.dll unchanged, SHA-256 c9bf9e647376461219def2731bda6670c6360b79074765dacf8b64aea04d9b28. Email drafted
  (EMAIL_TAKION_DRAFT.md), not sent. Plan section 14: blockers and test roadmap. Nothing built, loaded, tested or pushed.
