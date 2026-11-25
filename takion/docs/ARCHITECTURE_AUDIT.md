# Takion architecture audit and proposed rollout

Date: 2026-11-24. Workspace: US-STOCKS worktree stage2. Branch inspected: `codex/takion-phase1`.

**Design only.** This report is the only file written for this audit. No build, test executable, DLL load, order, deployment, push, production database connection, or production configuration change was performed. MT5, A.27 and Smart Move were not modified. Existing duplicate-protection state was not removed.

## Decision and current readiness

Proceed with a separate, read-only price-node project first, then a separately gated demo execution project. The SDK offers the necessary quote-observer primitives, but neither whole-universe capacity nor a guaranteed update rate is established. The existing Phase 1 build is a deliberately restricted one-order proof of concept, not a production trading connector.

The owner confirms written approval both to trade client accounts through the DLL/connector and to display Takion bid/ask to app users. Those approvals are accepted. The remaining licence questions concern the exact deployment, exchanges, audience, last-trade data, non-display strategy use and retention covered by that approval.

An important scope distinction: today's Strategy Trades decisions primarily consume **last/board prices**, not side-specific bid/ask. Supplying Takion last through the same contract can preserve decision semantics. Changing long entries to ask, short entries to bid, long exits to bid and short exits to ask changes the execution-price model and potentially trade outcomes. This requested end state needs an explicit, separately versioned pricing decision; it must not be described as an invisible provider replacement. A.27 formulas, thresholds, entry gates and cadence remain frozen.

### Verified here versus prior evidence

| Item | Evidence and status |
| --- | --- |
| Repository | Current branch is `codex/takion-phase1`; initial status was only untracked `takion/`. Existing work is not committed. |
| Phase 1 binaries | [PROGRESS](PROGRESS.md) records successful x64 Release/v142 builds, six offline safety cases and static import/export checks. These were not rerun in this audit. |
| Runtime | Owner and latest progress entry identify Takion 1.0.8.129 x64, demo login and connected VPN. This audit did not revalidate the running process or login. Earlier .73/.193 observations are superseded in the progress notes. |
| Local setup | Read-only checks confirm expected demo account and AMZN, token presence, PFX presence, empty destination, and `armed=NO`. No secret values were output. |
| Private files | `git check-ignore` confirms [local secrets](../connector/local_secrets.json), [local PFX](../server_stub/local_certificate.pfx), and [bridge INI](../dll_bridge/bin/bridge.local.ini) are excluded. Prior progress records owner-only ACL and certificate verification; those checks were not repeated here. |
| Demo acceptance | DLL never loaded according to owner/progress. Destination, simulation flags, callbacks, actual fills and restart reconciliation are not runtime-proven. |
| Buying power | USD 2,000,000 is owner-reported, not an API-verified balance or a permanent risk limit. |

Read first: [HANDOFF](../../HANDOFF.md), [PROGRESS](PROGRESS.md), [DEMO_TEST_PLAN](DEMO_TEST_PLAN.md). Source review covered all first-party Takion code/build/configuration templates, the relevant SDK headers and observer/order examples, and the Strategy Trades/MT5 paths below. Vendor SDK review was targeted, not a line-by-line audit of every vendor file or binary. No secret/environment configuration was sourced and no backend modules were imported. No Figma file/link was supplied; Part C is a proposed extension to the existing redesigned page, not a verified Figma-frame implementation.

## 1. Architecture in words: components and locations

**Shared price path:** Takion's market-data service → vendor VPN on a dedicated Windows machine → logged-in Takion desktop → quote-only C++ extension inside Takion → authenticated local IPC → quote publisher process on that same machine → outbound WSS over TLS → new server quote-ingest service → shared canonical quote cache/source selector → Strategy Trades quote adapter and authenticated browser quote stream.

The current provider remains a separately authenticated server-side fallback and supplies non-quote inputs. A comparison service reads both feeds in Stage 0 and produces differences without driving orders or changing the current Strategy Trades book. A server-side monitor detects missing node heartbeats independently of the node.

**Per-user execution path:** committed strategy event → durable server event/outbox record → Takion fan-out and per-user risk/permission gate → that user's durable command queue → outbound authenticated connection from their Windows connector → authenticated local IPC → execution extension inside their own logged-in Takion → Takion's broker/demo execution service.

Execution/order/position updates return from Takion → local durable connector journal → HTTPS event ingestion → server execution ledger/reconciliation → that user's Takion web page. Shared strategy paper trades and each user's actual executions are separate books. A market quote or paper exit never counts as a broker fill.

**Browser path:** existing signed-in web account → new Takion pairing/settings/status page; separate Strategy Trades event stream → event strip, matching row highlight, bell/voice controller. Authentication and model-privacy filtering apply before events reach the browser.

**Operational components:** on the node, quote publisher health and bounded buffering; on each user PC, connector health, local journal and visible log; on the server, device registry, token revocation, account fencing, command/event ledgers, quote-quality monitor and alert routing. Proposed server components can initially run together in an isolated local/staging environment. They are logical boundaries, not a requirement to buy many servers. Nothing is installed on the current production VPS by this plan.

Separate node and user-device identities. A quote-publisher credential cannot read orders or report fills; a user connector cannot publish the shared market feed or fetch another user's commands. Prefer a separate quote-only DLL artifact with no order entry handler and no trading call sites. Merely leaving the current execution bridge disarmed is weaker separation.

## 2. What Phase 1 already does, and its gaps

