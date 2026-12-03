# Validation methodology and results

This document explains exactly how SwingDesk decides whether a strategy has a real edge, and what happened
when the 12 built-in strategies were put through that process on real data. Per-strategy detail is in
`reports/<strategy>.md` (and in the Strategy Lab UI).

**Headline: no strategy passed. SwingDesk will not approve trades from any of them.**

---

## 1. Data

| Item | Value |
|---|---|
| Source | yfinance daily bars (split/dividend adjusted); Alpaca historical data for 77 delisted names that yfinance lacks |
| Period | 2004-01 → 2026-12-01 (trading from 2005 after indicator warm-up) |
| Universe | Point-in-time S&P 500: 854 symbols were members at some point; 695 have usable data |
| Filters | Member on the signal date, price ≥ $5, 20-day average dollar volume ≥ $20M, ≥ 260 bars of history |
| Benchmark | SPY (buy & hold, same window); VIX for market context |

### Survivorship and point-in-time bias (disclosed on every report card)

Membership is rebuilt from Wikipedia's "Selected changes" log. It is a good but not exhaustive record. The share of
each year's actual members for which price data exists:

| Year | 2005 | 2008 | 2011 | 2014 | 2017 | 2020 | 2023 |
|---|---|---|---|---|---|---|---|
| Coverage | 61% | 66% | 68% | 75% | 83% | 90% | 99% |

The missing members are mostly companies that were acquired, went bankrupt or were delisted, so **early-period
results are biased upward**. This bias makes strategies look *better*, not worse, so it cannot explain the
rejections below. The validation (2019–2023) and holdout (2024–2026) windows have 90–99% coverage.

## 2. Execution and cost model

* Signals use the daily **close** of bar t; entry is at the **open** of bar t+1. If that open is already beyond the stop
  or target, the trade is skipped.
* Exits in priority order: gap through stop (fill at the open), stop, gap through target, target, time exit at the close.
  If stop and target are touched in the same bar, the **stop is assumed first**.
* Costs per side: half-spread `max(1bp, 12/√ADV$M)` + slippage `0.05 × daily vol` + 0.3 bp fees on sells; stop exits pay
  2× slippage. Typical round trip on S&P 500 names: 0.03–0.10R.
* Portfolio simulation: 0.5% risk per trade, ≤ 10 positions, ≤ 15% per position, ≤ 100% gross exposure, ≤ 1% of ADV.

Lookahead is prevented by construction and **tested**. Features, signals and ML scores are identical whether or not
future bars exist (`tests/test_lookahead.py`).

## 3. Protocol

1. **Chronological splits.** Train 2005–2018 · Validation 2019–2023 · **Final holdout 2024-01-01 → 2026-12-01**.
   25-business-day embargo; a trade belongs to a window only if it both enters and exits inside it (purging).
2. **Holdout lock.** Research code only ever receives data truncated before 2024-01-01. Full data is reachable only through
   `HoldoutGuard.evaluate()`. It allows **one evaluation per configuration hash** (strategy + params + costs + splits +
   universe), records the access *before* running, and logs every attempt (granted or denied) in `holdout_access`.
   Visible in the UI under Strategy Lab → Holdout access log.
3. **Trial registry.** All 100 configurations (12 strategies × small grids) are logged with train-window stats. This count
   drives the multiple-testing correction.
4. **Selection on train only**, with a plateau-smoothed objective: the mean expectancy of a configuration and its grid
   neighbours, minimum 50 trades. Validation data is never used to choose.
5. **Walk-forward.** Yearly anchored re-selection 2011–2023 on purged + embargoed training data; out-of-sample results
   reported separately.
6. **Robustness on the chosen config:** bootstrap CIs (moving-block) on expectancy and trade Sharpe; Monte Carlo trade-order
   reshuffles (drawdown distribution); regimes (bull-quiet, bull-volatile, bear, chop) plus named episodes (2008, 2011,
   2015–16, 2018 Q4, 2020 crash, 2022 bear, bull years); sectors; years; parameter-sensitivity heatmap.
7. **Benchmarks:** SPY buy & hold and **100 random-entry runs** with identical exits, universe and period.
8. **Gates** (strict defaults, all configurable in `config/default.yaml`):

| Gate | Requirement |
|---|---|
| enough_trades | ≥ 100 validation trades |
| positive_expectancy | ≥ +0.05R net per trade (validation) |
| expectancy_ci_above_zero | 95% bootstrap lower bound > 0 |
| deflated_sharpe | ≥ 0.95, with N = all configurations ever tried |
| max_drawdown | ≤ 25% (validation portfolio) |
| regime_consistency | positive in ≥ 50% of regimes with ≥ 30 trades; none below −0.25R |
| sector_breadth | positive in ≥ 50% of sectors with ≥ 20 trades |
| parameter_stability | ≥ 60% of grid positive; neighbours ≥ 50% of chosen |
| beats_random_entries | p < 0.05 vs 100 random-entry runs |
| beats_spy_risk_adjusted | portfolio Sharpe > SPY Sharpe |
| holdout_enough_trades | ≥ 30 holdout trades |
| holdout_consistent | holdout expectancy > 0 and ≥ 50% of validation |

