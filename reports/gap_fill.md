# Report card: Gap-down fill in an uptrend (`gap_fill`)

**Status: REJECTED**

> REJECTED. Validation expectancy -0.069R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, max drawdown, regime consistency, sector breadth, parameter stability, beats random entries, beats spy risk adjusted, holdout consistent.

_A stock in a long-term uptrend gaps down and stays down: buy next open expecting the gap to fill back to the prior close. Target is the pre-gap close._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `5f37d701e01b2e6a`

## Selected parameters (chosen on train window only)

```
{'min_gap': 0.02, 'stop_atr': 2.5, 'max_hold': 7}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 4093 | 100 |
| positive_expectancy | validation | FAIL | -0.069 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.102 | > 0 |
| deflated_sharpe | validation | FAIL | 0.0 | 0.95 |
| max_drawdown | validation | FAIL | 0.262 | 0.25 |
| regime_consistency | validation | FAIL | {'positive_share': 0.25, 'worst': -0.103} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | FAIL | 0.25 | 0.5 |
| parameter_stability | validation | FAIL | {'positive_share': 0.25, 'neighbour_ratio': -0.9} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 1.0 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': -0.229, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 3180 | 30 |
| holdout_consistent | holdout | FAIL | {'holdout': 0.0, 'validation': -0.069} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 4093 · expectancy -0.069R · win rate 61.3% · profit factor 0.75 · avg cost 0.035R/trade
- 95% bootstrap CI on expectancy: [-0.102, -0.039]R
- Portfolio sim: CAGR -2.6% · Sharpe -0.23 · max drawdown 26.2% · avg exposure 41.7%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.006R, 95th pct 0.022R, p-value 1.000
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 76.6%, 95th pct 77.5%; bootstrap P(loss) 100.0%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) -0.32 vs. luck threshold 0.88
- Probabilistic Sharpe 0.112 · **Deflated Sharpe 0.000**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 7452 trades, expectancy -0.028R
- Distinct parameter choices across folds: 1 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'min_gap': 0.02, 'stop_atr': 2.5} | 650 | 0.102 |
| wf_2012 | {'min_gap': 0.02, 'stop_atr': 2.5} | 410 | -0.005 |
| wf_2013 | {'min_gap': 0.02, 'stop_atr': 2.5} | 359 | 0.039 |
| wf_2014 | {'min_gap': 0.02, 'stop_atr': 2.5} | 308 | -0.030 |
| wf_2015 | {'min_gap': 0.02, 'stop_atr': 2.5} | 315 | -0.061 |
| wf_2016 | {'min_gap': 0.02, 'stop_atr': 2.5} | 573 | 0.150 |
| wf_2017 | {'min_gap': 0.02, 'stop_atr': 2.5} | 318 | -0.007 |
| wf_2018 | {'min_gap': 0.02, 'stop_atr': 2.5} | 412 | -0.144 |
| wf_2019 | {'min_gap': 0.02, 'stop_atr': 2.5} | 446 | -0.017 |
| wf_2020 | {'min_gap': 0.02, 'stop_atr': 2.5} | 1330 | -0.205 |
| wf_2021 | {'min_gap': 0.02, 'stop_atr': 2.5} | 1108 | 0.057 |
| wf_2022 | {'min_gap': 0.02, 'stop_atr': 2.5} | 673 | -0.102 |
| wf_2023 | {'min_gap': 0.02, 'stop_atr': 2.5} | 550 | 0.012 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 4582 | -0.016 | 60.7% |
| bull_volatile | 1178 | -0.103 | 61.0% |
| bear | 1790 | -0.002 | 67.0% |
| chop | 2533 | 0.031 | 63.4% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 452 | 0.002 |
| 2011 debt-ceiling selloff | 150 | 0.211 |
| 2015-16 chop | 266 | -0.134 |
| 2018 Q4 selloff | 101 | -0.291 |
| 2020 COVID crash | 505 | -0.659 |
| 2022 bear market | 551 | -0.139 |
| Bull year 2013 | 361 | 0.038 |
| Bull year 2017 | 322 | -0.001 |
| Bull year 2019 | 446 | -0.017 |
| Bull year 2021 | 1109 | 0.058 |
| Bull year 2023 | 549 | 0.012 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Information Technology | 1635 | -0.009 |
| Unknown | 1383 | -0.007 |
| Financials | 1329 | -0.006 |
| Industrials | 1296 | -0.016 |
| Consumer Discretionary | 1044 | 0.013 |
| Health Care | 953 | -0.069 |
| Energy | 623 | 0.035 |
| Materials | 601 | -0.018 |
| Consumer Staples | 470 | -0.043 |
| Real Estate | 319 | 0.084 |
| Communication Services | 228 | -0.093 |
| Utilities | 202 | -0.047 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 25.0% of 4
- Chosen 0.027R vs. neighbour mean -0.024R (ratio -0.90)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 3180 · expectancy 0.000R · win rate 61.5%
- Portfolio: CAGR 2.4% · Sharpe 0.30 · max DD 15.3% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