| Component | Implemented in source | Missing for the requested system |
| --- | --- | --- |
| [C++ bridge](../dll_bridge/Bridge.cpp), [order arguments](../dll_bridge/SendOrderArguments.inc) | Loopback-only port 17891; token; nonblocking socket; SDK calls on initialization thread via 50 ms timer; account and simulation gates; one configured symbol/route; one BUY MARKET/DAY share; existing-position/pending-order rejection; durable reservation before SendOrder; execution callback; queried position and execution-time position snapshot. | No quote stream, account-wide position stream, BP preflight, sells/shorts/exits/cancel/replace, repeated-order lifecycle, pairing, per-user sessions, EOD controller or remotely acknowledged kill switch. |
| [Connector](../connector/Program.cs), [shared models](../connector/Shared.cs) | Visible console; fixed localhost HTTPS endpoint; TLS certificate pin; bearer auth; two-second polling; persisted intent/submission attempt/fill; expiry and one-share validation; queries status before attempting submission; ambiguous outcomes stop rather than blindly retry. | No remote server protocol, heartbeat, GUI/tray lifecycle, pairing, refresh-token rotation, generalized sizing/mappings, partial-fill aggregation, account reconciliation or automated recovery. |
| [Stub](../server_stub/Program.cs) | Loopback TLS listener on 18443; one signal; authenticated POST fills; duplicate identical fill acceptance and conflicting-fill rejection; explicit seed operation. | Not a production HTTP server, multi-user database, command queue or authorization system. Single-client processing and one signal/fill slot are intentional test limitations. |
| [Setup](../prepare-local.ps1), [ignore rules](../.gitignore) | Separate random tokens; local 30-day localhost certificate; private file ACLs; configurable account/symbol/route; pending destination allowed; bridge disarmed. | Renewal/rotation UX, device-bound production secrets, atomic multi-file recovery, authenticated production provisioning and account migration policy. Do not rerun setup over existing files. |
| [Build](../build.ps1), [project](../dll_bridge/TakionBridge.vcxproj), [exports](../dll_bridge/Bridge.def), [PE inspection](../dll_bridge/verify_imports.py) | x64 Release, v142, dynamic MFC, /MD, C++14, iterator level 0; static vendor import checks and compatibility exports. | Runtime proof, signed release artifacts, reproducible release manifest, supported upgrades and installer/update recovery. |

Specific limitations that must remain visible:

1. One reservation consumes the bridge's one-order allowance for its state directory. This is useful for acceptance safety, not a reusable per-order store. State is not namespaced by account/session/day. Changing accounts cannot safely mean editing a configuration field and deleting state.
2. `READY` reports account/simulation readiness, not armed status. The pending empty route currently prevents bridge initialization and connector startup. Future health must explicitly report `armed`, readiness and refusal reason independently.
3. Only `TM_NEW_EXECUTION` is processed for fills. Asynchronous rejection/cancellation, multiple partial executions, corrections/busts, late events, restart history and full position reconciliation are missing. `SUBMITTED` is not a fill.
4. The vendor `userId` is derived from part of the key. No evidence establishes that Takion deduplicates submissions using that ID. Existing safety is application-side reservation plus refusal to resend uncertain orders.
5. Disk flushes and order submission occur on the Takion timer thread. Generalizing this into heavy filesystem/network work risks freezing the host. Callback copying must be short; asynchronous persistence design must still guarantee a durable reservation before a send.
6. Account replacement sets a fatal state; failures can appear as a silent timeout. Lifecycle/unsubscribe handling, structured errors and disconnect recovery need vendor-backed tests. Do not weaken the simulation guard if the demo reports unexpected flags.
7. Local token authentication does not protect against malware running as the same Windows user. Restrict IPC and secrets to that user, avoid exposing listeners, and retain local manual disarm controls.
8. The six recorded offline cases cover selected persistence/validation helpers. They do not prove C++ crash recovery, DLL ABI behavior, route acceptance, actual fills or EOD safety.

The latest matching-runtime build configuration is **Release**, not ReleaseD. The older ReleaseD discussion in progress notes is historical. Microsoft's [MSVC compatibility rules](https://learn.microsoft.com/en-us/cpp/porting/binary-compat-2015-2017) permit compatible 14.x toolsets subject to linker/runtime restrictions; they do not establish Takion SDK ABI compatibility across application builds. Preserve the supplied component header versions and verify the actual loaded CRT/MFC on each target machine.

## 3. Existing Strategy Trades and MT5 integration evidence

### Strategy prices and rules

[demo_trade_service](../../backend/demo_trade_service.py) calls UW through `_quote`, cached for 15 seconds; the underlying [UW service](../../backend/unusualwhales_service.py) has a 30-second quote TTL. `_fresh_quote` uses provider age plus cache residence and rejects missing timestamps for entries. Entries use `q["price"]`, not ask/bid. `_priced` prefers a qualifying board price, then a quote; changing only `_quote` would leave a mixed source system. `_quote_fields` reads cached quotes for open rows and stored entry bid/ask for closed rows, and can fall back to entry values even for an open row.

The current UW adapter also obtains daily bars for open/high/low/previous-close context. Its quote timestamp is the last-trade timestamp, not proof of separate bid/ask freshness. A Takion adapter must not relabel that contract without documenting the distinction.

[tab_settings](../../backend/tab_settings.py) currently selects the legacy workflow. A.27 includes 0.5 ATR target, 0.40 ATR breakeven trigger, SPY/QQQ short-market filter, and 2.5% stop cap; score exits use the existing 15-point rule. Preserve these and all confirmation/entry-lock/calendar rules. The alternative [intraday workflow](../../backend/intraday_workflow.py) has its own quote reader; cover it in an integration inventory, but do not enable it.

Configured EOD is **15 minutes before the official close: 15:45 ET normally, 12:45 on an early close**. Some service comments still say 15:50. Use configuration plus the exchange calendar, not those comments or a fixed Dubai/UTC offset.

