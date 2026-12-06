# The two VPS files the paper-only PreCheck did not recognise (2026-12-06)

STATUS: **PARTIAL.** The repository evidence is complete; the VPS facts for `takion_trading.py` and the full hashes are
still to be read (read-only command given to the owner). Nothing was changed on the VPS. Nothing was installed,
restarted or pushed.

## 1. What the PreCheck said (pasted by the owner, 2026-12-06 12:47 VPS)

- `user_mt5_routes.py`: UNKNOWN VERSION, hash prefix `e527a15d2f3c`.
- `takion_trading.py`: UNKNOWN VERSION, **no hash printed**. The kit prints `cur[:12]` of the VPS hash; when the file
  does not exist that value is the word `MISSING`, and the state is still `UNKNOWN VERSION` (the kit's "new file"
  exception applies only to files whose "before" is "absent", which `takion_trading.py` is not). So this output is
  consistent with the file being **absent** on the VPS. Not yet confirmed.
- `mt5_autotrade.py` f4b45345567b, `user_copy_service.py` 168f20763bde, `user_symbol_map.py` 2a6d8ef95eb7 matched the kit's
  baseline; the four paper-book files matched; no lock; the install window was open.

## 2. Matching commits (from git history, all branches)

| File | VPS hash | Matching commit |
|---|---|---|
| user_mt5_routes.py | `e527a15d2f3c…` (12 characters known; the full hash has not been read) | **af49ac26** (2026-11-26, "V: plain-language reasons for the user, no supplier name on the page; My Broker stylesheet back on theme"). It is on `release/kit-n` and `origin/release/kit-n`. The match is on a 12-hex-digit prefix (48 bits): practically certain, not proven until the full hash is read |
| takion_trading.py | not printed | cannot match; see below |

`takion_trading.py` exists in git only on `feature/takion-monitor`: first commit a8ebbcbb (2026-11-28), then 64db9b41
(2026-11-28), 55ec2f8d (2026-11-28; this is the kit's "baseline" `b94ef7b9…`), then 5278ef0 (the paper-only commit).
It is **not** on `release/kit-n`, the line the VPS runs (kits V and W). At the VPS's line (af49ac26) there is no
`takion_*.py` file, no `mt5_audit_report.py`, and `main.py` has 0 references to Takion.

## 3. Why the kit's "baseline" did not match

The paper-only kit took its "before" hashes from `5278ef0^`, which is on the Takion monitor branch. That branch also
carries work from 28 November that was never deployed to the VPS. For four of the six files this did not matter (the
files had not changed between the VPS line and the branch). For two it did:

- **user_mt5_routes.py**: the branch has 7 more lines than the VPS (the `/report` route, commit 66318735 "My Broker: the
  user's own MT5 live view and order log"). Diff in `docs/vps_diff_user_mt5_routes.patch` (18 lines, +7 -0): a new
  `GET /report` route that does `import mt5_audit_report` inside the function.
- **takion_trading.py**: a file that belongs to the Takion work, not deployed.

## 4. Diffs, nearest known version

- user_mt5_routes.py: VPS file (= af49ac26) against the kit's baseline (66318735): **+7 lines, -0**: a small addition, not
  a rewrite. It is the VPS that is behind the kit, not a hand edit on the VPS. Patch: `docs/vps_diff_user_mt5_routes.patch`.
- takion_trading.py: **no diff can be made** until the VPS reading says whether the file exists. If it is absent there is
  nothing to diff. If it exists with a hash that equals none of a8ebbcbb (`3d21f1553c43`), 64db9b41 (`446b22389ede`),
  55ec2f8d (`b94ef7b9cd23`) or 5278ef0 (`25e2cd3879c8`), the file must be copied off the VPS (a read) and diffed here.
  No `docs/vps_diff_takion_trading.patch` was written, because writing one without the evidence would be a guess.

## 5. Hand-edit check

- user_mt5_routes.py: nothing to check: the VPS file is a committed version, so there is no line that is not already in
  git history (subject to the prefix caveat above).
- takion_trading.py: not checkable yet.
No secret value appears in anything here.

## 6. What each change would do, and risk (installing the kit as it stands)

| Change the kit would make on the VPS | Affects | Risk |
|---|---|---|
| user_mt5_routes.py: payload = branch version, so the VPS also gets the `/report` route | a user route. `import mt5_audit_report` fails on the VPS (the module is not there), so a signed-in user calling `/api/.../report` gets an error. No order and no symbol list | **LOW to MEDIUM**: a new broken route is exposed; it is read only, but it should not be added by accident |
| user_mt5_routes.py: the paper-only hunk (3 lines refusing HPE before asking the broker) | user symbol mapping | the intended change; touches **symbol mapping**, so rated **HIGH-RISK AREA** by the task's rule, but the change only adds a refusal |
| takion_trading.py: installing the branch file | nothing: it imports `takion_connect`, `takion_core`, `takion_sender`, `takion_service`, none of which exist on the VPS, and nothing imports it (main.py has no Takion). A dead file | **LOW**, but pointless |
| mt5_autotrade.py, user_copy_service.py, user_symbol_map.py, paper_only.py | the intended paper-only change (order path and symbol list) | **HIGH-RISK AREA** by the rule (order placement and symbol mapping), matched the VPS baseline, tested |

## 7. Recommendation (not acted on)

- **Option 1 (keep the VPS files, the kit refuses them): not enough.** The kit would never install.
- **Option 2 (replace VPS files with the kit's baseline): NOT recommended.** It would push undeployed 28 November work
  (the `/report` route; a Takion file) onto production under a paper-only approval.
- **Option 3 (re-pin to the VPS's real versions): recommended.** Rebuild the paper-only kit from the VPS line:
  - `user_mt5_routes.py`: "before" = the VPS hash (af49ac26's version; the full hash is needed to pin it); "after" = af49ac26
    plus only the paper-only hunk. Not 66318735's `/report` route.
  - `takion_trading.py`: **drop it from the kit** if the VPS has no Takion code (nothing there can reach Takion; the
    guard stays in the repository for the day Takion is deployed). The kit's payload then has 5 files.
  - Re-run the test suite, re-hash the kit, and give the new hashes for the owner to confirm. The early-close kit, which
    is pinned to the same user_mt5_routes.py baseline, must be re-pinned the same way.
- What I need from the owner: (1) the read-only VPS output requested below; (2) a yes to "rebuild both kits from the VPS
  line, without takion_trading.py and without the `/report` route". Nothing is installed on the strength of this report.

## 8. VPS facts still needed (read-only; the command was given to the owner)

Full SHA-256, size and last-modified time of `takion_trading.py` and `user_mt5_routes.py` (or "does not exist"); which
`takion*.py` files and `mt5_audit_report.py` exist in `backend`; how many times `main.py` mentions `takion`.
