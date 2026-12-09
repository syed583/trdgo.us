# Takion decisions and corrections

## 2026-11-27 - account of the 18:15 Dubai probe run
- Owner confirms: the 14:16 UTC (18:16 Dubai) output was on the DEMO account, not JSUH. The Takion extension
  session for that run was DEMO. Basis: the owner's statement only.
- Withdrawn: the earlier entry attributing it to JSUH.
- So the read-only run on JSUH has not been recorded; it remains to be done.

## 2026-11-27 - standing rules
- Read-only only (market data, account status, positions). No order, cancel, replace, arming or hotkeys.
- App auto trade stays OFF; order switches and kill switch unchanged.
- Owner reports Takion confirmed in writing that read-only checks on JSUH are allowed. Orders NOT approved.
- The TD_IsSimulation() question still goes to Takion. Until answered it is not relied on as a safety guard.

## 2026-11-27 - owner decision: exits, live bid/ask, log panel (plan only; nothing built, no order)
1. Every Takion trade exits by the Strategy Trades rules: score exit (15 points), target, stop (with the breakeven
   move), and the market-close exit 15 minutes before the close (15:45 New York; 12:45 on early-close days), run on
   the live Takion bid/ask.
2. Strategy Trades shows entry bid/ask and live bid/ask from that user's own Takion account; same P&L formulas, only
   the quote source changes.
3. Per-user log panel (accepted, sent, filled, time, price, live open state). Close from the site only if it is
   reliable, else monitor with "close manually in Takion". Close action NOT built until the owner approves it.
4. Strict close-time exit; red warning and owner alert if it cannot run; no entry without a fresh quote.
Details, differences from paper and open questions: docs/TAKION_USER_CONNECT_PLAN.md section 9.

## 2026-11-27 - plan section 10 (plan only; nothing built, installed or loaded; no order)
- Owner reports written approval for read-only AND order use on JSUH. Orders are still approved step by step; none
  placed. This supersedes the earlier "orders NOT approved" line as to Takion's permission only.
- Plan: no entry and no P&L display without a valid quote at most 3 s old (threshold to be confirmed).
- Close button NOT built. Cancel/replace in Takion's window is not evidence that a position can be closed via the SDK.
- Window flags ProActive, Hidden, ImbOnly, Closeout: meaning unknown; not to be changed.
- Known gap, not fixed: the MT5 safety sweep ignores early closes (release/kit-n: mt5_autotrade.py:61 and :1093,
  user_copy_service.py:878/:886).
- Open questions are listed in docs/TAKION_USER_CONNECT_PLAN.md section 10.9; owner proposals are not yet decisions.

## 2026-11-27 - read-only monitor built (safe mode)
- Owner approved READING Takion data for account JSUH. Orders NOT approved. Loading any extension needs a separate
  written approval from the owner; none given yet and nothing was loaded.
- Built on branch feature/takion-monitor (merge of release/kit-n): admin page /admin/takion, dry-run log, close
  warning, TAKION_ORDERS_ENABLED=false by default with no order code behind it, monitor extension + laptop viewer.
