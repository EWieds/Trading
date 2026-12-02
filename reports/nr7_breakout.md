# Report card: Volatility contraction (NR7) (`nr7_breakout`)

**Status: REJECTED**

> REJECTED. Validation expectancy -0.017R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, beats random entries, beats spy risk adjusted, holdout consistent.

_Today's high-low range is the narrowest of the last 7 days (volatility contraction, Crabel) in an uptrend, closing in the upper half of the bar: buy next open for the expansion move._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `b89ade4588eb1ab4`

## Selected parameters (chosen on train window only)

```
{'stop_atr': 2.5, 'target_r': 3.0, 'max_hold': 10}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 11625 | 100 |
| positive_expectancy | validation | FAIL | -0.017 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.037 | > 0 |
| deflated_sharpe | validation | FAIL | 0.04 | 0.95 |
| max_drawdown | validation | PASS | 0.19 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.75, 'worst': -0.001} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.917 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.694} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 1.0 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.318, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 7247 | 30 |
| holdout_consistent | holdout | FAIL | {'holdout': 0.02, 'validation': -0.017} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 11625 · expectancy -0.017R · win rate 50.0% · profit factor 0.95 · avg cost 0.035R/trade
- 95% bootstrap CI on expectancy: [-0.037, 0.002]R
- Portfolio sim: CAGR 3.1% · Sharpe 0.32 · max drawdown 19.0% · avg exposure 78.4%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.029R, 95th pct 0.042R, p-value 1.000
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 70.6%, 95th pct 75.4%; bootstrap P(loss) 99.6%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.40 vs. luck threshold 0.88
- Probabilistic Sharpe 0.934 · **Deflated Sharpe 0.040**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 28382 trades, expectancy 0.001R
- Distinct parameter choices across folds: 1 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'stop_atr': 2.5, 'target_r': 3.0} | 1713 | -0.117 |
| wf_2012 | {'stop_atr': 2.5, 'target_r': 3.0} | 1904 | 0.023 |
| wf_2013 | {'stop_atr': 2.5, 'target_r': 3.0} | 2815 | 0.089 |
| wf_2014 | {'stop_atr': 2.5, 'target_r': 3.0} | 2463 | 0.024 |
| wf_2015 | {'stop_atr': 2.5, 'target_r': 3.0} | 1659 | -0.078 |
| wf_2016 | {'stop_atr': 2.5, 'target_r': 3.0} | 2016 | 0.045 |
| wf_2017 | {'stop_atr': 2.5, 'target_r': 3.0} | 2737 | 0.083 |
| wf_2018 | {'stop_atr': 2.5, 'target_r': 3.0} | 1956 | -0.064 |
| wf_2019 | {'stop_atr': 2.5, 'target_r': 3.0} | 2405 | 0.076 |
| wf_2020 | {'stop_atr': 2.5, 'target_r': 3.0} | 1979 | -0.034 |
| wf_2021 | {'stop_atr': 2.5, 'target_r': 3.0} | 3233 | 0.007 |
| wf_2022 | {'stop_atr': 2.5, 'target_r': 3.0} | 1286 | -0.173 |
| wf_2023 | {'stop_atr': 2.5, 'target_r': 3.0} | 2216 | -0.052 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 24323 | -0.001 | 50.3% |
| bull_volatile | 3418 | 0.013 | 52.1% |
| bear | 2520 | 0.008 | 52.6% |
| chop | 8332 | 0.049 | 53.3% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 862 | -0.214 |
| 2011 debt-ceiling selloff | 166 | -0.390 |
| 2015-16 chop | 959 | -0.146 |
| 2018 Q4 selloff | 360 | -0.379 |
| 2020 COVID crash | 125 | -0.306 |
| 2022 bear market | 1031 | -0.217 |
| Bull year 2013 | 2997 | 0.091 |
| Bull year 2017 | 2889 | 0.110 |
| Bull year 2019 | 2583 | 0.068 |
| Bull year 2021 | 3386 | -0.003 |
| Bull year 2023 | 2203 | -0.054 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Financials | 5794 | 0.006 |
| Industrials | 5620 | 0.001 |
| Health Care | 4420 | 0.006 |
| Information Technology | 4101 | 0.021 |
| Unknown | 3839 | -0.009 |
| Consumer Discretionary | 3204 | 0.032 |
| Utilities | 2806 | 0.026 |
| Consumer Staples | 2790 | 0.024 |
| Real Estate | 1859 | 0.033 |
| Materials | 1714 | 0.009 |
| Energy | 1422 | 0.007 |
| Communication Services | 1024 | 0.006 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 4
- Chosen 0.022R vs. neighbour mean 0.016R (ratio 0.69)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 7247 · expectancy 0.020R · win rate 50.6%
- Portfolio: CAGR -2.1% · Sharpe -0.12 · max DD 15.3% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
