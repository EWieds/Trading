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

## Round 2 outcomes (run 2026-12-03)

**All 5 rejected.** 128 configurations have now been tried in total.

| ID | Strategy | Train | Validation 2019–2023 | Holdout 2024–2026 | Failed gates |
|---|---|---|---|---|---|
| H1 | Momentum 12-1 (top 50, inv-vol, market filter) | alpha +7.0%/yr, t 2.51 | CAGR 0.5%, Sharpe 0.11, alpha −4.6% | CAGR 12.1%, Sharpe 0.66 | 7 incl. alpha, SPY, random, holdout |
| H2 | Value + quality (top 50, filter) | alpha +1.3%, t 0.47 | CAGR 8.5%, Sharpe 0.56, alpha +0.8% (t 0.13); beats random p = 0.01 | CAGR 16.4%, Sharpe 1.11, alpha +10.3% (t 1.42) | alpha, SPY, equal-weight, DSR, years |
| H3 | Value + quality + momentum (top 50, filter) | alpha +2.9%, t 1.30 | CAGR 5.3%, Sharpe 0.44 | CAGR 15.9%, Sharpe 1.21 | 6 |
| H4 | Earnings drift (surprise ≥ 5%, reaction ≥ 0, hold 40) | — | **+0.108R/trade, CI [+0.04, +0.18], 2,786 trades** | **+0.112R/trade, 1,548 trades** | DSR, random entries (+0.143R, p 0.92), SPY Sharpe |
| H5 | ML ranker v2 (top 20, filter) | alpha −2.3% | CAGR 8.3%, alpha +0.5% | CAGR 8.0%, alpha −6.4% | 8 |

Benchmarks: SPY 15.6%/yr, Sharpe 0.80 (validation); 17.7%, Sharpe 1.09 (holdout). Equal-weight universe 12.1% / 13.8%.

Observations:
* The market filter (cash below SPY's 200-day average) won train selection in every portfolio family and then cut returns
  in 2019–2023 (the V-shaped 2020 rebound). Momentum's train alpha (t 2.5) vanished out of sample: overfitting to an era.
* ML v2 (more features, excess-return label) did worse than v1. Complexity is not an edge by itself.
* Earnings drift is the most stable result in two rounds: similar expectancy in walk-forward, validation and holdout,
  positive in every regime and at every grid point. It still loses to random long entries held as long.

## Round 3 (pre-registered 2026-12-03, after seeing round 2; disclosed as post-hoc)

**Iteration rule applied.** Among portfolio families the best validation alpha t-stat is value + quality (0.13, not
significant). Earnings drift is the only family with a significantly positive validation expectancy, so it is the
iteration target.

**R3-1 (analysis, no new configuration).** *Concern:* the R-based comparison may be biased against event entries.
Stops are ATR-based, ATR is inflated right after an earnings reaction, so the same % move is fewer R than for a random
entry. *Test:* for the fixed chosen config, measure each trade's % return **minus SPY's % return over the identical
entry→exit window**, versus random entries (same universe, period, exits; 100 runs), on train + validation only. The
holdout is not touched; the guard would refuse a second evaluation of this config. *Decision rule, fixed now:* if
earnings drift's mean excess return beats ≥ 95% of random runs, it becomes a **paper-trading candidate**. Paper only:
its status stays REJECTED under the round-2 gates, which are not changed after the fact.

**R3-2 (platform).** Add a `PAPER_CANDIDATE` status so a rejected-but-promising strategy can be forward-tested in PAPER
mode only. It is never alerted as a trade in ALERTS_ONLY and never allowed in LIVE. Forward paper results are the only
genuinely new out-of-sample evidence available.

## Round 3 outcomes (run 2026-12-03)

**R3-1.** Fixed earnings-drift config, train + validation 2005–2023, 7,805 trades, average hold 32 trading days:

| | Mean % return minus SPY over the same days |
|---|---|
| Earnings drift | **+0.05%** per trade (95% CI −0.15% … +0.24%); positive in 11 of 19 years |
| Random entries, same exits (100 runs) | −0.12% mean; 95th percentile +0.04% |
| p-value | **0.040**, meets the pre-registered ≤ 0.05 rule |

**Decision (per the rule):** `earnings_drift` becomes a **PAPER_CANDIDATE**. Its status under the round-2 gates stays
"rejected", and the economic effect is tiny: about +0.05% per month-long trade, roughly half a percent a year before
any slippage beyond the model. This is consistent with the literature: post-earnings drift has largely been
arbitraged away in large US stocks. It is worth forward-testing only because it is the most stable signal found and
paper trading costs nothing.

**R3-2.** Implemented and tested. PAPER_CANDIDATE strategies:
* trade only in PAPER mode, at half the normal risk, with no confidence or Kelly scaling;
* are judged on their historical net expectancy instead of the binary-outcome EV formula;
* never alert as trades in ALERTS_ONLY, never trade in LIVE, and never satisfy the live gate.

The daily job now refreshes earnings data for companies that just reported. A real-data scan on 2026-12-01 found
68 setups across all strategies. 67 were blocked; 1 was approved as a paper candidate (NTAP: EPS beat 8.9%,
+5.4% vs SPY on the reaction day).

## Where this leaves the search

Three rounds, 17 strategy families, 128 configurations, about 3 hours of compute. Nothing beats holding SPY
risk-adjusted in large-cap US stocks after realistic costs. Further iteration on the same 2005–2023 history would mostly
fit noise: every additional variant raises the bar for luck, and the holdout years have now been seen. The
evidence that can still change the conclusion is **new data**:
1. forward paper trading of the candidate(s), which accumulates automatically once PAPER mode runs daily;
2. a different universe or data source (small caps, international, options), each needing its own pre-registered round.
