# Report card: Mean reversion: Bollinger + RSI (`bollinger_reversion`)

**Status: REJECTED**

> REJECTED. Validation expectancy +0.041R per trade after costs. Failed: positive expectancy, expectancy ci above zero, deflated sharpe, max drawdown, beats random entries, beats spy risk adjusted.

_Buy a close below the lower Bollinger band with RSI(14) below 35, only when the long-term trend is up (price above 200-day). Bet on a snap-back._

Run `20261202-043911-5a830e` · generated 2026-12-02 04:43 · config hash `f8de8b5c97090be9`

## Selected parameters (chosen on train window only)

```
{'band_k': 2.0, 'stop_atr': 2.5, 'target_r': 1.0, 'max_hold': 10}
```

## Acceptance gates

| Gate | Stage | Result | Value | Threshold |
|---|---|---|---|---|
| enough_trades | validation | PASS | 2024 | 100 |
| positive_expectancy | validation | FAIL | 0.041 | 0.05 |
| expectancy_ci_above_zero | validation | FAIL | -0.017 | > 0 |
| deflated_sharpe | validation | FAIL | 0.029 | 0.95 |
| max_drawdown | validation | FAIL | 0.282 | 0.25 |
| regime_consistency | validation | PASS | {'positive_share': 0.5, 'worst': -0.039} | {'positive_share': 0.5, 'worst': -0.25} |
| sector_breadth | validation | PASS | 0.917 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 0.917, 'neighbour_ratio': 0.71} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| beats_random_entries | validation | FAIL | 0.228 | < 0.05 |
| beats_spy_risk_adjusted | validation | FAIL | {'strategy_sharpe': -0.045, 'spy_sharpe': 0.796} | strategy > SPY |
| holdout_enough_trades | holdout | PASS | 1277 | 30 |
| holdout_consistent | holdout | PASS | {'holdout': 0.046, 'validation': 0.041} | > 0 and >= 0.5 x validation |

## Validation (2019-01-01 to 2023-12-31), costs included

- Trades: 2024 · expectancy 0.041R · win rate 55.0% · profit factor 1.12 · avg cost 0.036R/trade
- 95% bootstrap CI on expectancy: [-0.017, 0.098]R
- Portfolio sim: CAGR -0.8% · Sharpe -0.04 · max drawdown 28.2% · avg exposure 40.3%
- SPY buy & hold, same window: CAGR 15.6% · Sharpe 0.80 · max drawdown 33.7%
- Random entries with same exits (100 runs): mean 0.029R, 95th pct 0.063R, p-value 0.228
- Monte Carlo (trade order reshuffled 1000x at 0.50% risk): median max DD 12.4%, 95th pct 18.4%; bootstrap P(loss) 2.9%

## Multiple-testing control

- Configurations ever tried (all strategies): 100
- Train Sharpe (annualized) 0.36 vs. luck threshold 0.88
- Probabilistic Sharpe 0.911 · **Deflated Sharpe 0.029**

## Walk-forward (yearly re-selection, purged + embargoed)

- Out-of-sample: 5305 trades, expectancy 0.022R
- Distinct parameter choices across folds: 4 of 13

| Fold | Params | OOS trades | OOS expectancy |
|---|---|---|---|
| wf_2011 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 345 | -0.097 |
| wf_2012 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 359 | 0.030 |
| wf_2013 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 358 | 0.094 |
| wf_2014 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 556 | -0.002 |
| wf_2015 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 306 | 0.170 |
| wf_2016 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 401 | 0.200 |
| wf_2017 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.0} | 377 | 0.071 |
| wf_2018 | {'band_k': 2.0, 'stop_atr': 1.5, 'target_r': 1.5} | 586 | -0.148 |
| wf_2019 | {'band_k': 2.0, 'stop_atr': 2.5, 'target_r': 1.0} | 346 | 0.162 |
| wf_2020 | {'band_k': 2.0, 'stop_atr': 2.5, 'target_r': 1.5} | 376 | -0.226 |
| wf_2021 | {'band_k': 2.0, 'stop_atr': 2.5, 'target_r': 1.0} | 645 | 0.229 |
| wf_2022 | {'band_k': 2.0, 'stop_atr': 2.5, 'target_r': 1.5} | 266 | -0.247 |
| wf_2023 | {'band_k': 2.0, 'stop_atr': 2.5, 'target_r': 1.0} | 384 | -0.053 |

## Regimes (train + validation)

| Regime | Trades | Expectancy (R) | Win rate |
|---|---|---|---|
| bull_quiet | 2912 | 0.063 | 55.9% |
| bull_volatile | 232 | -0.039 | 53.4% |
| bear | 775 | -0.003 | 53.3% |
| chop | 2538 | 0.076 | 57.8% |

| Episode | Trades | Expectancy (R) |
|---|---|---|
| 2008 financial crisis | 129 | -0.205 |
| 2011 debt-ceiling selloff | 107 | -0.688 |
| 2015-16 chop | 199 | -0.041 |
| 2018 Q4 selloff | 231 | -0.184 |
| 2020 COVID crash | 177 | -0.595 |
| 2022 bear market | 253 | -0.260 |
| Bull year 2013 | 345 | 0.171 |
| Bull year 2017 | 376 | 0.100 |
| Bull year 2019 | 350 | 0.162 |
| Bull year 2021 | 647 | 0.230 |
| Bull year 2023 | 384 | -0.053 |

## Sectors (train + validation)

| Sector | Trades | Expectancy (R) |
|---|---|---|
| Industrials | 944 | 0.077 |
| Financials | 915 | 0.043 |
| Health Care | 719 | 0.051 |
| Unknown | 681 | 0.018 |
| Information Technology | 664 | 0.051 |
| Consumer Discretionary | 560 | 0.057 |
| Consumer Staples | 506 | 0.059 |
| Utilities | 451 | -0.020 |
| Real Estate | 300 | 0.106 |
| Materials | 295 | 0.177 |
| Energy | 259 | 0.073 |
| Communication Services | 163 | 0.099 |

## Parameter sensitivity (train)

- Grid points with positive expectancy: 91.7% of 12
- Chosen 0.062R vs. neighbour mean 0.044R (ratio 0.71)

## Final holdout (single evaluation)

- Window 2024-01-01 to 2026-12-01
- Trades 1277 · expectancy 0.046R · win rate 52.8%
- Portfolio: CAGR 1.0% · Sharpe 0.15 · max DD 16.7% (SPY: CAGR 17.9%, Sharpe 1.11)
- Holdout evaluations ever run for this strategy family: 1
- Note: informational only: strategy already failed validation gates

## Data limitations (read this)

- Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).
- 854 symbols were S&P 500 members at some point since 2004-01-01.
- Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).
- Point-in-time members with price data: mean 77.6%, worst year 61.5%. Members without price data are mostly companies that were acquired, went bankrupt or were delisted. Their absence biases results upward (survivorship bias), most strongly in early years where coverage is lowest. Treat early-period results as optimistic.
- Execution model: Signals on daily close; entry next open; stop-first when both levels touched in one bar; stop gaps fill at the open.
- Earnings dates are not filtered in backtests (the live risk engine does filter them).
