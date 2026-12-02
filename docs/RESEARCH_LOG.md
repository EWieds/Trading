# Research log (pre-registered)

Every hypothesis is written here **before** it is tested, with its exact grid, and the outcome is appended
afterwards. Nothing is deleted. Every configuration evaluated is also recorded in the trial registry
(`trials` table) and counted in the deflated-Sharpe correction.

## Round 1 (2026-12-02)

12 swing strategies, 100 configurations. All rejected. See `docs/VALIDATION.md`.

## Round 2 (pre-registered 2026-12-02, before any round-2 results)

Requested by the user: test earnings-surprise drift and monthly momentum, try a fundamentals strategy,
keep iterating on the best idea while searching for new ones.

### Disclosure about the holdout

I have already seen round-1 holdout results (2024-01 → 2026-12) for 12 strategies, so I know the market's
broad character in those years. Round-2 holdout results are therefore weaker evidence than round 1's. The
protocol below still keeps each configuration to one holdout evaluation, and only the single selected
configuration per family is evaluated. **The clean test from here is forward paper trading.**

### New engine: ranked portfolios

At each month-end close, rank eligible stocks (point-in-time S&P 500, price ≥ $5, ADV ≥ $20M) and hold the top N
from the next open until the next month-end. Costs on turnover use the same spread + slippage model. Benchmarks:
SPY, the equal-weight portfolio of all eligible stocks, and 100 random top-N portfolios.

### Hypotheses and grids

| ID | Family | Engine | Score / rule | Grid | Configs |
|---|---|---|---|---|---|
| H1 | **Momentum 12-1** | portfolio | return from t−252 to t−21 trading days (skip the last month) | top_n {20, 50} × market_filter {off, on} × weighting {equal, inv_vol} | 8 |
| H2 | **Value + quality** | portfolio | mean cross-sectional rank of earnings yield, book-to-market, gross profitability (SEC, point-in-time lags) | top_n {20, 50} × market_filter {off, on} | 4 |
| H3 | **Value + quality + momentum** | portfolio | mean rank of H2's three factors and 12-1 momentum | top_n {20, 50} × market_filter {off, on} | 4 |
| H4 | **Earnings-surprise drift (PEAD)** | swing | buy next open after the reaction day if EPS surprise ≥ X and reaction-day return vs SPY ≥ Y; 3-ATR stop, 4R target | surprise {5%, 10%} × reaction {0%, 2%} × max_hold {20, 40} | 8 |
| H5 | **ML ranker v2** (iteration on round 1's best idea) | portfolio | LightGBM (fixed hyperparameters, yearly walk-forward) predicting 21-day return **in excess of SPY**; adds momentum 12-1, fundamentals ranks and earnings-surprise features | top_n {20, 50} × market_filter {off, on} | 4 |

`market_filter`: hold cash whenever SPY closes below its 200-day average at a rebalance.

28 new configurations; the deflated-Sharpe N becomes 128.

### Selection (train only, 2005–2018; 2010–2018 for fundamentals families)

* Portfolio families: plateau-smoothed **train alpha t-stat** vs SPY (config + grid neighbours).
* PEAD: same as round 1 (plateau-smoothed train expectancy, ≥ 50 trades).

### Gates for portfolio strategies (strict defaults, fixed now)

| Gate | Requirement (validation 2019–2023 unless noted) |
|---|---|
| alpha_significant | annualized alpha vs SPY > 0 with Newey-West t ≥ 1.96 |
| beats_spy_sharpe | Sharpe > SPY Sharpe |
| beats_equal_weight | Sharpe > equal-weight-universe Sharpe |
| beats_random_portfolios | p < 0.05 vs 100 random top-N portfolios (Sharpe) |
| deflated_sharpe | ≥ 0.95, N = all configurations ever tried |
| drawdown | max DD ≤ SPY's max DD + 10 percentage points |
| year_consistency | beats SPY in ≥ 50% of calendar years (train + validation) |
| parameter_stability | ≥ 60% of the grid has positive train alpha; neighbour mean ≥ 50% of chosen |
| holdout_consistent (holdout) | holdout alpha > 0 and Sharpe ≥ 50% of validation Sharpe |

PEAD uses the round-1 swing gates unchanged.

### Iteration rule

After round 2, the best family (highest validation alpha t-stat among portfolio families, or best validation
expectancy if PEAD) may get **at most one** further pre-registered iteration (round 3), written here before
running, evaluated on train/validation, with its single holdout evaluation at the end.

### Side experiment (no trading decision depends on it)

**Leverage on random entries.** Random entries (same exits as round 1), validation period, 0.25% → 4% risk
per trade and 1× → 3× gross exposure with 6%/yr margin interest. It answers whether a positive reward/risk
ratio plus leverage makes random entries profitable.

---

## Round 2 outcomes

_(appended after the run)_
