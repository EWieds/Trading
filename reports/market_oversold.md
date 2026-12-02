# Report card: Market-wide oversold bounce (`market_oversold`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.034R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, beats random entries, beats spy risk adjusted.

_When the whole market is short-term oversold (SPY 2-day RSI low) but still above its 200-day average, buy individual stocks that are oversold too. Panic dips in bull markets tend to recover._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `822f3f785a0bae6a`

## Selected parameters (chosen on train window only)

```
{'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5, 'max_hold': 7, 'mkt_rsi2_max': 15}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 3415 | 100 |
| positive_expectancy | validation | FAIL | 0.034 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.02 | > 0 |
| deflated_sharpe | validation | FAIL | 0.204 | 0.95 |
| max_drawdown | validation | PASS | 0.156 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.667, 'worst': -0.006} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 1.0 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.917} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.059 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': -0.077, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 2430 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.114, 'validation': 0.034} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 3415 · expectancy 0.034R · win rate 52.1% · profit factor 1.09 · avg cost 0.047R/trade
- 95% bootstrap CI on expectancy: [-0.020, 0.086]R
- Portfolio sim: CAGR -0.9% · Sharpe -0.08 · max drawdown 15.6% · avg exposure 24.9%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.012R, 95th pct 0.032R, p-value 0.059
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 17.2%, 95th pct 25.7%; bootstrap P(loss) 4.3%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.65 vs. luck threshold 0.88
- Probabilistic Sharpe 0.992 · **Deflated Sharpe 0.204**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 13002 trades, expectancy 0.056R
- Distinct parameter choices across folds: 2 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 721 | 0.027 |
| wf_2012 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 1016 | 0.157 |
| wf_2013 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 783 | 0.008 |
| wf_2014 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 844 | -0.029 |
| wf_2015 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 780 | 0.064 |
| wf_2016 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 421 | 0.371 |
| wf_2017 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 428 | 0.315 |
| wf_2018 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 873 | -0.091 |
| wf_2019 | {'rsi2_max': 5, 'stop_atr': 2.0, 'target_r': 1.5} | 673 | 0.172 |
| wf_2020 | {'rsi2_max': 15, 'stop_atr': 2.0, 'target_r': 1.5} | 1643 | -0.104 |
| wf_2021 | {'rsi2_max': 15, 'stop_atr': 2.0, 'target_r': 1.5} | 2685 | 0.297 |
| wf_2022 | {'rsi2_max': 15, 'stop_atr': 2.0, 'target_r': 1.5} | 425 | -0.674 |
| wf_2023 | {'rsi2_max': 15, 'stop_atr': 2.0, 'target_r': 1.5} | 1710 | -0.088 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 6346 | 0.138 | 57.4% |
| bull_volatile | 743 | -0.006 | 51.8% |
| bear | 0 | n/a | n/a |
| chop | 5000 | 0.041 | 51.3% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 47 | 0.165 |
| 2011 debt-ceiling selloff | 95 | -0.999 |
| 2015-16 chop | 264 | 0.044 |
| 2018 Q4 selloff | 161 | -0.525 |
| 2020 COVID crash | 242 | -1.099 |
| 2022 bear market | 227 | -0.697 |
| Bull year 2013 | 783 | 0.008 |
| Bull year 2017 | 389 | 0.323 |
| Bull year 2019 | 673 | 0.172 |
| Bull year 2021 | 1138 | 0.328 |
| Bull year 2023 | 682 | -0.092 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Industrials | 1966 | 0.096 |
| Financials | 1951 | 0.104 |
| Information Technology | 1414 | 0.059 |
| Unknown | 1308 | 0.123 |
| Health Care | 1287 | 0.065 |
| Consumer Discretionary | 1044 | 0.096 |
| Consumer Staples | 727 | 0.066 |
| Materials | 609 | 0.111 |
| Utilities | 561 | 0.038 |
| Real Estate | 490 | 0.064 |
| Energy | 429 | 0.176 |
| Communication Services | 303 | 0.042 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 100.0% of 8
- Chosen 0.111R vs. neighbour mean 0.102R (ratio 0.92)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 2430 · expectancy 0.114R · win rate 55.2%
- Portfolio: CAGR 1.3% · Sharpe 0.20 · max DD 12.4% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
