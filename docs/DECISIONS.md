# Engineering decisions

Every non-obvious choice made while building SwingDesk, with the reasoning. Where the brief was
ambiguous, the safer option was chosen.

## Stack and structure

| # | Decision | Why |
|---|---|---|
| D1 | **Custom vectorized/event backtester instead of vectorbt.** | Swing trades with ATR/structure stops, R-targets, time exits, gap-through-stop fills, "stop first if both touched" and per-signal cost estimates are clearer and easier to audit in ~150 lines than in vectorbt's portfolio abstraction. It also keeps the dependency tree light. Lookahead is tested directly (`tests/test_lookahead.py`). |
| D2 | **Python 3.11+ (developed on 3.13), FastAPI, SQLAlchemy 2, SQLite, APScheduler 3, LightGBM, React 18 + Vite 6 + Tailwind 4.1 + Recharts.** | As specified. Tailwind 4.0.0 had a build bug with `@utility`; pinned to 4.1.11. |
| D3 | **Two SQLite databases: `var/swingdesk.db` (real) and `var/demo.db` (demo).** | Demo activity can never contaminate the real journal, trial registry or holdout log. |
| D4 | **Config = `config/default.yaml` + git-ignored `config/user.yaml`, validated by pydantic, plus code-level `HARD_LIMITS`.** | The UI writes only overrides. Hard ceilings (1% risk/trade, quarter Kelly, 8% heat, 5%/10% daily/weekly loss, live caps) live in code and are re-clamped inside the risk engine even if the config object were tampered with (tested). |
| D5 | **Secrets only from environment/.env; structured JSON logs with redaction of env secrets, Alpaca headers and Telegram tokens.** | As specified. `.env`, `config/user.yaml`, `var/` are git-ignored. |
| D6 | **Cloud-sandbox credentials:** `SWINGDESK_PROXY_CREDENTIALS=1` makes the Alpaca clients send placeholder headers that a network proxy replaces. | Needed in the build environment, where keys are injected by a proxy and never visible to the process. On a normal machine, set keys in `.env`. |

## Data

| # | Decision | Why |
|---|---|---|
| D7 | **Default data provider: yfinance (split- and dividend-adjusted daily bars); Alpaca as fallback and for delisted names.** | yfinance has 20+ years of history for free. Alpaca's history covers 2016+ and still serves some delisted symbols. It filled 77 of the 201 members yfinance could not, which reduces survivorship bias. |
| D8 | **Full re-download on refresh, not append.** | Adjusted prices are restated after every dividend/split; appending would mix adjustment bases. |
| D9 | **Point-in-time S&P 500 universe reconstructed from Wikipedia** (constituents snapshots 2026-08 and 2026-12, plus the "Selected changes" table from revision 1368675864, the last revision that contained it). | This is the best free source. Saved as CSVs in `backend/swingdesk/data/reference/` so research is reproducible offline. Limitations (incomplete change log, delisted names without data, ticker renames) are quantified per run and printed on every report card. Changes between the two 2026 snapshots are assigned 2026-10-01. |
| D10 | **Universe filters: price ≥ $5, 20-day average dollar volume ≥ $20M, ≥ 260 bars of history, member on the signal date.** | Liquidity floor from the brief; history requirement because 200-day averages need it. |
| D11 | **Benchmark calendar = SPY's trading days**; symbols are aligned to it. | Avoids off-calendar prints. |

## Strategies

| # | Decision | Why |
|---|---|---|
| D12 | **Long-only.** | Short selling adds borrow cost and availability, hard-to-borrow risk and uptick rules that free data cannot model honestly. Recorded as a known limitation. |
| D13 | **Signal on the daily close, entry at the next open; skip the trade if the open is already beyond the stop or target.** | It is realistic, and a bracket order there would be meaningless. |
| D14 | **Stop-first when stop and target are touched in the same bar; gaps through the stop fill at the open with 2× slippage.** | Conservative and realistic for daily bars. |
| D15 | **12 strategies, ≤ 3 tuned parameters each, coarse grids (100 configurations total).** | Few parameters and plateau-based selection resist overfitting. The original 8 cover the brief's families. **4 more research-backed ones were added at the user's request (ML ranker, short-term reversal, market-oversold, NR7) BEFORE the first real validation run, so all 12 were pre-registered.** |
| D16 | **ML ranker = LightGBM regressor with fixed hyperparameters, retrained yearly on labels realized ≥ 25 business days before the year.** | The brief allowed "more sophisticated" strategies if they actually work better. Hyperparameters are not tuned, to avoid a hidden second layer of overfitting. A test proves past-year scores don't change when future data is added. In the holdout years it keeps retraining yearly on past data only, as it would live. |
| D17 | **One open trade per symbol per strategy.** | Prevents stacking the same idea. |

## Validation (anti-overfitting)

