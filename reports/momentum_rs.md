# Report card: Momentum / relative strength (`momentum_rs`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.025R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, beats random entries, beats spy risk adjusted.

_Buy stocks in the top slice of 6-month return across the point-in-time S&P 500 when they make a fresh 10-day closing high above a rising 50-day average._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `45a9c1e2570a9c6e`

## Selected parameters (chosen on train window only)

```
{'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0, 'max_hold': 25}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 4211 | 100 |
| positive_expectancy | validation | FAIL | 0.025 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.019 | > 0 |
| deflated_sharpe | validation | FAIL | 0.035 | 0.95 |
| max_drawdown | validation | PASS | 0.165 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.75, 'worst': -0.073} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.75 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.841} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 1.0 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.428, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 2693 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.043, 'validation': 0.025} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 4211 · expectancy 0.025R · win rate 48.6% · profit factor 1.06 · avg cost 0.033R/trade
- 95% bootstrap CI on expectancy: [-0.019, 0.067]R
- Portfolio sim: CAGR 4.2% · Sharpe 0.43 · max drawdown 16.5% · avg exposure 66.3%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.099R, 95th pct 0.122R, p-value 1.000
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 22.6%, 95th pct 33.2%; bootstrap P(loss) 8.0%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.39 vs. luck threshold 0.88
- Probabilistic Sharpe 0.926 · **Deflated Sharpe 0.035**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 9418 trades, expectancy 0.027R
- Distinct parameter choices across folds: 1 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 508 | -0.191 |
| wf_2012 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 591 | 0.029 |
| wf_2013 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 703 | 0.248 |
| wf_2014 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 686 | 0.037 |
| wf_2015 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 648 | -0.159 |
| wf_2016 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 742 | 0.109 |
| wf_2017 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 770 | 0.259 |
| wf_2018 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 785 | -0.217 |
| wf_2019 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 843 | 0.093 |
| wf_2020 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 760 | 0.084 |
| wf_2021 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 814 | 0.132 |
| wf_2022 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 714 | -0.270 |
| wf_2023 | {'min_rank': 0.8, 'stop_atr': 3.0, 'target_r': 2.0} | 854 | 0.088 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 7186 | 0.044 | 48.8% |
| bull_volatile | 1118 | 0.025 | 50.4% |
| bear | 1622 | -0.073 | 47.2% |
| chop | 3301 | 0.110 | 53.3% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 581 | -0.402 |
| 2011 debt-ceiling selloff | 60 | -0.236 |
| 2015-16 chop | 474 | -0.183 |
| 2018 Q4 selloff | 174 | -0.624 |
| 2020 COVID crash | 70 | -0.213 |
| 2022 bear market | 586 | -0.286 |
| Bull year 2013 | 764 | 0.226 |
| Bull year 2017 | 855 | 0.321 |
| Bull year 2019 | 925 | 0.118 |
| Bull year 2021 | 896 | 0.047 |
| Bull year 2023 | 852 | 0.088 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Information Technology | 1747 | 0.104 |
| Industrials | 1738 | 0.033 |
| Financials | 1618 | 0.049 |
| Unknown | 1595 | 0.033 |
| Health Care | 1484 | 0.058 |
| Consumer Discretionary | 1372 | 0.066 |
| Consumer Staples | 786 | -0.020 |
| Utilities | 710 | 0.058 |
| Energy | 644 | -0.003 |
| Real Estate | 619 | -0.015 |
| Materials | 575 | 0.027 |
| Communication Services | 339 | 0.030 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 8
- Chosen 0.049R vs. neighbour mean 0.041R (ratio 0.84)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 2693 · expectancy 0.043R · win rate 47.3%
- Portfolio: CAGR 3.5% · Sharpe 0.41 · max DD 10.3% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
