# Prospective V3 validation audit

Generated: 2026-12-16T17:26:45.458232+00:00
Fixed review: 2027-06-15T22:45:01.031000+00:00
Decision: collecting_prospective_evidence

| Gate | Satisfied |
|---|---|
| fixed_horizon_completed | no |
| at_least_50_closed_trades | no |
| usable_hourly_coverage_at_least_95pct | no |
| integrity_ok | yes |
| final_observation_within_two_hours | no |
| no_open_position_at_review | yes |
| not_halted_or_invalid | yes |
| drawdown_below_10_eur | yes |
| no_realized_loss_above_1_eur | yes |
| positive_net_after_simulated_costs | no |
| positive_lower_bounds_both_block_lengths | no |

Checks: {'records': 2, 'expected_completed_hour_slots': 18, 'observed_slots': 1, 'usable_slots': 1, 'usable_coverage': 0.05555555555555555, 'last_check_utc': '2026-12-16T10:11:41.099000+00:00'}

Metrics: {'closed_trades': 0, 'wins': 0, 'losses': 0, 'realized_net_eur': 0, 'profit_factor': None, 'drawdown_eur': 0, 'losses_over_1_eur': 0, 'position_open': False}

Limitations:
- Thresholds are conservative project rules, not a statistically justified sample size or guarantee.
- Block bootstrap is conditional on approximate stationarity and is not proof of persistent alpha; 26 weekly blocks is a small sample.
- Hourly GitHub checks are not continuous, and observed quote simulations are not guaranteed real fills.
- Weekly realized PnL ignores unrealized PnL; the final review requires no open position. No tax calculation or cash interest benchmark.
- The fixed model lost money in exploratory historical tests. An inconclusive or failing review is not an invitation to tune this experiment.
- Eligibility only permits independent review; actual order protection, fees, current liquidity, user confirmation and tax records still need verification.