- Not built: laptop-to-website feed (needs a login exception or a relay: owner's approval), close button, orders.
- monitor/bin/TakionMonitor.dll SHA-256 987b730b2ba3a42a6af07ecad558da40c55188990003b58cbdc8130dd9a3182c
- Known gap, not fixed: MT5 safety sweep ignores early closes (mt5_autotrade.py:61, :1093; user_copy_service.py:878, :886).

## 2026-11-28 - audit from recorded logs: the 18:15 probe run is in the JSUH log (conflicts with the entry above)
- The owner asked for an audit using existing logs. `Takion_JSUH_112726.log` records
  `Loaded Takion Extension ...quote_probe\bin\TakionQuoteProbe.dll` at 09:15:21-807 New York and `Unloaded` at
  09:19:17-838. `quote_probe.txt` has exactly one run: STARTED 14:15:21.819Z, STOPPED 14:19:17.837Z (the same
  instants). No JZZZ log of that day loads the probe.
- So the recorded evidence says that run was in the JSUH session. The owner's statement of 27 Nov said DEMO. Both are
  kept here; the owner is to confirm. If it was JSUH, `TD_IsSimulation()` was true on JSUH, and Takion's log writes
  `CustomRiskProfile SIMULATION JSUH`.
- Orders: no JSUH log line with ORDER_ or ClId= (27 and 28 Nov). The only ORDER_SENT lines in all logs are six on
  24 Nov (JZZZ), none sent by our code, all cancelled.
- TAKION_ORDERS_ENABLED gates only the web app. The bridge DLL's SendOrder (Bridge.cpp:213) is gated by its own
  armed setting (armed=NO) and demo checks, not by that variable.

## 2026-11-28 - owner decisions: real account, scope, switches
- **JSUH is a REAL account.** The 27 Nov 14:15 UTC quote probe ran in the JSUH real session. This replaces the 27 Nov
  entry that said DEMO.
- Owner reports: Takion gives no data and allows no trading on demo for this purpose, so real accounts are the only
  target; Takion approved DLL and connector trading on client accounts in writing (not seen here).
- Real-money trading only through an opt-in per-user switch AND the global switch, and only after the owner's written
  approval of the first live run. Until then orders stay blocked. armed=NO until written approval.
- No Takion password or token is stored; the user logs in inside Takion.
- Evidence that must be resolved before any live order, recorded so it is not lost: on that JSUH run
  TD_IsSimulation() returned true and Takion's log says `CustomRiskProfile SIMULATION JSUH`; DEMO logs also show
  manual demo orders accepted on 24 Nov.

## 2026-11-28 - built, and deliberately not built
- Built: per-user connect page and connector (read data only), per-user quote board, symbol map, gates, entry and exit
  rules, monitor, MT5 audit view additions.
- NOT built: the adapter that sends anything to Takion (`takion_trading.BROKER` is None), resting stop/target orders at
  the broker (support not verified), native order code. TAKION_ORDERS_ENABLED=false, TAKION_CONNECTOR_ENABLED=false.
- Implemented reading of "trades go out only when both are on": exit orders are also blocked when a switch is off; a
  due exit then raises a red warning to close by hand. Owner to confirm.

## 2026-11-28 - owner decision: shared data feed, per-user execution (Takion approval reported)
- The owner states Takion confirmed IN WRITING that the subscriber may fetch bid/ask and exchange data, show it to
  users and have trades executed at the real-time bid/ask, with Nasdaq and exchange fees already paid by Takion for
  this use. **The written copy is held by the owner.** It has not been seen or checked by the assistant.
- JSUH supplies quotes only. Each user trades only their own account. A user's account never supplies quotes to others.
- This is the owner's decision. docs/TAKION_MODEL_AUDIT.md (same day) found that the public Takion and Nasdaq
  subscriber terms forbid such sharing without a further written licence; the approval above is relied on as that
  licence. Recommended: keep it with the agreement, check it names display to other users, automated use and the
  exchanges concerned, before switching the feed on.
- Gates for any order: TAKION_ORDERS_ENABLED, TAKION_LIVE_APPROVED + TAKION_LIVE_ACCOUNTS, a recorded approval
  (user, account, symbol, quantity <= 10, date; one entry), the user's switch, the order module reporting armed,
  and a broker adapter (not built). TAKION_SHARED_FEED_ENABLED, TAKION_CONNECTOR_ENABLED and orders stay off.

## 2026-11-28 - order sender built to the module boundary
- Owner's wording: "Takion has said in writing that stop and target orders are attached and that they hold at the
  broker." Original held by the owner; not seen.
- Built the queue sender, arming, reports and relay; fakes only. The order module (native Takion calls) is NOT built:
  the exact method for linked resting stop and target is not identified. No real order, no extension load.
- A close command tells the module to cancel the resting stop and target and wait for confirmation before closing.
- Closes use the signed arming the trade was opened under; a switch turned off still blocks closes (open decision).

## 2026-11-28 - Takion written confirmations (vendor-confirmed, not implemented or tested)
Status of every line in this list: **vendor-confirmed, not implemented or tested**. Source: Takion's written
confirmations as the owner relayed them on 2026-11-28. The written original is held by the owner; it was not seen.

1. JSUH is a real (live) trading account.
2. Custom SDK extensions are authorized to submit orders.
3. Native server-side stop-loss, take-profit, bracket and OCO orders are supported.
4. Protective orders stay active if the computer shuts down or connectivity is lost.
5. Stop-loss and take-profit can adjust to the actual entry execution price and filled quantity.
6. Quantity-aware OCO and partial-fill handling are supported.
7. Multiple independent trades in the same symbol are supported.
8. Reduce-only exit orders are supported.
9. SDK-generated orders can be managed by hand in the native Takion terminal.
10. Manual changes and closures trigger SDK callbacks.
11. Takion can provide a simulation account with equivalent SDK capabilities.
12. Extension-level market data authorization is separate. Takion asks for the exact DLL name, version, identifying
    hash and registration key where applicable.

The exact SDK calls, order types and documentation for points 3 to 10 have not been received or identified.

Approved rules (unchanged), with what the current local code does:

| Approved rule | Current code | Match |
|---|---|---|
| Limit-order entry, no adverse slippage | entry priced at the ask (buy) or bid (short) | yes for the price; never sent |
| Stop and target calculated from actual execution prices | available as the "distance" level basis | partly: a setting, not fixed |
| Multiple entries in the same stock | one position per symbol | NO |
| Market-order strategy exits | closes are limit-price orders | NO |
| Auto Trading OFF stops new entries, existing positions stay managed | a switch turned off also blocks closes | NO |
| No daily profit or loss limit | none | yes |
| All strategy positions closed 15 minutes before market close | 15:45 New York, 12:45 on early-close days | yes in the web rules; never run live |
| Application-only notifications | an optional webhook alert exists (off unless a URL is set) | NO |

The rows marked NO or partly are gaps to build later. No strategy code was changed on 2026-11-28 for them.

This updates the "not confirmed in writing" and "open" rows of plan section 13 as to vendor support only.

## 2026-12-04 - extension access is per login, not per DLL (third-party analysis; partly verified)
- Source: an explanation the owner pasted on 2026-12-04 (author not named; it describes a different login, JTAS, and
  a different DLL, TakionAutoTrader.dll). Its JTAS log lines were NOT seen here.
- Verified in OUR SDK headers: `DisableExtensions = 0x02` (TakionDataApi.h:12560), `isExtensionsEnabled()`
  (TakionGui.h:58105), `validExtensionCode = 1` (TakionDataApi.h:21805), and the 12-feed MdEntitlements bit list
  (TakionDataApi.h:12238-12255).
- Verified in OUR logs (27 Nov): `LOGGED to MarketData JZZZ ... 192 0 0 2` and `... JSUH ... 73727 0 0 10`. The field
  layout differs from the JTAS lines in the paste, so we do not decode the last two fields until Takion confirms.
  No `ENV=Production` line exists in our JZZZ or JSUH logs of 27 Nov; both show a built-in "Simulation" clearing firm
  line at start-up. So "JSUH is live" still rests on Takion's statement, not on our logs.
- Consequence: the registration/hash request is withdrawn from the email. Asked instead: enable extensions and set
  the extension market-data mask for JZZZ and JSUH, widen JZZZ's user mask (192), explain TD_IsSimulation()=true on
  JSUH and what bit 0x10000 in 73727 is, and the order-capability items. Whether rebuilds need approval is kept as
  a one-line question, because the claim that no per-DLL check exists is the author's and unconfirmed by Takion.
- Nothing loaded, built, ordered or changed in code.

## 2026-12-09 (evening): the JSUH login is LIVE, and why it showed "simulation" on 27-28 Nov (owner statement + our logs)
- Owner statement: on the JSUH login the user first had the **Simulation box ticked** at logon, then **unticked** it; the
  session open since 17:00:53 local (Takion pid 21552, `Takion.exe` in the runtime folder in Downloads) is therefore **LIVE**.
- Evidence read from the files (read only, nothing changed): `Takion.ini [Credentials] Simulation=0`, rewritten at 17:01:32 by the running
  session; the current logon in `Takion_JSUH_120926.log` is at 08:01:40 log time with `LogonRequestSent to Executor |JSUH| ... ENV=Production`;
  the first session of the day (07:34:18) recovered the account as `Account QuickRecovery Done simulated JSUH` and the second (08:01:49) as
  `Account QuickRecovery Done received ...` (the figures are not copied here). No `Loaded Takion Extension` line of ours exists in the JSUH log of today.
- This answers the open question in the Takion emails: `TD_IsSimulation()` was true on JSUH on 27-28 Nov because the logon box was ticked, not because of
  the account. Not yet confirmed by Takion in writing.
- Rules from now on: treat JSUH as LIVE; **no extension of ours is loaded on JSUH, no order of any kind**; the stop rule (LIVE means stop
  and ask) stays. Loading on the live login still needs the owner's separate written approval.
