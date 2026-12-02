# Report card: Pullback in an uptrend (`pullback_uptrend`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.015R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, max drawdown, beats random entries, beats spy risk adjusted.

_In an established uptrend (50-day above 200-day average, price above the 200-day), buy a short-term oversold dip measured by 2-day RSI._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `8977e465eac63478`

## Selected parameters (chosen on train window only)

```
{'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0, 'max_hold': 10}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 10501 | 100 |
| positive_expectancy | validation | FAIL | 0.015 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.017 | > 0 |
| deflated_sharpe | validation | FAIL | 0.031 | 0.95 |
| max_drawdown | validation | FAIL | 0.283 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.75, 'worst': -0.096} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 1.0 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.856} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.931 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.262, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 7145 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.066, 'validation': 0.015} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 10501 · expectancy 0.015R · win rate 48.4% · profit factor 1.03 · avg cost 0.049R/trade
- 95% bootstrap CI on expectancy: [-0.017, 0.047]R
- Portfolio sim: CAGR 2.7% · Sharpe 0.26 · max drawdown 28.3% · avg exposure 83.8%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.030R, 95th pct 0.048R, p-value 0.931
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 37.3%, 95th pct 51.0%; bootstrap P(loss) 16.0%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.38 vs. luck threshold 0.88
- Probabilistic Sharpe 0.919 · **Deflated Sharpe 0.031**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 24863 trades, expectancy 0.017R
- Distinct parameter choices across folds: 3 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 2.0} | 961 | 0.085 |
| wf_2012 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 2.0} | 1088 | -0.030 |
| wf_2013 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 1.5} | 2265 | 0.118 |
| wf_2014 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 2329 | 0.046 |
| wf_2015 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 1814 | -0.040 |
| wf_2016 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 1763 | 0.000 |
| wf_2017 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 2281 | 0.150 |
| wf_2018 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 2141 | -0.135 |
| wf_2019 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 1913 | 0.123 |
| wf_2020 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 1930 | 0.017 |
| wf_2021 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 2983 | 0.033 |
| wf_2022 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 1422 | -0.277 |
| wf_2023 | {'rsi2_max': 10, 'stop_atr': 2.0, 'target_r': 2.0} | 1973 | 0.026 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 19970 | 0.040 | 49.9% |
| bull_volatile | 2084 | 0.060 | 52.1% |
| bear | 2897 | -0.096 | 44.7% |
| chop | 9993 | 0.089 | 51.3% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 825 | -0.206 |
| 2011 debt-ceiling selloff | 198 | -0.478 |
| 2015-16 chop | 1040 | -0.191 |
| 2018 Q4 selloff | 547 | -0.413 |
| 2020 COVID crash | 395 | -0.855 |
| 2022 bear market | 1241 | -0.299 |
| Bull year 2013 | 2269 | 0.136 |
| Bull year 2017 | 2323 | 0.158 |
| Bull year 2019 | 1982 | 0.120 |
| Bull year 2021 | 3052 | 0.048 |
| Bull year 2023 | 1972 | 0.027 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Industrials | 5085 | 0.071 |
| Financials | 5065 | 0.067 |
| Health Care | 4068 | 0.039 |
| Information Technology | 3685 | 0.036 |
| Unknown | 3667 | 0.018 |
| Consumer Discretionary | 2952 | 0.035 |
| Consumer Staples | 2505 | 0.009 |
| Utilities | 2377 | 0.028 |
| Real Estate | 1634 | 0.056 |
| Materials | 1579 | 0.042 |
| Energy | 1380 | 0.030 |
| Communication Services | 947 | 0.083 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 12
- Chosen 0.056R vs. neighbour mean 0.048R (ratio 0.86)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 7145 · expectancy 0.066R · win rate 50.0%
- Portfolio: CAGR -3.5% · Sharpe -0.22 · max DD 18.7% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
