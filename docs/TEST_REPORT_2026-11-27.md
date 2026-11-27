# Backend test report - 2026-11-27

Our branch c08e1030: 2261 tests, 2188 passed, 56 failed, 17 skipped.
Live commit 407a1c24 (clean worktree): 2229 tests, 2153 passed, 59 failed, 17 skipped.
All 56 failures on our branch also fail on live. Production build: passed. No code changed.

## Failing on our branch (all also fail on live)

### 1. test_a25_menu_and_ua_budget::test_the_seven_boards_are_out_of_the_menu_but_their_routes_still_exist
Alone (its file run by itself): FAILS. On live: FAILS.
```
AssertionError: /post-earnings-forward should still be in the menu
assert ("to: '%s'" % '/post-earnings-forward') in "import React from 'react';\nimport {\n  Activity, Brain, CalendarDays, Compass, Crosshair, FlaskConical, Flame, Gauge...ROUPS.map((g) => (g.heading === 'Analysis' ? { ...g, items: [...g.items, ...MT5_ITEMS] } : g))\n    : NAV_GROUPS\n);\n"
```

### 2. test_db_cache_compression::test_value_too_large_even_compressed_is_reported_not_silent
Alone (its file run by itself): FAILS. On live: FAILS.
```
AssertionError: assert (123.0, {'blob': 'ieqh524yng5by1a2rogubbb8ayn1b7o259owoo3sb09glshv616mts56zc4pz0lx9xf26gk7zx5b4ctzkk6oam89oz6ww3r9ay6i...rifgicmt2m682so7icieeeat93o5m5184ch4yf3ujn7ulhgqcmjq8y6lruqa70vrprlqltjt7h1lxl0ktwlot2vwrkrmooxmiufmdqctzhs3or9n7bza'}) is None
 +  where (123.0, {'blob': 'ieqh524yng5by1a2rogubbb8ayn1b7o259owoo3sb09glshv616mts56zc4pz0lx9xf26gk7zx5b4ctzkk6oam89oz6ww3r9ay6i...rifgicmt2m682so7icieeeat93o5m5184ch4yf3ujn7ulhgqcmjq8y6lruqa70vrprlqltjt7h1lxl0ktwlot2vwrkrmooxmiufmdqctzhs3or9n7bza'}) = <function get at 0x000001CFD5F2D640>('huge:key')
 +    where <function get at 0x000001CFD5F2D640> = <module 'db_cache' from 'C:\\Users\\initi\\Downloads\\US-STOCKS\\.worktrees\\stage2\\backend\\db_cache.py'>.get
```

### 3. test_new_strategy_trades_page::test_reward_to_risk_is_computed_from_the_trade_levels
Alone (its file run by itself): FAILS. On live: FAILS.
```
IndexError: list index out of range
```

### 4. test_position_lifecycle::test_a_competing_close_is_never_overwritten_or_duplicated
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('TARGET', 102.0, 200.0)
  
  At index 0 diff: 'OPEN' != 'TARGET'
  Use -v to get more diff
```

### 5. test_position_lifecycle::test_a_competing_close_of_a_leftover_is_never_overwritten_by_the_cleanup
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('STOP', 99.0, -100.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 6. test_position_lifecycle::test_a_database_failure_during_the_tick_loses_nothing_and_the_next_tick_closes_once
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('STOP', 98.0, -200.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 7. test_position_lifecycle::test_a_leftover_is_cleaned_up_and_never_blocks_or_doubles_todays_entry_for_the_same_symbol
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('CLEANUP', 100.2)
  
  At index 0 diff: 'OPEN' != 'CLEANUP'
  Use -v to get more diff
```

### 8. test_position_lifecycle::test_a_leftover_is_cleanup_even_when_its_levels_are_breached_and_is_never_managed
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('CLEANUP', 94.0, -600.0)
  
  At index 0 diff: 'OPEN' != 'CLEANUP'
  Use -v to get more diff
```

### 9. test_position_lifecycle::test_a_leftover_with_no_reliable_price_for_the_configured_trading_days_ends_as_no_price_without_pnl
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN' == 'NO_PRICE'
  
  - NO_PRICE
  + OPEN)
```

### 10. test_position_lifecycle::test_a_leftover_with_no_reliable_price_stays_open_and_no_fill_is_invented
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('CLEANUP', 100.8)
  
  At index 0 diff: 'OPEN' != 'CLEANUP'
  Use -v to get more diff
