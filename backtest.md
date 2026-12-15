# Experimental backtest (not a trading signal)

2026-12-15T21:55:06.545841+00:00

| Strategy | Holdout trades | Net EUR (0.1% friction/side) | Net EUR (0.3% friction/side) | Drawdown EUR |
|---|---:|---:|---:|---:|
| momentum | 29 | -1.5584 | -6.9019 | 5.0377 |
| pullback | 26 | -4.6033 | -4.2232 | 5.0082 |
| breakout | 25 | 4.7155 | -2.1947 | 3.7422 |
| mean_reversion | 21 | -3.1847 | -5.0543 | 5.278 |
| relative_strength | 26 | -7.285 | -10.0912 | 8.5781 |

Coverage: {'BTC-EUR': {'candles': 4379, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'ETH-EUR': {'candles': 4379, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'SOL-EUR': {'candles': 4379, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'XRP-EUR': {'candles': 4379, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'LINK-EUR': {'candles': 4379, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'HYPE-EUR': {'candles': 4356, 'expected': 4380, 'first': 1734523200000, 'last': 1797278400000}, 'LTC-EUR': {'candles': 4378, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'ALGO-EUR': {'candles': 4376, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'ENA-EUR': {'candles': 4377, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'KAIA-EUR': {'candles': 3866, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'DOT-EUR': {'candles': 4377, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'STRK-EUR': {'candles': 4291, 'expected': 4380, 'first': 1734220800000, 'last': 1797278400000}, 'ICNT-EUR': {'candles': 3174, 'expected': 4380, 'first': 1751529600000, 'last': 1797278400000}}

Errors: {}

Current watchlist: survivorship and selection bias. No historical spread/order book or delisted assets. Fixed exploratory rules, no tuning. Chronological segments reset capital; not a continuous equity curve. OHLC fills are approximations; stop first on ambiguous candles, gaps can exceed risk. No taxes. Not an entry signal. Holdout is no longer unseen after first inspection. No empirical edge established.