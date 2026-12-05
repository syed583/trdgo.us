# Strategy change test, paper book (2026-12-05, read-only)

Data: closed trades with a P/L opened on or after 2026-11-20 (1094 trades, total +1571.66, matches the earlier
report), the per-tick score log on the VPS, VPS database. Nothing live was changed. Baseline reference:
`docs/LIVE_BASELINE_2026-12-05.md`. Source of all numbers: output pasted by the owner on 2026-12-05.

## Summary

1. **Block entries with entry score 80 or above: KEEP (adopt for a forward trial).** CONFIRMED in this data: the 75
   blocked trades lost 745.56 in total, so the book would have been 2317.22 instead of 1571.66. The worst day
   improves (2 Dec: -4085.56 to -3779.39). It is not one day (5 days better, 4 worse, 1 unchanged), and 2 Dec
   supplies 306.17 of the 745.56. Caution below.
2. **Stop 0.7 and 1.0 ATR: INCONCLUSIVE.** The ticks stop when the real trade stops, so 59 of the 62 stopped trades
   cannot be followed. No result can be shown. The bounds show a wider stop only pays if enough stopped trades recover.
3. **Score exit 20 and 25: INCONCLUSIVE.** 355 (at 20) and 555 (at 25) of the 1094 trades cannot be followed past their
   score exit, and 839 of 1094 trades end that way.
4. **Does the live setting need a rollback? No evidence for one.** Nothing tested shows the current stop (0.5 ATR) or
   score exit (15) is worse than an alternative; the two tests that could say so are inconclusive. This is not proof
   the live setting is right.
5. The book total is carried by two days: 20 Nov +4128.84 and 2 Dec -4085.56 (2 Dec lost almost exactly what 20 Nov
   made). Without those two days the total is +1528.38 on 837 trades.

## Replay check (does the method reproduce reality?)

| Real exit | Trades | Reproduced | Differs |
|---|---|---|---|
| EOD_CLOSE | 146 | 146 | 0 |
| SCORE_EXIT | 839 | 839 | 0 |
| STOP | 62 | 62 | 0 |
| TARGET | 47 | 47 | 0 |

1094 of 1094 reproduced with the baseline settings. Caution: for exits that end the tick series this is partly built
in (the last point is the recorded exit price), so it checks the rules and score series, not the price timing.
The tick price check was ambiguous (last row price equals the exit price in 455 trades, differs in 530); the run
treated each row's price as the previous tick's. Test 1 does not depend on this reading.

## Test 1: block entry score >= 80 (exact, from the book)

| | Trades | Win % | Total P/L | Avg win | Avg loss |
|---|---|---|---|---|---|
| Baseline, trades kept | 1019 | 50.2 | 2317.22 | 42.74 | -41.19 |
| Blocked (entry score 80+) | 75 | derived about 37 (28 wins) | -745.56 | n/a | n/a |
| Whole book | 1094 | 49.4 | 1571.66 | 41.59 | -40.72 |

The blocked win count is derived from the two win rates and rounded; it is not printed in the output.

| Day opened | Trades | Baseline P/L | After blocking | Change |
|---|---|---|---|---|
| 2026-11-20 | 118 | 4128.84 | 4315.11 | +186.27 |
| 2026-11-23 | 101 | 325.34 | 256.46 | -68.88 |
| 2026-11-24 | 121 | 492.29 | 722.56 | +230.27 |
| 2026-11-25 | 124 | -1139.42 | -1139.42 | 0.00 |
| 2026-11-27 | 85 | 419.99 | 387.59 | -32.40 |
| 2026-11-30 | 91 | 1517.13 | 1523.16 | +6.03 |
| 2026-12-01 | 78 | 1050.19 | 1207.19 | +157.00 |
| 2026-12-02 (focus) | 139 | -4085.56 | -3779.39 | +306.17 |
| 2026-12-03 (focus) | 98 | -1291.40 | -1300.60 | -9.20 |
| 2026-12-04 | 139 | 154.26 | 124.56 | -29.70 |

- Without 2 Dec the gain is +439.39; without 2 Dec and 20 Nov it is +253.12. Still positive, but small.
- Worst day: 2 Dec, -4085.56 before, -3779.39 after. 3 Dec: -1291.40 before, -1300.60 after (focus days both shown).
- Against the KEEP rule: better total (yes), not worse on the worst day (yes), at least 100 trades in the test
  (1019 trades remain; but only 75 are affected, so under a strict "100 affected" reading this would be
  INCONCLUSIVE), not from one day (yes). Status: KEEP, evidence CONFIRMED in-sample.
- Not shown: the 80 level was chosen from the same data it is tested on, so the result is optimistic. A blocked entry
  can free a slot for another trade; not modelled.

## Test 2: stop distance (0.5 baseline, 0.7, 1.0 ATR)

For every setting the trades that can be followed are the ones whose real exit was not a stop, so their result does
not change (the "changed" and "baseline" rows are identical by construction). The stopped trades cannot be followed.

| Setting | Followable trades | Total (followable, both) | Cannot be followed | Their baseline P/L |
|---|---|---|---|---|
| 0.5 ATR | 1089 | 2209.67 | 5 (stops originally under 0.5 ATR) | -638.01 |
| 0.7 ATR | 1035 | 8436.28 | 59 | -6864.62 |
| 1.0 ATR | 1035 | 8436.28 | 59 | -6864.62 |

Bounds for the 62 real STOP trades (baseline -6942.57):

| k | Worst case (every trade hits the wider stop) | Best case (every trade reaches the target) | Recovery rate needed to break even |
|---|---|---|---|
| 0.7 | -10225.67 | +7304.05 | 17% |
| 1.0 | -14608.10 | +7304.05 | 33% |

The break-even rate is a two-outcome approximation (target first or wider stop first). Which one is true is
UNKNOWN from this data. Status: INCONCLUSIVE; missing data: the prices after each stop was hit (minute prices).

## Test 3: score exit (15 baseline, 20, 25)

| Setting | Followable | Total (followable, both) | Cannot be followed | Their baseline P/L |
|---|---|---|---|---|
| 15 points | 1094 | 1571.66 | 0 | 0.00 |
| 20 points | 739 | 969.76 | 355 | +601.90 |
| 25 points | 539 | 1331.79 | 555 | +239.87 |

The trades that cannot be followed are score exits that a higher threshold would have held longer; what they would have
done after that is not in the log. Status: INCONCLUSIVE; missing data: prices after each score exit.

## Combined check

Block 80+ plus a wider stop or a higher score exit was run: every combination leaves the followable trades unchanged
(change 0.00) and leaves 58 to 396 trades unfollowable, so no combined result exists. Only Test 1 has a number, and
it does not interact with Tests 2 and 3 on the trades checked (they are different trades).

## Risks and what the data cannot show

- Backtests on paper data do not prove live results (fills, spreads and slippage differ).
- Wider stops and later score exits change which trades exist: an open trade blocks a new entry in the same symbol,
  so later entries shift. This was not modelled.
- The tick log has no price after a trade closes and none after the last tick of the day; the score exit and stop
  tests need exactly that.
- The tick price may be one tick late (ambiguous in the check above).
- 2 Dec (139 trades, -4085.56) and 20 Nov (118 trades, +4128.84) dominate; whatever caused them is not tested here.
- The effects of the earlier A.27 changes (target 0.5 ATR, short filter) cannot be separated in this window.

## Next step that would settle Tests 2 and 3

Minute prices after each exit for the 62 stop trades and the 839 score exits (from the market data provider, a request
budget decision for the owner). Not done: no extra requests were made.