[paper_fills](../../backend/paper_fills.py) models observed-price fills and normally distinguishes reliable prices from stale descriptions. However, the legacy fast EOD path explicitly permits last-known-price paper booking when the quote wait expires (`eod_last_known_fill=True`). Preserve and label that existing assumption in the paper book; it can never certify a Takion close. A feed redesign must expose this discrepancy rather than silently altering existing policy.

Strategy events are emitted through in-memory hooks **after** the paper transaction commits. [main](../../backend/main.py) registers the operator MT5 engine and per-user copy service. A process crash between commit and emission can lose delivery. A Takion integration therefore needs a durable outbox or deterministic catch-up reader from committed records, with unique event IDs, before reliable fan-out. No hook should block strategy calculation on a user's laptop.

### MT5 patterns to preserve, not copy blindly

Reviewed [operator engine](../../backend/mt5_autotrade.py), [bridge](../../backend/mt5_bridge.py), [operator routes](../../backend/mt5_routes.py), [session watcher](../../backend/mt5_session_watch.py), [user service](../../backend/user_mt5_service.py), [user routes](../../backend/user_mt5_routes.py), [user store](../../backend/user_mt5_store.py), [copy service](../../backend/user_copy_service.py), and [shared throttle](../../backend/broker_rate.py).

Useful precedents are explicit user sessions with account checks and no operator-token fallback; verified symbol mappings; user-selected shares; stop cap, position/loss limits; shared broker throttling; close failures remaining visible; operator/per-user pauses and EOD sweep. MT5's user close path explicitly treats an acknowledgement without a fill price as unconfirmed.

Limits observed in those precedents:

- The copy queue is an in-memory deque and drops events when full. Per-user entry submission does not establish a durable before-send idempotency reservation. Its order log schema is not an order-command uniqueness contract.
- The equity check rejects known nonpositive equity; unknown equity can pass that particular check, and equity is not a full buying-power/margin reservation. Takion needs its own fail-closed account risk check.
- The MT5 adapter can substitute its current quote when a successful entry response omits a fill price. Do not carry that behavior into Takion's actual-fill ledger.
- Operator reconciliation and user copying have different implementations; do not assume automatic, complete per-user reconciliation already exists.
- MT5's fixed 15:45–15:58 sweep and 09:31 retry constants are useful operational context, not a complete early-close/holiday specification for Takion.
- MT5 stores broker credentials for a cloud API. Takion must use an entirely different pairing flow; no password fields or saved-login service may be reused.

[My Broker](../../frontend/src/pages/MyBrokerPage.tsx), [symbol mapping UI](../../frontend/src/pages/MyBrokerSymbols.tsx), and [operator MT5 page](../../frontend/src/pages/Mt5AutoTradePage.tsx) provide UI patterns. Reuse the ideas of an explicit blocked reason and verified mappings, not their credential form or MT5 transport.

## 4. Part A: shared price node design

### SDK capability and unknown limits

The [data header](../sdk/Api/TakionDataApi.h) exposes `TD_ObtainStock(symbol, true)`, `TD_ReleaseStock`, stock counts, entitlement queries and observables. The [security observer example](../sdk/Extension/ExtensionSample/BaseDialogSettingStrategy.cpp) reads `GetL1Bid`, `GetL1Ask` and `GetLastNbboPrintPrice` under `LockInquiryLevel1`/`UnlockInquiryLevel1`, and handles update, refresh, invalid-symbol, deletion and entitlement events. The [utility header](../sdk/Api/TakionUtilsApi.h) exposes separate Level 1 side timestamps and multiple definitions of last price.

These show a feasible implementation path, not a promise of unrestricted consolidated NBBO or exchange tick-by-tick data. No authoritative numeric subscription limit, request rate or update-frequency guarantee was established. The bridge's 50 ms timer is not a 20 Hz vendor feed guarantee. Confirm whether observer updates are conflated, what market-sorter data represents, and which last-price definition/odd-lot treatment is appropriate.

### Transport and data contract

- Subscribe once per unique canonical stock, using a versioned server-managed universe and rate-limited subscription scheduler. Maintain reference counts and handle invalid/deleted securities, entitlement changes, disconnect/resubscribe and refresh completion.
- Copy consistent quote snapshots in the allowed SDK context; release locks promptly. Send value objects through bounded local IPC to a separate publisher. Never perform WAN calls in SDK callbacks.
- Prefer one outbound WSS connection on port 443 for push and acknowledgements. Initial proposal: batches every 100 ms or at 250 records, whichever comes first; tune from measurement. HTTPS batch POST using the same sequence/epoch contract is an operational fallback. Polling every symbol over HTTPS is not the primary design.
- Every snapshot carries schema version, node ID, boot/feed epoch, symbol, monotonic sequence, bid/ask prices and sizes, last price, separate source times where available, node receipt time, server receipt time, session, entitlement/delay flags and quality. Use decimal/fixed-point prices with explicit scale; never treat SDK compact integers as dollar values.
- Verify vendor timestamp units, timezone, trading-date association and midnight rollover. Preserve missing timestamps; local receipt time alone does not prove an old vendor snapshot is current. Monitor clock skew separately from monotonic liveness.
- Server acknowledges batches, deduplicates epoch/sequence, rejects regressions and unauthorized symbols, and requires a fresh snapshot after a gap/restart. Old buffered quotes may be retained as diagnostics, but must not overwrite current prices or drive delayed entries.
- Maintain a shared canonical cache across server workers. Browser clients receive deltas at a modest display rate, for example 2–4 Hz, plus source/as-of/quality. A single snapshot version is used consistently for each strategy evaluation. All users share that published price; delivery times can naturally differ.

