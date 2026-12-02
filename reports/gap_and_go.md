# Report card: Gap-and-go continuation (`gap_and_go`)

**Status: REJECTED**

> REJECTED. Validation expectancy -0.018R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, parameter stability, beats random entries, beats spy risk adjusted, holdout consistent.

_A stock gaps up strongly on heavy volume and closes near its high: buy next open expecting continuation. Stop under the gap day's low (structure)._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `53cc0bd7ad55b7a5`

## Selected parameters (chosen on train window only)

```
{'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5, 'max_hold': 10}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 261 | 100 |
| positive_expectancy | validation | FAIL | -0.018 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.156 | > 0 |
| deflated_sharpe | validation | FAIL | 0.0 | 0.95 |
| max_drawdown | validation | PASS | 0.078 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.5, 'worst': -0.125} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.556 | 0.5 |
| parameter_stability | validation | FAIL | {'positive_share': 0.0, 'neighbour_ratio': None} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.743 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': -0.006, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 226 | 30 |
| holdout_consistent | holdout | FAIL | {'holdout': 0.079, 'validation': -0.018} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 261 · expectancy -0.018R · win rate 48.7% · profit factor 0.96 · avg cost 0.084R/trade
- 95% bootstrap CI on expectancy: [-0.156, 0.110]R
- Portfolio sim: CAGR -0.1% · Sharpe -0.01 · max drawdown 7.8% · avg exposure 12.2%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.022R, 95th pct 0.136R, p-value 0.743
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 9.0%, 95th pct 12.7%; bootstrap P(loss) 62.7%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) -0.06 vs. luck threshold 0.88
- Probabilistic Sharpe 0.408 · **Deflated Sharpe 0.000**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 599 trades, expectancy -0.044R
- Distinct parameter choices across folds: 3 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'min_gap': 0.03, 'min_vol_ratio': 2.0, 'target_r': 2.5} | 80 | -0.349 |
| wf_2012 | {'min_gap': 0.05, 'min_vol_ratio': 3.0, 'target_r': 2.5} | 20 | -0.265 |
| wf_2013 | {'min_gap': 0.05, 'min_vol_ratio': 3.0, 'target_r': 2.5} | 29 | 0.296 |
| wf_2014 | {'min_gap': 0.05, 'min_vol_ratio': 3.0, 'target_r': 2.5} | 23 | -0.133 |
| wf_2015 | {'min_gap': 0.05, 'min_vol_ratio': 3.0, 'target_r': 2.5} | 44 | -0.236 |
| wf_2016 | {'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5} | 68 | 0.352 |
| wf_2017 | {'min_gap': 0.05, 'min_vol_ratio': 3.0, 'target_r': 2.5} | 32 | -0.100 |
| wf_2018 | {'min_gap': 0.05, 'min_vol_ratio': 3.0, 'target_r': 2.5} | 38 | -0.094 |
| wf_2019 | {'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5} | 65 | 0.138 |
| wf_2020 | {'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5} | 63 | -0.207 |
| wf_2021 | {'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5} | 41 | 0.278 |
| wf_2022 | {'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5} | 38 | -0.159 |
| wf_2023 | {'min_gap': 0.03, 'min_vol_ratio': 3.0, 'target_r': 1.5} | 58 | -0.118 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 509 | -0.024 | 46.8% |
| bull_volatile | 70 | 0.101 | 55.7% |
| bear | 135 | -0.125 | 46.7% |
| chop | 249 | 0.022 | 51.4% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 57 | -0.344 |
| 2011 debt-ceiling selloff | 3 | -1.069 |
| 2015-16 chop | 40 | -0.162 |
| 2018 Q4 selloff | 15 | -0.176 |
| 2020 COVID crash | 10 | -1.081 |
| 2022 bear market | 30 | -0.357 |
| Bull year 2013 | 45 | 0.318 |
| Bull year 2017 | 56 | 0.006 |
| Bull year 2019 | 67 | 0.151 |
| Bull year 2021 | 41 | 0.278 |
| Bull year 2023 | 58 | -0.118 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Unknown | 195 | 0.049 |
| Consumer Discretionary | 156 | 0.005 |
| Information Technology | 155 | -0.005 |
| Health Care | 114 | -0.224 |
| Industrials | 105 | 0.057 |
| Consumer Staples | 75 | 0.204 |
| Financials | 73 | -0.201 |
| Materials | 29 | -0.222 |
| Communication Services | 25 | 0.235 |
| Energy | 15 | 0.014 |
| Real Estate | 13 | -0.431 |
| Utilities | 8 | -0.098 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 0.0% of 8
- Chosen -0.017R vs. neighbour mean -0.035R (ratio n/a)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 226 · expectancy 0.079R · win rate 53.1%
- Portfolio: CAGR 3.4% · Sharpe 0.64 · max DD 5.4% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
