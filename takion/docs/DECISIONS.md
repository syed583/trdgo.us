# Takion decisions and corrections

## 2026-11-27 - account of the 18:15 Dubai probe run
- Owner confirms: the 14:16 UTC (18:16 Dubai) output was on the DEMO account, not JSUH. The Takion extension
  session for that run was DEMO. Basis: the owner's statement only.
- Withdrawn: the earlier entry attributing it to JSUH.
- So the read-only run on JSUH has not been recorded; it remains to be done.

## 2026-11-27 - standing rules
- Read-only only (market data, account status, positions). No order, cancel, replace, arming or hotkeys.
- App auto trade stays OFF; order switches and kill switch unchanged.
- Owner reports Takion confirmed in writing that read-only checks on JSUH are allowed. Orders NOT approved.
- The TD_IsSimulation() question still goes to Takion. Until answered it is not relied on as a safety guard.

## 2026-11-27 - owner decision: exits, live bid/ask, log panel (plan only; nothing built, no order)
1. Every Takion trade exits by the Strategy Trades rules: score exit (15 points), target, stop (with the breakeven
   move), and the market-close exit 15 minutes before the close (15:45 New York; 12:45 on early-close days), run on
   the live Takion bid/ask.
2. Strategy Trades shows entry bid/ask and live bid/ask from that user's own Takion account; same P&L formulas, only
   the quote source changes.
3. Per-user log panel (accepted, sent, filled, time, price, live open state). Close from the site only if it is
   reliable, else monitor with "close manually in Takion". Close action NOT built until the owner approves it.
4. Strict close-time exit; red warning and owner alert if it cannot run; no entry without a fresh quote.
Details, differences from paper and open questions: docs/TAKION_USER_CONNECT_PLAN.md section 9.

## 2026-11-27 - plan section 10 (plan only; nothing built, installed or loaded; no order)
- Owner reports written approval for read-only AND order use on JSUH. Orders are still approved step by step; none
  placed. This supersedes the earlier "orders NOT approved" line as to Takion's permission only.
- Plan: no entry and no P&L display without a valid quote at most 3 s old (threshold to be confirmed).
- Close button NOT built. Cancel/replace in Takion's window is not evidence that a position can be closed via the SDK.
- Window flags ProActive, Hidden, ImbOnly, Closeout: meaning unknown; not to be changed.
- Known gap, not fixed: the MT5 safety sweep ignores early closes (release/kit-n: mt5_autotrade.py:61 and :1093,
  user_copy_service.py:878/:886).
- Open questions are listed in docs/TAKION_USER_CONNECT_PLAN.md section 10.9; owner proposals are not yet decisions.

## 2026-11-27 - read-only monitor built (safe mode)
- Owner approved READING Takion data for account JSUH. Orders NOT approved. Loading any extension needs a separate
  written approval from the owner; none given yet and nothing was loaded.
- Built on branch feature/takion-monitor (merge of release/kit-n): admin page /admin/takion, dry-run log, close
  warning, TAKION_ORDERS_ENABLED=false by default with no order code behind it, monitor extension + laptop viewer.
- Not built: laptop-to-website feed (needs a login exception or a relay: owner's approval), close button, orders.
- monitor/bin/TakionMonitor.dll SHA-256 987b730b2ba3a42a6af07ecad558da40c55188990003b58cbdc8130dd9a3182c
- Known gap, not fixed: MT5 safety sweep ignores early closes (mt5_autotrade.py:61, :1093; user_copy_service.py:878, :886).
