# Takion: VPS quotes, user-connected trading, per-symbol history - PLAN ONLY

Written 2026-11-27 (sections 9 and 10 added the same day; the later section wins where they differ). Nothing here is built. No order is placed, nothing is armed, no live trading, until the owner
approves each step.

## 0. Read this first: five things that change the plan

1. **Sharing one account's quotes with all users is probably not covered.** Takion's written approval (owner's
   report) covers read-only and order use. Showing exchange quotes from one login to other people is
   *redistribution*, which US exchanges normally license separately. Get a written answer (question T1) before any
   Takion quote is shown to anyone but you. Until then Part A is built for the admin account only.
2. **The password rule.** Your request says the user enters their Takion ID and password in a local connector.
   The earlier rule says our app never asks for, stores or transmits a Takion password. **Recommended: the
   connector never takes a password.** The user logs in inside Takion's own window; the connector only reads which
   account is logged in. This is safer and needs no password handling at all. The plan is written this way.
3. **Do not run Takion on the website's server.** Takion needs a VPN. A VPN client can reroute all traffic and
   take the website or your remote desktop offline. Use a second, separate Windows VPS for Takion.
4. **A closed laptop cannot close a position.** Exits sent by software stop when the laptop sleeps, Takion closes
   or the VPN drops. Whether a protective stop can rest at the broker through this SDK is **not verified**
   (question T4). Without it, user trading is not safe to release.
5. **The "gap rule" needs a definition for Takion.** In the other project (`NSE-MCX-ARB/docs/TRADE_RULES.md`) it is
   the price gap between two venues (ODIN and MT5, 0.2%). Here no second venue is defined, and that project has
   **no exits and no position cap**, while this app's strategy trades have stops, targets and an end-of-day close
   (questions O1-O3).

## 1. What is proven and what is not

| Proven (see `takion/docs/PROGRESS.md`, `DECISIONS.md`) | Not proven |
|---|---|
| Read-only probe received live AMZN bid/ask on DEMO, 27 Nov 18:15-18:19 Dubai (owner: DEMO account) | Prices compared with the screen at the same moment |
| Same morning the demo showed no extension market data (192 / 0) | Why that changed, and whether it stays |
| Load/unload stable after the Winsock fix (limited manual test) | Running for days; reconnect after a VPN drop |
| Bridge loads, answers position and quote queries on DEMO | **No order has ever been sent by our code** |
| | Any run on account JSUH; more than one symbol; regular-hours volume |
| | What `TD_IsSimulation()` means (question to Takion still open) |

Version: everything is built for **1.0.8.129** (Utils 1.0.8.128). Two other installs on the development PC are
1.0.8.193 and must not load this DLL. A Takion upgrade on any machine stops the extension until it is rebuilt with
that version's SDK.

## 2. Architecture

```
 TAKION VPS (new, separate)                 WEB APP (existing VPS)                USER LAPTOP
 VPN -> Takion (owner login)                                                      VPN -> Takion (user logs in)
   -> QUOTE extension (no order code)         /takion/quotes  <- push 1/s           -> ORDER extension
   -> quote agent (localhost) --HTTPS out-->  in-memory quote board                    ^ localhost + token
   -> watchdog ------------heartbeat------>   source state LIVE/DELAYED/DOWN        Connector (tray app)
                                              signals, rules, limits, symbol   <--HTTPS out (polls)--
                                              choice, order log, kill switch   --order intents-->
                                                                               <--results/positions--
```

All connections go **outward** from the VPS and the laptop. No inbound port is opened on either.

**Two builds of one code base**, not one DLL:
- *Quote build* (VPS): subscribes to a symbol list, no order function compiled in; the same source/import gate as
  today's probe fails the build if a trading name appears.
- *Order build* (laptop): orders, positions, executions. Today's `TakionBridge.dll` is a one-order test bridge
  (one symbol, one BUY, 1-10 shares, partial fills stop it). It needs a large rewrite, not a small change.

### 2.1 VPS part: a Takion that stays on

