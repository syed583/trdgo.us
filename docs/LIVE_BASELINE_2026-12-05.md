# Live baseline, 2026-12-05 (rollback reference)

Read-only, from the VPS (`C:\apps\us-stock-reader\backend`, clock 2026-12-05 11:36:03 VPS time, which is ET + 6).
Source: output pasted by the owner on 2026-12-05. Nothing was changed by this check.

## Files that run the paper book (SHA-256, modified time)

| File | SHA-256 | Modified |
|---|---|---|
| demo_trade_service.py | b58cee7f648571d7f57d4324b8a804836b7ec02f6254fc140fc797a446761c6d | 2026-11-26 09:05:50 |
| tab_settings.py | 82beb391ab12a1f5b575262efd2d4840701c45fc0d47a19c65c2d2e8cbf87ea6 | 2026-11-26 09:05:50 |
| paper_fills.py | efd292010b3e0696957209b2a19cae36ca05ae5de22c16788da6a71f80c9c180 | 2026-11-26 09:05:50 |
| models_demo_trades.py | a4f60f2da9d98f56cf4a4b74545e9bc67a1ff8c04285c8c2732effd1faad6c5d | 2026-11-26 09:05:50 |

- git HEAD in the VPS folder: `b4533203e1d561c82809c72d7eed054745d42665`. This is **not** the running version: kits
  are installed as pinned files over it (the four files above changed on 2026-11-26). Use the hashes above as the
  reference for what runs, and the kit backup folder of the install that wrote them for the actual rollback.
- The kit backup folder for the 2026-11-26 install was not read by this check: UNAVAILABLE here.

## Exit and entry settings (running)

| Setting | Value | Source |
|---|---|---|
| Score exit | 15.0 points drop from the entry score | `SCORE_DROP_EXIT` in demo_trade_service.py |
| Stop distance | the board's own distance, median 0.50 ATR (min 0.25, max 0.55; the 2.5% stop cap shortens some) | measured on 1094 trades |
| Stop cap | `max_stop_pct` 2.5 | PAPER_EXECUTION |
| Target | `target_atr_mult` 0.5 ATR | PAPER_EXECUTION |
| Breakeven | `breakeven_atr` 0.4 ATR (`breakeven_at` 0.5 is the old fallback, unused while breakeven_atr is set) | PAPER_EXECUTION |
| Fill model for STOP and TARGET | `observed` (booked at the observed price, not the level) | paper_fills |
| Entry window | 10:00 to 15:00 ET (never later than 60 minutes before the close) | PAPER_EXECUTION |
| End-of-day close | 15 minutes before the close | `eod_minutes_before_close` 15 |
| Position size | `notional_usd` 10000 | PAPER_EXECUTION |
| Short filter | on, proxies SPY and QQQ | PAPER_EXECUTION |
| Score tick log | on | PAPER_EXECUTION |
| Other | max_price_age_s 300, quote_max_age_s 60, eod_quote_wait_s 3.0, eod_last_known_fill True, max_unpriced_trading_days 5 | PAPER_EXECUTION |

**Entry score rule: UNAVAILABLE from this check.** The file has no minimum-score line; entries open from the board
signal BUY or SELL. The score threshold that creates that signal lives in the board code, which was not read here.
There is no entry block on a high score today (confirmed by the 75 trades with entry score 80 or above in the book).

## Rollback use
To roll back, restore the four files to the hashes above, from the kit backup taken before any later install.
This document records the state at the time of the check only.
