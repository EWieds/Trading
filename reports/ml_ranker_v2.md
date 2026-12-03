# Report card: ML ranker v2 (excess-return, monthly) (`ml_ranker_v2`)

**Status: REJECTED**

> REJECTED. Validation: CAGR 8.3%, Sharpe 0.50 (SPY 0.80), alpha +0.5%/yr (t=0.07). Failed: alpha significant, beats spy sharpe, beats equal weight, beats random portfolios, deflated sharpe, year consistency, parameter stability, holdout consistent.

_Iteration on round 1's best idea. A LightGBM model, retrained yearly on past data only, predicts each stock's next-month return in excess of SPY from price, momentum, fundamentals and earnings-surprise features. Hold the top-ranked names, rebalance monthly._

Run `20261203-000644-119f97` · params `{'top_n': 20, 'market_filter': True, 'weighting': 'equal'}`

## Gates

| Gate | Stage | Result | Value | Needs |
|---|---|---|---|---|
| alpha_significant | validation | FAIL | {'alpha_annual': 0.004625370167185672, 't': 0.07389600566092172} | alpha > 0, t >= 1.96 |
| beats_spy_sharpe | validation | FAIL | {'strategy': 0.5028972447025396, 'spy': 0.7971438123006167} | strategy > SPY |
| beats_equal_weight | validation | FAIL | {'strategy': 0.5028972447025396, 'equal_weight': 0.6220337246543501} | strategy > equal-weight universe |
| beats_random_portfolios | validation | FAIL | 0.1188118811881188 | < 0.05 |
| deflated_sharpe | validation | FAIL | 0.059999374258828196 | 0.95 |
| drawdown | validation | PASS | {'strategy': 0.3085792062372156, 'spy': 0.3371726378600285} | <= SPY + 10pp |
| year_consistency | validation | FAIL | 0.21428571428571427 | 0.5 |
| parameter_stability | validation | FAIL | {'positive_share': 0.0, 'neighbour_ratio': None} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| holdout_consistent | holdout | FAIL | {'alpha_annual': -0.06446640771376488, 'sharpe': 0.5451939610861454, 'val_sharpe': 0.5028972447025396} | alpha > 0 and Sharpe >= 0.5 x validation |

## Validation 2019-01-01 → 2023-12-31 (costs included)

| | Strategy | SPY | Equal-weight universe |
|---|---|---|---|
| CAGR | 8.3% | 15.6% | 12.1% |
| Sharpe | 0.50 | 0.80 | 0.62 |
| Max drawdown | 30.9% | 33.7% | 39.5% |
| Alpha vs SPY (t) | 0.5% (0.07) | — | -3.3% (-0.97) |
| Beta | 0.56 | 1.00 | 1.04 |

- Turnover 1342.7%/yr, cost drag 1.6%/yr
- Random portfolios (100): mean Sharpe 0.32, 95th pct 0.61, p = 0.119
- Deflated Sharpe 0.060 (N = 120)

## Walk-forward (yearly re-selection)

| Year | Params | Strategy | SPY |
|---|---|---|---|
| 2013 | {'top_n': 20, 'market_filter': True} | 27.2% | 32.3% |
| 2014 | {'top_n': 20, 'market_filter': True} | 1.7% | 13.5% |
| 2015 | {'top_n': 50, 'market_filter': True} | -10.1% | 1.2% |
| 2016 | {'top_n': 20, 'market_filter': True} | 11.7% | 12.0% |
| 2017 | {'top_n': 20, 'market_filter': True} | 0.7% | 21.7% |
| 2018 | {'top_n': 20, 'market_filter': True} | -13.9% | -4.6% |
| 2019 | {'top_n': 20, 'market_filter': True} | 10.8% | 31.2% |
| 2020 | {'top_n': 20, 'market_filter': True} | 30.3% | 18.3% |
| 2021 | {'top_n': 20, 'market_filter': True} | 32.4% | 28.7% |
| 2022 | {'top_n': 20, 'market_filter': True} | -24.5% | -18.2% |
| 2023 | {'top_n': 20, 'market_filter': True} | 3.3% | 26.2% |

## Calendar years (train + validation)

| Year | Strategy | SPY |
|---|---|---|
| 2010 | 26.6% | 15.1% |
| 2011 | -3.8% | 1.9% |
| 2012 | 15.3% | 16.0% |
| 2013 | 27.2% | 32.3% |
| 2014 | 1.7% | 13.5% |
| 2015 | -3.9% | 1.2% |
| 2016 | 11.7% | 12.0% |
| 2017 | 0.7% | 21.7% |
| 2018 | -13.9% | -4.6% |
| 2019 | 10.8% | 31.2% |
| 2020 | 30.3% | 18.3% |
| 2021 | 32.4% | 28.7% |
| 2022 | -24.5% | -18.2% |
| 2023 | 3.3% | 26.2% |

## Final holdout (single evaluation)

- 2024-01-01 → 2026-12-01: CAGR 8.0%, Sharpe 0.55, max DD 20.3%, alpha -6.4% (t -1.99)
- SPY: CAGR 17.7%, Sharpe 1.09 · equal-weight: CAGR 13.8%, Sharpe 0.99
- informational only: strategy already failed validation gates

## Data notes

- Point-in-time S&P 500 universe (see VALIDATION.md for coverage).
- Fundamentals: SEC EDGAR frames with 90-day (annual) / 60-day (balance sheet) availability lags; frames carry last-filed values, so restatements leak in slightly; only symbols with a CIK in the constituent tables have fundamentals.
- Execution at the next open after month-end; costs on turnover; cash earns 0%.
