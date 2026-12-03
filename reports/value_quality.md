# Report card: Value + quality (SEC fundamentals) (`value_quality`)

**Status: REJECTED**

> REJECTED. Validation: CAGR 8.5%, Sharpe 0.56 (SPY 0.80), alpha +0.8%/yr (t=0.13). Failed: alpha significant, beats spy sharpe, beats equal weight, deflated sharpe, year consistency.

_Each month hold the stocks that rank best on a blend of cheapness (earnings yield, book-to-market) and profitability (gross profit / assets), using SEC filings as they were known at the time._

Run `20261203-000644-119f97` · params `{'top_n': 50, 'market_filter': True, 'weighting': 'equal'}`

## Gates

| Gate | Stage | Result | Value | Needs |
|---|---|---|---|---|
| alpha_significant | validation | FAIL | {'alpha_annual': 0.008429738961665212, 't': 0.13294344474932446} | alpha > 0, t >= 1.96 |
| beats_spy_sharpe | validation | FAIL | {'strategy': 0.5613494468706363, 'spy': 0.7971438123006167} | strategy > SPY |
| beats_equal_weight | validation | FAIL | {'strategy': 0.5613494468706363, 'equal_weight': 0.6220337246543501} | strategy > equal-weight universe |
| beats_random_portfolios | validation | PASS | 0.009900990099009901 | < 0.05 |
| deflated_sharpe | validation | FAIL | 0.3000242450218523 | 0.95 |
| drawdown | validation | PASS | {'strategy': 0.2494368092922844, 'spy': 0.3371726378600285} | <= SPY + 10pp |
| year_consistency | validation | FAIL | 0.42857142857142855 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 1.0, 'neighbour_ratio': 1.355994951255533} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| holdout_consistent | holdout | PASS | {'alpha_annual': 0.10339826502780203, 'sharpe': 1.1142690868890606, 'val_sharpe': 0.5613494468706363} | alpha > 0 and Sharpe >= 0.5 x validation |

## Validation 2019-01-01 → 2023-12-31 (costs included)

| | Strategy | SPY | Equal-weight universe |
|---|---|---|---|
| CAGR | 8.5% | 15.6% | 12.1% |
| Sharpe | 0.56 | 0.80 | 0.62 |
| Max drawdown | 24.9% | 33.7% | 39.5% |
| Alpha vs SPY (t) | 0.8% (0.13) | — | -3.3% (-0.97) |
| Beta | 0.54 | 1.00 | 1.04 |

- Turnover 464.6%/yr, cost drag 0.5%/yr
- Random portfolios (100): mean Sharpe 0.33, 95th pct 0.47, p = 0.010
- Deflated Sharpe 0.300 (N = 112)

## Walk-forward (yearly re-selection)

| Year | Params | Strategy | SPY |
|---|---|---|---|
| 2013 | {'top_n': 50, 'market_filter': True} | 42.1% | 32.3% |
| 2014 | {'top_n': 50, 'market_filter': True} | 19.6% | 13.5% |
| 2015 | {'top_n': 50, 'market_filter': True} | -10.4% | 1.2% |
| 2016 | {'top_n': 50, 'market_filter': True} | 13.7% | 12.0% |
| 2017 | {'top_n': 50, 'market_filter': True} | 25.2% | 21.7% |
| 2018 | {'top_n': 50, 'market_filter': True} | -15.5% | -4.6% |
| 2019 | {'top_n': 50, 'market_filter': True} | 2.7% | 31.2% |
| 2020 | {'top_n': 20, 'market_filter': False} | 17.4% | 18.3% |
| 2021 | {'top_n': 20, 'market_filter': True} | 46.7% | 28.7% |
| 2022 | {'top_n': 20, 'market_filter': True} | -15.6% | -18.2% |
| 2023 | {'top_n': 20, 'market_filter': True} | 0.8% | 26.2% |

## Calendar years (train + validation)

| Year | Strategy | SPY |
|---|---|---|
| 2010 | 9.4% | 15.1% |
| 2011 | -2.2% | 1.9% |
| 2012 | 15.8% | 16.0% |
| 2013 | 42.1% | 32.3% |
| 2014 | 19.6% | 13.5% |
| 2015 | -10.4% | 1.2% |
| 2016 | 13.7% | 12.0% |
| 2017 | 25.2% | 21.7% |
| 2018 | -15.5% | -4.6% |
| 2019 | 2.7% | 31.2% |
| 2020 | 17.9% | 18.3% |
| 2021 | 44.5% | 28.7% |
| 2022 | -17.3% | -18.2% |
| 2023 | 3.6% | 26.2% |

## Final holdout (single evaluation)

- 2024-01-01 → 2026-12-01: CAGR 16.4%, Sharpe 1.11, max DD 10.6%, alpha 10.3% (t 1.42)
- SPY: CAGR 17.7%, Sharpe 1.09 · equal-weight: CAGR 13.8%, Sharpe 0.99
- informational only: strategy already failed validation gates

## Data notes

- Point-in-time S&P 500 universe (see VALIDATION.md for coverage).
- Fundamentals: SEC EDGAR frames with 90-day (annual) / 60-day (balance sheet) availability lags; frames carry last-filed values, so restatements leak in slightly; only symbols with a CIK in the constituent tables have fundamentals.
- Execution at the next open after month-end; costs on turnover; cash earns 0%.