| # | Decision | Why |
|---|---|---|
| D18 | **Splits: train 2005–2018, validation 2019–2023, holdout 2024-01-01 → latest (~3 years). Embargo 25 business days.** | Train contains 2008, 2011 and 2015–16; validation contains the 2020 crash and the 2022 bear market; the holdout is untouched recent data. The embargo exceeds the longest holding period (25 days). |
| D19 | **The holdout is physically absent from research memory**: research loads data truncated at the holdout start; only `HoldoutGuard.evaluate()` loads full data. It allows one evaluation per config hash (strategy, params, costs, splits, universe), records the grant *before* running (a crash still uses up the shot) and logs every attempt. | The brief demanded a locked holdout with logged access. Changing costs or splits creates a new hash, but those accesses are counted per strategy family and shown on report cards. |
| D20 | **Selection uses train only; validation is evaluated once for the chosen configuration.** Plateau-smoothed objective: mean expectancy of the config and its grid neighbours, minimum 50 trades. | Validation is used to judge, not to choose. |
| D21 | **Walk-forward (yearly, anchored, purged + embargoed) is reported in addition to the fixed-config validation.** | It shows parameter stability and true out-of-sample performance under re-selection. |
| D22 | **Holdout evaluated for every strategy, including ones that failed validation, but labelled "informational only".** A failed strategy can never be promoted by its holdout. | It gives honest evidence about whether validation was right, and spends each configuration's single shot so it cannot be re-tested quietly. |
| D23 | **Deflated Sharpe uses the train-window portfolio Sharpe of the selected config, with N = all distinct configurations ever tried (all strategies) and the variance of their Sharpe ratios.** | Selection happened on train, so that is where the multiple-testing penalty belongs. N counts every strategy, not just one, which is the strict choice. |
| D24 | **Cost model per side: half-spread = max(1 bp, 12/√ADV$M) + slippage = 0.05 × daily vol + 0.3 bp fees on sells; stop exits get 2× slippage; commission $0 (Alpaca).** | Scales with liquidity and volatility as the brief requires. On S&P 500 names this is ~5–15 bp per side, conservative for retail size. |
| D25 | **Portfolio simulation: 0.5% risk per trade, max 10 positions, 15% max position, ≤ 100% gross exposure (cash account), ≤ 1% ADV participation, same-day ties broken by a deterministic hash.** | Alphabetical tie-breaking would bias toward A-tickers. An early version allowed ~101% exposure; fixed before any real run. |
| D26 | **Random baseline: same universe, period, stop ATR multiple, R-target and max hold; entries drawn uniformly over eligible stock-days at the strategy's frequency; 100 runs; p-value = share of runs ≥ strategy.** | "Same exits", as the brief specified. |
| D27 | **SPY benchmark compares risk-adjusted return (Sharpe) over the same window.** | A strategy that uses part of the capital should not be compared on raw CAGR alone. Both are shown. |
| D28 | **Strict default gates** (see `config/default.yaml`): ≥ 100 validation trades, expectancy ≥ +0.05R, bootstrap CI > 0, DSR ≥ 0.95, max DD ≤ 25%, regime and sector consistency, sensitivity plateau, random p < 0.05, Sharpe > SPY; holdout ≥ 30 trades, > 0 and ≥ 50% of validation expectancy. | "Strict defaults" per the brief. All are configurable. |
| D29 | **Debug runs used a scratch DB with the holdout disabled.** A smoke test at default parameters showed pre-holdout aggregates for the first 8 strategies before the pipeline was finished. No strategy rule or parameter grid was changed after that; the 4 new strategies came from the user's request, not from those numbers. | Full disclosure of every look at the data. |

## Confidence layer

| # | Decision | Why |
|---|---|---|
| D30 | **Label = target hit before stop (time exits count as misses). Features = 17 stock features, 6 market features, R-multiple, stop distance in ATR, strategy one-hot.** | It matches the EV formula's binary win/lose model and is conservative for time exits. |
| D31 | **Evaluation: yearly purged walk-forward. In each fold the most recent 20% of training (purged) fits an isotonic calibrator. Baseline = per-strategy hit rate from the same training data.** | It is purged and calibrated, as the brief requires, and compared with plain strategy statistics. |
| D32 | **Model is used only if out-of-sample Brier skill > 0, calibration error < 0.05, and model-approved trades are at least as good as base-rate-approved and all trades.** Otherwise the platform falls back to per-strategy hit rates and says so in the UI. | Required fallback. |
| D33 | **The final model is fitted on all pre-holdout trades; the holdout is evaluated once through the same guard.** | Same discipline as the strategies. |

## Risk, sizing, execution