- **Not truly headless.** Takion is a desktop program and needs a signed-in Windows session. Design: dedicated
  low-privilege Windows user, Windows auto-logon (stored by Microsoft's Autologon tool), leave Remote Desktop by
  "tscon to console" so the session stays active.
- **Start order** (a scheduled task at logon): VPN -> wait for the VPN route -> Takion -> extension (Takion's
  "Make Auto" + "Load Custom Extensions") -> quote agent.
- **Staying logged in:** unknown whether Takion or the VPN client can save a login or reconnect unattended
  (question T2). We will not script typing a password. If there is no supported auto-login, a restart needs you,
  and the watchdog tells you.
- **Restarts:** the watchdog restarts the agent and Takion on a crash, at most 3 times an hour, then only alerts. A
  planned daily restart goes in the closed window (after 20:00 New York) once login behaviour is known.
- **Symbols:** start with the app's trading universe. The subscription limit per account is unknown (T3).
- **Quote message:** symbol, bid, ask, last, Takion update time, agent send time. Kept in memory on the web app;
  never one database write per tick (the database allows 15 connections).

**Source state shown in the web app**

| State | Rule (proposed, adjustable) |
|---|---|
| LIVE | heartbeat <= 5 s, market-data connected, at least one reference symbol (SPY) updated <= 15 s |
| DELAYED | heartbeat arrives, but relay lag > 3 s or the reference symbol is 15-60 s old |
| DOWN | no heartbeat for 15 s, Takion or VPN down, extension not entitled, or reference > 60 s old in session |

Each symbol also carries its own age: a quiet pre-market stock reads "last update 40 s ago", not LIVE. Outside
04:00-20:00 New York the state is "Market closed", not an alarm.

**Watchdog and alerts:** two independent watchers, because a dead machine cannot report itself. On the VPS:
process, VPN, quote age. On the web app: missing heartbeat. Alert channel to be chosen (question O8); one alert on
failure, one reminder every 30 minutes, one on recovery.

### 2.2 Laptop part: "Connect Takion"

1. User opens Settings -> Connect Takion, accepts the risk notice, downloads the connector, and gets a pairing code
   valid for 10 minutes.
2. User installs the connector and enters the pairing code. The server returns a per-user device key, stored
   encrypted for that Windows user (DPAPI). It can be revoked from the web app.
3. User starts the VPN and Takion and **logs in inside Takion**.
4. Connector checks the Takion process, its version, and that the order extension is loaded (it answers on
   localhost with the local token). It does not load DLLs into Takion by itself; the user adds it once as "Auto".
5. Extension reports: account ID, simulation flag, market-data and execution connection state, extension
   entitlement, positions readable.
6. Web app shows the account **masked**; the user confirms "this is my account". The server pins that ID to the
   user. A different ID later stops all orders until confirmed again. One account ID cannot be pinned to two users,
   and the VPS quote account is refused.
7. Every order intent names the user and account; the extension refuses a mismatch.

| What happens | App shows | Orders |
|---|---|---|
| Connector not running / laptop asleep | Offline | none; intents expire, never queued |
| Takion closed or wrong version | Takion closed / version not supported | none |
| Extension not loaded or not entitled | Extension missing / no market data | none |
| VPN or Takion connection lost | Not connected | none |
| Not logged in or account differs | Login needed / account changed | none |
| Positions or orders unreadable | Cannot read account | none |
| All checks pass, user switch on | Ready | allowed by the rules |

"Login confirmed" means the extension reads the pinned account and the needed connections. Which connection flags
are required is open: the demo once reported the execution connection as down although manual orders worked (T5).

### 2.3 Web app part and where each secret lives

New: Connect Takion page, per-user settings (shares, limit, cool-down, lock minutes, symbols, auto switch default
OFF), order log, positions as reported, quote-source badge, owner kill switch (separate from MT5's), admin view.
Existing MT5 switches and the paper book are not changed.

| Secret | Lives only in | Never in |
|---|---|---|
| Owner's Takion and VPN passwords | typed into Takion / VPN on the VPS (their own storage if supported) | our code, `.env`, database, chat |
| User's Takion and VPN passwords | the user's own Takion / VPN | connector, server, web page, logs |
| Windows auto-logon password (VPS) | Windows protected storage on the Takion VPS | files, scripts |
| VPS quote-agent key | Takion VPS (DPAPI); server keeps only a hash | git, logs |
| User device key | user's laptop (DPAPI); server keeps only a hash | browser, git, logs |
| Localhost extension token | generated per machine, current-user file permissions | network |
| Takion account ID | server (pinned, shown masked) and the laptop | logs in full |

## 3. Trading rules on Takion

Settings per user: shares per trade (e.g. 10 or 20), max limit, cool-down seconds (other project's default 30),
opposite-side lock minutes (default 15), selected symbols. Auto trade default OFF.

**Limit (proposed definition, confirm in O4).** Count = number of distinct (symbol, side) *exposures*:
- open positions with non-zero size, **plus**
- symbols with a working order that would open or add and no position yet, **plus**
- our orders sent and not yet acknowledged.

Read from Takion by the extension under the account lock (position iterator and order iterator), including trades
made by hand. `GetPositionCount()` is not used as is, until we have checked whether it counts closed positions.
If the read fails or is older than 5 s, no order. The count is read again immediately before each send. Whether
hand-entered orders appear to an extension is to be proven on demo.

"Never less than the rule allows" is read as: do not silently skip a signal that every rule permits; every skip is
logged with its reason. The app does not add orders to fill up a limit. Confirm in O5.

**Lock and cool-down (as in the other project):** both per user and per symbol, starting at a **confirmed fill**.
Lock: the opposite side is blocked for N minutes; same side allowed. Cool-down: no new order on that symbol until N
seconds after the fill. Rejected order: no lock, next try after one cool-down. Unknown outcome: symbol blocked,
account read back, never re-sent. Locks survive restarts. The other project also blocks the opposite side while a
position is open (netting) - confirm for Takion (O3).

**Other fixed guards:** user switch, per-symbol selection, kill switch; one order in flight per symbol; idempotency
key per signal; intent expires after 10 s; quote age <= 3 s on the laptop's own Takion quote (never the VPS quote);
spread ceiling; limit orders only to start; daily loss limit (O6); partial fills accumulated.

## 4. Per-symbol history on Strategy Trades

Source: table `demo_trades` only. No provider call.

| Column | Definition |
|---|---|
| Trades | closed rows with an exit price and profit |
| Win rate | profit > 0 divided by trades (zero counts as not a win) |
| Total P&L | sum of stored profit |
| Average P&L | total / trades, with average % beside it (share counts differ between rows) |
| Also shown | long / short split, first and last trade date, open rows, excluded rows |

- Excluded and counted separately: `NO_PRICE`, `PENDING_RECON`, open rows; `CLEANUP` rows shown with a flag.
- Filters: date range (default: since the current rules, 14 Nov 2026), Agent, side. Agent names only for users.
- Fewer than 20 trades: labelled "too few trades to judge", sorted separately.
- Fixed note: "Paper trades. No commission, slippage or missed fills. Real results differ - the MT5 audit showed
  they can differ widely. Past results do not predict future ones. Not financial advice."
- Several Agents can hold the same symbol at once, so the sum is across Agents; with a one-position rule a user
  would not get all of those trades. The page says so.
- Selecting a symbol only adds it to the user's list; nothing is selected automatically.

This part needs no Takion and can be delivered first.

## 5. When a trade is NOT placed

Takion closed or wrong version; VPN or connection down; extension missing or not entitled; login or account check
failed; connector offline or laptop asleep; user switch off; kill switch on; symbol not selected; limit reached;
lock or cool-down running; opposite position open; order already in flight; stale, zero or crossed quote; spread
too wide; positions or orders unreadable; not enough buying power; odd lot or route refusal; market closed or
session not enabled; daily loss limit; intent expired; unresolved earlier order; restart with an unreconciled state.
Every case is written to the user's order log in plain words.

**Main risks**

| Risk | Handling |
|---|---|
| Position left open with nobody to close it | resting stop at broker if possible (T4); end-of-day check and alert; release blocked until answered |
| Duplicate order after a crash or timeout | durable record before send, read-back, never resend |
| Simulation flag misread | do not rely on it; explicit per-account allow-list approved by the owner |
| Quote redistribution breach | admin only until T1 is answered |
| VPN drops after idle time (2015 vendor guide says 30 minutes) | heartbeat traffic if permitted, alert, reconnect (T2) |
| Extension crashes a user's Takion | long demo soak before any user install; one-click removal |
| Takion upgrade | version check refuses; rebuild per version |
| Unsigned program flagged on user laptops | code-signing certificate |

## 6. Order of steps (each needs your approval before it starts)

| # | Step | You do | Gate to pass |
|---|---|---|---|
| 0 | Send questions T1-T6; answer O1-O8 | send, answer | written answers |
| 1 | Per-symbol history page | approve, install the kit | numbers match a direct database count |
| 2 | Screen comparison with the probe (laptop) | two screenshots | prices match |
| 3 | New Takion VPS | rent it (below) | Takion logs in over VPN, you stay connected |
| 4 | Quote build + agent + badge, admin only | install on VPS | 5 trading days incl. pre- and after-market |
| 5 | Auto-restart + watchdog | run the kill tests below | alert arrives within 1 minute |
| 6 | Connector + pairing + status, **no orders** | install on your laptop | every row of the status table reproduced |
| 7 | Order build on DEMO, one order by hand approval | approve each order | fill, reject, partial, cancel, restart all reconciled |
| 8 | Automated rules on DEMO, your laptop | switch on | 10 trading days, no unexplained row |
| 9 | One real-account order, smallest size | approve it | separate approval |
| 10 | Second user | choose the person | T-answers cover other users |

**VPS steps, one at a time (step 3-5; do not start yet)**
1. Rent a second Windows Server VPS near Takion's servers (ask Takion which region): 4 CPU, 8 GB, 100 GB.
2. Turn on snapshots and note the provider's web console, so you can get in if the VPN cuts remote desktop.
3. Create the Windows user `takionsvc`; set the clock to sync.
4. Take a snapshot.
5. From the provider console, install the VPN client and connect. Check remote desktop still works. If it drops,
   stop: the VPN needs split tunnelling (ask Takion).
6. Install Takion 1.0.8.129 exactly. Log in yourself. Check AMZN quotes. Note whether any "remember me" or
   auto-connect option exists.
7. Add the quote extension by hand. Check the badge in the admin page.
8. Set up auto-logon and the start task. Reboot. Check what comes back without you.
9. Kill tests: close Takion; disconnect the VPN; reboot. Note the alert time for each.

**Laptop steps (steps 6-8):** keep Takion 1.0.8.129; install the connector; pair; log in to Takion on DEMO; add the
extension as Auto; set Windows not to sleep during market hours.

## 7. Effort (working days of build; excludes waiting for Takion and soak time)

| Part | Days |
|---|---|
| Per-symbol history page with tests and kit | 2-3 |
| Quote build, agent, web quote board and badge | 6-8 |
| VPS auto-start, watchdog, alerts | 3-4 |
| Connector, pairing, installer, status screens | 7-10 |
| Order extension rewrite (multi-order, partials, cancel, positions, recovery) | 10-15 |
| Server rules, limits, locks, order log, user pages | 7-9 |
| Demo test harness, fault tests, fixes | 6-10 |
| **Total** | **41-59** |

Plus at least 3 calendar weeks of demo running. The estimate assumes Takion allows unattended login, stop orders
through the SDK and use by other users; a "no" to any of these changes the design.

## 8. Questions

**To Takion (written answers)**
- T1. May quotes read by our extension on one account be shown to other people on our website, pre-market and
  after-hours? Which exchange agreements and fees apply?
- T2. Is unattended login / auto-reconnect supported for Takion and its VPN? Which VPN client, on Windows Server?
  Split tunnelling? Idle timeout? Daily restart times? Is a second login of the same user allowed?
- T3. How many symbols may one extension subscribe to?
- T4. Can an extension send a stop or bracket order that rests at the server when Takion is closed? Which routes
  and sessions (pre-market, after-hours)?
- T5. What exactly does `TD_IsSimulation()` report, and how can an extension reliably tell that orders would be
  real? Which connection flags must be true before sending an order? Do orders sent by an extension appear in the
  Takion window?
- T6. Does the written approval cover other users' own accounts running our extension? Does each account need
  extension market data enabled? How are version upgrades handled?

**For you**
- O1. Gap rule: between which two prices, what threshold? Or does Takion follow the Agent signals and the other
  project's rules give only lock and cool-down?
- O2. Exits: copy this app's stop / target / score exit / end-of-day close, or no exits as in the other project?
- O3. Block the opposite side while a position is open (netting rule)?
- O4. Confirm the limit definition in section 3, and its default number.
- O5. Confirm the meaning of "never less than the rule allows".
- O6. Daily loss limit per user: same as MT5?
- O7. Password: confirm the connector never takes it (recommended).
- O8. Alert channel (WhatsApp, Telegram, email) and who else is alerted.
- O9. Which account feeds quotes on the VPS, and can it stay logged in while you also trade elsewhere?
- O10. Pre-market and after-hours **trading** as well as quotes, or quotes only?

## 9. Owner decision 2026-11-27: exits, live bid/ask, log panel (PLAN ONLY)

This section replaces any earlier text it contradicts (section 0 item 5 on exits, question O2). Nothing is built.

### 9.1 Exit rules that exist in Strategy Trades today (read from the code)

Source: `backend/demo_trade_service.py`, `backend/paper_fills.py`, `backend/tab_settings.py` (`PAPER_EXECUTION`),
`backend/market_calendar.py`; workflow mode `legacy`. Read in the repository, not on the server.

| Rule | Strategy Trades (paper) | Takion copy |
|---|---|---|
| Stop | LONG: price <= stop. SHORT: price >= stop. Level = board stop (0.5 ATR) re-based on the entry | same level; LONG tested on **bid**, SHORT on **ask** |
| Target | LONG: price >= target. SHORT: price <= target. 0.5 ATR from entry | same level; LONG on bid, SHORT on ask |
| Breakeven trail | when gain >= 0.40 ATR the stop moves to the entry price, once, only in the trade's favour | same; gain from bid (LONG) / ask (SHORT); entry = the user's fill |
| Score exit | LONG: entry score - current >= 15. SHORT: current - entry score >= 15. Score from the strategy's board | same; the score is computed on our server and sent to the laptop. Bid/ask does not apply to it |
| Market-close exit (`EOD_CLOSE`) | **15 minutes before the official close: 15:45 New York; 12:45 on early-close days** (27 Nov and 24 Dec 2026: 12:45) | same minute, from the same calendar, on the laptop's own clock check |
| Leftover from an earlier day (`CLEANUP`) | closed at the current price on the next tick | closed at the next session with a fresh quote; red warning until then |
| Never priced (`NO_PRICE`) | bookkeeping: closed unpriced after 5 trading days | **not copied**: a real position is never marked closed without a broker fill |

Order of tests in one pass: breakeven, then stop, target, score, end of day. Tick: every 60 s plus page requests (not
more than one per 15 s), waking at the cutoff. `TIMED_EXIT`, `MARKET_CLOSE`, `PENDING_RECON` are older or
non-active-workflow labels. Code comments that say 15:50 / 12:50 are out of date: the setting is 15.
The MT5 safety sweep (15:45-15:58, fixed) does not follow early closes; the Takion version must.

Entry conditions (unchanged, for reference): entries 10:00-15:00 New York (to 12:00 on early closes), 15-minute
confirmation, shorts only when SPY or QQQ is below its day open, stop no wider than 2.5%, regular hours only. Takion
quotes pre-market and after-hours do not create trades under these rules.

**Where each exit runs.** Stop, target, breakeven and end of day run **on the laptop**, on that user's own Takion
bid/ask, so they keep working if our website is unreachable. The score exit needs the server. Exits are limit orders
at the bid (sell) or ask (cover), re-priced if not filled; route behaviour is not verified.

### 9.2 One unavoidable difference from the Strategy Trades page

Strategy Trades prices exits and P&L on **one price** (board price, else last quote), books paper fills at the
observed price, with no fees. Takion triggers on bid/ask and books real fills. So:
- a stop can trigger **earlier** than on the paper page, by about the spread, and a target **later**;
- exit time, price and P&L will differ, sometimes in sign;
- share count is the user's setting, not $10,000 notional, so dollars differ; compare percentages.

The formula is identical: `P&L = (exit or mark - entry) x shares`, reversed for shorts; `% = per-share difference /
entry`; rounded to cents. Mark = bid for LONG, ask for SHORT; entry = actual volume-weighted fill; before fees. The
page shows **both** "Strategy (paper)" and "Your Takion" side by side, labelled, with the difference. It never
overwrites one with the other. (Question O11.)

### 9.3 What the user sees

**Log panel (own rows only; admin sees all)** - one line per event, time in New York and local:

| Column | Content |
|---|---|
| Signal | Agent, symbol, side, time |
| Decision | Accepted, or Skipped with the plain reason |
| Order | sent time, buy/sell, shares, limit price, bid and ask at sending |
| Result | Filled / Partly filled (n of m) / Rejected (Takion's words) / Cancelled / **Unknown - checking** |
| Fill | time, average price, bid and ask at the fill |
| Exit | which rule, order time, fill time and price, P&L |

Filters by date, symbol, status; CSV export. Events are never edited, only added.

**Live trade view** - per open position: symbol, side, shares as Takion reports them; bid and ask **at entry**; **live**
bid and ask from the same user's Takion with their age; entry fill; stop and target (breakeven marked); score at entry
and now; live P&L; paper twin; status (Open, Closing, Closed, **Close failed**, Unreadable); and the line
"Monitoring only - close manually in Takion" whenever automatic closing is not available.
Quotes travel laptop -> server -> that user's browser, so expect 1-2 seconds delay; shown values are for watching,
the laptop decides on its local quote. Older than 3 s: greyed and marked stale, P&L not updated.

**Close button: NOT BUILT, needs separate approval.** Planned: confirm dialog -> laptop re-reads the position ->
cancels that symbol's working orders -> sends the opposite order for the open size less pending closing shares ->
shows the fill. Disabled when offline, quote stale or position unreadable.

### 9.4 Safety

**No entry without a fresh quote:** the user's own Takion bid and ask, non-zero, not crossed, at most 3 s old, checked
again at the moment of sending. (Paper allows 60 s; Takion is stricter.) An open position with a stale quote cannot be
tested against stop or target: red warning at 10 s in regular hours.

**Market-close exit, strict** (T = official close):

| When (normal day / early day) | Action |
|---|---|
| T-45 (15:15 / 12:15) | readiness check: Takion, VPN, quotes, positions readable; red and alert if not |
| T-60 onwards | no new entries (the existing rule) |
| T-15 (15:45 / 12:45) | close every open position the app opened; retry every 5 s, re-priced |
| T-14 | anything open: red warning, alert owner and user: "close manually in Takion NOW" |
| T-10, T-5 | repeat alerts; keep retrying |
| After T | list what is still open and keep the warning until it is closed |

**Red warning and alert triggers:** connector heartbeat lost while a position is open; Takion or VPN down; quote
stale; positions unreadable; close rejected or unfilled; server and Takion disagree. The **server** raises the alert
when the laptop goes silent, because the laptop cannot. An alert does not close anything. With the laptop off, only
the user (or an order already resting at the broker) can close.

### 9.5 Possible today / not verified

| Item | State |
|---|---|
| Live bid/ask in an extension | seen once on DEMO (27 Nov); not compared with the screen; not run on the real account |
| Read position size for a symbol | built in the test bridge; returned "no position" on DEMO |
| Send an entry order | code for one BUY limit exists; **never sent** |
| Close a position | no close function found in the headers searched. The vendor sample (inside a commented-out block) sends the **opposite order** for size less pending shares. Not built, not tested |
| Cancel orders | SDK has `Order::Cancel()` and `Account/Position::CancelOrders()`: they cancel **orders**, they do not close a position. Not built |
| Short entry and cover | a sell-short side exists in the SDK; locate / borrow rules not checked. Not built |
| Stop order resting at Takion / broker | SDK has stop order types, a stop price and `TD_SetCancelStopOrdersOnMarketClose`; whether this account's routes accept them from an extension, and whether they survive Takion closing: **not verified** (T4) |
| At-close order as a backstop (`TIF_ATC`) | exists in the SDK; cutoff and route support not verified |
| Partial fills, rejects, execution list | bridge handles one full fill only. Not built |
| Extension orders visible in Takion's window | the 2015 vendor guide says they may not be; not verified. This matters for "close manually" (T5) |

### 9.6 Effort (revised)

| Added work | Days |
|---|---|
| Exit engine on Takion bid/ask, breakeven, early-close calendar, tests | 6-8 |
| Log panel and live trade view (beyond the 7-9 already in section 7) | 5-7 |
| Red warnings, close-time checks, alerts | 2-3 |
| Extra fault tests (stale quote, VPN drop at close, restart) | 3-4 |
| **Added** | **16-22** |
| Close from the site, only if approved | 3-4 |

**Total: 57-81 working days, 60-85 with close-from-site**, plus the demo weeks. A resting stop at the broker, if
possible, adds work not estimated until T4 is answered.

### 9.7 Questions still open

- O1. Gap rule: still undefined (between which prices, what threshold), or dropped now that exits follow Strategy Trades?
- O3. Opposite-side block while a position is open, and the 15-minute lock: keep both?
- O4/O5. Limit definition and "never less than the rule allows".
- O6. Daily loss limit. O7. Connector never takes the password (recommended). O8. Alert channel.
- O11. Accept that Takion P&L differs from the paper page, shown side by side?
- O12. Stop and target: same price levels as the paper trade, or the same distances from the user's own fill (proposed)?
- O13. Several Agents on one symbol: one position per symbol per user (proposed), or one per Agent as on paper? Takion
  holds one position per symbol, so per-Agent exits would need our own share bookkeeping.
- O14. If a closing limit order does not fill: chase with limits (proposed), or allow a market order in regular hours?
- O15. Positions opened by hand in Takion: show only, never close (proposed)?
- T4 and T5 to Takion decide the close and stop design.

## 10. Exit table, live view, log panel, safety (2026-11-27, PLAN ONLY)

Builds on section 9; where they differ, section 10 wins. Nothing built, no order, no extension loaded for this work.

### 10.1 Exit rules, with code locations

`D` = `backend/demo_trade_service.py`, `T` = `backend/tab_settings.py`.

| # | Rule as the code runs it | Code | Takion plan |
|---|---|---|---|
| 1 | **Stop.** LONG price <= stop, SHORT price >= stop. Board stop (0.5 ATR) re-based on the entry. A row with no level gets a default 1% stop | `D:383 _exit_reason`, `D:562 rebase_levels`, `D:481 _with_levels` | **Copied**, price source changed: LONG on bid, SHORT on ask. Default 1% level **not copied**: no Takion entry without a stop |
| 2 | **Target.** LONG price >= target, SHORT price <= target. 0.5 ATR (`target_atr_mult`). Default 2% if missing | `D:383`, `T:473` | **Copied**, bid / ask. Default 2% **not copied**: no entry without a target |
| 3 | **Breakeven.** Gain >= 0.40 ATR (ATR = target distance / 0.5) moves the stop to the entry; only in the trade's favour | `D:398 breakeven_stop`, `T:468` | **Copied**, from the real fill price, gain from bid (LONG) / ask (SHORT) |
| 4 | **Score exit.** LONG entry score - score >= 15, SHORT score - entry score >= 15 | `D:36`, `D:383` | **Copied**. Needs the server; if the server is unreachable this rule cannot fire (warning shown) |
| 5 | **Market close.** 15 minutes before the official close: **15:45 New York; 12:45 on early-close days**. Stop / target are tested first | `D:163 eod_cutoff`, `D:171`, `T:463` | **Copied**, same minute and calendar |
| 6 | **Close fallback.** Waits at most 3 s for a quote, then books the close at the **last known price** | `D:656 _close_due_fast`, `T:465-466` | **Not copied**: a real position cannot be booked at an old price. The order is sent only on a fresh quote and retried; red warning meanwhile |
| 7 | **Leftover** from an earlier day: closed at the current price (`CLEANUP`) | `D:811` | **Copied with change**: closed next session on a fresh quote, after an alert |
| 8 | **Never priced:** after 5 trading days marked `NO_PRICE`, no P&L | `D:244`, `D:798` | **Not copied**: only a broker fill closes a real position |

Test order in one pass: breakeven, stop, target, score, close. Check interval 60 s (and on page requests, at most one
per 15 s). Takion checks run on every quote update on the laptop, so they can fire between two paper checks.

### 10.2 Known gap: MT5 safety sweep ignores early closes (NOT fixed)

Branch `release/kit-n` (live code):
- `backend/mt5_autotrade.py:61` `EOD_SWEEP_START, EOD_SWEEP_END = (15, 45), (15, 58)` - fixed clock times;
- `backend/mt5_autotrade.py:1093` operator sweeper uses that window;
- `backend/user_copy_service.py:878` `sweep_once()`, window test at `:886` (users); only weekends are excluded.

Neither file consults `market_calendar`. On an early-close day (27 Nov, 24 Dec) the sweep starts 2 h 45 min after the
13:00 close. Paper exits at 12:45 are still copied to MT5; what is missing is the safety net if such a copy fails.

### 10.3 Freshness rule

**Threshold: 3 seconds** since the last valid bid and ask (both non-zero, not crossed), measured on the user's laptop;
plus relay delay of at most 2 seconds for display. Older, or unknown: **no entry**, and **P&L, bid and ask are not
shown** (a dash with "quote older than 3 s"). Status, stop, target and shares stay visible. This replaces 9.3's
"greyed".

Warning from our one measurement (DEMO, pre-market, AMZN, 232 samples): **78 samples (34%) were older than 3 s**,
4 older than 10 s, longest 12.5 s. Age here means time since the last update; an unchanged quote may still be current.
So 3 s may blank the screen and block entries often outside regular hours. Measure in regular hours before fixing the
number. Exits: a stop or target cannot be tested without a fresh quote; red warning after 10 s in regular hours.

### 10.4 Mock-ups (illustrative numbers, not real data)

**Live view (Strategy Trades page)**

```
TAKION: LIVE  account ****UH   quotes 0.4 s old        [ no close button - not built ]

AMZN  LONG  Agent 2        status: OPEN          score  72 at entry -> 68 now (exit at 57)
                      Strategy (paper)          Your Takion
shares                39                        10
entry time (NY)       10:14:05                  10:14:07
entry bid / ask       250.10 / 250.14           250.11 / 250.15
entry price           250.12                    250.15 (filled)
live  bid / ask       250.40 / 250.46 (paper    250.41 / 250.45   age 0.4 s
                       row: last 250.43)
stop                  249.12                    249.15
target                251.12                    251.15
P&L  $                +12.09                    +2.60
P&L  %                +0.12                     +0.10
```
```
NVDA  SHORT Agent 1        status: CLOSE FAILED  !! CLOSE MANUALLY IN TAKION !!
                      Strategy (paper)          Your Takion
status                Target, closed 12:03      OPEN, 10 shares
live bid / ask        -                         --  quote older than 3 s
P&L  $                +8.40                     --  (last confirmed 12:04:11)
Note: the two columns differ. Takion uses your own fills and bid/ask; the difference can change sign.
```

**Log panel**

```
Time (NY)  Symbol Side  Event            Shares  Price    Bid / Ask         Detail
10:14:05   AMZN   BUY   SIGNAL           -       250.12   250.10 / 250.14   Agent 2
10:14:05   AMZN   BUY   ACCEPTED         10      -        250.11 / 250.15
10:14:06   AMZN   BUY   ORDER SENT       10      250.15   250.11 / 250.15   limit
10:14:07   AMZN   BUY   FILLED           10/10   250.15   250.12 / 250.15
10:31:40   TSLA   SELL  SKIPPED          -       -        -                 position limit reached
11:02:10   MSFT   BUY   PARTLY FILLED    6/10    412.30   412.28 / 412.31   rest working
11:05:00   META   BUY   REJECTED         0/10    -        ...               Takion's own words
11:07:22   NVDA   SELL  UNKNOWN          ?/10    -        -                 checking; not re-sent
12:03:00   NVDA   BUY   EXIT: TARGET     0/10    -        --                CLOSE FAILED - close manually in Takion
13:20:15   AMZN   SELL  EXIT FILLED      10/10   251.16   251.16 / 251.19   Target  P&L +10.10
```

Per user only (admin sees all); both New York and local time; filters and CSV; rows are added, never edited.

### 10.5 Close routes (close button NOT built)

| Route | Verified from the repository | Not verified |
|---|---|---|
| A. Opposite order for the open size less pending closing shares | SDK defines sell, buy and sell-short sides; our bridge contains one `SendOrder` call (BUY only, never sent); the vendor sample shows this method inside a commented-out block | that a sell or cover is accepted from an extension; partial fills; extended hours; short cover rules |
| B. Cancel/replace | SDK declares `ReplaceOrders(...)` and cancel calls; owner reports a "C/Replace" control with a price-offset tooltip in the JSUH window (screenshots described by the owner, not seen here) | **anything about closing**: replace changes working orders; it is not evidence that a position can be closed. Usable only to re-price a closing order already sent (route A) |
| C. None: monitor and "close manually in Takion" | position size read exists in the test bridge (DEMO returned no position) | live updates of a real position; whether extension orders show in Takion's window |

Recommendation: build C first; A only after demo proof and your approval; B only as a helper to A.

**Flags in the Takion control window** (not to be changed). The repository holds no Takion user documentation for them.

| Flag | What it does |
|---|---|
| ProActive | unknown (the SDK names a routing `RI_PROACTIVE`; behaviour not documented here) |
| Hidden | unknown |
| ImbOnly | unknown (the SDK has "imbalance only" members; behaviour not documented here) |
| Closeout | unknown (the SDK has `closeout` parameters; behaviour not documented here) |

### 10.6 Safety

- Close time is strict: schedule in 9.4. From **T-14** (15:46 normal, 12:46 early) any open position, or a laptop,
  Takion or VPN that cannot be reached, raises a **red warning and alerts the owner and the user**. Earlier readiness
  check at T-45. **The alert closes nothing.**
- No entry without a fresh quote (10.3).
- Stop order resting at the broker: **not verified.** SDK order types for stops exist; nothing in the repository proves
  this account's routes accept them from an extension or keep them when Takion is closed.
- Account JSUH: owner reports written approval for read-only and order use. Orders still need step-by-step approval
  here. The owner's screenshots at 09:19 and 09:21 Dubai show no extension loaded at those moments (owner's report).

### 10.7 Verified / not verified

**Verified:** exit rules and times (code); live bid/ask reached the read-only probe on DEMO (27 Nov); probe load and
unload; test bridge reads a position count on DEMO; our code has never sent an order.

**Not verified:** screen price match; anything on JSUH by our code; regular-hours quote gaps; entry, close, cancel,
replace or stop orders; partial fills and rejects; short sales; unattended login and reconnect; what
`TD_IsSimulation()` means; the four window flags.

### 10.8 Effort

Unchanged from 9.6: **57-81 working days; 60-85 with close from the site**, plus at least 3 weeks of demo. The mock-ups
and the freshness measurement fit inside the log / live view line.

### 10.9 Open questions (not decided)

1. P&L difference between paper and Takion: accepted or not?
2. Stop and target: same price levels as the paper trade, or same distance from the real fill? (Owner proposal: same distance from fill.)
3. Several Agents on one stock: one position per stock per user, or one per Agent? (Owner proposal: one per stock per user.)
4. Limit order not filled near the bell: keep re-pricing, or allow market? (Owner proposal: re-price.)
5. Positions opened by hand: show only, never close? (Owner proposal: show only.)
6. Gap rule. 7. Position limit. 8. 15-minute lock. 9. Daily loss limit. 10. Alert channel.
11. (New) Freshness threshold: keep 3 s, or set it after a regular-hours measurement?

## 11. Build of 2026-11-28 (fake Takion only; no order sent; where earlier sections differ, section 11 wins)

JSUH is a real account (owner). Earlier statements that the probe run was on DEMO are withdrawn.

| Part | State |
|---|---|
| 1 Connect page, pairing, admin status | built; connector off unless TAKION_CONNECTOR_ENABLED=true |
| 2 Quotes with exchange and time on Strategy Trades | built as a panel of the user's OWN quotes; the paper book still prices from the public feed |
| 3 Auto-trade rules | built against a broker interface; **no Takion adapter, nothing can be sent** |
| 4 Monitor, outside positions read-only | built; current score not recorded (score at entry only) |
| 5 MT5 | audit view gained stop, target, outside rows, switch state, order log; switches stay on My Broker / Copy Trading |
| 6 Symbol map | built, owner edits, empty by default |

Connector paths `/api/takion/connector/pair` and `/snapshot` skip the browser login only while the connector switch is
on; they need a one-time code or the device key (stored as a hash; DPAPI on the laptop). Quotes are shown only to the
user whose Takion produced them, which avoids showing one account's exchange data to others.

Needed before the adapter: Takion's answers on resting stop/target orders and cancel-one-cancels-other, order and
execution events through the SDK, close and cover behaviour, TD_IsSimulation() on JSUH; owner decisions below.
Account identity is the masked id (last two characters): too weak to approve live trading on; a stronger identifier is
needed first.

Open decisions: stop/target basis; one position per stock; unfilled close near the bell; exits when a switch is off;
position limit meaning; 15-minute lock and gap rule; daily loss limit; alert channel for users; P&L difference from
paper; 3-second threshold.

## 12. Shared feed build, 2026-11-28 (fakes only; no order; where earlier sections differ, section 12 wins)

- Replaces "each user's own quotes" (section 11). Quotes come only from the data account: connector user
  TAKION_FEED_USER logged in to TAKION_FEED_ACCOUNT while TAKION_SHARED_FEED_ENABLED=true. Shown to every signed-in
  user with exchange, time and source. Fresh = quote age at the source plus time held on the server <= 3 s.
- Every other connector's quotes are removed on arrival. Entries, stop/target tests, closes and live P&L use the feed.
  The data account never trades and cannot be approved.
- First live run: one recorded approval per user, at most 10 shares, one mapped symbol, one date, one entry.
- MT5: My Broker gains the user's own live view and order log; the switch there is unchanged.
- NOT built: the Takion order adapter, resting stop/target at the broker, the order module that reports "armed". So no
  order can be sent. Account identity is still the masked id (last two characters).
- Open: Takion's technical answers (audit questions 8-10); stop/target basis; one position per stock; close order near
  the bell; closes when a switch is off; position limit; lock; gap rule; daily loss limit; alerts; P&L difference;
  3-second threshold in regular hours.

## 13. Order sender and written-answer check, 2026-11-28 (fakes only; no real order)

Built: `backend/takion_sender.py` (durable command queue: one delivery, gates re-checked at delivery, 10 s expiry,
15 s silence = unknown, never resent), signed arming (`TAKION_ARM_KEY`, exact typed sentence, per approval), connector
relay to an `order_module/` folder. Off unless TAKION_SENDER_ENABLED=true.
NOT built: the order module that would call Takion. Reason: the call that attaches a linked stop and target at the
broker is not identified. The SDK has stop kinds (native, trailing, synthetic) and an order grouping call set on an
order object; its send function takes no group, and two full-size resting sells could oversell.

The owner holds the written original. It was not pasted and no copy is in the repository. "Owner's wording" below is
the owner's own summary from the task message.

| # | Point | Owner's wording | Status |
|---|---|---|---|
| 1a | Stop and target rest at the broker | "Takion has said in writing that stop and target orders are attached and that they hold at the broker." | confirmed in writing (owner's report; not seen) |
| 1b | They survive the PC being off | not addressed in that wording | not confirmed in writing |
| 1c | How to send them (call, order kind, linking so one cancels the other, routes, pre/after hours) | none | open - blocks the order module |
| 2a | How fills, partial fills and closes are reported | none | not confirmed in writing |
| 2b | Extension orders can be closed by hand in Takion | none (the 2015 guide says API orders do not appear in the application) | not confirmed in writing |
| 3 | JSUH is live money despite SIMULATION markers | none (the owner states it is real) | not confirmed in writing |
| 4 | A full account identifier for real trading | none | open |
| - | Data fetch, display and execution at real-time bid/ask | "Takion confirmed in writing that the subscriber may fetch bid/ask and exchange data, show it to users, and execute trades at the real-time bid/ask." | confirmed in writing (owner's report; not seen) |

## 14. Vendor-confirmed, not implemented or tested (2026-11-28; where section 13's status column differs, this wins)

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

### 14.1 Approved rules and code gaps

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

### 14.2 Remaining blockers

1. Extension market-data permission: not yet requested in writing with the DLL details, and no whitelisting reply.
2. The recorded entitlement results differ: DEMO user JZZZ at 10:07 UTC on 27 Nov read NOT_ENTITLED_FOR_EXTENSIONS
   (masks 192 / 0, bridge DLL); the 14:15 UTC quote-probe run, in the JSUH log, read LIVE (masks 73727 / 73727).
   Takion has not explained the difference.
3. No simulation account with equivalent SDK permissions has been received.
4. No SDK documentation or sample for linked server-side stop/target/OCO, reduce-only, multiple independent trades,
   partial fills, or order and manual-change callbacks.
5. The order module (the native Takion calls) does not exist.
6. The code gaps in 14.1.
7. Open from section 13: a full account identifier for real trading. Order routes and time-in-force values are not
   confirmed, and none will be guessed.
8. Conflicting evidence to clear with Takion: on JSUH, TD_IsSimulation() returned true and the log says
   `CustomRiskProfile SIMULATION JSUH`, while Takion states that JSUH is live.
9. The bridge DLL has no version resource, signature or unique identifier, so each rebuild changes its hash.
10. Written confirmations are held by the owner; they are not in the repository and were not checked.
11. Separate owner approvals are still needed for each extension load, each order test and the first live run.

### 14.3 Test roadmap (written only; nothing run). Each step needs the previous one to pass and its own approval.

| # | Step | Account | Passes when |
|---|---|---|---|
| 1 | Read-only bid, ask and last validation, after whitelisting | read only | values match the Takion window for the same symbol and time |
| 2 | Market data entitlement verification (Level 1, Level 2, trade prints) | read only | extension entitlement flags and masks show each feed, and data arrives |
| 3 | Simulation account connectivity | simulation | login in Takion, extension loads, account and positions read correctly |
| 4 | Order execution (separate approval) | simulation | limit entry and market exit reported by callbacks; no price worse than the limit |
| 5 | Server-side stop / target / OCO | simulation | orders rest at the server, one cancels the other, still there with the computer off |
| 6 | Partial fills | simulation | protective quantity always equals the filled open quantity |
| 7 | Multiple trades in one symbol | simulation | each trade keeps its own protection and closes alone |
| 8 | Manual change and closure sync | simulation | callbacks update the app; no second close, no reversed position |
| 9 | Disconnection and recovery | simulation | state rebuilt from Takion; no duplicate order |
| 10 | End-to-end strategy run | simulation | entries, all exits and the 15-minute-before-close exit match the approved rules |

Any step on the real account is outside this list and needs a new written approval.

### 14.4 Update 2026-12-04: access is granted per login (see DECISIONS.md, same date)
Blocker 1 and 9 above are replaced: the request to Takion is to enable extensions and set extension market-data
entitlements per login (JZZZ, JSUH), not to whitelist a hash. Takion's reply is still needed to confirm this.
