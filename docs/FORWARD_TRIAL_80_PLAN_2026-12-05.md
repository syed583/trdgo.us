# Forward trial plan: block paper entries with entry score 80 or above (2026-12-05)

PLAN ONLY. Nothing is deployed, changed or started by this document. Read-only checks on the VPS were run by the
owner and pasted on 2026-12-05. Evidence behind the rule: `docs/STRATEGY_CHANGE_TEST_2026-12-05.md` (in-sample).
Baseline reference: `docs/LIVE_BASELINE_2026-12-05.md`.

## Summary

- **Is the backup available? Yes.** `C:\apps\us-stock-reader\_backup_w1_20261127_045753\backend\` (kit W) and
  `C:\apps\us-stock-reader\_backup_v1_20261126_154315\backend\` (kit V) each hold all four paper-book files, and all
  four SHA-256 values MATCH the baseline. Either restores the baseline exactly. The backup from kit U
  (`_backup_u1_20261126_104345`) does NOT match on tab_settings.py: it holds the older version, so do not use it.
- **Where is the threshold?** There is no entry-score threshold in the paper book. Each of the four boards makes the
  signal with `signal = "BUY" if score >= cut["buy"] else "SELL" if score <= cut["sell"] else "NEUTRAL"` and
  `cut = {"buy": 55.0, "sell": 45.0}` (`tab_settings.py:60`). So a long opens at a score of 55 or more and a short at
  45 or less. A score of 80 or above is therefore always a long: the 75 trades in the window are all LONG.
- **What must the owner approve?** (1) Start of the forward trial and its date. (2) The stop conditions in Task 3.
  (3) Later, only if the trial passes: the written approval of a code change naming the date. Nothing is approved yet.
- **A code "shadow counter" is not needed.** Every trade already stores `score_at_entry`. A read-only report that
  removes entries with score 80 or above from the trades opened since the start date gives the same figures as a
  counter would, with no change to the running app. This plan uses that report.

## Task 1: rollback source (read-only, VPS)

Search of `C:\apps`, `C:\backups` and the owner's folders: 244 copies of the four files found; the first 60 (newest
by file time) were printed. Nothing was copied, moved or deleted.

Baseline hashes (from the baseline doc):

| File | SHA-256 |
|---|---|
| demo_trade_service.py | b58cee7f648571d7f57d4324b8a804836b7ec02f6254fc140fc797a446761c6d |
| tab_settings.py | 82beb391ab12a1f5b575262efd2d4840701c45fc0d47a19c65c2d2e8cbf87ea6 |
| paper_fills.py | efd292010b3e0696957209b2a19cae36ca05ae5de22c16788da6a71f80c9c180 |
| models_demo_trades.py | a4f60f2da9d98f56cf4a4b74545e9bc67a1ff8c04285c8c2732effd1faad6c5d |

Backup folders (prefix of the SHA-256 printed; full hashes were not printed for the backups):

| Backup folder | demo_trade_service | tab_settings | paper_fills | models_demo_trades | Use as rollback? |
|---|---|---|---|---|---|
| `_backup_w1_20261127_045753` | MATCH | MATCH | MATCH | MATCH | Yes (newest; kit W) |
| `_backup_v1_20261126_154315` | MATCH | MATCH | MATCH | MATCH | Yes (kit V, the 26 Nov install) |
| `_backup_u1_20261126_104345` | MATCH | MISMATCH (18821db2) | MATCH | MATCH | No |
| `_backup_t1` to `_backup_l1` (earlier) | MATCH | MISMATCH (18821db2) | MATCH | MATCH | No |
| `_backup_i1`, `_backup_h1` (17 to 18 Nov) | MISMATCH (cfe5ab22) | MISMATCH | MATCH | MATCH | No |

- Which install is "the 2026-11-26 install": the folder name `_backup_v1_20261126_154315` carries 15:43:15 on 26 Nov
  (VPS clock), which matches the kit V install. Both v1 and w1 match.
- Only the four files were checked. The full file list of each backup folder was not printed: UNAVAILABLE here.
- Not printed: the other 184 copies. A newer folder than w1 could exist; the owner's listing sorted by file time, not
  by folder creation time.
- The folder `C:\backups` has only three old folders (6 to 11 Nov); it is not a rollback source.
- A backup taken by a kit holds the files as they were BEFORE that kit. Because v1 and w1 equal today's files, kits V
  and W did not change them. **Before any future deployment, take a new backup of the files to be changed**, and
  record its hashes; do not rely on v1 or w1 for that deployment.

## Task 2: where the entry score and threshold come from (read-only)

Running code on the VPS (lines read by the owner) equals this repository's files: the four paper-book files in this
worktree have the same SHA-256 prefixes as the baseline, so line numbers below apply to both.

| What | File and line | Exact text |
|---|---|---|
| Cut-offs | `tab_settings.py:60` | `V3_CUTOFFS: dict[str, float] = {"buy": 55.0, "sell": 45.0}` |
| Grok board signal | `intraday_grok_service.py:75` | `signal = "BUY" if score >= cut["buy"] else "SELL" if score <= cut["sell"] else "NEUTRAL"` |
| Meta board signal | `meta_intraday_service.py:69` | same text |
| Kimi board signal | `kimi_intraday_service.py:74` | same text |
| Gemini board signal | `gemini_intraday_service.py:71` | same text |
| New entries only inside the entry window | `demo_trade_service.py:833` | `if _can_open(et):` |
| Last entry gate | `demo_trade_service.py:848` | `if not _entry_allowed(sym, sig, et):` |
| Score stored on the trade | `demo_trade_service.py:874` | `score_at_entry=info.get("score"), last_price=entry,` |

Can an entry with score 80 or above reach the paper book today? **Yes (CONFIRMED).** 75 closed trades since
2026-11-20, all LONG, entered through the loop in `demo_trade_service.py` at lines 839 to 884.

| Strategy | Trades with score >= 80 | P/L | Sample |
|---|---|---|---|
| gemini | 8 | -220.61 | small sample |
| grok | 26 | -213.01 | small sample |
| kimi | 25 | -175.06 | small sample |
| meta | 16 | -136.88 | small sample |
| All | 75 | -745.56 | |

- Entry score range in the window: LONG 55 to 98 (692 trades), SHORT 7 to 45 (402 trades). A rule at 80 can only
  affect longs; about 11% of longs (75 of 692).
- All four strategies lose on these trades (same sign, each under 30 trades). Per day: 20 Nov 10, 23 Nov 14, 24 Nov 12,
  27 Nov 3, 30 Nov 3, 1 Dec 7, 2 Dec 11, 3 Dec 1, 4 Dec 14 (25 Nov none).
- Where a block would go (NOT edited): in the loop in `demo_trade_service.py`, directly after line 849 (the
  `continue` of the `_entry_allowed` gate) and before line 850 (`q, why = _fresh_quote(sym, et)`), so no quote
  is fetched for a blocked entry. The condition would use `info.get("score")` and `sig == "BUY"`. A switch in
  PAPER_EXECUTION (`tab_settings.py`) would carry the 80, off by default.

## Task 3: forward trial design

**What runs.** The live book keeps trading exactly as now. No file on the VPS is changed. A read-only report script
(to be written and run on the VPS only when the owner approves) lists, for trades opened on or after the start date:
the trades with score_at_entry >= 80 that the rule WOULD have blocked, and compares the book with and without them.

**Start date:** not set. Proposed: the first trading day after the owner approves this plan in writing. Date to be
named by the owner. Trades opened before it do not count.

**Sample size.** The owner's rule is at least 100 affected entries. The window had 75 affected trades in 10 trading
sessions (20 Nov to 4 Dec), about 7.5 a session but uneven (0 to 14). 100 affected needs about 13 to 14 sessions,
roughly 3 weeks, longer around holidays. If 100 affected entries are not reached, the result is INCONCLUSIVE and the
rule is not adopted on that evidence. (An earlier estimate of 3.5 weeks in the chat was too long.)

**Measured, all against the same live trades:**
1. Total P/L with and without the flagged trades.
2. Win rate, average win and average loss of the kept trades and of the flagged trades.
3. Worst day with and without the flagged trades.
4. The result with the best day removed and with the single biggest flagged loss removed (to show it does not rest on
   one day or one trade).
5. Per strategy, with the small-sample flag under 30 trades.
6. Interim reading at 25, 50 and 75 affected entries; reported, no decision taken from an interim reading.

**Stop conditions (proposed, owner to confirm):** the rule is dropped if, at the end of the trial, any of these holds:
- the flagged trades have a total P/L at or above zero (blocking them would not have improved the book);
- the worst day is worse without the flagged trades than with them;
- the gain disappears when the best single day is removed;
- fewer than 100 affected entries were reached (INCONCLUSIVE, not adopted).
The trial is also stopped at any time at the owner's request.

**Rollback.** The trial changes no file, so there is nothing to roll back during it. For a later deployment, restore
the four files from `_backup_w1_20261127_045753\backend\` (or v1), or from the fresh pre-change backup, then check
each SHA-256 against the baseline table above before restarting the service; the installer's lock rules apply (an
update is refused while a collection lock exists). Exact steps and the restore command are written and reviewed
at deployment, not now.

**Known biases (cannot be removed by this design):**
- The level 80 was chosen on the same data the first test used, so the first result is optimistic. The forward trial
  is the answer to that.
- A blocked entry could free a slot, so another trade in the same symbol could open later. A live rule would change
  those trades; the report removes only the flagged trades. Not modelled, and no shadow counter could capture it.
- Trades from a different market regime may behave differently; 2 Dec supplied 306.17 of the 745.56.
- Paper fills differ from live fills.

## Task 4: before any deployment

Every one of these must be true, and the owner must approve in writing, naming the date:
1. Backup verified: Task 1 done (v1 and w1 match), plus a new backup and its hashes taken at deployment time.
2. Threshold located: Task 2 done.
3. The forward trial finished with at least 100 affected entries, without any stop condition holding.
4. The report script tested against a COPY of the data or the VPS copy of the code, not the live files.
5. The code change written and tested locally (unit tests plus the full suite), then installed as a kit with a
   pre-check and rollback, outside the Smart Move lock window.
6. Written owner approval naming the date, and a note that the live rule can be turned off without a rollback (the
   switch in PAPER_EXECUTION, off by default).

Unrelated and still open (listed, not fixed): the MT5 safety sweep ignores early closes
(`backend/mt5_autotrade.py:61` and `:1093`, `backend/user_copy_service.py:878` and `:886`).
