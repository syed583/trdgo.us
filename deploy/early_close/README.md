# Early-close sweep install kit (commit c8e52ea), PREPARED, NOT INSTALLED

Nothing here has been run on the VPS. Owner approval for the install: NOT given. No push, no restart.
What it changes: the end-of-day MT5 sweep follows early-close days. `eod_window(now_et)` gives 15:45 to 15:58 New York
on a regular day and 12:45 to 12:58 on a 13:00-close day (taken from `market_calendar.close_time`); the owner's engine
and every copy-trading user share it; the 09:31 retry is unchanged; the user notice says "12:45 on early-close days".
Account 250094 is a copy-trading USER account, not the owner's account 250086; this kit touches code only, not accounts.

**Install order: the paper-only kit (`deploy/paper_only/`, commit 5278ef0) FIRST.** This kit refuses to run before it:
see `docs/EARLY_CLOSE_INSTALL_ORDER_2026-12-05.md` (Option A, with the reasons). The paper-only kit is not changed.

## 1. File list (VPS destination `C:\apps\us-stock-reader\backend\`)

| File | SHA-256 after install (payload = commit c8e52ea) | VPS must have BEFORE (the paper-only kit's result) |
|---|---|---|
| mt5_autotrade.py | 9e3de33d10ff387aaadd71152616797635ff4474bb9e532f4c8e90e7f5ffafd6 | 4b09d028f461c910ab66050081691f89d1acdaedb6d461b110ce9d951059c375 |
| user_copy_service.py | 0349e8a2c633bba6bef102706b4a1775c403d6b34b06895452e9d3bd94babbbe | 9a776a5a81d344c37e0c3784fed1007aaa4bc5ba6f7402c0c7bab61a79af08d6 |
| user_mt5_routes.py | e3347b6dcc21bd871bce4358102b5922fba45bf258ba72fd89386512984dc076 | 50d64ca13645a80f4d6bced6ced7c6987afa32244a2d2469d6cc62f35caa244d |

Prerequisite files (not changed by this kit; must be the paper-only versions): `paper_only.py`
444489808b3a4fb57258df592fc62bdc06f41899c2f480a0c40e9c9876bc58a7, `takion_trading.py`
25e2cd3879c82ce2bb31108a2a53cf2cd2eec4adbc3db61d5a66ae74dd485aec, `user_symbol_map.py`
a31321293456ca97a5c825ff97c31b173dc3bf4161566e2856f0eca9e3d1ad32. The four paper-book files must stay at the baseline of
`docs/LIVE_BASELINE_2026-12-05.md`. The diff 5278ef0..c8e52ea touches 29 lines in the three files and none concerns the
paper-only set. Not installed: the tests.

## 2. Backup plan (nothing copied yet)

`C:\apps\us-stock-reader\_backup_y1_<YYYYMMDD_HHMMSS>` (VPS clock), made by `install`: the three paper-only files in
`<folder>\backend\` and `HASHES_BEFORE.txt`. `rollback --backup <folder>` refuses (changing nothing) unless the folder
holds all three files and HASHES_BEFORE.txt and each file is the paper-only version; it then restores them, checks every
hash, refuses while a lock exists, follows the same install-slot rules as `install`, and never restarts anything.
`install` refuses when any file is already the new version. If a copy fails or a hash does not match afterwards,
`install` restores the backup by itself (even if a lock appeared in the meantime; the lock is never touched) and exits 3.
Rollback order if both kits are installed: this kit first, then (only if wanted) the paper-only kit.

## 3. Install rules, enforced by the kit

Hash check first; no `*.lock` file anywhere (named, never deleted); not in the collector minutes (VPS :05 to :35); not
within 10 minutes of the LIVE triggers 05:45, 11:45, 14:35, 23:45 (VPS time = Dubai minus 3 h = New York plus 6 h);
market closed (a trading day from 09:25 to five minutes after the close: 16:05, or 13:05 on an early-close day; NYSE
holidays count as closed); New York time known; the kit's own calendar (2026 to 2029, equal to `backend/market_calendar.py`,
pinned by a test) refuses any date outside it.

## 4. Commands and expected output (copy `deploy\early_close\` to the VPS next to `deploy\paper_only\`; run from `C:\apps\us-stock-reader`)

PreCheck (read-only; writes nothing):
```powershell
Set-Location C:\apps\us-stock-reader; backend\.venv\Scripts\python.exe deploy\early_close\early_close_kit.py precheck
```
Expected once the paper-only kit is installed, in an allowed slot (exit code 0):
```
PASS  backend folder                     C:\apps\us-stock-reader\backend
PASS  kit payload hashes                 3 of 3 match the manifest
PASS  VPS mt5_autotrade.py               paper-only version (ready) 4b09d028f461
PASS  VPS user_copy_service.py           paper-only version (ready) 9a776a5a81d3
PASS  VPS user_mt5_routes.py             paper-only version (ready) 50d64ca13645
PASS  paper-only file paper_only.py      444489808b3a
PASS  paper-only file takion_trading.py  25e2cd3879c8
PASS  paper-only file user_symbol_map.py a31321293456
PASS  paper book demo_trade_service.py   b58cee7f6485
PASS  paper book tab_settings.py         82beb391ab12
PASS  paper book paper_fills.py          efd292010b3e
PASS  paper book models_demo_trades.py   a4f60f2da9d9
PASS  no *.lock file                     none
PASS  install window                     VPS <day hh:mm> | NY <day hh:mm> | ok
PRECHECK: ALL PASS
```
Before the paper-only kit is installed the same command ends `PRECHECK: STOP` with `FAIL  VPS mt5_autotrade.py
BASELINE: install the paper-only kit first f4b45345567b` (and the other two files, and the three paper-only files). Any
other FAIL: `UNKNOWN VERSION` (the VPS file is neither version: do not install, send me the hash), a lock (named, never
deleted: wait), or the install window (collector minutes, a trigger, market hours, unknown or out-of-range New York
date: rerun in a free slot).

Approval sentence (printed by `... early_close_kit.py template`; the owner fills the blanks):
```
I approve installing commit c8e52ea on the VPS on <YYYY-MM-DD>, after the paper-only kit (commit 5278ef0) is installed, with exactly these files: backend/mt5_autotrade.py, backend/user_copy_service.py, backend/user_mt5_routes.py. Signed: <name>.
```
`install` refuses unless the sentence names the commit, today's date, the paper-only kit and all three files, then runs
the whole PreCheck again.

Install (only after approval; the owner runs it; it restarts nothing):
```powershell
backend\.venv\Scripts\python.exe deploy\early_close\early_close_kit.py install --approval "<the filled sentence>"
```
Expected: `PRECHECK: ALL PASS`, `backup : C:\apps\us-stock-reader\_backup_y1_<stamp>`, `installed: OK 3 of 3 match`,
`NOT RESTARTED. The running service still holds the old code until it is restarted by the owner.` Then the owner restarts the
service (free slot, market closed), then PostCheck:
```powershell
backend\.venv\Scripts\python.exe deploy\early_close\early_close_kit.py postcheck
```
Expected (exit code 0): `PASS  installed <3 files>` with the three hashes above, `PASS  paper-only file <3 files>`,
`PASS  unchanged <4 paper-book files>`, `PASS  users' sweep uses eod_window`, `PASS  user notice mentions 12:45`,
`PASS  paper_only set still enforced  HPE refused, AAPL not`,
`PASS  eod_window 2026-11-27 (13:00 close) ((12, 45), (12, 58))`, `PASS  eod_window 2026-12-08 (regular day) ((15, 45), (15, 58))`,
an `INFO` or `WARN` line for the paper-book score log, `PASS  service USStockReader  RUNNING`, `POSTCHECK: ALL PASS`.
The functional lines import `paper_only` and `mt5_autotrade` only; no database query, no broker call.

## 5. Local dry run (2026-12-05, no VPS)

A fake app folder holding the paper-only versions: PreCheck ALL PASS (output above); on the pre-paper-only files it
stops with the "install the paper-only kit first" lines; stops in the collector slot, near a trigger, in market hours,
during an early-close morning, outside the calendar, with a lock, with a hand-edited file and with a changed paper-book
file; install with a wrong or partial sentence is refused; an approved install writes the backup, matches 3 of 3,
leaves the three prerequisite files untouched; a second install is refused; a failed or corrupted copy restores
automatically; rollback restores and refuses a wrong backup or a blocked slot. PostCheck run against this repository's
backend: ALL PASS including the two `eod_window` lines. These are the 30 tests in `backend/tests/test_early_close_kit.py`.
