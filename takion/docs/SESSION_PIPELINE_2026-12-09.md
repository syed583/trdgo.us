# Takion session pipeline, first version (read only), 2026-12-09

Local work. Nothing was loaded into Takion, nothing was pushed, the VPS was not touched, no order code was added.
Built DLL (not loaded anywhere): `takion/monitor/bin/TakionMonitor.dll`, SHA-256 `c11bd39548a820f60a1c7b4413ae7b7182cf6b667a2124173aae34b637eede7b`,
158,208 bytes; `verify_monitor.py` PASS on the source and on the 31 imports of the built DLL (no trading name, no network).

## SDK names, read from the 1.0.8.129 headers (`takion/sdk/Api`)

| Need | Function or constant | Header and line |
|---|---|---|
| Live or simulated | `bool WINAPI TD_IsSimulation()` | TakionDataApi.h:23822 |
| Market-data mask, user | `unsigned __int64 WINAPI TD_GetMarketDataEntitlements()` | TakionDataApi.h:24234 |
| Market-data mask, extension | `unsigned __int64 WINAPI TD_GetExtMarketDataEntitlements()` | TakionDataApi.h:24239 |
| Market data connected | `TD_IsMarketDataConnected()` | TakionDataApi.h:23928 |
| Entitlement-change messages | `TM_ENTITLEMENTS_CHANGED`, `TM_EXT_ENTITLEMENTS_CHANGED` from `TD_GetAdminObservable()` | TakionDataApi.h:814-815, 3563-3573, 18336 |
| userL1 / extensionL1 / extensionPrint per symbol | `isEntitledL1()`, `isEntitledExtensionL1()`, `isEntitledExtensionPrint()` | TakionUtilsApi.h:8813-8817 |
| The same, account wide | `TU_IsLevel1QuotesEntitled(bool nasdaq)`, `TU_IsPrintsEntitled(bool nasdaq)`, `TU_IsExtensionLevel1QuotesEntitled(bool nasdaq)`, `TU_IsExtensionPrintsEntitled(bool nasdaq)` | TakionUtilsApi.h:26724-26746 |

Not used: `TD_IsTradingAllowed()` (TakionDataApi.h:24096) is an order-side call; the monitor has none.

## What changed

1. **`takion/monitor/TakionMonitor.cpp` (version 1.1, still read only).**
   - The snapshot gets `"environment"` ("LIVE", "SIMULATION" or "UNKNOWN"), straight from `TD_IsSimulation()`. UNKNOWN until an
     account is logged on; never a guess.
   - The snapshot gets a `"session"` object: environment, md_connected, masked account, `user_md_mask` and `ext_md_mask` in decimal AND
     hex, and the user and extension L1 and print entitlements for NASDAQ and other exchanges. Each symbol row gets `user_l1`,
     `extension_l1`, `extension_print`.
   - **Session log:** `takion_session.jsonl` next to the DLL, one JSON line at the first snapshot after load or logon, whenever
     any of those facts change, and on every Takion entitlement message. Masks are written in full.
2. **`takion/connector_py/session_watch.py` (outside process, no network).** `status` prints the environment and the last session
   line (exit code 0 only when LIVE); `tail --takion-log-dir <folder>` copies every "LOGGED to MarketData" line with all four numbers
   into `md_logged_lines.jsonl` (reads only; never changes Takion's log).
3. **`backend/takion_core.py`:** `session_environment(snapshot)` returns LIVE only when a logged-on account is reported and
   `simulation` is false.
4. **`backend/takion_trading.py`:** `send_blockers` now refuses EVERY order (entry or exit) unless the session is confirmed LIVE. That
   adds to the existing gates (global switch, owner approval, user switch, signed arming, order module, adapter). Order sending is
   still not built (`BROKER` is None). `backend/tests/test_takion_trading.py`: its fixture snapshot now says `simulation: False`.
5. **Tests:** `backend/tests/test_takion_session.py`, 13 tests.

## What this does NOT do, and what is not verified

- **The literal "LOGGED to MarketData" line cannot be read from inside the extension.** It is Takion's own log text; no header
  function returns it. The extension logs the same facts in its own words (the two masks). The outside process reads Takion's
  log folder for the literal lines. **Takion's log folder is not known here: it must be given with `--takion-log-dir`.**
  The meaning of the four numbers after `|MDServer ...|` (for example `192 0 0 2` on JZZZ, `73727 0 0 10` on JSUH) is
  still unanswered by Takion; they are kept as a, b, c, d and never interpreted.
- Not tested in Takion: the DLL has not been loaded on JZZZ or JSUH (the owner's written approval is still required for any
  load on the live login JSUH; Takion says no approval is needed on the demo login JZZZ). Live market data on JSUH is
  still unverified (the extension entitlement question with Takion is open).
- "No orders until the user has explicitly enabled trading": the existing gates already require the owner's approval, the
  user's own switch and a signed arming; this version adds the LIVE requirement. There is no order code in the DLL.
- The DLL is not a "pipe": it writes files and the outside process reads them. That keeps the DLL free of any network or
  process code, which `verify_monitor.py` enforces. The pipeline does not depend on one static DLL beyond the two file formats.
- Nothing here has been run against a real Takion.
