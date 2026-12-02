# Report card: Machine-learning cross-sectional ranker (`ml_ranker`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.042R per trade after costs. Failed: positive expectancy, deflated sharpe, max drawdown, beats random entries, beats spy risk adjusted.

_A LightGBM model, retrained every year on past data only, ranks every S&P 500 stock on predicted 10-day risk-adjusted return. Buy names entering the top slice with a positive forecast._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `4372c6c657161a8a`

## Selected parameters (chosen on train window only)

```
{'top_frac': 0.05, 'stop_atr': 2.0, 'target_r': 2.0, 'max_hold': 10}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 10189 | 100 |
| positive_expectancy | validation | FAIL | 0.042 | 0.05 |
| expectancy_ci_above_zero | validation | PASS | 0.015 | > 0 |
| deflated_sharpe | validation | FAIL | 0.018 | 0.95 |
| max_drawdown | validation | FAIL | 0.291 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 1.0, 'worst': 0.019} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.917 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.783} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.149 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.118, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 3801 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.065, 'validation': 0.042} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 10189 · expectancy 0.042R · win rate 50.4% · profit factor 1.11 · avg cost 0.046R/trade
- 95% bootstrap CI on expectancy: [0.015, 0.071]R
- Portfolio sim: CAGR 0.7% · Sharpe 0.12 · max drawdown 29.1% · avg exposure 87.4%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.030R, 95th pct 0.048R, p-value 0.149
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 21.7%, 95th pct 31.3%; bootstrap P(loss) 0.0%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.31 vs. luck threshold 0.88
- Probabilistic Sharpe 0.878 · **Deflated Sharpe 0.018**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 18868 trades, expectancy 0.079R
- Distinct parameter choices across folds: 3 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'top_frac': 0.05, 'stop_atr': 3.0} | 1093 | -0.024 |
| wf_2012 | {'top_frac': 0.05, 'stop_atr': 3.0} | 1284 | 0.105 |
| wf_2013 | {'top_frac': 0.05, 'stop_atr': 3.0} | 1512 | 0.186 |
| wf_2014 | {'top_frac': 0.02, 'stop_atr': 2.0} | 1001 | 0.102 |
| wf_2015 | {'top_frac': 0.02, 'stop_atr': 2.0} | 838 | -0.023 |
| wf_2016 | {'top_frac': 0.05, 'stop_atr': 2.0} | 2039 | 0.092 |
| wf_2017 | {'top_frac': 0.05, 'stop_atr': 2.0} | 1734 | 0.219 |
| wf_2018 | {'top_frac': 0.05, 'stop_atr': 2.0} | 2055 | -0.050 |
| wf_2019 | {'top_frac': 0.05, 'stop_atr': 2.0} | 2227 | 0.200 |
| wf_2020 | {'top_frac': 0.05, 'stop_atr': 2.0} | 2148 | 0.044 |
| wf_2021 | {'top_frac': 0.02, 'stop_atr': 2.0} | 815 | 0.078 |
| wf_2022 | {'top_frac': 0.02, 'stop_atr': 2.0} | 1257 | -0.038 |
| wf_2023 | {'top_frac': 0.02, 'stop_atr': 2.0} | 865 | -0.010 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 13181 | 0.060 | 50.5% |
| bull_volatile | 2480 | 0.019 | 48.8% |
| bear | 5494 | 0.063 | 51.9% |
| chop | 6721 | 0.106 | 53.3% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 1492 | -0.158 |
| 2011 debt-ceiling selloff | 194 | -0.550 |
| 2015-16 chop | 1382 | -0.096 |
| 2018 Q4 selloff | 551 | -0.176 |
| 2020 COVID crash | 286 | -0.535 |
| 2022 bear market | 2100 | -0.114 |
| Bull year 2013 | 1635 | 0.231 |
| Bull year 2017 | 1824 | 0.236 |
| Bull year 2019 | 2312 | 0.185 |
| Bull year 2021 | 1804 | 0.094 |
| Bull year 2023 | 1525 | 0.003 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Financials | 4324 | 0.086 |
| Industrials | 4007 | 0.075 |
| Consumer Staples | 3528 | 0.039 |
| Health Care | 3395 | 0.077 |
| Utilities | 2948 | 0.082 |
| Information Technology | 2117 | 0.099 |
| Unknown | 1855 | -0.011 |
| Consumer Discretionary | 1831 | 0.099 |
| Real Estate | 1333 | 0.059 |
| Materials | 1079 | 0.060 |
| Communication Services | 832 | 0.056 |
| Energy | 627 | 0.040 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 4
- Chosen 0.072R vs. neighbour mean 0.057R (ratio 0.78)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 3801 · expectancy 0.065R · win rate 50.3%
- Portfolio: CAGR 8.7% · Sharpe 0.78 · max DD 10.1% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
