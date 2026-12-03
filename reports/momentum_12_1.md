# Report card: Momentum 12-1 (monthly) (`momentum_12_1`)

**Status: REJECTED**

> REJECTED. Validation: CAGR 0.5%, Sharpe 0.11 (SPY 0.80), alpha -4.6%/yr (t=-1.28). Failed: alpha significant, beats spy sharpe, beats equal weight, beats random portfolios, deflated sharpe, year consistency, holdout consistent.

_Each month hold the S&P 500 stocks with the best return over the past 12 months excluding the most recent month (Jegadeesh & Titman 1993; Carhart 1997). Rebalance monthly._

Run `20261203-000644-119f97` · params `{'top_n': 50, 'market_filter': True, 'weighting': 'inv_vol'}`

## Gates

| Gate | Stage | Result | Value | Needs |
|---|---|---|---|---|
| alpha_significant | validation | FAIL | {'alpha_annual': -0.04556679871580249, 't': -1.2798272022573725} | alpha > 0, t >= 1.96 |
| beats_spy_sharpe | validation | FAIL | {'strategy': 0.1125824849949608, 'spy': 0.7971438123006167} | strategy > SPY |
| beats_equal_weight | validation | FAIL | {'strategy': 0.1125824849949608, 'equal_weight': 0.6220337246543501} | strategy > equal-weight universe |
| beats_random_portfolios | validation | FAIL | 1.0 | < 0.05 |
| deflated_sharpe | validation | FAIL | 0.2804322403989227 | 0.95 |
| drawdown | validation | PASS | {'strategy': 0.2761464741307843, 'spy': 0.3371726378600285} | <= SPY + 10pp |
| year_consistency | validation | FAIL | 0.3157894736842105 | 0.5 |
| parameter_stability | validation | PASS | {'positive_share': 0.625, 'neighbour_ratio': 0.6357529152699547} | {'positive_share': 0.6, 'neighbour_ratio': 0.5} |
| holdout_consistent | holdout | FAIL | {'alpha_annual': -0.02261558185432122, 'sharpe': 0.6628752349551577, 'val_sharpe': 0.1125824849949608} | alpha > 0 and Sharpe >= 0.5 x validation |

## Validation 2019-01-01 → 2023-12-31 (costs included)

| | Strategy | SPY | Equal-weight universe |
|---|---|---|---|
| CAGR | 0.5% | 15.6% | 12.1% |
| Sharpe | 0.11 | 0.80 | 0.62 |
| Max drawdown | 27.6% | 33.7% | 39.5% |
| Alpha vs SPY (t) | -4.6% (-1.28) | — | -3.3% (-0.97) |
| Beta | 0.36 | 1.00 | 1.04 |

- Turnover 885.7%/yr, cost drag 0.9%/yr
- Random portfolios (100): mean Sharpe 0.36, 95th pct 0.51, p = 1.000
- Deflated Sharpe 0.280 (N = 108)

## Walk-forward (yearly re-selection)

| Year | Params | Strategy | SPY |
|---|---|---|---|
| 2011 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | -3.9% | 1.9% |
| 2012 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 15.7% | 16.0% |
| 2013 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 40.1% | 32.3% |
| 2014 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 11.6% | 13.5% |
| 2015 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 1.2% | 1.2% |
| 2016 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 0.8% | 12.0% |
| 2017 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 19.2% | 21.7% |
| 2018 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | -8.3% | -4.6% |
| 2019 | {'top_n': 50, 'market_filter': True, 'weighting': 'inv_vol'} | -0.2% | 31.2% |
| 2020 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 12.9% | 18.3% |
| 2021 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | 16.7% | 28.7% |
| 2022 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | -18.2% | -18.2% |
| 2023 | {'top_n': 50, 'market_filter': True, 'weighting': 'equal'} | -3.7% | 26.2% |

## Calendar years (train + validation)

| Year | Strategy | SPY |
|---|---|---|
| 2005 | 17.3% | 4.8% |
| 2006 | 8.2% | 15.8% |
| 2007 | 17.8% | 5.1% |
| 2008 | -0.1% | -36.8% |
| 2009 | 24.2% | 26.4% |
| 2010 | 13.3% | 15.1% |
| 2011 | -2.8% | 1.9% |
| 2012 | 13.0% | 16.0% |
| 2013 | 36.8% | 32.3% |
| 2014 | 13.0% | 13.5% |
| 2015 | 1.7% | 1.2% |
| 2016 | 0.6% | 12.0% |
| 2017 | 19.4% | 21.7% |
| 2018 | -6.2% | -4.6% |
| 2019 | -0.2% | 31.2% |
| 2020 | 10.4% | 18.3% |
| 2021 | 15.0% | 28.7% |
| 2022 | -16.2% | -18.2% |
| 2023 | -3.2% | 26.2% |

## Final holdout (single evaluation)

- 2024-01-01 → 2026-12-01: CAGR 12.1%, Sharpe 0.66, max DD 20.7%, alpha -2.3% (t -0.48)
- SPY: CAGR 17.7%, Sharpe 1.09 · equal-weight: CAGR 13.8%, Sharpe 0.99
- informational only: strategy already failed validation gates

## Data notes

- Point-in-time S&P 500 universe (see VALIDATION.md for coverage).
- Price-only strategy.
- Execution at the next open after month-end; costs on turnover; cash earns 0%.
