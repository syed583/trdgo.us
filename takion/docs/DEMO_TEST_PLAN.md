# Phase 1 demo acceptance checkpoints

## Friday 2026-11-27 pre-market plan (13:00 Dubai = 04:00 ET) - armed=NO, no order

A. Vendor sample (Takion's own code): load `sdk/ExtensionOutput/ExtensionSample/x64/Release/
   ExtensionSample.dll`, open MarketData -> "Level1, Level2", enter AMZN, watch Bid/Ask for 20 s,
   screenshot, unload. Touch no Order tab and no "Simulate..." tab.
B. Our bridge, disarmed: load `dll_bridge/bin/TakionBridge.dll`, run `connector.exe` (no flag),
   paste its 7 lines (READY, POSITION, five QUOTE lines), unload.
C. Crash check: load and unload our bridge a second time in the same Takion session, wait 15 s.
   Takion must stay up.
Result table: sample live + bridge live -> ready to ask for the one order. Sample live + bridge
zero -> compare further. Sample zero -> demo login gives extensions no quotes; use the manual
price option for the acceptance test.


## 0. Read-only diagnostic load (approved 2026-11-25: disarmed load only, no order)

Vendor-confirmed: AMZN minimum on this demo route is 10 shares, so the LIMIT_EXTENDED
quantity below is 10. The private files receive the whole LIMIT_EXTENDED block (with 10) only
after this diagnostic, because `quantity` other than 1 is refused while the profile is still
MARKET_DAY.

`bridge.local.ini` already has `armed=NO` and `diagnostic=READ-ONLY`. In this mode the DLL
opens no socket and has no reachable order path; it only writes
`takion/dll_bridge/bin/diagnostic.txt`.

1. Takion 1.0.8.129 x64 running, DEMO login, VPN connected.
2. Open AMZN in a Takion window so the symbol is loaded. Do not press any order hotkey.
3. Right-click the main bar -> New Extension. In the extension window right-click -> Add ->
   select `takion/dll_bridge/bin/TakionBridge.dll`. Keep Make Auto OFF.
4. Wait 10 seconds (up to 2 minutes if AMZN was not open), then unload the extension
   (select it -> Remove) and paste the contents of `diagnostic.txt`.
5. Do not run the connector or the stub. Do not change `armed`.

After the values are verified, REMOVE the `diagnostic=READ-ONLY` line before any later load.


## Separate LIMIT/Extended route checkpoint — do not run without approval

This is a second, isolated acceptance path. It does not replace the existing
one-share MARKET/DAY path. The existing MARKET/DAY state is retained under its
current `state` folders; the LIMIT path uses `state-limit-extended` folders so
neither test can overwrite the other's reservation, intent, attempt, or fill.

The observed manual configuration is BUY `BidBoxClose` / SELL `OfferBoxClose`,
destination `NSDQ`, routing `ProA`, routing ID `1`, subtype `0`, LIMIT,
Extended, and a 10-share manual size. The bridge supports an explicitly
configured BUY test quantity from 1 through 10; it never substitutes 10. It
reads the current L1 bid under the SDK inquiry lock and rejects a zero/busy bid.

`TIF_GTX` is the SDK's Good Till Crossing value and Takion's destination model
marks it as Extended. The `tifMillisecond` argument is an unsigned millisecond
value; the observed `Extended@00:00:20-000` therefore maps to `20000` for this
controlled test. Route acceptance remains a runtime question.

The SDK exposes `Destination::HasMnemonic()`: zero is safe only when the loaded
destination reports `MT_NONE`; otherwise the bridge refuses the request before
its durable reservation. The available historical records do not reveal whether
`NSDQ`/`ProA` requires a mnemonic or its value. Do not infer it from the
unlabelled `40000` log token. Until a disarmed runtime inspection or Takion
confirms it, leave both existing private configuration files as they are: empty
route and `armed=NO`.

After written confirmation, while the DLL is unloaded and still disarmed, add
the same profile and quantity to `connector/local_secrets.json`, and add the
following **verified** fields to `dll_bridge/bin/bridge.local.ini`:

```ini
route=NSDQ
profile=LIMIT_EXTENDED
quantity=10
routingName=ProA
routingId=1
routingSubType=0
mnemonic=<0 only if destination reports MT_NONE; otherwise Takion-confirmed numeric mnemonic>
limitTifMilliseconds=20000
armed=NO
```

The local JSON must use `"profile":"LIMIT_EXTENDED"` and the identical
`"quantity":10`. This only enables a disarmed read-only bridge check; it does
not authorize loading the DLL or an order. Once explicitly approved, the
runtime sequence is `server_stub.exe --seed-limit`, then
`connector.exe --execute-demo-limit`. The connector and bridge require matching
profiles, preserve a durable pre-send reservation, stop on rejection/cancel or
ambiguous status, and do not retry an order automatically.

The bridge also rejects an undersized order before reservation when the loaded
security reports `isRoundLotsOnly()` and the configured quantity is below its
reported round lot. SDK support for an odd-lot parameter is not proof that this
demo route accepts a one-share order.

### Runtime evidence to collect after separate approval

1. Load the still-disarmed extension and run the connector with no execution
   flag. Record `READY`/position only; do not seed a signal. A missing route,
   wrong simulation account, missing mnemonic configuration, unsupported
   Extended TIF, or round-lot restriction must remain a refusal.
2. After an additional explicit execution approval, seed exactly one LIMIT
   signal and run the LIMIT connector once. Record the bridge state, Takion's
   `ORDER_SENT`/`OnMarket` or rejection line, and the destination/routing/TIF
   values shown by Takion. The connector reports a fill only from
   `TM_NEW_EXECUTION`; the actual execution ID, quantity, price, and position
   snapshot must agree with the local stub record.
3. If the order is rejected, canceled, expires, or has no final execution,
   stop in reconciliation. The bridge's durable reservation is already
   consumed and it will not submit another key. Do not use Escape, delete
   state, or create a replacement signal; inspect the Takion order/execution
   record manually.
4. Restart the connector after an acknowledged fill. It must report the saved
   fill without a second order. A conflicting fill remains an HTTP 409 from the
   stub. These checks validate local idempotency; they do not claim broker-side
   exactly-once behavior.

Current scope: one user, one configured symbol, one BUY MARKET order for exactly
one share. No sell, short, cancel, replace, live-account support, or real backend.
Do not manually trade the configured symbol during this test.

## 1. Local configuration — stop after this checkpoint

Configuration can be completed with the destination pending. Use
`prepare-local.ps1 -AccountId <demo-account> -Symbol <symbol> -DestinationPending`
for noninteractive setup. This leaves `route` empty and `destinationStatus`
pending, with `armed=NO`. Existing bridge and connector validation deliberately
reject startup in this state. A candidate name in a file is not confirmation
that a destination accepts simulated market orders for the account.

Account, symbol and route remain local configuration values, not compiled-in
constants. After support confirms the destination, update both private config
files consistently while disarmed; do not rerun initial setup over existing
secrets and do not clear reservation/reconciliation state. Changing accounts
later needs a separate state/reconciliation review before any execution.

In PowerShell, from the repository worktree:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\takion\prepare-local.ps1
```

Enter the demo account ID, chosen stock symbol, and Takion-confirmed destination
locally. No Takion password or VPN password is requested. The script generates
tokens, a 30-day localhost TLS certificate, and configuration restricted to your
Windows user. It does not install a certificate in Windows or contact Takion.

Secrets: [local_secrets.json](../connector/local_secrets.json).
Additional private files: the stub PFX and DLL-adjacent `bridge.local.ini`.
All are gitignored. Do not share their contents. The bridge starts DISARMED.
If the script fails, stop and report the error without file contents.

## 2. Load the DISARMED bridge — only after checkpoint 1 is reviewed

1. Keep the VPN connected and verify Takion **1.0.8.129 x64**, demo account.
2. In Takion, right-click the main bar and choose **New Extension**.
3. In the extension window, right-click and select **Add**.
4. Select the full path to `takion/dll_bridge/bin/TakionBridge.dll` in this worktree.
5. Keep **Make Auto** off. Do not change the Windows-installed Takion files.
6. If the loader reports a mismatch, stop; do not remove version exports or copy
   different vendor DLLs into the bridge folder.
7. Run the connector without the execution flag:

```powershell
.\takion\connector\bin\connector.exe
```

Expected: `Read-only bridge check: READY`. READY confirms simulation checks and
the configured account; it does not mean the bridge is armed. NOT_READY can mean
the vendor demo does not report both simulation flags; do not bypass the checks.
Stop and report the result. No signal exists and the bridge is disarmed.

## 3. Arm and execute — separate owner checkpoint

1. Unload the extension in Takion.
2. Locally change `armed=NO` to `armed=DEMO-ONE-SHARE` in the private
   `takion/dll_bridge/bin/bridge.local.ini`.
3. Reload the DLL and run the connector's read-only check again.
4. Open the chosen symbol in Takion so its data is loaded. Confirm no existing
   position in it and no pending account orders. Confirm the destination accepts
   a one-share BUY market order in this demo session.
5. Create exactly one signal (stub must not already be running):

```powershell
.\takion\server_stub\bin\server_stub.exe --seed-one-share
.\takion\server_stub\bin\server_stub.exe
```

The stub binds only `127.0.0.1:18443`, serves TLS 1.2, and authenticates the local
user's bearer token. Signal expires in ten minutes. Leave its console visible.

6. In a second PowerShell window from the worktree:

```powershell
.\takion\connector\bin\connector.exe --execute-demo-one-share
```

7. Verify ONE execution for ONE share in Takion's order/execution view, using the
   actual fill price. Verify matching key, execution ID, quantity and price in
   `takion/server_stub/state/fill.json`; position is the execution-time snapshot.
8. The connector exits after the stub acknowledges the fill. Stop the stub with
   Ctrl+C and unload the extension. Any demo position remains for the owner to
   manage manually; there is no automatic liquidation.

## 4. Duplicate and failure acceptance checks

- Restart the connector after a successful fill: it must report the existing
  fill, not send another order. The stub accepts the identical fill idempotently.
- A conflicting fill for a key is rejected with HTTP 409.
- On a timeout after submission, the connector queries STATUS and never blindly
  repeats ORDER. The bridge reserves the single allowance on disk before calling
  the SDK. A new key is refused after that reservation.
- A bridge restart with unresolved state reports RECONCILE. Stop and inspect
  Takion orders/executions manually. Do not delete state to retry.
- A rejected order consumes the one-order allowance. Resolve its cause with the
  owner; there is no automatic retry with a fresh key.
- Invalid token, non-demo account, other symbol, existing position, pending orders,
  disabled trading and wrong runtime version must prevent submission.
- No test claims exactly-once execution across a broker crash. The design favors
  stopping over a duplicate; uncertain outcomes require manual reconciliation.

## Build and offline tests

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\takion\build.ps1
.\takion\server_stub\bin\server_stub.exe --self-test
```

Offline tests never load Takion or send orders. SDK files must be extracted from
the provided 1.0.8.129 archives into ignored `takion/sdk/Api` and
`takion/sdk/Extension` before building. The standard runtime uses Release,
`_ITERATOR_DEBUG_LEVEL=0`, v142, x64, /MD and dynamic MFC. ReleaseD is different
(`T_RELEASED`, iterator level 1) and must not be mixed with this build.

## Known limits before real-app integration

Runtime loading, demo flag semantics, route acceptance and execution callbacks
still need the above demo validation. The connector logs the configured symbol's
current position on each order-status poll, and fill reports retain the immutable
execution-time position snapshot. There is no account-wide position stream or
automated reconciliation.
The local stub is a single-user test fixture, not production service code.
Do not merge into the real backend until successful demo acceptance and a separate
review of production authentication, signal lifecycle, reconciliation and risk limits.