```

### 11. test_position_lifecycle::test_a_live_quote_is_an_executable_price_when_no_board_has_one
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('STOP', 98.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 12. test_position_lifecycle::test_a_new_signal_never_doubles_a_position_already_open_or_traded_today
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert 0 == 1
 +  where 0 = count(namespace(engine=Engine(sqlite://), Session=sessionmaker(class_='Session', bind=Engine(sqlite://), autoflush=True, expire_on_commit=True), board={}), symbol='YYY', status='OPEN')
```

### 13. test_position_lifecycle::test_a_no_price_close_is_in_no_total_win_rate_or_realized_pnl
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert 'OPEN' == 'NO_PRICE'
  
  - NO_PRICE
  + OPEN
```

### 14. test_position_lifecycle::test_a_prior_day_open_row_is_closed_as_cleanup_at_the_first_tick_with_a_reliable_price
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('CLEANUP', 97.3, -270.0)
  
  At index 0 diff: 'OPEN' != 'CLEANUP'
  Use -v to get more diff
```

### 15. test_position_lifecycle::test_a_restart_recovers_every_open_position_of_every_date_and_closes_leftovers_exactly_once
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert (('OPEN', None) == ('CLEANUP', 100.7)
  
  At index 0 diff: 'OPEN' != 'CLEANUP'
  Use -v to get more diff)
```

### 16. test_position_lifecycle::test_a_rollback_is_refused_while_any_position_is_open_and_allowed_when_flat
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN' == 'CLEANUP'
  
  - CLEANUP
  + OPEN)
```

### 17. test_position_lifecycle::test_a_score_exit_fires_on_a_15_point_drop_and_is_booked_at_the_observed_price[LONG-54.0-SCORE_EXIT]
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert 'OPEN' == 'SCORE_EXIT'
  
  - SCORE_EXIT
  + OPEN
```

### 18. test_position_lifecycle::test_a_score_exit_fires_on_a_15_point_drop_and_is_booked_at_the_observed_price[SHORT-86.0-SCORE_EXIT]
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert 'OPEN' == 'SCORE_EXIT'
  
  - SCORE_EXIT
  + OPEN
```

