# MT5 exclusion for new paper-only symbols: preparation (2026-12-05)

PREPARED, NOT APPLIED. Nothing was changed on the VPS, no service was restarted, no MT5, Takion or provider call was
made. The owner has not approved editing MT5 map data.

## Summary

1. **Symbols to exclude: at most HPE.** Of the nine requested symbols only HPE is traceable in our records (12 Nov
   audit: Hewlett Packard Enterprise, NYSE, found at the data provider), and even its 60-day data is unconfirmed.
   MU is already in the universe and already on the exclusion list. SNDK, CRMD, CRMV, OZC, NCC, FRONTNET and ROCKLABS
   are UNCONFIRMED and are excluded from every step. The universe task has not produced a "passed" list yet, so this
   kit takes the symbols as an explicit argument.
2. **The exclusion list is read at trade time, not at startup.** Premise corrected: an excluded symbol is still
   auto-mapped; it can never trade. The block is `mt5_autotrade.py:783` (`if is_excluded(ev["symbol"]): return
   "EXCLUDED"`). Your wording "skipped at startup" does not match the code (see Step 1).
3. **Important gap: the exclusion protects only the operator's own MT5 account, not copy-trading users.** The users'
   path never reads the exclusion list (`user_copy_service.py:352-354`). A user's account trades a symbol only if
   that user has mapped it. New universe symbols appear in every user's "unmapped" list and in their "map all exact
   names" action (`user_mt5_routes.py:159, 204`), so a user who presses it and whose broker offers HPE would then
   copy HPE paper trades. The exclusion kit alone does not meet "must never reach MT5". It needs an owner decision
   (see "Decisions" at the end).
4. Tests: the new kit tests pass (7); the existing MT5 tests pass. Full-suite and build results are below.

## Step 1: how the MT5 map and the exclusion list work (read from this repository)

The four paper-book files match the running baseline, but `mt5_autotrade.py` is not in the baseline table: the VPS
copy was NOT hash-checked. Line numbers below are from this worktree and must be re-checked against the VPS file.

| What | File and line |
|---|---|
| Map file name | `mt5_autotrade.py:52`: `MAP_FILE = "symbol_map.json"` |
| State folder | `mt5_autotrade.py:50`: `STATE_DIR = Path(os.getenv("MT5_STATE_DIR") or (Path(__file__).parent / "mt5_state"))` |
| Seed list | `mt5_autotrade.py:500`: `DEFAULT_EXCLUDED = ("ADBE", "AMD", "AVGO", "CAT", "COP", "COST", "LLY", "MU", "ORCL", "QQQ", "SPY", "UNH")` (12 names); `MT5_EXCLUDED_SYMBOLS` overrides the seed |
| Where the list is read | `load_map()` `:509-515`: the list is the `"excluded"` key of `symbol_map.json`; it is seeded only when the key is missing |
| Operator switch | `set_excluded()` `:526-547`: adds the symbol, drops its mapping, writes an audit line |
| What happens at startup | `startup()` `:1211-1220` calls `apply_exclusions(who="startup")` (`:550-562`): it DROPS an existing mapping of an excluded symbol |
| What auto-map does | `run_automap()` `:652-704`: maps every software symbol the broker offers, **including excluded ones** (comment `:683-685`: "They still cannot trade: _entry_allowed refuses an excluded symbol first") |
| Where trading is refused | `_entry_allowed()` `:769-791`, condition at `:783`: `if is_excluded(ev["symbol"]): return "EXCLUDED"` |
| Where the universe feeds the map | `software_symbols()` `:464-491`: `ai_trade_service.UNIVERSE` plus every symbol in the paper book; `start_automap()` runs when the MT5 account connects (`:402-403`) |

Current contents on the VPS: **UNAVAILABLE here** (the map file is on the VPS). The seed has 12 names (above); the live
list may differ if the operator changed it. A read-only command to read it is given in the chat and at the end.

Existing test `test_an_excluded_symbol_is_mapped_but_never_trades` (`tests/test_mt5_autotrade.py:459`) pins this
behaviour, so no code change is needed for the admin account. The seed in code is NOT the thing to edit: it only applies
when the key is missing, and 12 other tests count "(12 excluded)".

## Step 2: the change (prepared, not applied)

It is data, not code: add the verified symbol(s) to the `excluded` list in the VPS file `symbol_map.json`, using the
operator's own switch so a mapping is dropped and an audit line is written.

- Kit script: `deploy/mt5_exclusion/apply_mt5_exclusion.py`, SHA-256
  `8f938c3ec2426afb995994fe68fd5df0031a5d8ed802d9af8a37ecf33665803d`.
- New list = current list on the VPS plus the verified symbols, sorted (the file keeps `sorted(...)`; the script
  does the same). For HPE alone: the 12 seed names plus HPE, if the live list equals the seed.
