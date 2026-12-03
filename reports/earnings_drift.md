# Report card: Post-earnings-announcement drift (`earnings_drift`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.108R per trade after costs. Failed: deflated sharpe, beats random entries, beats spy risk adjusted.

_After a clear EPS beat that the market also rewarded on the reaction day, buy the next open and hold for weeks: prices tend to keep drifting in the direction of the surprise (Bernard & Thomas 1989)._

Run `20261203-001202-4aff00` · generated 2026-12-03 00:12 · config hash `4ad4f3c29582a242`

## Selected parameters (chosen on train window only)

```
{'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40, 'stop_atr': 3.0, 'target_r': 4.0}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 2786 | 100 |
| positive_expectancy | validation | PASS | 0.108 | 0.05 |
| expectancy_ci_above_zero | validation | PASS | 0.04 | > 0 |
| deflated_sharpe | validation | FAIL | 0.09 | 0.95 |
| max_drawdown | validation | PASS | 0.143 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 1.0, 'worst': 0.096} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 1.0 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.764} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.921 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': 0.416, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 1548 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.112, 'validation': 0.108} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 2786 · expectancy 0.108R · win rate 47.8% · profit factor 1.24 · avg cost 0.034R/trade
- 95% bootstrap CI on expectancy: [0.040, 0.177]R
- Portfolio sim: CAGR 3.6% · Sharpe 0.42 · max drawdown 14.3% · avg exposure 58.1%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.143R, 95th pct 0.177R, p-value 0.921
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 12.7%, 95th pct 18.0%; bootstrap P(loss) 0.0%

## Multiple-testing control

- Configurations ever tried (all strategies): 128
- Train Sharpe (annualized) 0.58 vs. luck threshold 0.94
- Probabilistic Sharpe 0.984 · **Deflated Sharpe 0.090**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 4983 trades, expectancy 0.106R
- Distinct parameter choices across folds: 3 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'min_surprise': 0.1, 'min_reaction': 0.0, 'max_hold': 40} | 224 | -0.409 |
| wf_2012 | {'min_surprise': 0.1, 'min_reaction': 0.0, 'max_hold': 40} | 172 | 0.137 |
| wf_2013 | {'min_surprise': 0.1, 'min_reaction': 0.0, 'max_hold': 40} | 208 | 0.478 |
| wf_2014 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 337 | 0.495 |
| wf_2015 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 384 | -0.275 |
| wf_2016 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 399 | 0.390 |
| wf_2017 | {'min_surprise': 0.05, 'min_reaction': 0.02, 'max_hold': 40} | 243 | 0.330 |
| wf_2018 | {'min_surprise': 0.05, 'min_reaction': 0.02, 'max_hold': 40} | 331 | -0.151 |
| wf_2019 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 448 | 0.228 |
| wf_2020 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 515 | 0.238 |
| wf_2021 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 621 | 0.189 |
| wf_2022 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 545 | -0.269 |
| wf_2023 | {'min_surprise': 0.05, 'min_reaction': 0.0, 'max_hold': 40} | 556 | 0.099 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 4149 | 0.146 | 50.9% |
| bull_volatile | 408 | 0.346 | 62.0% |
| bear | 1378 | 0.096 | 50.4% |
| chop | 1870 | 0.156 | 51.1% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 433 | -0.247 |
| 2011 debt-ceiling selloff | 64 | -0.714 |
| 2015-16 chop | 282 | -0.232 |
| 2018 Q4 selloff | 117 | -0.733 |
| 2020 COVID crash | 88 | 0.012 |
| 2022 bear market | 447 | -0.401 |
| Bull year 2013 | 354 | 0.569 |
| Bull year 2017 | 418 | 0.438 |
| Bull year 2019 | 479 | 0.253 |
| Bull year 2021 | 646 | 0.189 |
| Bull year 2023 | 556 | 0.099 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Financials | 1094 | 0.138 |
| Industrials | 1079 | 0.267 |
| Unknown | 963 | 0.042 |
| Information Technology | 895 | 0.219 |
| Health Care | 852 | 0.154 |
| Consumer Discretionary | 719 | 0.141 |
| Consumer Staples | 516 | 0.169 |
| Utilities | 451 | 0.104 |
| Real Estate | 369 | 0.064 |
| Energy | 340 | 0.182 |
| Materials | 330 | 0.102 |
| Communication Services | 197 | 0.058 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 8
- Chosen 0.171R vs. neighbour mean 0.131R (ratio 0.76)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 1548 · expectancy 0.112R · win rate 49.4%
- Portfolio: CAGR 1.1% · Sharpe 0.17 · max DD 10.4% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
