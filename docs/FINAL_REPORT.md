# SwingDesk: final report

> **Update (2026-12-03, rounds 2–3):** 5 more pre-registered strategies were tested: monthly momentum, value + quality
> from SEC filings, value + quality + momentum, ML ranker v2, and post-earnings drift. All were rejected; 128
> configurations have now been tried. Post-earnings drift was the most stable signal (+0.11R/trade in validation and
> holdout) but is only +0.05% per trade better than the market once measured market-relative. It is now a **paper-trading
> candidate**: PAPER mode only, half risk, never live. The leverage experiment shows random entries with 2:1 or 3:1
> reward/risk never beat SPY at any leverage, and drawdowns explode as leverage rises. Details: `docs/RESEARCH_LOG.md`.

## Bottom line

**No strategy passed.** All 12 strategies were run through the full anti-overfitting pipeline on 22 years of real,
point-in-time S&P 500 data with realistic costs, and every one was rejected. The platform therefore approves no trades.
The most consistent pattern: **random entries with the same stops and targets did about as well**, and **simply holding
SPY beat every strategy risk-adjusted**, in both validation (Sharpe 0.80) and the final holdout (Sharpe 1.11).

The platform itself is complete and verified: research, validation, confidence, risk, execution in all three modes,
alerts, UI, demo, tests and docs.

## What was built

| Area | What exists | Verified by |
|---|---|---|
| Data | yfinance + Alpaca providers with fallback, parquet cache, point-in-time S&P 500 (854 historical members, 695 with data) | real download; coverage report on every card |
| Backtester | next-open entries, stop-first, gap fills at the open, liquidity/vol-scaled spread + slippage, portfolio sim with exposure/participation caps | `test_lookahead.py` (unit cases for gaps, stop-first, costs) |
| Strategies | 12 plugins: trend breakout, pullback, Bollinger/RSI, z-score, momentum/RS, volume base breakout, gap-and-go, gap-fill, short-term reversal, market-oversold, NR7, **walk-forward LightGBM ranker** | causal-signal tests for all 12, including ML score invariance to future data |
| Validation | locked holdout guard (one shot, logged), trial registry, purged/embargoed walk-forward, deflated Sharpe, block bootstrap, Monte Carlo, regimes/episodes/sectors/years, sensitivity heatmaps, SPY + 100× random baselines, 12 gates, report cards (md + json + UI) | `test_validation_guard.py`, including a full synthetic pipeline run; real run below |
| Confidence | LightGBM + isotonic calibration, purged walk-forward, Brier/AUC/ECE/calibration plot, automatic fallback, one-shot holdout | real run below |
| Risk & sizing | fixed-fractional × modest confidence scale, quarter-Kelly cap, position/sector/heat/positions/correlation/earnings/liquidity/buying-power/ADV limits, daily/weekly loss halts, code-level hard limits re-clamped against tampering | `test_risk_sizing.py` (19 tests) |
| Execution | broker abstraction; Alpaca (paper/live) with GTC brackets, idempotent client ids, retries; persistent mock broker; reconciliation that protects naked positions; time exits; kill switch (keeps stops; optional flatten); restart-safe | `test_execution.py` (18 tests) + **live Alpaca paper run** |
| Modes | ALERTS_ONLY, PAPER, LIVE_RESTRICTED with 7 gate conditions; auto-fallback to ALERTS_ONLY on any breach | tests for every condition, breach fallback |
| Drift | per-trade paper R vs backtester R on the same signal, slippage vs model, tolerance verdict | demo replay (≈0.02R drift) |
| Alerts | in-app, Telegram, SMTP; channel failures isolated; secrets redacted | test |
| UI | onboarding wizard, dashboard, signals with "why", strategy lab + report cards + trial registry + holdout log, confidence page, journal, drift page, settings with safe ranges, always-visible mode banner + kill switch, tooltips, mobile layout, demo mode | Playwright run of all 9 pages at 1366px and 390px: no JS errors, no horizontal overflow |
| Ops | `make setup`, `make run`, `make test`, `make research`, CLI, APScheduler jobs, JSON logs | **fresh clone: `make setup` (36 s) → `make run` → demo served** |

## Strategy results (costs included)

Validation 2019–2023 with parameters chosen on 2005–2018 only; holdout 2024-01-01 → 2026-12-01, evaluated once.

