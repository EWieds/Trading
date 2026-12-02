# Report card: Volume-confirmed base breakout (`volume_breakout`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.065R per trade after costs. Failed: expectancy ci above zero, deflated sharpe, beats random entries, beats spy risk adjusted.

_Find a tight 15-day base (range small relative to ATR), then buy a close above the base high on volume well above average. Stop goes under the base (structure)._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `cd246cb06050c967`

## Selected parameters (chosen on train window only)

```
{'max_base_atr': 3.0, 'min_vol_ratio': 1.5, 'target_r': 3.0, 'max_hold': 20, 'base_len': 15}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 1188 | 100 |
| positive_expectancy | validation | PASS | 0.065 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.029 | > 0 |
| deflated_sharpe | validation | FAIL | 0.025 | 0.95 |
| max_drawdown | validation | PASS | 0.11 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.75, 'worst': -0.051} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.75 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.936} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.743 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.705, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 718 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.067, 'validation': 0.065} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 1188 · expectancy 0.065R · win rate 47.8% · profit factor 1.16 · avg cost 0.037R/trade
- 95% bootstrap CI on expectancy: [-0.029, 0.163]R
- Portfolio sim: CAGR 5.8% · Sharpe 0.71 · max drawdown 11.0% · avg exposure 56.5%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.078R, 95th pct 0.120R, p-value 0.743
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 11.7%, 95th pct 17.5%; bootstrap P(loss) 4.3%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.35 vs. luck threshold 0.88
- Probabilistic Sharpe 0.903 · **Deflated Sharpe 0.025**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 8402 trades, expectancy 0.034R
- Distinct parameter choices across folds: 3 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 551 | -0.089 |
| wf_2012 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 774 | 0.052 |
| wf_2013 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 828 | 0.205 |
| wf_2014 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 791 | -0.050 |
| wf_2015 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 638 | -0.098 |
| wf_2016 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 765 | 0.107 |
| wf_2017 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 1025 | 0.203 |
| wf_2018 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 743 | -0.222 |
| wf_2019 | {'max_base_atr': 3.0, 'min_vol_ratio': 1.5, 'target_r': 3.0} | 230 | 0.052 |
| wf_2020 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 718 | 0.012 |
| wf_2021 | {'max_base_atr': 4.5, 'min_vol_ratio': 1.5, 'target_r': 2.0} | 889 | 0.102 |
| wf_2022 | {'max_base_atr': 4.5, 'min_vol_ratio': 2.0, 'target_r': 3.0} | 210 | -0.046 |
| wf_2023 | {'max_base_atr': 3.0, 'min_vol_ratio': 1.5, 'target_r': 3.0} | 240 | 0.019 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 3110 | 0.039 | 49.5% |
| bull_volatile | 242 | 0.060 | 49.6% |
| bear | 325 | -0.051 | 47.7% |
| chop | 1087 | 0.127 | 51.8% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 203 | -0.369 |
| 2011 debt-ceiling selloff | 14 | -0.762 |
| 2015-16 chop | 126 | -0.105 |
| 2018 Q4 selloff | 38 | -0.798 |
| 2020 COVID crash | 7 | -0.201 |
| 2022 bear market | 87 | 0.229 |
| Bull year 2013 | 304 | 0.247 |
| Bull year 2017 | 381 | 0.263 |
| Bull year 2019 | 267 | 0.127 |
| Bull year 2021 | 322 | 0.135 |
| Bull year 2023 | 240 | 0.019 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Financials | 671 | 0.016 |
| Industrials | 664 | 0.131 |
| Health Care | 609 | 0.069 |
| Unknown | 532 | -0.090 |
| Information Technology | 509 | 0.149 |
| Consumer Discretionary | 430 | 0.055 |
| Consumer Staples | 362 | 0.122 |
| Utilities | 303 | -0.025 |
| Materials | 234 | -0.024 |
| Real Estate | 185 | 0.025 |
| Communication Services | 141 | 0.013 |
| Energy | 124 | 0.236 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 8
- Chosen 0.048R vs. neighbour mean 0.045R (ratio 0.94)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 718 · expectancy 0.067R · win rate 50.6%
- Portfolio: CAGR -2.5% · Sharpe -0.24 · max DD 17.4% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
