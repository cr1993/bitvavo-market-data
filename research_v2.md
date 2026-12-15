# Walk-forward research v2 — exploratory only

2026-12-15T22:41:15.067045+00:00

| Test start UTC | Selected using preceding 180 days | Trades low/high friction | Net EUR low/high friction |
|---|---|---:|---:|
| 2025-06-13T00:00:00+00:00 | cash | 0 / 0 | 0.0 / 0.0 |
| 2025-08-12T00:00:00+00:00 | cash | 0 / 0 | 0.0 / 0.0 |
| 2025-10-11T00:00:00+00:00 | momentum_daily | 0 / 0 | 0.0 / 0.0 |
| 2025-12-10T00:00:00+00:00 | momentum_daily | 1 / 1 | -0.663353 / -0.740545 |
| 2026-02-08T00:00:00+00:00 | cash | 0 / 0 | 0.0 / 0.0 |
| 2026-04-09T00:00:00+00:00 | cash | 0 / 0 | 0.0 / 0.0 |
| 2026-06-08T00:00:00+00:00 | cash | 0 / 0 | 0.0 / 0.0 |
| 2026-08-07T00:00:00+00:00 | momentum_daily | 18 / 16 | 1.884207 / 2.948553 |
| 2026-10-06T00:00:00+00:00 | momentum_daily | 4 / 4 | -2.953641 / -3.038172 |

Totals: {'0.001': {'net_eur': -1.732786, 'drawdown_eur': 6.595516, 'trades': 23, 'wins': 6, 'halted': False, 'invalid': False}, '0.003': {'net_eur': -0.830165, 'drawdown_eur': 4.364339, 'trades': 21, 'wins': 6, 'halted': False, 'invalid': False}}

Coverage: {'BTC-EUR': {'candles': 4379, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'ETH-EUR': {'candles': 4379, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'SOL-EUR': {'candles': 4379, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'XRP-EUR': {'candles': 4379, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'LINK-EUR': {'candles': 4379, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'HYPE-EUR': {'candles': 4356, 'expected': 4380, 'first': '2024-12-18T12:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'LTC-EUR': {'candles': 4378, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'ALGO-EUR': {'candles': 4376, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'ENA-EUR': {'candles': 4377, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'KAIA-EUR': {'candles': 3866, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'DOT-EUR': {'candles': 4377, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'STRK-EUR': {'candles': 4291, 'expected': 4380, 'first': '2024-12-15T00:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}, 'ICNT-EUR': {'candles': 3174, 'expected': 4380, 'first': '2025-07-03T08:00:00+00:00', 'last': '2026-12-14T20:00:00+00:00'}}

Errors: {}

Historical data already inspected in v1; not a fresh independent holdout. Fixed current watchlist and survival bias. No historical spread or order book. Simulated next-open execution; stops may gap. Candle close drawdown excludes unobserved intrabar excursions. Missing held-position candles invalidate the run, never imputed. Model closes positions at fold boundaries; balance and risk halt carry across folds. No tax calculation. No trading signal or account access.