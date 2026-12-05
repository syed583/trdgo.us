# MT5 audit, account 250094, after the 27 November 2026 early close (12:45 New York)

STATUS: **INCOMPLETE. Steps 1 to 3 are NOT verified.** They need a read from the MT5 gateway and the production
database. Neither can be reached from the development machine (the gateway key and the production database exist only
on the VPS, and local tools must never touch the production database). Nothing was read, ordered, closed, modified,
restarted, installed or pushed. Step 4 (the early-close gap) was done from the code and is complete.

## 1. Summary

- **Do MT5 and our records agree now? UNKNOWN.** No current reading of account 250094 exists in this report, and
  old numbers are not reused as current.
- What the owner must look at first, once the read-only audit below has run: **PFE tickets 906269 and 906270**.
  Last known (kit V log, 2026-11-27): both were really open at MT5 as SHORT positions and in our order log, while the
  software had closed its own trades on 25 November. The same note says the service was to close them at 09:31 ET
  unless closed by hand. Their state after that is not known.
- **Account 250094 is a copy-trading USER account** (login 250094, "user ..7036, DEMO", `docs/MT5_SLIPPAGE_AUDIT.md`),
  not the owner's own demo account 250086. The closing code for it is `user_copy_service.py`. The request's wording
  "MT5 owner path" does not match.
- Early-close gap: **CONFIRMED in the code** (section 4): a position still open after the paper close on 27 November
  was not touched by any sweep until 15:45 ET, when the market had been closed for 2 hours 45 minutes, and then the
  broker refuses it; the retry is next Monday 09:31 ET (30 November), over a weekend.

## 2. The read-only audit the owner runs on the VPS (not run yet)

The script was written for this audit and is in the chat reply that came with this report, not committed (the task
allowed a report file only). It:
- opens one database session set READ ONLY and runs SELECTs only (`user_mt5_orders` for the account, 25 to 28 November
  plus every row of tickets 906269 and 906270 at any date; `demo_trades` for the same trade ids);
- asks the broker only two GETs: `OpenedOrders` (open positions now) and `OrderHistory` (closed deals, 27 and 28
  November UTC), using the user's own session as `mt5_phantom_list.py` does;
- loads `backend\.env` explicitly (the defect noted in `docs/KIT_V_PROGRESS.md`), prints no password, key or token;
- compares and labels: OPEN IN MT5 BUT CLOSED IN OUR RECORDS, OPEN IN OUR RECORDS BUT NOT IN MT5, VOLUME OR SIDE
  DIFFERS, PRICE DIFFERS BEYOND TOLERANCE, MATCHES, or UNKNOWN. **Price tolerance: 0.10 % of the price or 2 cents,
  whichever is larger.** A close reason is printed on both sides and is never guessed.
- If the gateway or the history cannot be read it says so and stops. The comparison logic was tested locally with
  fake data (four cases). The database and gateway parts have NOT been run anywhere.

Existing read-only tools that cover part of it: `deploy/mt5_phantom_list.py --login 250094 --broker` (open positions
and closing deals of the log-open tickets) and `deploy/mt5_user_audit.py --login 250094 --days 5` (records). Neither
lists every closed deal on 27 and 28 November, which is why the new script exists.

## 3. Results (to be filled from the pasted output)

| Item | Result |
|---|---|
| MT5 open positions now (ticket, symbol, side, volume, open price, current price, P&L, open time) | NOT READ |
| MT5 closed deals 27 and 28 Nov | NOT READ |
| Our records 25 to 28 Nov (trade id, symbol, side, status, close reason, close time, P&L) | NOT READ |
| Comparison per position and per deal | NOT DONE |
| PFE 906269: every status it has had | NOT READ |
| PFE 906270: every status it has had | NOT READ |
| Is any position in the early-close state (open after 12:45 ET on 27 November)? | UNKNOWN until the history is read |

PFE evidence on file (not current): `docs/KIT_V_PROGRESS.md` lines 70 to 73: "log-open now 2 = PFE SHORT 906269,
906270, really open" on 2026-11-27, after 18 phantom rows were recorded closed with the broker's own prices. The slippage
audit (`docs/MT5_SLIPPAGE_AUDIT.md` line 77) mentions two PFE positions among 20 with failed closes (502 CLOSE_FAIL).

## 4. Early-close gap (from the code, in the worktree; the VPS copy of `mt5_autotrade.py` has the same hash as this
repository's, `f4b45345…`, verified 2026-12-05; the user-side files were not hash-checked on the VPS)

Line numbers differ a little from the ones in the request (they moved): `mt5_autotrade.py:62` and `:1097`,
`user_copy_service.py:889` and `:894`.

```
mt5_autotrade.py:62    EOD_SWEEP_START, EOD_SWEEP_END, PENDING_RETRY_FROM = (15, 45), (15, 58), (9, 31)
mt5_autotrade.py:1097  if EOD_SWEEP_START <= hm < EOD_SWEEP_END:
mt5_autotrade.py:1104  if PENDING_RETRY_FROM <= hm < EOD_SWEEP_START and _positions().get("pending_close"):
user_copy_service.py:889  if now.weekday() >= 5:            (weekend: nothing at all)
user_copy_service.py:894  if _in_window(now, AT.EOD_SWEEP_START, AT.EOD_SWEEP_END):
user_copy_service.py:903  if (now.hour, now.minute) >= AT.PENDING_RETRY_FROM and now.hour < 12 \
```

- Neither file references the market calendar or an early close (searched: no `early_close`, no `market_calendar`).
- On 27 November the market closed at 13:00 ET. The sweep window is the fixed 15:45 to 15:58 ET, so nothing
  swept before 15:45; at that time the broker refuses with MARKET_CLOSED, the close is queued
  (`mt5_autotrade.py` `_queue_pending`) and retried from 09:31 ET on the next trading day, Monday 30 November
  (the user path also skips weekends, line 889).
- **Conclusion: a position still open after 12:45 ET on 27 November would NOT have been closed by the sweep that day.**
  Closing on 27 November depended only on the paper book's own exit events (the paper end-of-day close is 15 minutes
  before the close, 12:45 ET on an early-close day), which the copy engine mirrors. That mirroring is the expected
  mechanism; it is not proven here.
- Whether any position is in that state: UNKNOWN until Step 1 is read. A position opened on or before 27 November
  that is still open at MT5 now, with a closing deal after 13:00 ET or none, would be one.
- Not fixed here (listed, not changed): the sweep follows no early closes.

## 5. What is verified and what is not

| Verified (read from the repository) | Not verified |
|---|---|
| Account 250094 is a user account, not 250086 | Anything about MT5 positions or deals now |
| The sweep windows and the absence of any early-close logic (lines above) | Anything in the production database for 25 to 28 November |
| The comparison logic of the audit script (four fake cases) | The audit script against the real database and gateway |
| The PFE history up to 2026-11-27 as written in `KIT_V_PROGRESS.md` | PFE 906269 and 906270 status today |
| `mt5_autotrade.py` on the VPS equals the repository copy (hash, 2026-12-05) | Hashes of the user-side files on the VPS |

The paper-only change (commit 5278ef0, HPE) is not installed, so the VPS runs the older code. It does not affect this
audit.
