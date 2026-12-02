# Report card: Short-term reversal (weekly losers) (`short_term_reversal`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.001R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, regime consistency, parameter stability, beats random entries, beats spy risk adjusted, holdout consistent.

_Buy the S&P 500's worst 5-day performers (bottom slice of the cross-section), a documented liquidity-provision effect (Jegadeesh 1990; Lehmann 1990). Quick exit._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `ad91333cdb67a0bf`

## Selected parameters (chosen on train window only)

```
{'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5, 'max_hold': 5}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 10000 | 100 |
| positive_expectancy | validation | FAIL | 0.001 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.014 | > 0 |
| deflated_sharpe | validation | FAIL | 0.001 | 0.95 |
| max_drawdown | validation | PASS | 0.22 | 0.25 |
| regime_consistency | validation | FAIL | {'positive_share': 0.25, 'worst': -0.011} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.583 | 0.5 |
| parameter_stability | validation | FAIL | {'positive_share': 0.0, 'neighbour_ratio': None} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.366 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.018, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 6314 | 30 |
| holdout_consistent | holdout | FAIL | {'holdout': -0.002, 'validation': 0.001} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 10000 · expectancy 0.001R · win rate 51.2% · profit factor 1.01 · avg cost 0.027R/trade
- 95% bootstrap CI on expectancy: [-0.014, 0.015]R
- Portfolio sim: CAGR -0.4% · Sharpe 0.02 · max drawdown 22.0% · avg exposure 51.9%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean -0.001R, 95th pct 0.007R, p-value 0.366
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 22.7%, 95th pct 32.4%; bootstrap P(loss) 46.8%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.06 vs. luck threshold 0.88
- Probabilistic Sharpe 0.591 · **Deflated Sharpe 0.001**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 22736 trades, expectancy -0.003R
- Distinct parameter choices across folds: 1 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1364 | -0.048 |
| wf_2012 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1313 | -0.000 |
| wf_2013 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1500 | 0.051 |
| wf_2014 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1614 | 0.015 |
| wf_2015 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1617 | -0.064 |
| wf_2016 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1704 | 0.012 |
| wf_2017 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1743 | 0.008 |
| wf_2018 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1835 | -0.053 |
| wf_2019 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 1857 | 0.036 |
| wf_2020 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 2076 | 0.014 |
| wf_2021 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 2020 | 0.012 |
| wf_2022 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 2015 | -0.064 |
| wf_2023 | {'max_rank': 0.05, 'stop_atr': 3.0, 'target_r': 1.5} | 2078 | 0.031 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 15110 | -0.003 | 50.2% |
| bull_volatile | 2429 | -0.007 | 48.8% |
| bear | 5299 | 0.031 | 54.2% |
| chop | 7662 | -0.011 | 49.6% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 1716 | -0.051 |
| 2011 debt-ceiling selloff | 255 | -0.242 |
| 2015-16 chop | 1172 | -0.109 |
| 2018 Q4 selloff | 480 | -0.166 |
| 2020 COVID crash | 407 | -0.088 |
| 2022 bear market | 1613 | -0.088 |
| Bull year 2013 | 1528 | 0.045 |
| Bull year 2017 | 1773 | 0.016 |
| Bull year 2019 | 1901 | 0.033 |
| Bull year 2021 | 2055 | 0.007 |
| Bull year 2023 | 2070 | 0.030 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Unknown | 6199 | -0.015 |
| Information Technology | 3566 | 0.005 |
| Health Care | 3377 | -0.006 |
| Consumer Discretionary | 3106 | 0.006 |
| Financials | 3041 | -0.006 |
| Industrials | 2760 | 0.015 |
| Energy | 1861 | -0.005 |
| Consumer Staples | 1680 | 0.023 |
| Materials | 1457 | 0.003 |
| Utilities | 1424 | 0.008 |
| Real Estate | 1308 | -0.001 |
| Communication Services | 721 | 0.023 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 0.0% of 8
- Chosen -0.002R vs. neighbour mean -0.008R (ratio n/a)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 6314 · expectancy -0.002R · win rate 49.7%
- Portfolio: CAGR 0.9% · Sharpe 0.14 · max DD 16.0% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
