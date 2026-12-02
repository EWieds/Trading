# Report card: Mean reversion: z-score extreme (`zscore_reversion`)

**Status: REJECTED**

> REJECTED. Validation expectancy -0.005R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, parameter stability, beats random entries, beats spy risk adjusted, holdout consistent.

_Buy when price is an extreme number of standard deviations below its 20-day mean (no trend filter) in liquid large caps; exit quickly._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `be96a123cdc5b42f`

## Selected parameters (chosen on train window only)

```
{'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0, 'max_hold': 7}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 11256 | 100 |
| positive_expectancy | validation | FAIL | -0.005 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.025 | > 0 |
| deflated_sharpe | validation | FAIL | 0.01 | 0.95 |
| max_drawdown | validation | PASS | 0.21 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.75, 'worst': -0.058} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.667 | 0.5 |
| parameter_stability | validation | FAIL | {'positive_share': 0.333, 'neighbour_ratio': 0.64} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 1.0 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.2, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 6932 | 30 |
| holdout_consistent | holdout | FAIL | {'holdout': 0.039, 'validation': -0.005} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 11256 · expectancy -0.005R · win rate 52.0% · profit factor 0.98 · avg cost 0.027R/trade
- 95% bootstrap CI on expectancy: [-0.025, 0.013]R
- Portfolio sim: CAGR 1.6% · Sharpe 0.20 · max drawdown 21.0% · avg exposure 55.1%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.012R, 95th pct 0.022R, p-value 1.000
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 43.7%, 95th pct 53.6%; bootstrap P(loss) 83.9%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.25 vs. luck threshold 0.88
- Probabilistic Sharpe 0.822 · **Deflated Sharpe 0.010**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 25953 trades, expectancy 0.009R
- Distinct parameter choices across folds: 2 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 1762 | -0.013 |
| wf_2012 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 1436 | 0.122 |
| wf_2013 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 1363 | 0.160 |
| wf_2014 | {'z_max': -2.0, 'stop_atr': 2.0, 'target_r': 1.0} | 1890 | -0.053 |
| wf_2015 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2157 | -0.016 |
| wf_2016 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2080 | 0.058 |
| wf_2017 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 1647 | 0.052 |
| wf_2018 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2378 | -0.055 |
| wf_2019 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 1731 | 0.117 |
| wf_2020 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2269 | -0.124 |
| wf_2021 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2193 | 0.111 |
| wf_2022 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2650 | -0.068 |
| wf_2023 | {'z_max': -2.0, 'stop_atr': 3.0, 'target_r': 1.0} | 2397 | -0.020 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 13161 | 0.033 | 53.9% |
| bull_volatile | 1488 | 0.099 | 62.0% |
| bear | 7972 | -0.058 | 49.2% |
| chop | 11348 | 0.027 | 53.0% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 2753 | -0.131 |
| 2011 debt-ceiling selloff | 703 | -0.265 |
| 2015-16 chop | 1977 | -0.127 |
| 2018 Q4 selloff | 1059 | -0.175 |
| 2020 COVID crash | 960 | -0.594 |
| 2022 bear market | 2334 | -0.084 |
| Bull year 2013 | 1366 | 0.160 |
| Bull year 2017 | 1652 | 0.051 |
| Bull year 2019 | 1736 | 0.115 |
| Bull year 2021 | 2193 | 0.111 |
| Bull year 2023 | 2396 | -0.021 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Financials | 4901 | 0.027 |
| Industrials | 4665 | 0.023 |
| Unknown | 4526 | -0.028 |
| Health Care | 3719 | 0.026 |
| Information Technology | 3394 | 0.009 |
| Consumer Discretionary | 2843 | 0.044 |
| Consumer Staples | 2356 | 0.043 |
| Utilities | 2122 | -0.026 |
| Real Estate | 1568 | -0.010 |
| Materials | 1532 | 0.013 |
| Energy | 1419 | -0.012 |
| Communication Services | 924 | 0.027 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 33.3% of 12
- Chosen 0.020R vs. neighbour mean 0.013R (ratio 0.64)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 6932 · expectancy 0.039R · win rate 53.2%
- Portfolio: CAGR -1.6% · Sharpe -0.12 · max DD 16.0% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
