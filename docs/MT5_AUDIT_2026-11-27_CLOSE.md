# MT5 audit, account 250094, after the 27 November 2026 early close (12:45 New York)

Read-only. Nothing was ordered, closed, modified, restarted, installed or pushed. Sources: the owner's read-only run of
the audit script on the VPS on 2026-12-05 (broker read at 15:47:32 UTC; records read from the production database in a
READ ONLY session) and the repository code. The raw output is not committed (it is long); the figures below are copied
from it.

## 1. Summary

- **Do MT5 and our records agree? YES, for everything this audit could read.**
  - MT5 has **0 open positions** on account 250094 now.
  - Our records have **no trade left open** from 25 to 28 November (every FILLED row has a CLOSED row).
  - All **40 closed deals** MT5 shows for 27 and 28 November match a record: same ticket, same symbol, close price
    equal to the record's close price within the tolerance (0.10 % of the price or $0.02, whichever is larger).
    No deal on 28 November (a Saturday).
- **PFE 906269 and 906270 are closed** (section 3). Both were kept open in error from 25 November to 27 November
  09:31 New York because every close failed; they were closed at 28.46 by the 09:31 retry.
- **The early-close gap did not bite on 27 November.** Every position of that day was closed by 12:45 New York, by the
  paper book's own exits mirrored to MT5 (section 4). The gap is still in the code.
- What the owner should look at first: the **two PFE positions' history** (a two-day overnight hold, loss about
  2.9 plus costs) and **why every close failed on 25 and 26 November** (trial gateway expired, then a missing id
  parameter; both fixed by kit W on 27 November, per `docs/KIT_V_PROGRESS.md`). Nothing in the audit needs a trade
  action.
- **Account 250094 is a copy-trading USER account** (`docs/MT5_SLIPPAGE_AUDIT.md`), not the owner's demo account 250086.

## 2. MT5 against our records, 27 and 28 November

Broker times are UTC+2; our records are UTC. Inferred, not stated by the broker: PFE closed at 14:31:29 in our records
and at 16:31:29 at the broker, and the 12:45 New York close is 17:45 in our records and 19:45 at the broker.

| Result | Count | Tickets |
|---|---|---|
| MATCHES (closed in both, close price within tolerance) | 40 | 906269, 906270, 912461-912463, 912466-912469, 912474-912475, 912480-912483, 912485, 912508-912516, 912551-912553, 912555-912556, 912637, 912641-912643, 912651-912654, 912665-912666 |
| OPEN IN MT5 BUT CLOSED IN OUR RECORDS | 0 | none open at MT5 |
| OPEN IN OUR RECORDS BUT NOT IN MT5 | 0 | |
| DEAL WITH NO RECORD | 0 | |
| VOLUME OR SIDE DIFFERS | not tested by the script (see section 5) | |
| PRICE DIFFERS BEYOND TOLERANCE | 0 | |

Of the 40: 38 were opened and closed on 27 November (38 FILLED rows, 38 CLOSED rows), plus the two PFE tickets that
were opened on 25 November. Total of the 40 broker profits: +29.60; commission -1.50 per deal (-60.00); swap -0.40
(PFE only); net about -30.80. The record side of the P/L was not printed, so profit was not compared (UNKNOWN).

Close reasons: the broker's close comment is empty on all 40 deals, so the broker cannot confirm any reason. The
reasons are our own (SCORE_EXIT, EOD_CLOSE, PENDING_RETRY), and the close times line up with our own exits
(for example EOD_CLOSE at 17:45:03 to 17:45:08 in our records, 19:45:03 to 19:45:08 at the broker). Agreement of the
reason with the broker: **UNKNOWN**; consistent with our own closes in every case checked.

## 3. PFE tickets 906269 and 906270, every status

| When (UTC) | Event | Detail |
|---|---|---|
| 2026-11-25 15:42:28 | FILLED | SHORT, 0.1 lot, 28.32 (906269) and 28.31 (906270); software trades 3847 and 3848 |
| 2026-11-25 16:01:35 / 16:01:50 | software exit | trades 3847 and 3848 closed in the paper book as SCORE_EXIT at 28.34 (loss 7.06 each) |
| 2026-11-25 16:01:39 / 16:01:55 | CLOSE_FAIL | first MT5 close attempts: "CloudTrial failed ... Trial expired" |
| 2026-11-25 20:45 to 20:59 | CLOSE_FAIL (repeated) | the end-of-day sweep, same error, retried every 30 s |
| 2026-11-26 14:31 | CLOSE_FAIL | same error |
| 2026-11-26 14:43 to 20:59 | CLOSE_FAIL (repeated) | error changed to "Id parameter is required" |
| 2026-11-27 14:31:29 | CLOSED | via PENDING_RETRY (09:31 New York) at 28.46 for both |
| broker, 2026-11-27 16:31:29 (broker time) | deal | closed at 28.46; profit -1.4 and -1.5, commission -1.5 each, swap -0.2 each |