| Strategy | Validation exp. | Holdout exp. | Holdout trades | Main failures |
|---|---|---|---|---|
| ML cross-sectional ranker | +0.042R (CI low +0.015) | **+0.065R** (Sharpe 0.78, DD 10%) | 3,801 | random p = 0.15, Sharpe < SPY, DD 29%, DSR 0.02 |
| Volume base breakout | +0.065R | +0.067R | 718 | CI crosses 0, random, SPY, DSR |
| Trend breakout | +0.043R | +0.018R | 5,081 | random (p = 1.0), SPY, DSR, holdout collapse |
| Bollinger + RSI | +0.041R | +0.046R | 1,277 | CI, DD, random, SPY, DSR |
| Market oversold | +0.034R | +0.114R | 2,430 | CI, random (p = 0.06), SPY, DSR |
| Momentum / RS | +0.025R | +0.043R | 2,693 | CI, random (p = 1.0), SPY, DSR |
| Pullback (RSI-2) | +0.015R | +0.066R | 7,145 | CI, DD, random, SPY, DSR |
| Short-term reversal | +0.001R | −0.002R | 6,314 | nearly everything |
| Z-score reversion | −0.005R | +0.039R | 6,932 | negative validation |
| NR7 | −0.017R | +0.020R | 7,247 | negative validation |
| Gap-and-go | −0.018R | +0.079R | 226 | negative validation, fragile |
| Gap fill | −0.069R | +0.000R | 3,180 | fails 10 of 12 gates |

**Accepted strategies: none.** Since none passed validation, every holdout number above is informational only. Full
detail is in `reports/*.md` and in the Strategy Lab.

**Confidence model:** informative and well calibrated out of sample (Brier skill +0.030 walk-forward, +0.047 holdout;
AUC 0.78–0.80; ECE 0.009–0.021). It is **not used**, because the trades it approves are not better. The platform has
fallen back to per-strategy hit rates and says so.

## End-to-end checks actually run

* Full validation pipeline on real data: 100 configurations, 695 symbols, 100 random-baseline runs per strategy,
  12 one-shot holdout evaluations (26 minutes). Confidence model training, walk-forward evaluation and its holdout.
* **PAPER against your real Alpaca paper account**, in a scratch database: signal → risk engine (sized 13 SPY shares
  ≈ 0.5% risk) → GTC bracket order accepted by Alpaca with stop and target legs → resubmitting the same id returned the
  existing order → reconcile → kill switch cancelled it at Alpaca → journal shows CANCELLED. Nothing filled; the account is
  unchanged.
* Demo: a 120-day synthetic replay through the real PAPER loop (35 bracket trades, 30 closed by stop/target/time,
  drift ≈ 0.02R).
* 85 automated tests pass (lookahead, holdout guard, sizing math, every risk limit, execution, live gates, alerts,
  Alpaca client, API).
* `make setup && make run` from a fresh clone; UI checked in a headless browser on desktop and phone.

## Known limitations

1. **Survivorship bias.** 61–68% of point-in-time members have data before 2012 (99% by 2023). Early results are optimistic.
2. **The Wikipedia change log is "selected", not complete; ticker renames (e.g. FB→META) are not mapped.**
3. **Long-only, daily bars.** No shorts, no intraday stop sequencing beyond "stop first".
4. **Earnings are not filtered in backtests** (they are filtered live via yfinance); there is no historical earnings calendar.
5. **The EV gate formula treats time exits as −1R.** It is very strict for strategies where ~89% of trades exit on time.
6. **Live mode was never exercised against a real-money account**, by design. The gate logic is tested; the live API base
   URL is the same client as paper.
7. **The scheduler needs the app running.** The cloud build sandbox cannot run it for 60 days; run it on your own
   machine or a small always-on server.
8. **Email (SMTP) is untested against a real server** here, because SMTP traffic is blocked in the sandbox. Telegram is
   tested only with mocks.

## Additions beyond the brief

* **Pre-registration discipline.** The 4 extra strategies were added *before* the first real run. Every look at the data,
  including debug runs, is logged in `DECISIONS.md` (D29).
* **Walk-forward ML ranker**, with a test proving its scores can't see the future.
* **Alpaca back-fill of 77 delisted names** to reduce survivorship bias.
* **The holdout grant is recorded before evaluation**, so a crash still uses up the shot.
* **Kill switch that keeps broker-side stops**, with "flatten" as an explicit choice.
* **Reconciliation automatically places a protective stop** on any position the broker holds without one.
* **Strategy status:** you can always reject a strategy but can never accept one that failed its gates.
* **The research verdict stays visible above demo data**, so the demo can't be mistaken for real results.

## Recommended next steps

1. **Don't trade any of these strategies with real money.** Keep ALERTS_ONLY or PAPER for learning only.
2. **Research the ML ranker further, but as new configurations** (they will be counted and flagged). Ideas: rank on
   beta-adjusted or market-neutral residual returns, longer horizons (20–60 days), turnover penalties. Its holdout cannot be
   reused; future gains must come from new out-of-sample time. Paper-trade it in parallel to collect that.
3. **Add a three-outcome EV** (target / stop / time-exit distribution) as an option, and test whether it improves selection
   out of sample.
4. **Get better data if you're serious:** a survivorship-free source (CRSP, Norgate, Sharadar) and historical earnings
   calendars.
5. **Consider market-neutral or hedged variants.** Most of the long-only edge here is market beta, which SPY already provides
   more cheaply.
6. **Run `make run` on an always-on machine** if you want daily scans, alerts and paper results to accumulate.