### 19. test_position_lifecycle::test_a_stale_board_price_or_a_wait_row_is_not_an_executable_price
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('STOP', 98.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 20. test_position_lifecycle::test_a_stop_or_target_is_booked_at_the_observed_crossing_price_symmetrically[LONG-100.0-99.0-102.0-98.5-103.0--150.0-300.0]
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('STOP', 98.5, -150.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 21. test_position_lifecycle::test_a_stop_or_target_is_booked_at_the_observed_crossing_price_symmetrically[SHORT-100.0-101.0-98.0-101.5-97.0--150.0-300.0]
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('STOP', 101.5, -150.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 22. test_position_lifecycle::test_a_stop_takes_precedence_over_the_eod_close_at_the_cutoff
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('STOP', 98.7)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 23. test_position_lifecycle::test_a_weekend_or_holiday_tick_cleans_up_a_leftover_rather_than_carrying_it
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('CLEANUP', 100.3)
  
  At index 0 diff: 'OPEN' != 'CLEANUP'
  Use -v to get more diff
```

### 24. test_position_lifecycle::test_an_early_close_day_closes_at_12_45
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('EOD_CLOSE', 100.5)
  
  At index 0 diff: 'OPEN' != 'EOD_CLOSE'
  Use -v to get more diff
```

### 25. test_position_lifecycle::test_every_open_position_is_closed_at_15_45_at_the_observed_price_and_not_a_minute_earlier
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('EOD_CLOSE', 100.6, 60.0)
  
  At index 0 diff: 'OPEN' != 'EOD_CLOSE'
  Use -v to get more diff
```

### 26. test_position_lifecycle::test_nothing_happens_at_16_00_to_a_position_already_closed_at_15_50
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert 'OPEN' == 'EOD_CLOSE'
  
  - EOD_CLOSE
  + OPEN
```

### 27. test_position_lifecycle::test_the_entry_lock_blocks_new_entries_but_never_monitoring_or_exits
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('STOP', 98.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 28. test_position_lifecycle::test_the_explicit_level_model_still_books_at_the_level_for_comparison
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None, None) == ('STOP', 99.0, -100.0)
  
  At index 0 diff: 'OPEN' != 'STOP'
  Use -v to get more diff
```

### 29. test_position_lifecycle::test_the_gap_effect_and_realized_pnl_are_reported_without_distorting_the_entry_date_view
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert 'OPEN' == 'CLEANUP'
  
  - CLEANUP
  + OPEN
```

### 30. test_position_lifecycle::test_todays_position_with_no_price_at_the_cutoff_waits_and_is_closed_at_the_first_reliable_price
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN', None) == ('EOD_CLOSE', 100.8)
  
  At index 0 diff: 'OPEN' != 'EOD_CLOSE'
  Use -v to get more diff
```

### 31. test_scoring_unchanged::test_no_scoring_module_differs_from_the_production_base
Alone (its file run by itself): FAILS. On live: FAILS.
```
AssertionError: scoring modules changed since 38ca61d: ['tab_settings.py', 'directional_score_service.py']
assert not ['tab_settings.py', 'directional_score_service.py']
```

### 32. test_signal_verification::test_a_failing_signal_is_recorded_but_still_trades_exactly_as_before
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert [] == ['AMD']
  
  Right contains one more item: 'AMD'
  Use -v to get more diff
```

### 33. test_signal_verification::test_audit_mode_records_every_signal_and_leaves_the_trades_identical
Alone (its file run by itself): passes. On live: FAILS.
```
assert ([])
```

### 34. test_signal_verification::test_the_audits_own_health_is_counted_without_the_database
Alone (its file run by itself): passes. On live: FAILS.
```
assert (0 >= 2)
```

### 35. test_signal_verification::test_the_report_counts_passes_and_failures_and_explains_why
Alone (its file run by itself): passes. On live: FAILS.
```
KeyError: 'signals'
```

### 36. test_signal_verification_continuity::test_a_database_failure_inside_the_audit_leaves_the_committed_trades_and_the_next_tick_working
Alone (its file run by itself): passes. On live: FAILS.
```
assert 0 == 10
 +  where 0 = len([])
```

### 37. test_signal_verification_continuity::test_audit_faults_do_not_stop_the_other_signals_from_being_audited
Alone (its file run by itself): passes. On live: FAILS.
```
assert (0 == 10)
 +  where 0 = len([])
 +    where [] = trades()
 +      where trades = <test_signal_verification_continuity.Rig object at 0x000001CFEBEDC550>.trades
```

### 38. test_signal_verification_continuity::test_audit_pass_time_for_a_full_board_is_small
Alone (its file run by itself): passes. On live: FAILS.
```
assert ((640178.482876 - 640178.4828692) < 5.0 and 0 == 80)
 +  where 640178.482876 = <built-in function monotonic>()
 +    where <built-in function monotonic> = time.monotonic
 +  and   0 = len([])
 +    where [] = trades()
 +      where trades = <test_signal_verification_continuity.Rig object at 0x000001CFE9594D60>.trades
```

### 39. test_signal_verification_continuity::test_every_opened_trade_is_attributed_to_the_right_strategy_symbol_side_entry_and_score
Alone (its file run by itself): passes. On live: FAILS.
```
assert (0 == 10)
 +  where 0 = len([])
```

### 40. test_signal_verification_continuity::test_staleness_is_reported_as_not_assessed_when_a_build_has_no_timestamps
Alone (its file run by itself): passes. On live: FAILS.
```
KeyError: 'stale_not_assessed'
```

### 41. test_signal_verification_continuity::test_the_audit_can_use_its_own_database_role
Alone (its file run by itself): passes. On live: FAILS.
```
assert (0 >= 1)
```

### 42. test_signal_verification_continuity::test_the_audit_only_starts_after_the_legacy_trades_are_committed
Alone (its file run by itself): passes. On live: FAILS.
```
assert (0 == 10)
 +  where 0 = len([])
 +    where [] = trades()
 +      where trades = <test_signal_verification_continuity.Rig object at 0x000001CFE95AC590>.trades
```

### 43. test_signal_verification_continuity::test_the_time_budget_bounds_the_audit
Alone (its file run by itself): passes. On live: FAILS.
```
assert ((640178.4257065 - 640178.4257019) < 5 and 0 == 10)
 +  where 640178.4257065 = <built-in function monotonic>()
 +    where <built-in function monotonic> = time.monotonic
 +  and   0 = len([])
 +    where [] = trades()
 +      where trades = <test_signal_verification_continuity.Rig object at 0x000001CFE9597BB0>.trades
```

### 44. test_tracker_rules::test_a_full_simulated_day
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert [] == [('AAA', 100), ('BBB', 50)]
  
  Right contains 2 more items, first extra item: ('AAA', 100)
  Use -v to get more diff
```

### 45. test_tracker_rules::test_a_gap_through_the_stop_costs_what_it_cost
Alone (its file run by itself): passes. On live: FAILS.
```
IndexError: list index out of range
```

### 46. test_tracker_rules::test_a_stale_quote_blocks_the_entry_but_a_fresh_one_later_opens_it
Alone (its file run by itself): passes. On live: FAILS.
```
assert 0 == 1
 +  where 0 = len([])
 +    where [] = rows()
 +      where rows = <test_tracker_rules.Sim object at 0x000001CFEB9C2490>.rows
```

### 47. test_tracker_rules::test_breakeven_trail_then_stop_at_entry_books_the_observed_price
Alone (its file run by itself): passes. On live: FAILS.
```
IndexError: list index out of range
```

### 48. test_tracker_rules::test_early_close_day_closes_at_12_45
Alone (its file run by itself): passes. On live: FAILS.
```
IndexError: list index out of range
```

### 49. test_tracker_rules::test_entry_is_priced_at_the_fresh_quote_sized_to_ten_thousand_with_evidence
Alone (its file run by itself): passes. On live: FAILS.
```
IndexError: list index out of range
```

### 50. test_tracker_rules::test_eod_close_happens_before_any_board_is_rebuilt
Alone (its file run by itself): passes. On live: FAILS.
```
IndexError: list index out of range
```

### 51. test_tracker_rules::test_eod_fast_close_keeps_stop_and_target_precedence_and_skips_unquoted
Alone (its file run by itself): passes. On live: FAILS.
```
KeyError: 'AAA'
```

### 52. test_tracker_rules::test_everything_open_is_closed_at_15_45_and_nothing_opens_after
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert [] == ['AAA', 'BBB']
  
  Right contains 2 more items, first extra item: 'AAA'
  Use -v to get more diff
```

### 53. test_tracker_rules::test_no_entry_before_ten_or_after_three_and_entries_inside_the_window
Alone (its file run by itself): passes. On live: FAILS.
```
assert (0 == 1)
 +  where 0 = len([])
```

### 54. test_tracker_rules::test_prior_day_leftovers_are_closed_as_cleanup_at_the_current_price
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: assert ('OPEN' == 'CLEANUP'
  
  - CLEANUP
  + OPEN)
```

### 55. test_tracker_rules::test_the_blotter_reports_sizing_quote_fields_and_rules
Alone (its file run by itself): passes. On live: FAILS.
```
IndexError: list index out of range
```

### 56. test_unusualwhales::test_a_settled_day_is_asked_for_once_and_kept
Alone (its file run by itself): passes. On live: FAILS.
```
AssertionError: a finished day cannot change under the cache
assert 2 == 1
 +  where 2 = len([('https://www.sec.gov/Archives/edgar/data/1783879/000109796326000011/wk-form4_1790975379.xml', {'User-agent': 'US-Sto...l=true', {'Authorization': 'Bearer uw_test_token', 'Accept': 'application/json', 'User-agent': 'US-Stock-Reader/1.0'})])
```

## Failing only on live

### test_unusualwhales::test_repeated_reads_of_one_symbol_cost_one_request
```
AssertionError: assert 40 == 1
 +  where 40 = len([('https://api.unusualwhales.com/api/stock/MA/earnings', {'Authorization': 'Bearer uw_test_token', 'Accept': 'applicat...e', {'Authorization': 'Bearer uw_test_token', 'Accept': 'application/json', 'User-agent': 'US-Stock-Reader/1.0'}), ...])
```

### test_unusualwhales::test_the_app_keeps_its_own_ceiling
```
AssertionError: assert 'BUDGET_EXHAUSTED' == 'OK'
  
  - OK
  + BUDGET_EXHAUSTED
```

### test_unusualwhales::test_the_market_wide_scan_is_one_request_for_everyone
```
AssertionError: assert 25 == 1
 +  where 25 = len([('https://api.unusualwhales.com/api/stock/XLB/quote', {'Authorization': 'Bearer uw_test_token', 'Accept': 'applicatio...e', {'Authorization': 'Bearer uw_test_token', 'Accept': 'application/json', 'User-agent': 'US-Stock-Reader/1.0'}), ...])
```

## Resolution - same day
Fixed in two local commits after this report: full suite 2244 passed, 0 failed, 17 skipped, three complete runs.