A strategy is ACCEPTED only if every gate passes. Strategies that fail validation still get their single holdout
evaluation, labelled "informational only". A holdout result can never promote a failed strategy.

## 4. Results (run `20261202-043911-5a830e`, all costs included)

Validation = 2019–2023 with the train-selected parameters fixed. Holdout = 2024-01-01 → 2026-12-01, evaluated once.
SPY Sharpe: 0.80 (validation), 1.11 (holdout).

| Strategy | Val trades | Val exp. (R) | 95% CI low | Val Sharpe | Random mean (p) | DSR | Holdout trades | Holdout exp. (R) | Holdout Sharpe | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| ML cross-sectional ranker | 10,189 | **+0.042** | **+0.015** | 0.12 | +0.030 (0.15) | 0.02 | 3,801 | **+0.065** | 0.78 | REJECTED |
| Volume-confirmed base breakout | 1,188 | +0.065 | −0.029 | 0.71 | +0.078 (0.74) | 0.02 | 718 | +0.067 | −0.24 | REJECTED |
| Trend-following breakout | 7,785 | +0.043 | +0.005 | 0.21 | +0.095 (1.00) | 0.04 | 5,081 | +0.018 | −0.28 | REJECTED |
| Bollinger + RSI reversion | 2,024 | +0.041 | −0.017 | −0.04 | +0.029 (0.23) | 0.03 | 1,277 | +0.046 | 0.15 | REJECTED |
| Market-wide oversold bounce | 3,415 | +0.034 | −0.020 | −0.08 | +0.012 (0.06) | 0.20 | 2,430 | +0.114 | 0.20 | REJECTED |
| Momentum / relative strength | 4,211 | +0.025 | −0.019 | 0.43 | +0.099 (1.00) | 0.04 | 2,693 | +0.043 | 0.41 | REJECTED |
| Pullback in uptrend (RSI-2) | 10,501 | +0.015 | −0.017 | 0.26 | +0.030 (0.93) | 0.03 | 7,145 | +0.066 | −0.22 | REJECTED |
| Short-term reversal | 10,000 | +0.001 | −0.014 | 0.02 | −0.001 (0.37) | 0.00 | 6,314 | −0.002 | 0.14 | REJECTED |
| Z-score reversion | 11,256 | −0.005 | −0.025 | 0.20 | +0.012 (1.00) | 0.01 | 6,932 | +0.039 | −0.12 | REJECTED |
| NR7 volatility contraction | 11,625 | −0.017 | −0.037 | 0.32 | +0.029 (1.00) | 0.04 | 7,247 | +0.020 | −0.12 | REJECTED |
| Gap-and-go | 261 | −0.018 | −0.156 | −0.01 | +0.022 (0.74) | 0.00 | 226 | +0.079 | 0.64 | REJECTED |
| Gap-down fill | 4,093 | −0.069 | −0.102 | −0.23 | +0.006 (1.00) | 0.00 | 3,180 | +0.000 | 0.30 | REJECTED |

### What this means

* **Every strategy failed at least four gates.** All 12 failed the deflated Sharpe gate, beating random entries, and
  beating SPY risk-adjusted.
* **The random baseline is the most telling result.** Buying S&P 500 stocks on *random* days with the same ATR stops,
  R-targets and holding periods earned +0.01R to +0.10R per trade in 2019–2023. Most strategies' "edge" is simply being
  long stocks in a rising market, which random entries capture just as well.
* **The ML ranker was the strongest candidate.** It has positive expectancy with a confidence interval above zero, positive
  expectancy in all four regimes, the best walk-forward result (+0.079R over 18,868 out-of-sample trades; +0.075R in
  2019–2023), and it held up on the holdout (+0.065R, portfolio Sharpe 0.78, max DD 10%). It still fails:
  * its edge over random entries is not statistically significant (p = 0.15);
  * the validation portfolio drew down 29% with a Sharpe of 0.12, versus 0.80 for SPY;
  * net expectancy (+0.042R) is just under the +0.05R bar;
  * the deflated Sharpe is 0.02: given 100 configurations tried, its train Sharpe (0.31) is well below the 0.88 expected
    from luck alone.

  It is the only idea worth further research (see the recommendations in the final report).
* **Holdout ≠ validation for several strategies** (e.g. market-oversold +0.034 → +0.114R; gap-and-go −0.018 → +0.079R).
  With a few thousand trades, swings of ±0.05R are within noise. That is exactly why a single good period is not
  accepted as evidence.
* The deflated Sharpe uses N = 100 configurations across all strategies. Even a single strategy tested alone would have
  failed on the random-entry and SPY gates.

## 5. Confidence model