Conflation must be explicit: latest-only snapshots are acceptable for a display and the existing sampled decision model, but cannot prove that no stop/target crossing occurred between samples. Preserve ordered updates in the bounded diagnostic stream during shadow testing. Do not introduce tick-triggered exits or invent crossing order from batch minima/maxima; either is a separate behavior change. A queue overflow marks a gap and forces a resnapshot, not silent data loss.

Capacity planning example, not a vendor claim: 5,000 symbols × 2 updates/sec × 200 encoded bytes is about 2 MB/sec before transport overhead, or 173 GB/day if continuous. Bursts may be much larger. Actual universe size, feed rate, CPU, memory, disk retention and entitlement caps must be measured. Do not write every tick into the production relational database; use an in-memory cache and bounded diagnostic capture. Quotes alone will not remove UW calls for bars, ATR, options/flow, news or model inputs, so universe growth remains constrained by those inputs too.

### Staleness, fallback and monitoring

Use independent health dimensions: publisher process, Takion process/session, VPN/data connectivity, subscription readiness, and per-symbol quote quality. A live socket/heartbeat does not establish live market data. An unchanged price is also not automatically stale: use vendor snapshot/connection semantics and explicit refresh evidence, without resetting an old price's timestamp just because it was resent.

Initial targets to validate in Stage 0: one-second node heartbeat; degraded after three missed heartbeats; feed unavailable after five seconds. Start with a conservative five-second quote-age eligibility target for liquid RTH symbols where vendor timestamps permit it; classify illiquid/halted/closed-session symbols separately. These are proposed operational gates, not observed vendor guarantees or replacements for A.27's current freshness settings.

Server source states: `SHADOW`, `TAKION_HEALTHY`, `PROVIDER_FALLBACK`, `NO_VALID_QUOTE`. Switch at an evaluation boundary and log reason, epoch and quote IDs. Choose a complete bid/ask pair from one source; never combine Takion bid with UW ask. A valid last does not fill a missing side. Source-specific timestamps remain attached to each field.

On Takion loss, fetch current-provider quotes through its existing rate limiter/cache, prioritizing open positions, then near-entry candidates, then display-only names. Reserve fallback capacity before increasing the universe; a fallback that requests thousands of symbols simultaneously can starve exits. Do not mark old cache entries fresh. With both sources invalid, block new risk, show stale/unavailable marks and alert; never create a broker fill. Existing paper EOD assumptions remain explicit. Broker-native protections, when supported and accepted, are independent of shared-node availability.

Recover only after subscriptions are complete, snapshots are fresh and a proposed 30-second healthy interval has passed; invalidate superseded caches. Persist source choice/provenance per entry, mark and exit. Never rewrite historical entries when changing source. Feature flags must support shadow, display-only, approved paper-pricing canary and provider rollback separately from user trading.

Monitor heartbeat age, oldest/percentile quote ages, desired/subscribed/valid symbol counts, entitlement errors, update rate, sequence gaps, clock skew, rejected/crossed quotes, queue depth, drops, latency p50/p95/p99, source switches, fallback quota, process CPU/memory and certificate expiry. Alert from the server even if the node dies. During the market session, alert on the five-second feed failure, open-position quote loss, overflow or authentication failure; aggregate noncritical symbol issues. Outside the session, distinguish planned closure from infrastructure failure. Route alerts to owner-selected channels only after separate configuration authorization; this audit sends none.

### Safe Strategy Trades integration

1. Add a read-only canonical quote interface with a provider implementation and a Takion implementation. Inventory entry quote, board mark, `_priced`, `_live_price`, EOD fast close, quote display and alternative-workflow reads. No monkey-patching MT5 or scoring modules.
2. Shadow Takion **last** against existing last, bid against bid and ask against ask, with aligned timestamps and identical session/entitlement definitions. Keep current provider driving the book.
3. Replay frozen inputs through unchanged A.27 rules to prove identical decisions for identical input values. Separately measure differences due to new prices; those differences are expected and must be explained, not disguised as a rule regression.
4. For the user's final side-aware pricing goal, version an execution-price policy: long entry ask/short entry bid, long liquidation bid/short liquidation ask, with separate last display. Keep rule coefficients, thresholds and evaluation cadence unchanged. Quantify effects on rebased stops/targets, sizing, breakeven, exit timing and P&L before approval. A last-to-side switch is a model change even if formulas are unchanged.
5. Choose cutover at a session boundary with no unresolved positions where feasible. Open trades retain their entry policy and provenance; mixed-policy rows must be labelled. Do not backfill new prices into old results. Expose current versus entry bid/ask explicitly in the UI.

Adopting this source in the shared Strategy Trades engine can also change the events consumed by existing MT5 hooks. Stage 0 must therefore use a genuinely separate shadow consumer and no order hooks. A later canonical-source cutover requires an explicit impact review for all consumers even if no MT5 file changes.

## 5. Part B: each user's own Takion

### Pairing and secrets

The user installs vendor-supported Takion/VPN and signs in locally. The website and connector contain **no Takion/VPN password input, storage or transmission path**. Store only the app's own device credentials and the verified account binding.

Proposed website-first pairing: an authenticated user requests a one-time code, shown on the Takion page; they enter it into their local connector. The connector generates a device key and redeems the code over TLS. The website then shows the pending device name/fingerprint and masked Takion account/environment reported locally, and asks the signed-in user to approve that specific device. Redemption alone cannot turn trading on. Expire the code after a proposed five minutes, hash it server-side, limit guesses/issuance and consume it transactionally once. Rate-limit by account, device and network, with no credentials in URLs/logs.

