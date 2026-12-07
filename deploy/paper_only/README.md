# Paper-only symbol install kit (kit paper-only-af49ac26), PREPARED, NOT INSTALLED

Nothing here has been run on the VPS by this kit. Owner approval for the install: NOT given. No push, no restart.
**Re-pinned on 2026-12-07 to what the VPS actually runs: the release line commit af49ac26 (release/kit-n, 26 November).**
The first version of this kit was pinned to the Takion monitor branch and its PreCheck stopped on the VPS (2026-12-06);
see `docs/VPS_UNKNOWN_FILES_2026-12-06.md`. Takion is not deployed on the VPS and is not part of this kit.
Scope: 5 backend files. No `takion_trading.py`, no `/report` route, no `mt5_audit_report.py`. The universe change is
NOT in this kit (no symbol is confirmed in writing). The VPS MT5 exclusion list is not touched.

## 1. File list (VPS destination `C:\apps\us-stock-reader\backend\`)

Payload = the release line af49ac26 plus ONLY the paper-only hunks (a test derives each payload file from af49ac26 and the
paper-only commit's own diff and compares bytes). Line endings are LF, like the VPS files.

| File | SHA-256 after install (payload) | VPS must have BEFORE (= af49ac26) |
|---|---|---|
| mt5_autotrade.py | 4b09d028f461c910ab66050081691f89d1acdaedb6d461b110ce9d951059c375 | f4b45345567bdf77fe9c7acf33b43f36a751e8b03e5dcc1a84da0e463dab2878 (read on the VPS 2026-12-05) |
| paper_only.py (new) | 4252096ce48f3d511c5b04b9dcce63113856493866b7f4b81cad6e5865dc481f | absent |
| user_copy_service.py | 9a776a5a81d344c37e0c3784fed1007aaa4bc5ba6f7402c0c7bab61a79af08d6 | 168f20763bde632495571347972a1a2b35def68d617a2e238529c7b38af2321b (PreCheck 2026-12-06: baseline) |
| user_mt5_routes.py | 04cd1fb37fa66af5eb685d82e84af213a8ccc5a351f6aff26b1d4612ae494af8 | e527a15d2f3c2491db900ab4dfd54b15961e8260eae592967e5b30b12e5636d0 (read on the VPS 2026-12-06) |
| user_symbol_map.py | a31321293456ca97a5c825ff97c31b173dc3bf4161566e2856f0eca9e3d1ad32 | 2a6d8ef95eb78fff194925f3f2a8b12c16855ff4fa1aac170422b2d79f7bf659 (PreCheck 2026-12-06: baseline) |

Changes against af49ac26: `mt5_autotrade.py` imports the set, drops paper-only names from the mapping list and refuses
them in `_entry_allowed` (6 changed lines); `user_copy_service.py` refuses them for every copy user (8); `user_symbol_map.py`
refuses to save a mapping for one (3); `user_mt5_routes.py` refuses before asking the user's broker (3); `paper_only.py`
is the new set (HPE only; SNDK, CRMD, CRMV, OZC, NCC, FRONTNET and ROCKLABS are not in it until the owner confirms them).
The four paper-book files stay at the baseline of `docs/LIVE_BASELINE_2026-12-05.md`; PreCheck and PostCheck re-check them.
Not installed: the tests.

## 2. Backup plan (nothing copied yet)

`C:\apps\us-stock-reader\_backup_x1_<YYYYMMDD_HHMMSS>` (VPS clock), made by `install`: the four existing files in
`<folder>\backend\` and `HASHES_BEFORE.txt` (`paper_only.py` has no backup because it does not exist before).
`rollback --backup <folder>` refuses (changing nothing) unless the folder holds all four files and HASHES_BEFORE.txt and each
file equals the "before" hash; it then restores them, removes only `paper_only.py` (after the restores), checks every hash,
refuses while a lock exists, follows the same install-slot rules as `install`, and never restarts anything. `install`
refuses (nothing written, no second backup) when any file is already the new version. If a copy fails or a hash does not
match afterwards, `install` restores the backup by itself (even if a lock appeared in the meantime; the lock is never
touched), prints `INSTALL FAILED (<reason>). Restoring the backup now.`, exits 3. The four paper-book files are not
modified; their rollback source, if ever needed, is `_backup_w1_20261127_045753\backend\`.

## 3. Install rules, enforced by the kit

Hash check first; no `*.lock` anywhere (named, never deleted); not in the collector minutes (VPS :05 to :35); not within 10
minutes of the LIVE triggers 05:45, 11:45, 14:35, 23:45 (VPS time = Dubai minus 3 h = New York plus 6 h); market closed (a
trading day from 09:25 to five minutes after the close: 16:05, or 13:05 on an early-close day; NYSE holidays count as
closed); New York time known; the kit's own calendar (2026 to 2029, equal to `backend/market_calendar.py`, pinned by a
test) refuses any date outside it.

## 4. Commands and expected output (the kit folders are on the VPS under `C:\apps\us-stock-reader\deploy\`)

PreCheck (read-only; writes nothing):
```powershell
Set-Location C:\apps\us-stock-reader; backend\.venv\Scripts\python.exe deploy\paper_only\paper_only_kit.py precheck
```
Expected, in an allowed slot (exit code 0):
```
PASS  backend folder                     C:\apps\us-stock-reader\backend
PASS  kit payload hashes                 5 of 5 match the manifest
PASS  VPS mt5_autotrade.py               baseline f4b45345567b
PASS  VPS paper_only.py                  MISSING (new file) MISSING
PASS  VPS user_copy_service.py           baseline 168f20763bde
PASS  VPS user_mt5_routes.py             baseline e527a15d2f3c
PASS  VPS user_symbol_map.py             baseline 2a6d8ef95eb7
PASS  paper book demo_trade_service.py   b58cee7f6485
PASS  paper book tab_settings.py         82beb391ab12
PASS  paper book paper_fills.py          efd292010b3e
PASS  paper book models_demo_trades.py   a4f60f2da9d9
PASS  no *.lock file                     none
PASS  install window                     VPS <day hh:mm> | NY <day hh:mm> | ok
PRECHECK: ALL PASS
```
Any FAIL ends with `PRECHECK: STOP - do not install` and exit code 3: `UNKNOWN VERSION` (the VPS file is neither the
baseline nor the new version: do not install, send me the hash), a `*.lock` file (named, never deleted: wait), or the
install window (collector minutes, a trigger, market hours, unknown or out-of-range New York date: rerun in a free slot).

Approval sentence (printed by `... paper_only_kit.py template`; the owner fills the blanks):
```
I approve installing the paper-only change (kit paper-only-af49ac26, pinned to the VPS release line af49ac26) on the VPS on <YYYY-MM-DD>, with exactly these files: backend/mt5_autotrade.py, backend/paper_only.py, backend/user_copy_service.py, backend/user_mt5_routes.py, backend/user_symbol_map.py. Universe change included: <NO|YES>. Signed: <name>.
```
`install` refuses unless the sentence names the kit, today's date and all five files and says "Universe change included: NO"
(a YES is refused: this kit has no universe change), then runs the whole PreCheck again.

Install (only after approval; the owner runs it; it restarts nothing):
```powershell
backend\.venv\Scripts\python.exe deploy\paper_only\paper_only_kit.py install --approval "<the filled sentence>"
```
Expected: `PRECHECK: ALL PASS`, `backup : C:\apps\us-stock-reader\_backup_x1_<stamp>`, `installed: OK 5 of 5 match`,
`NOT RESTARTED. The running service still holds the old code until it is restarted by the owner.` Then the owner restarts
the service (free slot, market closed), then PostCheck:
```powershell
backend\.venv\Scripts\python.exe deploy\paper_only\paper_only_kit.py postcheck
```
Expected (exit code 0): `PASS  installed <5 files>` with the hashes above, `PASS  unchanged <4 paper-book files>`,
`PASS  paper_only set  HPE refused, AAPL not`, `PASS  owner MT5 gate present`, `PASS  user copy refuses HPE`,
`PASS  user mapping refuses HPE`, an `INFO` (or, with the market open and the score log older than 15 minutes, a `WARN`)
line for the paper-book score log, `PASS  service USStockReader  RUNNING`, `POSTCHECK: ALL PASS`. The two user checks
return before any database or broker call; they load `backend\.env` like the app does (`--skip-import` skips them).

## 5. Local dry run (2026-12-07, no VPS)

A fake VPS folder built from af49ac26: PreCheck ALL PASS (the lines above, with the real VPS hashes); install writes the
backup and matches 5 of 5; PostCheck ALL PASS; rollback restores the four files and removes `paper_only.py`; stops in
the collector slot, near a trigger, in market hours, with a lock, with a hand-edited file and with a changed paper-book
file; a wrong or partial sentence is refused; a failed or corrupted copy restores automatically. The final fake folder
holds no Takion, no `/report` and no `mt5_audit_report`. Against the repository folder (which is the Takion branch state,
not the VPS state) PreCheck correctly STOPs with UNKNOWN VERSION. Tests: `backend/tests/test_paper_only_kit.py`.
