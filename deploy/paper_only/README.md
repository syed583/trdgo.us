# Paper-only symbol install kit (commit 5278ef0), PREPARED, NOT INSTALLED

Nothing here has been run on the VPS. Owner approval for the install: NOT given. No push, no restart.
Scope: 6 backend files. The universe change is NOT in this kit (no symbol is confirmed in writing; HPE is paper-only
and is added to the paper universe only if the owner confirms it). The VPS MT5 exclusion list is not touched.

## 1. File list (SHA-256 after install; VPS destination `C:\apps\us-stock-reader\backend\`)

| File | SHA-256 after (kit payload) | VPS must have BEFORE |
|---|---|---|
| mt5_autotrade.py | 4b09d028f461c910ab66050081691f89d1acdaedb6d461b110ce9d951059c375 | f4b45345567bdf77fe9c7acf33b43f36a751e8b03e5dcc1a84da0e463dab2878 (VERIFIED on the VPS 2026-12-05) |
| paper_only.py (new) | 444489808b3a4fb57258df592fc62bdc06f41899c2f480a0c40e9c9876bc58a7 | absent |
| takion_trading.py | 25e2cd3879c82ce2bb31108a2a53cf2cd2eec4adbc3db61d5a66ae74dd485aec | b94ef7b9cd23c20d7ad2863b9f46264fcf669bd93dadf7d6db3dcb27cd7ec43b (UNVERIFIED on the VPS) |
| user_copy_service.py | 9a776a5a81d344c37e0c3784fed1007aaa4bc5ba6f7402c0c7bab61a79af08d6 | 168f20763bde632495571347972a1a2b35def68d617a2e238529c7b38af2321b (UNVERIFIED) |
| user_mt5_routes.py | 50d64ca13645a80f4d6bced6ced7c6987afa32244a2d2469d6cc62f35caa244d | 3b8882997e6f57fe1782219bdee811f1861ed509f14a7915a7a554824241c47a (UNVERIFIED) |
| user_symbol_map.py | a31321293456ca97a5c825ff97c31b173dc3bf4161566e2856f0eca9e3d1ad32 | 2a6d8ef95eb78fff194925f3f2a8b12c16855ff4fa1aac170422b2d79f7bf659 (UNVERIFIED) |

The "before" hashes are the parent commit's files. Only `mt5_autotrade.py` has been seen on the VPS. The other four were
never hash-checked there: the kit's PreCheck reads them and STOPS if any differs (it overwrites whole files, so a
hand-edited or differently built VPS file must be looked at first, not overwritten). Not installed: the test file.

Baseline of the four paper-book files (docs/LIVE_BASELINE_2026-12-05.md; this install does not change them; PreCheck and
PostCheck re-check them): demo_trade_service b58cee7f..., tab_settings 82beb391..., paper_fills efd29201...,
models_demo_trades a4f60f2d... (full values in the kit). The paper_fills typo in docs/FORWARD_TRIAL_80_PLAN_2026-12-05.md
line 34 was fixed in commit 72f4f401; every hash there now equals the baseline doc.

## 2. Backup plan (nothing copied yet)