- Dry run by default; applying needs `--apply`.
- Backup: the script copies `symbol_map.json` to `<state>\_backup_excl_<stamp>\symbol_map.json` and prints the SHA-256
  before and after. The SHA-256 of the live file is UNAVAILABLE until the VPS command is run.

## Step 3: tests (local, fakes only)

New: `backend/tests/test_mt5_exclusion_kit.py` (SHA-256 `e278d9838435d6068458237716a9b1b23fff1b77d4208aa3d67255f7a7842188`).
It checks: a dry run changes nothing; an apply adds only the named symbol and keeps the 12 existing; the backup hash
equals the original; the mapping of the new symbol is dropped and other mappings stay; it refuses in the collector
minutes, near a LIVE trigger, while the market is open, when the New York clock is unknown, and while a
`collection.lock` exists (the lock is not deleted); and the engine refuses the new symbol with `EXCLUDED` while an
ordinary symbol is not refused that way.

Differences from the requested checks, with the reason:
- "none of the new symbols appears in the MT5 map": not true by design after the H change (excluded symbols are
  re-mapped by auto-map and only the order is refused). The test checks the refusal instead.
- "the paper board still includes the new symbols": the universe change is not part of this commit (no symbol has
  passed verification), so there is nothing to assert; the exclusion does not touch `ai_trade_service.UNIVERSE`.

Results: see the bottom of this file.

## Step 4: install kit (prepared only)

Rules (checked by the script, which never deletes a lock): hash check first; no `collection.lock`; not in the collector
window (VPS minutes :05 to :35); not within 10 minutes of the LIVE triggers 05:45, 11:45, 14:35, 23:45 (VPS time);
only while the market is closed (New York time; if the clock is unavailable the script refuses). VPS time is Dubai minus
3 hours, New York plus 6. Never during the A.21 "Update" lock rule.

Order: (1) hash check of `mt5_autotrade.py` on the VPS against the repository (not done yet); (2) read the current list and
the map file hash; (3) dry run; (4) apply (exclusion FIRST); (5) read back the list; (6) only then install the universe
change and restart.

PreCheck expected (dry run): `install rules  : OK`, `excluded before: 12 [...]` (or the live count),
`excluded after : 13 [... 'HPE' ...] (added: ['HPE'])`, `DRY RUN: nothing changed.`
PostCheck expected (apply): `backup : ...\_backup_excl_<stamp>\symbol_map.json SHA-256 <equal to "before">`, `set_excluded :
HPE {'ok': True, ...}`, `excluded read back: 13 [...]`, `RESULT : OK`. Then the MT5 mapping page shows HPE as EXCLUDED.

Rollback: stop nothing; copy `_backup_excl_<stamp>\symbol_map.json` back over `symbol_map.json` (or turn the switch off
for the symbol on the operator page: `POST /api/mt5/...` with `excluded:false`, which makes it tradable again), then check
the SHA-256 equals the "before" value recorded at apply time.

## Decisions needed before any apply

1. **Users' accounts.** To keep the new symbols off users' accounts the code must change (for example a paper-only set
   that `software_symbols()` and the copy engine both honour), or the universe change is held back. Not done here.
2. Whether HPE (the only traceable symbol) is the only symbol to add, and whether the unclear names (CRMV, OZC, NCC,
   FRONTNET, ROCKLABS, and SNDK, CRMD) are checked at the provider with a bounded request.
3. Written approval to edit MT5 map data, naming the date.

Also open and unrelated: the MT5 safety sweep ignores early closes (`mt5_autotrade.py:61`, `:1093`,
`user_copy_service.py:878`, `:886`).

## Results (2026-12-05)

- VPS read-only check (pasted by the owner): live `excluded` list = the 12 seed names (ADBE, AMD, AVGO, CAT, COP,
  COST, LLY, MU, ORCL, QQQ, SPY, UNH); `MT5_EXCLUDED_SYMBOLS` not set; 55 mapped; HPE neither mapped nor excluded.
- `symbol_map.json` SHA-256 on the VPS: `c6d65cf6f5316689ae956a35031d8091fac92c8c1ec8d13dcbdced7577e06045`.
- `mt5_autotrade.py` SHA-256 on the VPS = this repository's copy: `f4b45345567bdf77fe9c7acf33b43f36a751e8b03e5dcc1a84da0e463dab2878`
  (line numbers above are valid for the live file).
- Kit script SHA-256 `8f938c3ec2426afb995994fe68fd5df0031a5d8ed802d9af8a37ecf33665803d`; kit test SHA-256
  `e278d9838435d6068458237716a9b1b23fff1b77d4208aa3d67255f7a7842188`.
- Full backend suite: 2395 passed, 0 failed, 17 skipped (baseline 2387 plus the new kit tests). Production build: OK.
- A dry run on the live list would print `excluded after : 13 [... 'HPE' ...]`.
