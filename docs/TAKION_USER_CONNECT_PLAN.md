# Takion: VPS quotes, user-connected trading, per-symbol history - PLAN ONLY

Written 2026-11-27. Nothing here is built. No order is placed, nothing is armed, no live trading, until the owner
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