| # | Decision | Why |
|---|---|---|
| D34 | **Sizing = equity × min(base risk × confidence scale, quarter Kelly, hard cap) / (entry − stop)**, where confidence scale = clip(p / 0.5, 0.75, 1.25). Then caps for position %, buying power, gross exposure, 1% of ADV, and the live capital cap. Heat and sector limits shrink the position to fit, or reject it. | "Scaled modestly by confidence, capped by fractional Kelly." |
| D35 | **Correlation check: 60-day return correlation > 0.80 with any held symbol rejects.** | Avoids hidden concentration. |
| D36 | **Earnings: reject if an earnings date falls within the max holding period (in calendar days) plus a 5-day buffer.** yfinance earnings dates are cached for 3 days. Not applied in backtests. | Historical earnings calendars for ~850 tickers are not reliably free. Backtests therefore include earnings gap risk, which is conservative for long trades with stops. |
| D37 | **Bracket orders use market entry + GTC stop + GTC take-profit.** | A DAY bracket's legs expire at the close and would leave positions unprotected overnight. |
| D38 | **Idempotency via deterministic `client_order_id = sd-YYYYMMDD-strategy-SYMBOL`;** the broker is queried before every submit and duplicate-id errors count as success. | Safe across crashes and restarts (tested). |
| D39 | **Kill switch cancels pending entry orders and halts new trades but keeps protective stops; "flatten" is an explicit extra option.** | Cancelling every order (as a naive "cancel all" does) would remove broker-side stops and leave positions unprotected. This is safer than the literal reading of the brief and is documented in the UI. |
| D40 | **Reconciliation treats the broker as the source of truth.** It updates the journal from fills, places a GTC protective stop on any position without one (alerting critical), and flags orphan positions. It runs on start and every 15 minutes in market hours. | Covers restarts, API failures, partial fills and external interference. |
| D41 | **Submit runs at 09:20 ET only if the latest scan is from the previous session (1–4 days old) and the market opens today.** | Prevents stale or holiday orders. |
| D42 | **The mock broker is used for demo mode and for PAPER without Alpaca keys.** It fills with the same rules as the backtester (5 bp slippage by default) and persists its state in SQLite. | The platform works end to end with no keys. |
| D43 | **LIVE_RESTRICTED requires ALL of:** an ACCEPTED strategy (validation + holdout), ≥ 60 paper days (hard floor in config validation), drift within ±0.25R and slippage ≤ 15 bp over ≥ 20 paired trades, `live.enabled: true`, the exact typed phrase, live keys and a non-empty whitelist. Any loss-limit, capital-cap, order-count or whitelist breach drops to ALERTS_ONLY and alerts. Live hosts were deliberately not allowed in the build sandbox. | As specified. |
| D44 | **Strategy status: users can always reject; they can only accept a strategy whose gates and holdout passed.** | The human can be more conservative than the gates, never less. |

## Demo mode

| # | Decision | Why |
|---|---|---|
| D45 | **Demo = 26 synthetic tickers + mock broker. On first launch it replays 120 trading days through the real PAPER loop. Three strategies are marked "ACCEPTED (demo)" so the workflow is visible.** Banners say "DEMO · synthetic data", and the real research verdict stays visible above the demo. | It works with no keys or downloads. It never pretends synthetic results are real. |

## UI

| # | Decision | Why |
|---|---|---|
| D46 | **The FastAPI server serves the built SPA, so `make run` is a single process on port 8000.** | One command, as the brief asks. `make dev` gives hot reload. |
| D47 | **Always-visible sticky mode banner with the kill switch; jargon tooltips from a server-side glossary (hover, focus or tap).** | As specified, and usable on mobile. |

## Findings that shaped decisions after the real run

| # | Decision | Why |
|---|---|---|
| D48 | **Kept the specified EV gate `p·R − (1−p) − costs` unchanged**, even though only ~11% of trades hit their target first and most end by time exit (often slightly positive), which makes the gate very strict. | Changing a gate after seeing results would be tuning on outcomes. The strict formula errs toward *not* trading. A three-outcome EV is listed as a future, separately validated option. |
| D49 | **Confidence model not used (fallback to strategy base rates)** although its Brier skill is positive out of sample and on the holdout. | The predefined rule (D32) requires it to also improve trade selection, which it did not (35 approved trades at −0.29R). |
| D50 | **The research outputs (reports/*.json, *.md) are committed; raw data, trade parquet files and databases are not.** | Report cards are the deliverable and are small. Data is reproducible with `make research`. |
| D51 | **Round-2 data: SEC EDGAR frames for fundamentals; market cap = split-adjusted close × reported shares converted for later splits.** | Free and point-in-time capable. Mixing dividend/split-adjusted prices with reported share counts overstated cheapness for companies that later split (a lookahead bias); this was caught in a sanity check before any results and is tested. |
| D52 | **A separate monthly ranked-portfolio engine with alpha-based gates** (Newey-West t ≥ 1.96 vs SPY, beat SPY and equal-weight Sharpe, random portfolios, DSR, drawdown ≤ SPY + 10pp, year consistency, stability). | Momentum and value are portfolio strategies, not stop/target trades. Alpha separates skill from market exposure. |
| D53 | **The earnings-drift market-relative re-test (R3-1) was pre-registered after seeing round 2, disclosed as post-hoc, run on train + validation only, with no new configurations.** | The R-based random comparison may be biased against event entries (inflated post-earnings ATR). The holdout could not be reused. |
| D54 | **PAPER_CANDIDATE status:** PAPER only, half risk, empirical-expectancy gate, never alerts in ALERTS_ONLY, never LIVE or the live gate. | It allows forward testing (the only genuinely new evidence) without weakening any real-money rule. |