State now: **both closed**, at MT5 and in our records, and not open at MT5 on 2026-12-05 15:47 UTC. They were
held about 40 hours (25 November 15:42 to 27 November 14:31 UTC), including the 26 November holiday, at a net broker
result of about -1.4 -1.5 -3.0 (commission) -0.4 (swap) = about -6.3 (profit, commission and swap together). The same
gateway failure left 18 other positions (tickets 881569 to 902674) wrongly open in the log until a reconcile on 27 November 07:41 UTC (section 5).

## 4. The early-close gap

Code (this repository; `mt5_autotrade.py` on the VPS has the same hash as this copy, `f4b45345…`, verified 2026-12-05;
the user-side files were not hash-checked):

```
mt5_autotrade.py:62       EOD_SWEEP_START, EOD_SWEEP_END, PENDING_RETRY_FROM = (15, 45), (15, 58), (9, 31)
mt5_autotrade.py:1097     if EOD_SWEEP_START <= hm < EOD_SWEEP_END:
mt5_autotrade.py:1104     if PENDING_RETRY_FROM <= hm < EOD_SWEEP_START and _positions().get("pending_close"):
user_copy_service.py:889  if now.weekday() >= 5:
user_copy_service.py:894  if _in_window(now, AT.EOD_SWEEP_START, AT.EOD_SWEEP_END):
user_copy_service.py:903  if (now.hour, now.minute) >= AT.PENDING_RETRY_FROM and now.hour < 12 \
```

Neither file references the market calendar or an early close. A position still open after 12:45 New York on 27
November would **not** have been swept that day: the sweep starts at 15:45 New York, two hours 45 minutes after the
13:00 close, the broker refuses it as market closed, and the retry is the next trading day at 09:31 (Monday 30
November; the user path also skips weekends, line 889).

**Is any position in that state? No.** Evidence (read from MT5 and the database): the last deal of 27 November at the
broker is at 19:45:08 broker time (12:45:08 New York); the latest close in our records is 17:45:08 UTC (12:45:08 New
York). The 13 positions still open at the early close (DIS x3, COP x3, PCG, NKE, BA, LLY, PFE x3) were all closed by the
paper book's own end-of-day exit at 12:45:01 New York, which the copy engine mirrored within seconds. Also, MT5 shows 0
open positions now. So on 27 November the closing depended on the mirrored paper exit, not on the sweep. The gap is
listed, not fixed.

## 5. Verified and not verified

| Verified (read from MT5 or the database) | Not verified |
|---|---|
| 0 open positions at MT5 now (15:47 UTC, 2026-12-05) | MT5 history before 27 November (25 and 26 November closes) |
| 40 closed deals 27 and 28 November; every one has a record with a matching close price | The close side and volume of each deal were NOT compared by the script. By hand: volume 10,000,000 in the broker's unit is read as 0.1 lot (assumed unit), and the sign of each profit against the price move agrees with the record's side in all 40 deals (38 long, 2 PFE short). This is an inference, not a field comparison |
| Every FILLED row from 25 to 28 November has a CLOSED row | P/L of the records against the broker (record P/L was not printed) |
| PFE 906269 and 906270 statuses (table above) | Broker close reason (empty on every deal) |
| No position held after 12:45 New York on 27 November | |
| The 18 older rows (tickets 881569 to 902674) were recorded CLOSED on 27 November 07:41 UTC with reason `AT_BROKER:STOP/TARGET` and the broker's own prices, and their software trades show the same exits | Whether those 18 closes match the broker: they closed on 18 to 24 November, outside the history window read here (the earlier kit V reconcile took the prices from the broker) |

The rest of the 25 and 26 November rows are SKIPPED (MAX_OPEN_POSITIONS, trial-expired API errors, NOT_ENOUGH_MARGIN)
and CLOSE_FAIL rows: they opened nothing, and MT5 shows nothing open now.

Not changed and not fixed: the sweep ignores early closes; the missing price in the audit script's side check; the
earlier `mt5_gateway_check.py` `load_dotenv` defect. The paper-only change (commit 5278ef0) is not installed, so the VPS
runs the older code; it does not affect this audit.
