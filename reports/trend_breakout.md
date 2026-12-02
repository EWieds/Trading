# Report card: Trend-following breakout (`trend_breakout`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.043R per trade after costs. Failed: positive expectancy, deflated sharpe, beats random entries, beats spy risk adjusted, holdout consistent.

_Buy when the close breaks above the highest close of the last N days while the stock is above its 200-day average. Ride the new trend; exit on an ATR stop, an R-target or time._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `696c335c06e3937f`

## Selected parameters (chosen on train window only)

```
{'lookback': 55, 'stop_atr': 2.0, 'target_r': 2.0, 'max_hold': 25}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 7785 | 100 |
| positive_expectancy | validation | FAIL | 0.043 | 0.05 |
| expectancy_ci_above_zero | validation | PASS | 0.005 | > 0 |
| deflated_sharpe | validation | FAIL | 0.037 | 0.95 |
| max_drawdown | validation | PASS | 0.249 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.75, 'worst': -0.038} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 1.0 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.977} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 1.0 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.212, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 5081 | 30 |
| holdout_consistent | holdout | FAIL | {'holdout': 0.018, 'validation': 0.043} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 7785 · expectancy 0.043R · win rate 43.3% · profit factor 1.08 · avg cost 0.052R/trade
- 95% bootstrap CI on expectancy: [0.005, 0.082]R
- Portfolio sim: CAGR 1.9% · Sharpe 0.21 · max drawdown 24.9% · avg exposure 86.6%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.095R, 95th pct 0.120R, p-value 1.000
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 28.7%, 95th pct 41.7%; bootstrap P(loss) 0.9%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.40 vs. luck threshold 0.88
- Probabilistic Sharpe 0.930 · **Deflated Sharpe 0.037**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 20592 trades, expectancy 0.023R
- Distinct parameter choices across folds: 7 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'lookback': 20, 'stop_atr': 2.0, 'target_r': 2.0} | 1469 | -0.220 |
| wf_2012 | {'lookback': 100, 'stop_atr': 2.0, 'target_r': 2.0} | 1181 | -0.015 |
| wf_2013 | {'lookback': 100, 'stop_atr': 3.0, 'target_r': 2.0} | 1610 | 0.258 |
| wf_2014 | {'lookback': 55, 'stop_atr': 2.0, 'target_r': 3.0} | 1519 | 0.081 |
| wf_2015 | {'lookback': 20, 'stop_atr': 2.0, 'target_r': 2.0} | 1424 | -0.124 |
| wf_2016 | {'lookback': 20, 'stop_atr': 2.0, 'target_r': 2.0} | 1731 | -0.000 |
| wf_2017 | {'lookback': 55, 'stop_atr': 3.0, 'target_r': 2.0} | 1586 | 0.237 |
| wf_2018 | {'lookback': 55, 'stop_atr': 2.0, 'target_r': 3.0} | 1326 | -0.271 |
| wf_2019 | {'lookback': 55, 'stop_atr': 2.0, 'target_r': 2.0} | 1523 | 0.082 |
| wf_2020 | {'lookback': 55, 'stop_atr': 2.0, 'target_r': 2.0} | 1419 | 0.029 |
| wf_2021 | {'lookback': 20, 'stop_atr': 2.0, 'target_r': 2.0} | 2898 | 0.157 |
| wf_2022 | {'lookback': 20, 'stop_atr': 2.0, 'target_r': 3.0} | 1033 | -0.158 |
| wf_2023 | {'lookback': 20, 'stop_atr': 2.0, 'target_r': 3.0} | 1873 | -0.013 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 17045 | 0.053 | 43.1% |
| bull_volatile | 2127 | 0.069 | 46.4% |
| bear | 1335 | -0.038 | 41.0% |
| chop | 5425 | 0.191 | 49.2% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 523 | -0.379 |
| 2011 debt-ceiling selloff | 67 | -0.579 |
| 2015-16 chop | 601 | -0.227 |
| 2018 Q4 selloff | 237 | -0.627 |
| 2020 COVID crash | 82 | -0.859 |
| 2022 bear market | 630 | -0.332 |
| Bull year 2013 | 2197 | 0.256 |
| Bull year 2017 | 2018 | 0.319 |
| Bull year 2019 | 1695 | 0.126 |
| Bull year 2021 | 2352 | 0.109 |
| Bull year 2023 | 1408 | 0.018 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Financials | 3862 | 0.097 |
| Industrials | 3860 | 0.069 |
| Health Care | 2995 | 0.076 |
| Information Technology | 2795 | 0.101 |
| Unknown | 2553 | 0.012 |
| Consumer Discretionary | 2193 | 0.123 |
| Consumer Staples | 1889 | 0.054 |
| Utilities | 1804 | 0.112 |
| Real Estate | 1190 | 0.045 |
| Materials | 1146 | 0.034 |
| Energy | 966 | 0.104 |
| Communication Services | 679 | 0.116 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 12
- Chosen 0.092R vs. neighbour mean 0.090R (ratio 0.98)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 5081 · expectancy 0.018R · win rate 40.8%
- Portfolio: CAGR -4.1% · Sharpe -0.28 · max DD 24.2% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