* LightGBM classifier for P(target before stop), isotonic-calibrated, purged yearly walk-forward (2011–2023), 187,139
  out-of-sample trades.
* Out-of-sample: Brier 0.0842 vs 0.0868 for per-strategy base rates (**skill +0.030**), AUC 0.78, calibration error 0.009.
  The calibration plot is in the UI (Confidence page) and in `reports/confidence_model.md`.
* One-shot holdout (47,044 trades): Brier skill **+0.047**, AUC 0.80, calibration error 0.021.
* **Decision: fall back to per-strategy base rates.** The model is informative and well calibrated, but the trades its
  probabilities approve through the EV gate did worse (35 trades, −0.29R) than all trades (+0.032R). A better-calibrated
  probability does not produce better trade selection here, so the platform says so and does not use it.
* **Important finding about the EV formula.** Only ~11% of trades reach their target before the stop; most end with a time
  exit, often slightly positive. The specified gate `p·R − (1−p) − costs` counts every time exit as a full −1R loss, so it
  rejects almost everything for these strategies. This is conservative (safe), and kept as specified. A three-outcome EV
  (target / stop / time exit) is listed as a next step.

## 6. Reproducing

```bash
make research
```

This runs `swingdesk data`, `swingdesk research` and `swingdesk confidence` (~30 minutes on 4 cores).
Re-running the same configurations reuses the stored holdout results: the guard refuses a second evaluation and logs the
attempt. Changing parameters, costs or splits creates new configurations. They get counted in the trial registry and
flagged on the report cards as additional holdout evaluations for that strategy family.

---

# Round 2 (pre-registered in `docs/RESEARCH_LOG.md` before any results)

## New data

| Source | What | Point-in-time handling |
|---|---|---|
| SEC EDGAR XBRL frames (`data.sec.gov`) | annual net income, operating income, gross profit, revenue; quarterly equity, assets, shares outstanding, 2009+ | annual figures usable 90 days after fiscal year end; balance sheet 60 days after the quarter; share counts 10 days after their as-of date |
| Yahoo split history + non-dividend-adjusted closes | correct market caps | market cap = split-adjusted close × reported shares converted for any later splits. A first version mixed adjusted prices with reported share counts and overstated "cheapness" for companies that later split, a lookahead bias. A sanity check caught it before any results were produced; it was fixed and tested against known values (Apple, JPMorgan, Microsoft, Nvidia, GE in mid-2019). |
| Yahoo earnings dates with EPS surprise | 2002+ | information usable from the reaction session: the same day if released before 09:30 ET, otherwise the next session (tested) |

Fundamentals cover 453 of the 512 S&P 500 members that have an SEC CIK in the constituent tables (roughly 70–85% of
eligible stocks each year). Removed members without a CIK have no fundamentals; frames return the last-filed value,
so later restatements leak in slightly. Both are disclosed on the report cards.

## New engine: monthly ranked portfolios

At each month-end close, rank eligible stocks and hold the top N from the next open; turnover pays the same
spread + slippage model; cash earns 0%. Tested: a new holding cannot earn the overnight gap before it was bought;
scores are causal; costs are charged once per trade; alpha/beta regression recovers known values.

Benchmarks: SPY, the equal-weight portfolio of every eligible stock (the "average stock"), and 100 random
portfolios of the same size and rebalancing. Gates are in `docs/RESEARCH_LOG.md`.

## Round 2–3 results (all costs included)

| Strategy | Engine | Validation 2019–2023 | Holdout 2024–2026 | Status |
|---|---|---|---|---|
| Momentum 12-1 | monthly portfolio | CAGR 0.5%, Sharpe 0.11, alpha −4.6%/yr | CAGR 12.1%, Sharpe 0.66 | REJECTED |
| Value + quality | monthly portfolio | CAGR 8.5%, Sharpe 0.56, alpha +0.8% (t 0.13) | CAGR 16.4%, Sharpe 1.11 | REJECTED |
| Value + quality + momentum | monthly portfolio | CAGR 5.3%, Sharpe 0.44 | CAGR 15.9%, Sharpe 1.21 | REJECTED |
| ML ranker v2 | monthly portfolio | CAGR 8.3%, Sharpe 0.50 | CAGR 8.0%, Sharpe 0.55 | REJECTED |
| Earnings drift | swing (event) | +0.108R/trade, CI [+0.04, +0.18] | +0.112R/trade | REJECTED → **paper candidate** (round 3) |
| *SPY buy & hold* | | *CAGR 15.6%, Sharpe 0.80* | *CAGR 17.7%, Sharpe 1.09* | |
| *Equal-weight universe* | | *CAGR 12.1%, Sharpe 0.62* | *CAGR 13.8%, Sharpe 0.99* | |

Report cards: `reports/<strategy>.md`. Full narrative, observations and the round-3 market-relative analysis:
`docs/RESEARCH_LOG.md`. Leverage experiment: `reports/leverage_experiment.md`.
