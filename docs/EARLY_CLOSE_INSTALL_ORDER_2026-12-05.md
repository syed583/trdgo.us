# Install order for the paper-only kit (5278ef0) and the early-close sweep fix (c8e52ea)

> **Update 2026-12-07:** both kits were re-pinned to the VPS release line af49ac26 (see `docs/VPS_UNKNOWN_FILES_2026-12-06.md`).
> The recommendation (Option A) and the install logic below are unchanged, but the hash table below is the OLD one.
> The current hashes are in `deploy/paper_only/README.md` and `deploy/early_close/README.md`; `takion_trading.py` is no longer
> in either kit.

PREPARATION ONLY. Nothing was installed, restarted, pushed or changed on the VPS. Neither kit has been approved.

## The problem

Both changes edit the same three files (`mt5_autotrade.py`, `user_copy_service.py`, `user_mt5_routes.py`). The fix
(commit c8e52ea) is the paper-only version of each file plus the sweep-window hunks only: the diff 5278ef0..c8e52ea
touches 29 lines in those three files and none of them touches the paper-only set. So the fix's files cannot be
installed over the VPS baseline by the paper-only kit's rules, and the paper-only kit cannot be installed over the fix.

## File hashes at each state

| File | VPS baseline today | After paper-only kit (5278ef0) | After early-close fix (c8e52ea) |
|---|---|---|---|
| mt5_autotrade.py | f4b45345567bdf77fe9c7acf33b43f36a751e8b03e5dcc1a84da0e463dab2878 (verified on the VPS) | 4b09d028f461c910ab66050081691f89d1acdaedb6d461b110ce9d951059c375 | 9e3de33d10ff387aaadd71152616797635ff4474bb9e532f4c8e90e7f5ffafd6 |
| user_copy_service.py | 168f20763bde632495571347972a1a2b35def68d617a2e238529c7b38af2321b (unverified) | 9a776a5a81d344c37e0c3784fed1007aaa4bc5ba6f7402c0c7bab61a79af08d6 | 0349e8a2c633bba6bef102706b4a1775c403d6b34b06895452e9d3bd94babbbe |
| user_mt5_routes.py | 3b8882997e6f57fe1782219bdee811f1861ed509f14a7915a7a554824241c47a (unverified) | 50d64ca13645a80f4d6bced6ced7c6987afa32244a2d2469d6cc62f35caa244d | e3347b6dcc21bd871bce4358102b5922fba45bf258ba72fd89386512984dc076 |
| takion_trading.py | b94ef7b9cd23c20d7ad2863b9f46264fcf669bd93dadf7d6db3dcb27cd7ec43b (unverified) | 25e2cd3879c82ce2bb31108a2a53cf2cd2eec4adbc3db61d5a66ae74dd485aec | same as paper-only |
| user_symbol_map.py | 2a6d8ef95eb78fff194925f3f2a8b12c16855ff4fa1aac170422b2d79f7bf659 (unverified) | a31321293456ca97a5c825ff97c31b173dc3bf4161566e2856f0eca9e3d1ad32 | same as paper-only |
| paper_only.py (new) | absent | 444489808b3a4fb57258df592fc62bdc06f41899c2f480a0c40e9c9876bc58a7 | same as paper-only |

## Option A: paper-only kit first (unchanged), then the fix as its own kit

1. Paper-only kit PreCheck, install, restart, PostCheck exactly as already prepared. Its hashes and README stay as you
   confirmed them.
2. Early-close kit (new, `deploy/early_close/`): "before" = the paper-only column, "after" = the early-close column,
   plus a prerequisite check that the other three paper-only files are at their paper-only hashes.

What each PreCheck reports:

| When | Paper-only kit PreCheck | Early-close kit PreCheck |
|---|---|---|
| Now (baseline) | 6 files `baseline` or `MISSING (new file)`: PASS | `BASELINE: install the paper-only kit first` on 3 files, prerequisites FAIL: STOP |
| After the paper-only install | `ALREADY INSTALLED` x6 (install refuses) | `paper-only version (ready)` x3, prerequisites PASS: PASS |
| After the early-close install | `UNKNOWN VERSION` on 3 files: STOP (it cannot re-run over the fix) | `ALREADY INSTALLED` x3 (install refuses) |

Rollback order: early-close kit first (restores the paper-only files), then, if wanted, the paper-only kit (restores the
baseline). Rolling back the paper-only kit while the fix is installed would also remove the fix (it restores whole
files); do not do that.

Approval: **one new approval, for the early-close kit only.** The paper-only approval is separate and unchanged.

## Option B: one combined kit

A new kit that installs six files at their c8e52ea state over the baseline in one step (one backup, one restart).
PreCheck would require the baseline column for all six files. It needs: a new kit, new hashes, a new approval sentence
naming both commits, and a fresh review of everything. The paper-only kit would be retired, so the hashes you
confirmed for it would be wasted, and the owner cannot approve the paper-only change without also approving the sweep
change.

## Recommendation: Option A

- It keeps the already reviewed and confirmed paper-only kit exactly as it is (a hard rule of this task).
- Each approval covers one change you can read in full (6 files of paper-only; 29 lines of sweep window).
- A failure in the second install rolls back only the second change.
- The second kit refuses to run before the first is installed, so the order cannot be got wrong.
- Cost: two installs and two restarts, each in its own free slot. Two restarts also give a clean PostCheck for each
  change, which a single restart would not (the paper-only PostCheck cannot pass once the fix is installed, because
  three of its hashes change).
