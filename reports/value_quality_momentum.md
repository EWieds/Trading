# Report card: Value + quality + momentum (`value_quality_momentum`)

**Status: REJECTED**

> REJECTED. Validation: CAGR 5.3%, Sharpe 0.44 (SPY 0.80), alpha -0.9%/yr (t=-0.18). Failed: alpha significant, beats spy sharpe, beats equal weight, beats random portfolios, deflated sharpe, year consistency.

_Blend of cheapness, profitability and 12-1 momentum ranks. Combining factors that tend to work at different times is the best-documented approach in the factor literature (Asness, Moskowitz & Pedersen 2013)._

Run `20261203-000644-119f97` · params `{'top_n': 50, 'market_filter': True, 'weighting': 'equal'}`

## Gates

| Gate | Stage | Result | Value | Needs |
|---|---|---|---|---|
| alpha_significant | validation | FAIL | {'alpha_annual': -0.009109589340994928, 't': -0.17881117403840094} | alpha > 0, t >= 1.96 |
| beats_spy_sharpe | validation | FAIL | {'strategy': 0.43580022953028863, 'spy': 0.7971438123006167} | strategy > SPY |
| beats_equal_weight | validation | FAIL | {'strategy': 0.43580022953028863, 'equal_weight': 0.6220337246543501} | strategy > equal-weight universe |
| beats_random_portfolios | validation | FAIL | 0.12871287128712872 | < 0.05 |
| deflated_sharpe | validation | FAIL | 0.36463178014593656 | 0.95 |
| drawdown | validation | PASS | {'strategy': 0.2630356030904615, 'spy': 0.3371726378600285} | <= SPY + 10pp |
| year_consistency | validation | FAIL | 0.42857142857142855 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 0.90993662066407} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| holdout_consistent | holdout | PASS | {'alpha_annual': 0.07020837732955898, 'sharpe': 1.208500935722395, 'val_sharpe': 0.43580022953028863} | alpha > 0 and Sharpe >= 0.5 x validation |

## Validation 2019-01-01 → 2023-12-31 (costs included)

| | Strategy | SPY | Equal-weight universe |
|---|---|---|---|
| CAGR | 5.3% | 15.6% | 12.1% |
| Sharpe | 0.44 | 0.80 | 0.62 |
| Max drawdown | 26.3% | 33.7% | 39.5% |
| Alpha vs SPY (t) | -0.9% (-0.18) | — | -3.3% (-0.97) |
| Beta | 0.43 | 1.00 | 1.04 |

- Turnover 592.2%/yr, cost drag 0.6%/yr
- Random portfolios (100): mean Sharpe 0.33, 95th pct 0.47, p = 0.129
- Deflated Sharpe 0.365 (N = 116)

## Walk-forward (yearly re-selection)

| Year | Params | Strategy | SPY |
|---|---|---|---|
| 2013 | {'top_n': 50, 'market_filter': True} | 40.3% | 32.3% |
| 2014 | {'top_n': 50, 'market_filter': True} | 20.4% | 13.5% |
| 2015 | {'top_n': 50, 'market_filter': True} | -7.3% | 1.2% |
| 2016 | {'top_n': 50, 'market_filter': True} | 8.8% | 12.0% |
| 2017 | {'top_n': 50, 'market_filter': True} | 27.4% | 21.7% |
| 2018 | {'top_n': 50, 'market_filter': True} | -10.3% | -4.6% |
| 2019 | {'top_n': 50, 'market_filter': True} | 1.5% | 31.2% |
| 2020 | {'top_n': 50, 'market_filter': False} | 12.9% | 18.3% |
| 2021 | {'top_n': 50, 'market_filter': True} | 35.7% | 28.7% |
| 2022 | {'top_n': 50, 'market_filter': True} | -18.1% | -18.2% |
| 2023 | {'top_n': 50, 'market_filter': True} | -1.0% | 26.2% |

## Calendar years (train + validation)

| Year | Strategy | SPY |
|---|---|---|
| 2010 | 12.0% | 15.1% |
| 2011 | -1.5% | 1.9% |
| 2012 | 19.2% | 16.0% |
| 2013 | 40.3% | 32.3% |
| 2014 | 20.4% | 13.5% |
| 2015 | -7.3% | 1.2% |
| 2016 | 8.8% | 12.0% |
| 2017 | 27.4% | 21.7% |
| 2018 | -10.3% | -4.6% |
| 2019 | 1.5% | 31.2% |
| 2020 | 16.0% | 18.3% |
| 2021 | 35.7% | 28.7% |
| 2022 | -18.1% | -18.2% |
| 2023 | -1.0% | 26.2% |

## Final holdout (single evaluation)

- 2024-01-01 → 2026-12-01: CAGR 15.9%, Sharpe 1.21, max DD 10.7%, alpha 7.0% (t 1.17)
- SPY: CAGR 17.7%, Sharpe 1.09 · equal-weight: CAGR 13.8%, Sharpe 0.99
- informational only: strategy already failed validation gates

## Data notes

- Point-in-time S&P 500 universe (see VALIDATION.md for coverage).
- Fundamentals: SEC EDGAR frames with 90-day (annual) / 60-day (balance sheet) availability lags; frames carry last-filed values, so restatements leak in slightly; only symbols with a CIK in the constituent tables have fundamentals.
- Execution at the next open after month-end; costs on turnover; cash earns 0%.