Use the security considerations of [OAuth device authorization RFC 8628](https://www.rfc-editor.org/rfc/rfc8628) for short-code brute-force/phishing defenses. The requested website-first flow is a custom pairing protocol, not a claim to implement that RFC's exact device-first flow. Prefer a reviewed authentication implementation over inventing a complete OAuth stack.

Issue device-bound, short-lived access credentials and rotating refresh credentials scoped to that user/account/device/environment. Protect local keys with Windows user-bound protection plus ACLs; expose revoke-device and lost-device actions. Re-pairing or account changes revoke prior authority, force Auto OFF and require reconciliation. Match account identity reported by Takion on every session; no default/other-account fallback. Permit only one active execution lease per account, with an epoch/fencing token to reject commands from an obsolete connector.

The dedicated node instead uses a separately provisioned publisher identity, preferably mutual TLS, with server allowlisting, rotation and only quote/health permissions. Production HTTPS uses normal hostname/chain verification; the Phase 1 localhost self-signed pin is not a public authentication design.

### UI and configurable policy

New Takion page: paired device, masked account, DEMO/LIVE badge, Takion version, last heartbeat, account/bridge readiness, Auto ON/OFF and blocked reason. Distinguish “Auto requested ON” from “ready to trade.” Prominent text: **Trades can run only while this computer, the connector, VPN and Takion are running and logged in. Closing the laptop can prevent exits.**

Verified symbol mapping table: app symbol → actual Takion security identity, enabled/disabled, default share count and optional per-symbol override. Start demo defaults at one share; subsequent values are chosen by the user, with integer/range/notional limits. Resolve instruments from local SDK metadata and reject unknown/ambiguous mappings; do not borrow MT5 suffix guesses. Destination and any route-specific parameters stay configurable and account-validated. Settings revisions are copied into each command so a queued order cannot change size because a setting was edited later.

Show latest BP snapshot and age, skips/refusals, accepted/partial/filled states, reconciliation warnings and actual executions. Strategy paper P&L and user realized/unrealized P&L must have separate labels and quantities.

### Commands, risk and reconciliation

- Start with outbound HTTPS long polling for commands, HTTPS event batches and five-second heartbeats. A later WSS transport may reduce dispatch latency; delivery safety must not depend on the socket. No inbound Internet port on a user's PC.
- Durable command identity includes user, verified account/environment, strategy trade/signal ID, action/revision and a unique command ID. Delivery retries reuse that ID. Enforce uniqueness on server and local journals; payload changes under the same ID are a conflict.
- Persist command receipt/reservation before calling Takion. Track `QUEUED → RESERVED → SUBMISSION_UNKNOWN/ACCEPTED → PARTIAL/FILLED/REJECTED/CANCELLED`, with separate execution events. An HTTP or socket acknowledgement is not broker acceptance, and broker acceptance is not a fill.
- After uncertainty, reconcile broker order history/executions/positions using stable identifiers and the local reservation. No blind resubmission. If Takion cannot prove whether an order exists, hold that account's new risk for manual reconciliation. Exactly-once network delivery is not promised.
- Deduplicate executions by account/environment plus vendor execution identity and its documented uniqueness period; handle corrections and busts explicitly. Aggregate quantity and weighted price from actual executions. Persist events until server acknowledgement and retain an append-only audit trail.
- Reconcile at startup/reconnect, after uncertainty, periodically and at EOD. Compare expected app-owned quantity, pending orders and actual account position. Identify manual trades as external; never flatten arbitrary account holdings to make our ledger agree.
- Multiple strategies can share one symbol in a netted account. Initially allow only one app-owned position per account/symbol and reject conflicting/opposite exposure. Before supporting overlapping strategies, implement allocation/reservation accounting and coordinated exits so a close cannot reverse or oversell the account. Do not assume MT5 ticket semantics map to Takion positions.
- Before each risk-increasing order, check current account identity, demo/live environment, lease, Auto state, deadline/session, symbol/route permission, current local quote, buying power, reserved exposure, per-order shares/notional, total exposure/position limit and daily loss. Unknown/stale BP fails closed. Broker rejection remains authoritative; the owner's reported balance is not used as an executable risk check.
- Confirm short-sale availability, locate/borrow, SSR and oversell semantics before enabling strategy SELL/SHORT commands. A sell-to-close and opening short are different actions. Initial one-share buy acceptance does not validate shorts.
- Apply vendor-confirmed per-account and per-connection throttles, with an independent global cap if required. Do not copy MT5's numeric rate limit. Give cancels/risk-reducing exits priority. Expire delayed entries; do not trade an old signal when a laptop reconnects.
- Server and local checks both enforce risk. Initial proposed lease: renew every five seconds, prohibit new entries after fifteen seconds without renewal. Measure and tune before release. OFF immediately revokes future entry authority server-side and invalidates queued entries; UI shows pending local acknowledgement until confirmed or lease expiry. It cannot undo an already accepted order.

### OFF, kill switch and EOD

Auto OFF means **stop new entries; continue managing known open exposure**. Separate actions are cancel outstanding entry orders and emergency close app-owned exposure. Show their acknowledgements/failures individually. Preserve a local emergency control if the website is unreachable. No global remote switch can guarantee closure while a user's machine/VPN/Takion is offline.

Use the exchange calendar and `America/New_York`, including DST, holidays and early closes. Proposed Takion EOD intent follows the configured 15-minute-before-close policy, scheduled both server-side and locally so loss of the web link alone need not prevent an exit. Confirm vendor/native protective-order and OCO support; if they are client-side, disclose that they die with the terminal. Submission/acceptance/remaining quantity must be reconciled before any retry. A rejected or unverified close stays OPEN or CLOSE_UNCONFIRMED with an urgent alert, never booked at the shared quote or paper EOD assumption.

Do not widen the existing Phase 1 bridge by removing its one-share/simulation checks. General execution needs a separately reviewed policy implementation and state migration. The local stub remains a fixture; it should not be exposed as the real server.

## 6. Part C: Strategy Trades live event strip

Place a compact strip beneath the page heading and above the totals/filters. Example layout: `LIVE · TARGET · AMZN · $201.35 · 10:42:18 ET · +$12.40 paper P&L · Agent 2`. Prices here are illustrative UI content, not market data. Entry events show P&L as “—” or clearly labelled unrealized, never invented realized profit.

| Event | Tone | Text distinction |
| --- | --- | --- |
| BUY | Green | Long strategy entry; do not imply the user's broker filled. |
| SELL | Red | Short strategy entry; distinguish from a sell-to-close. |
| STOP LOSS | Red | Paper stop event, or separately labelled actual account execution. |
| TARGET | Green | Target exit; display the actual event price and P&L. |
| SCORE EXIT | Amber | Score-driven exit, regardless of whether P&L is positive. |

Keep EOD, pending reconciliation and unpriced events visible using neutral/warning labels. Each item contains durable event ID, trade ID, event time UTC rendered in ET, symbol, public strategy label, event price/source, quantity and appropriate P&L. Corrections reference the original event. Preserve A.26 privacy: ordinary users receive Agent labels, not hidden model names.

The matching row receives two gentle background pulses over roughly two seconds, then a persistent recent-event marker. Avoid saturated full-row red flashing; support reduced-motion with a static outline and icon/text. Ensure the combined strip/row animation stays within [W3C flash guidance](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html). Clicking the strip navigates to the matching row/date; if filtered or paginated away, offer “Show trade” instead of silently changing filters. Mobile shows one event plus an expandable recent list.

Use one authenticated SSE event stream with replay cursor and snapshot/catch-up endpoints; a bounded polling fallback uses the same IDs. Do not infer all events from current row status: a trade can open and close between polls. Publish committed strategy events separately from broker executions. Deduplicate across reconnects, preserve event ordering, mark delayed replay, and do not speak historical catch-up as new live activity.

Current [redesigned page](../../frontend/src/pages/NewStrategyTradesPage.tsx) polls every 15 seconds and already supports opt-in speech/beeps based on row status transitions. [TradeAlerts](../../frontend/src/components/TradeAlerts.tsx) polls every 60 seconds and remembers bell mute separately. Consolidate those consumers into one event/audio controller: voice, bell-only and mute; persisted preference; first-load baseline; browser-gesture unlock; bounded/coalesced speech queue; cross-tab audio ownership. Mute cancels pending speech immediately. Use polite screen-reader announcements without flooding them. Show feed-disconnected/last-event age; blinking must never substitute for connection status.

## 7. Rollout gates and rollback

All numbers below are proposed acceptance targets, not measured performance. Adjust only through a recorded review. Each stage requires owner approval before loading/build deployment or trading. Stage 0 may run quote collection after separate load approval; it must have no order capability or strategy order consumers attached.

| Stage | Entry criteria | Measure and exit criteria | Stop / rollback |
| --- | --- | --- | --- |
| 0 — prices only | Confirm node deployment/data scope and vendor capacity; quote-only extension reviewed; approved machine; isolate shadow ingest from production decisions. Start small then increase toward the approved universe. | At least five complete market sessions including open/close; matched-time bid/ask/last comparisons; valid-symbol coverage; age/latency distributions; CPU/memory, resubscription and fallback load. Proposed node-receipt→server p95 <250 ms, p99 <1 s, heartbeat outage detected ≤5 s. Investigate price differences above max(one tick, 5 bps) when timestamps are within 250 ms; require no unexplained systematic divergence, no unexplained sequence gaps, and ≥99.9% transport availability during observation. Measure actual provider-call savings by endpoint. | Any unlabelled delayed feed, invalid price ingestion, unexplained divergence, subscription loss, host freeze, overflow or fallback exhaustion stops promotion. Current provider remains authoritative; turn off shadow publisher if needed. No orders exist to unwind. |
| 1 — one demo account | Stage 0 evidence accepted; exact demo route confirmed; separate DLL-load approval; Phase 1 disarmed load then separately approved one-share acceptance. Generalized demo execution must then pass risk/idempotency/reconciliation tests before recurring trading. | First verify one BUY/one share using Takion execution ID, actual price, quantity and stub record. Then, only in the reviewed expanded demo implementation, exercise exits, rejection, cancel, partial fills, reconnect, restart-at-each-send-boundary, OFF/lease expiry, low BP and EOD/early-close replay. Minimum five stable sessions plus scripted failures. Zero duplicate orders, wrong-account orders or false closes; all quantities reconcile. Proposed signal-commit→local-dispatch p95 <1 s; report vendor fill latency separately. | Any duplicate, wrong account/symbol/size, unintended live account, uncertain uncontrolled risk, false close or unexplained ledger mismatch: stop new entries, preserve evidence and manage known exposure. Do not delete state, replay signals or automatically downgrade binaries over unresolved orders. |
| 2 — two demo accounts | Stage 1 complete; independent identities/devices/account bindings; no shared writable order journal; account lease and authorization tests passed. | At least five stable sessions. Simultaneous identical signals, different sizes/mappings, one offline device, one revoked token, account-switch refusal, independent BP and EOD. Zero cross-user data/command access; one user's outage does not delay the other beyond agreed SLO. | Any isolation failure stops both accounts' new risk and triggers review. For a contained device failure, quarantine that account and reconcile it while retaining healthy monitoring. |
| 3 — three demo accounts | Stage 2 accepted; signed distribution/update recovery and support runbooks ready; aggregate throttles sized from vendor limits. | At least ten stable sessions including a planned node/VPN failure, server restart and device disconnect; soak/load test greater than planned next cohort using simulation. Confirm support workload, journal retention and recoverability. | Same zero-tolerance safety gates; halt growth on sustained latency/quota problems or inability to reconcile. Revert to last validated cohort after review, not by clearing ledgers. |
| Growth / live | Separate owner decision, client consent, confirmed live routing/permissions and operational support. Demo fills do not establish live liquidity or execution quality. | Add small cohorts, with predeclared account/exposure ceilings and review after each. Maintain paper/actual execution separation and monitor rejects/slippage/partial fills. | Freeze onboarding/new risk on any safety failure; restore known healthy price mode independently of order recovery. |

Price-node rollback and trading rollback are independent. Restoring provider prices does not prove a user's account is flat. Reconciliation records and pending fills survive all rollbacks. No rollout stage authorizes automatically replacing protected A.27 logic or enables real accounts implicitly.

Future test matrix: pure quote normalization/timestamps; per-side freshness; disconnect/epoch/gap handling; provider quota exhaustion; frozen-input A.27 parity; pairing guess/replay/revocation and cross-user authorization; command expiry/fencing; power loss before/after reservation/send/fill/report; duplicate/conflicting events; account changes; partials/corrections; manual-position conflicts; short restrictions; EOD calendar; UI reconnect/filter/audio dedupe. Run these later in isolated fixtures with no production environment. This audit executed none of them.

## 8. Risks and operational controls

| Risk | Consequence and control |
| --- | --- |
| Licence/entitlement scope | Written approvals exist. Confirm exchanges, real-time versus delayed/demo data, users/geographies, non-display use, last data, retention and any reporting fees before shared distribution. Do not assume bid/ask approval covers every additional use. |
| One machine / VPN | A single price node is a single point of failure. Plan powered/network-stable Windows host, monitored desktop session, maintenance window and provider fallback. A second node requires vendor login/licence approval and fencing; it is not assumed available. |
| Latency / signal cadence | Fast quotes do not make minute-scale board rebuilds instantaneous. Measure each segment separately. Preserve strategy cadence until separately approved. |
| Duplicates / lost acknowledgements | Durable reservations, unique commands, explicit uncertainty and reconciliation; never auto-resend after an ambiguous send. Backup restoration must preserve consumed IDs, not resurrect old entry commands. |
| Pairing takeover | Short-lived single-use code, authenticated device approval, attempt limits, device keys, scoped rotation/revocation and account binding. One-time code is not a reusable trading token. |
| User PC compromise | User-bound key protection and signed releases reduce exposure but cannot secure a fully compromised Windows account. Keep scope limited and make revocation easy. |
| Antivirus / code signing | Unsigned DLLs/connectors may be quarantined. Plan Authenticode signing, publisher consistency, signed update manifests, hashes and reproducible artifacts. Signing is not a promise of antivirus acceptance; validate on clean supported machines. Never instruct users to disable protection globally. |
| SDK / host compatibility | Pin full vendor package, architecture, release configuration and runtime requirements. Vendor updates need a compatibility smoke test in a separate demo session before rollout. |
| Buying power / shorting / netting | Use current account-specific risk and vendor rules; reserve pending exposure. Do not mistake equity for available BP or net positions for independent strategy tickets. |
| Quote fallback | Whole-universe fallback can exceed provider limits. Prioritize risk and cap the admitted universe to tested recovery capacity. Preserve provenance and never synthesize missing bid/ask. |
| Database/resource pressure | Current handoff notes constrained DB connections. Cache quote traffic outside SQL; use bounded workers/pools for durable commands. No database capacity or schema changes are made now. |
| Honest reporting | Pending/unknown closes remain visible; broker fills carry actual execution evidence. Paper assumptions cannot be copied into the user execution ledger. |

## 9. Effort estimate

Assumptions: one experienced developer, one focused session = approximately four productive hours, normally one session per weekday; owner available for approved PC steps; supported SDK/build and vendor answers available; no new strategy rules. Estimates include implementation and local validation, not only typing code. Calendar ranges include ordinary weekends and test observation, but exclude vendor/legal/account-provisioning delays, which have no defensible upper bound. No claim that the existing bridge has already passed demo acceptance.

### Implementation effort by part (not additive to rollout engineering below)

| Part | Best / worst focused sessions | Best / worst calendar days | Scope |
| --- | --- | --- | --- |
| A — quote node, ingest, shared cache, shadow comparisons, fallback/monitoring and controlled quote adapter | 14 / 28 | 20 / 40 | Vendor cap unknown may require redesign; does not include changing A.27 rules. |
| B — durable multi-order demo engine, pairing, server queues/ledger, user page, risk, reconciliation, EOD and signed distribution | 30 / 60 | 42 / 84 | Largest component. Native protection, correction history or account-netting complexity drives upper range. |
| C — durable event delivery integration, strip/row effects, unified audio, reconnect/accessibility checks | 5 / 10 | 7 / 14 | Assumes the existing visual style; exact Figma frame work may add time. |
| Total implementation | 49 / 98 | 69 / 138 | Sequential single-developer baseline; shared infrastructure counted once, primarily under B. |

### Rollout validation after applicable implementation is ready

| Stage | Additional sessions best / worst | Observation/validation calendar days best / worst |
| --- | --- | --- |
| 0 | 3 / 6 | 7 / 14 |
| 1 | 5 / 10 | 7 / 21 |
| 2 | 3 / 6 | 7 / 14 |
| 3 | 4 / 8 | 14 / 28 |
| Total additional validation | 15 / 30 | 35 / 77 |

Conservative full sequential programme: **64–128 sessions, about 104–215 calendar days**, excluding unbounded external delays. Some observation days can overlap later development, so elapsed time can be shorter; do not double-count the implementation table again as stage work. Stage 0 is independently useful and should be prioritized: roughly **17–34 sessions / 27–54 calendar days** including its validation, once vendor/machine prerequisites are ready. A single Phase 1 one-share acceptance is much smaller than Part B, but is currently blocked by route confirmation and separate owner approval to load.

## 10. Exact questions for Takion support

Send the following as technical follow-up to the approvals already granted, without passwords:

1. For our approved shared quote-node deployment on Takion 1.0.8.129 x64, what are the hard and licensed simultaneous Level 1 stock subscription limits per login/process/machine? What are subscribe/unsubscribe request-rate limits and recommended burst sizes? Does market-sorter coverage have different limits or semantics?
2. Are bid/ask consolidated NBBO or venue-specific under our account entitlements? Which exchanges and sessions are included? Is demo market data real-time, delayed, synthetic or restricted? Do the approved redistribution rights include last trades, automated/non-display strategy use, server caching and replay retention for our intended users?
3. Are `TM_STOCK_UPDATE_LEVEL1` callbacks tick-by-tick or conflated? Is there a minimum interval/configurable throttle? What sustained and peak whole-universe update rates are supported, and how is backpressure/subscription rejection reported?
4. Which API provides authoritative separate bid/ask/last timestamps? What are the units, timezone/date/rollover semantics, and behavior when a quote is unchanged? Which last method should we use for regular-session trades and odd lots? How are halts, entitlement loss and delayed data flagged?
5. What are the required threading, reference-count, subscription-lifetime and inquiry-lock rules for a long-lived quote publisher? Please identify the recommended disconnect/reconnect/resubscription example and limits on callback processing.
6. May a dedicated always-on Windows VPS/PC run the approved feed 24/5? Which Windows/VPN versions are supported? Does Takion require an active interactive desktop, and what happens on RDP disconnect, lock, reboot, VPN renewal or session expiry?
7. Can the dedicated feed login and the same person's laptop login operate simultaneously? Are separate data-only credentials/accounts required? How many concurrent VPN/Takion logins are permitted, and is a standby price node allowed?
8. For demo account JZZZ and AMZN, what **exact destination name** accepts **BUY 1 share MARKET/DAY** as a simulated order? Please provide required routing ID, subtype, routing name and mnemonic; confirm whether zero/default routing values, one-share odd lots and no-redirect are valid. Please confirm the expected values of both simulation flags. We will not guess a destination.
9. Does the 1.0.8.129 SDK/runtime combination support our x64 Release v142 /MD dynamic-MFC extension configuration? Are there additional minimum CRT/MFC or extension-loader requirements? What is the supported upgrade/version-matching policy?
10. Are client/user order IDs retained and queryable across reconnects/restarts, and is any key broker-deduplicated? What are identifier uniqueness scopes/retention windows? How do we authoritatively resolve “send may have succeeded but acknowledgement was lost”?
11. Which callbacks/history queries cover acceptance, rejection, cancel/replace, partial executions, corrections/busts and position snapshots? How do we know an account recovery snapshot is complete and avoid gaps between snapshot and live events?
12. Which API values/checks represent currently available buying power after pending-order reservations and account-specific margin constraints? What are per-user/account/process/global order throttles, including cancel/replace limits?
13. Which demo and live destinations support sell-to-close, short sale, locate/borrow/SSR enforcement, stop/stop-limit, protective OCO/brackets and close-only behavior? Which protections remain active if the user's laptop, Takion or VPN disconnects?
14. Is there an authoritative order/position ownership tag suitable for our connector and reconciliation? How should multiple strategy allocations and manual positions be handled in a netted account, including partial closes without unintended reversal?
15. Can two and then three independent demo accounts be supplied for isolation testing? Are their routes/permissions representative of live accounts? Is there a recommended signing/distribution or extension certification process for client deployments?

## 11. Owner actions and next checkpoint

1. Obtain the destination and capacity/data-semantics answers above. Keep the existing destination empty until confirmed. Written approvals should be retained privately with their exact scope; they are not reproduced in this repository.
2. Choose one dedicated Windows host you can keep powered and connected through market hours, with supported Takion/VPN, reliable Internet, maintenance access and a recovery operator. Confirm hosting/login entitlement before purchasing extra machines or accounts. Do not reuse the production application VPS by default.
3. Keep the current demo environment available for a later separately approved disarmed-load checkpoint. No load or arm action follows automatically from this report. Existing [acceptance plan](DEMO_TEST_PLAN.md) remains the checkpoint procedure for the one-share prototype.
4. Arrange a second and third independent demo identity and corresponding isolated Windows sessions/devices for later stages. Confirm simultaneous-login rules first. Each user logs into Takion and VPN locally; no passwords enter the website, connector configuration or chat.
5. Choose initial universe and quote-quality targets, fallback budget, alert recipients and operational coverage. Approve the distinction between a same-semantics source replacement and the final side-aware pricing model before any shared-book cutover.
6. Before wider distribution, arrange code-signing ownership, supported Windows versions, a private staging service and support/recovery runbooks. Decide account/share/risk limits and OFF/EOD behavior explicitly; keep all identifiers/settings configurable.

**Current stopping point:** local configuration exists, destination is pending, bridge remains disarmed, Phase 1 runtime acceptance is outstanding. This report does not authorize DLL loading, demo orders, production integration or changes to MT5/A.27/Smart Move.