Folder: `C:\apps\us-stock-reader\_backup_x1_<YYYYMMDD_HHMMSS>` (VPS clock), made by `install`, which refuses if it exists.
It copies the 5 existing files above into `<folder>\backend\` and writes `HASHES_BEFORE.txt`. `paper_only.py` has no
backup because it does not exist before. The four paper-book files are not modified, so they are not backed up; their
rollback source, if ever needed, is `_backup_w1_20261127_045753\backend\` (verified to match the baseline hashes).
Rollback: `rollback --backup <folder>` first refuses (changing nothing) unless the folder holds all 5 files and HASHES_BEFORE.txt and each file equals the baseline hash; then restores the 5 files, removes only `paper_only.py`, checks every hash, refuses
while a lock exists, follows the same install-slot rules as `install` (collector minutes, LIVE triggers, market hours, unknown New York time), and does not restart anything. `install` refuses (nothing written, no second backup) when any of the six files is already the new version.

## 3. Commands and expected output (run from `C:\apps\us-stock-reader`, with `backend\.venv\Scripts\python.exe`)

PreCheck (read-only):
```powershell
backend\.venv\Scripts\python.exe deploy\paper_only\paper_only_kit.py precheck
```
Expected, in an allowed time slot, exit code 0:
```
PASS  backend folder                     C:\apps\us-stock-reader\backend
PASS  kit payload hashes                 6 of 6 match the manifest
PASS  VPS mt5_autotrade.py               baseline f4b45345567b
PASS  VPS paper_only.py                  MISSING (new file) MISSING
PASS  VPS takion_trading.py              baseline b94ef7b9cd23
PASS  VPS user_copy_service.py           baseline 168f20763bde
PASS  VPS user_mt5_routes.py             baseline 3b8882997e6f
PASS  VPS user_symbol_map.py             baseline 2a6d8ef95eb7
PASS  paper book demo_trade_service.py   b58cee7f6485
PASS  paper book tab_settings.py         82beb391ab12
PASS  paper book paper_fills.py          efd292010b3e
PASS  paper book models_demo_trades.py   a4f60f2da9d9
PASS  no *.lock file                     none
PASS  install window                     VPS Sat 20:50 | NY Sat 14:50 | ok
PRECHECK: ALL PASS
```
Any FAIL line ends with `PRECHECK: STOP - do not install` and exit code 3. FAIL causes: a hash that is neither the
baseline nor the installed one (`UNKNOWN VERSION`), a `*.lock` file (named, never deleted), VPS minute 5 to 35, within
10 minutes of 05:45, 11:45, 14:35 or 23:45, New York market hours (a trading day, 09:25 to 5 minutes after the close: 16:05, or 13:05 on an early-close day; NYSE holidays count as closed; the table covers 2026 to 2029 only and a date outside it is refused), or New York time unknown.
The five install-slot checks use the VPS clock (Dubai minus 3 hours, New York plus 6).

Approval sentence (template, printed by `... template`), to be filled in by the owner:
```
I approve installing commit 5278ef0 on the VPS on <YYYY-MM-DD>, with exactly these files: backend/mt5_autotrade.py, backend/paper_only.py, backend/takion_trading.py, backend/user_copy_service.py, backend/user_mt5_routes.py, backend/user_symbol_map.py. Universe change included: <NO|YES>. Signed: <name>.
```
`install` refuses unless the sentence names the commit, today's date, all six files and says "Universe change included:
NO" (a YES is refused: this kit has no universe change), then runs the whole PreCheck again.

Install (only after approval; the owner runs it, it does not restart anything):
```powershell
backend\.venv\Scripts\python.exe deploy\paper_only\paper_only_kit.py install --approval "<the filled sentence>"
```
Expected: `PRECHECK: ALL PASS`, `backup : C:\apps\us-stock-reader\_backup_x1_<stamp>`, `installed: OK 6 of 6 match`,
`NOT RESTARTED. The running service still holds the old code until it is restarted by the owner.`
If a copy fails or a hash does not match afterwards, `install` restores the backup by itself (even if a lock appeared in the meantime; the lock is never touched), prints `INSTALL FAILED (<reason>). Restoring the backup now.` then `restore: OK, all six files are back at the baseline`, `NOT RESTARTED. Nothing was loaded.`, exit code 3. If the restore itself is incomplete it names the files and the `rollback --backup <folder>` command to run. Order afterwards:
restart the service (owner, outside the lock, collector and trigger windows, market closed), then PostCheck.

PostCheck (read-only, after the restart):
```powershell
backend\.venv\Scripts\python.exe deploy\paper_only\paper_only_kit.py postcheck
```
Expected, exit code 0:
```
PASS  installed <each of the 6 files>    <first 12 of the hash above>
PASS  unchanged <each of the 4 files>    <baseline hash prefix>
PASS  paper_only set                     HPE refused, AAPL not
PASS  owner MT5 gate present
PASS  Takion gate present
PASS  user copy refuses HPE              (None, 'PAPER_ONLY')
PASS  user mapping refuses HPE           PAPER_ONLY
INFO  paper book score log newest file <today>.jsonl, <n> min old (market closed: not proof either way)
      (or, with the market open and the log older than 15 min: `WARN ... look at Strategy Trades before leaving it`; a WARN does not fail the PostCheck because the log may be quiet when no trade is open)
PASS  service USStockReader              RUNNING
POSTCHECK: ALL PASS
```
The two user checks return before any database or broker call (`_broker_symbol` and `symmap.save` refuse first); they
load `backend\.env` like the app does. On a machine without a database setting the import step fails with
`ArgumentError`; that is an environment limit, not a kit fault (`--skip-import` skips it).
"Paper book still producing signals": the INFO line must show an age of a few minutes at the NEXT market open (score log
is written per tick); the kit cannot prove it while the market is closed. Also check on the first session that new rows
still appear in Strategy Trades, as usual.

## 4. Local dry run (2026-12-05, no VPS)

Run against a fake app folder built from the parent commit's files plus the four paper-book files: PreCheck in an allowed
slot: ALL PASS (output above, 14 lines). In the collector slot, near a trigger, in market hours, with a lock, with a
hand-edited file and with a changed paper-book file: STOP, nothing written, the lock untouched. Install with a wrong or
partial sentence, or with "Universe change included: YES": refused, nothing written. Approved install on the fake folder:
backup written, 6 of 6 hashes match; rollback restores all six. These are the 27 tests in
`backend/tests/test_paper_only_kit.py`. Against the local repository copy (which already holds the new files) PreCheck
reads `ALREADY INSTALLED` for the six files and runs without errors.
