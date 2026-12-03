# SwingDesk

A personal swing-trading research and execution platform. It researches and validates strategies (holding days to
weeks) with strict anti-overfitting rules, scores live signals with a calibrated confidence, and acts only on trades
whose expected value clears your threshold. Positions are sized to your account and confidence, and every order passes
through hard risk limits. It runs in three modes: **Alerts only**, **Paper** and **Live (restricted)**.

> **Current verdict on real data (2005–2026, point-in-time S&P 500, costs included): none of the 17 strategy families
> (128 configurations, including SEC-fundamentals value/quality, momentum, earnings drift and two ML rankers) passed
> validation.** SwingDesk approves no real trades. One strategy (earnings drift) is a forward-test **paper candidate**:
> it trades only in PAPER mode, at half risk. Details: [`docs/VALIDATION.md`](docs/VALIDATION.md),
> [`docs/RESEARCH_LOG.md`](docs/RESEARCH_LOG.md) and [`reports/`](reports/).

## Quick start

Requirements: Python 3.11+, Node 18+, `make`.

```bash
make setup
```

```bash
make run
```

Then open <http://127.0.0.1:8000>. The first launch opens in **demo mode**: synthetic tickers, a mock broker, and
6 months of simulated paper trading. It needs no keys and no downloads. A setup wizard walks you through broker,
mode and risk level.

Other commands:

| Command | What it does |
|---|---|
| `make test` | full test suite (85 tests: lookahead, holdout guard, sizing, risk limits, execution, live gates, API) |
| `make research` | download data, run the full validation pipeline and train the confidence model (~30 min) |
| `make data` | refresh price history |
| `make kill` / `make unkill` | kill switch from the command line |
| `make dev` | API + Vite dev server with hot reload |
| `.venv/bin/swingdesk --help` | full CLI: `scan`, `submit`, `reconcile`, `status`, `mode`, `kill --flatten`, … |

## Configuration

* **Secrets** go in `.env` (copy `.env.example`): Alpaca paper/live keys, Telegram bot token and chat id, SMTP settings.
  All are optional. Never commit `.env`.
* **Settings** live in `config/default.yaml`. Changes made in the UI go to `config/user.yaml`. Hard safety ceilings are in
  code and cannot be raised from config: 1% risk per trade, quarter Kelly, 8% portfolio heat, live capital cap $25k.
* **Data, databases and logs** go in `var/` (or wherever `SWINGDESK_HOME` points).

## How it works

```
data (yfinance / Alpaca, parquet cache, point-in-time S&P 500)
  → features (causal indicators, market regime, cross-sectional ranks, walk-forward ML scores)
  → strategies (12 plugins: entry, ATR/structure stop, R-target, max hold)
  → backtest (next-open entries, stop-first, gap fills, spread + vol/liquidity slippage)
  → validation (train/validation/locked holdout, purged walk-forward, trial registry, deflated Sharpe,
                bootstrap, Monte Carlo, regimes, sectors, sensitivity, SPY + random baselines, gates → report card)
  → confidence (calibrated P(target before stop), with fallback to strategy stats)
  → risk & sizing (hard limits, quarter-Kelly cap, heat/sector/correlation/earnings/liquidity, loss halts)
  → execution (broker-side bracket orders, idempotent, reconciliation, kill switch, modes, live gates)
  → alerts (in-app, Telegram, email) · scheduler · API · web UI
```

### Modes

| Mode | Behaviour |
|---|---|
| **ALERTS_ONLY** (default) | Signals with entry, stop, target, suggested size and reasoning are sent as alerts. No orders. |
| **PAPER** | Bracket orders on the Alpaca paper account (or the built-in mock broker without keys). Every fill is journaled and compared with the backtest (drift page). |
| **LIVE_RESTRICTED** | Real money with a capital cap, symbol whitelist and orders-per-day cap. Unlocks only when **all** of these hold: a strategy passed every gate including the holdout; 60+ paper days with results within tolerance of the backtest; `live.enabled: true`; the confirmation phrase is typed in the UI; live keys are set. Any limit breach drops back to ALERTS_ONLY and alerts you. |

### Daily schedule (US/Eastern, weekdays)

| Time | Job |
|---|---|
| 16:40 | Refresh data → reconcile → equity snapshot → time exits → scan → alerts |
| 09:20 | Submit bracket orders for approved signals (PAPER/LIVE; only if the scan is from the previous session) |
| 15:45 | Close positions past their max holding period |
| every 15 min, 9:00–16:59 | Reconcile with the broker; check loss limits |

The scheduler runs inside `make run`, so the platform only trades while it is running. Broker-side stops protect open
positions even when it is off.

## What this can and cannot promise

**It can:**

* Test trading ideas honestly. It uses realistic costs, data that was knowable at the time, a locked holdout, a count of
  every variant tried, and comparison with SPY and random entries.
* Tell you plainly when an idea has no edge. That is the current result for all 12 strategies.
* Enforce risk rules you set, which no model can override.
* Keep a stop-loss order at the broker for every position, so a crash or a closed laptop doesn't leave it unprotected.
* Show you why it made each decision.

**It cannot:**

* **Promise profits.** A strategy that passes every test can still lose money. Markets change, and backtests are always
  optimistic about execution.
* Remove survivorship bias completely. Free data lacks many delisted companies, especially before 2015. This is disclosed
  on every report card.
* Model every real-world risk: trading halts, extreme gaps, broker outages, borrow (it is long-only) or taxes.
* Run while it is off. Scheduled scans and orders need the app running; stops at the broker do not.
* Replace your judgment. It is a research and execution tool, not financial advice.

## Repository layout

```
backend/swingdesk/   data, features, strategies, backtest, validation, models, risk, execution, alerts, api, scheduler, cli
backend/tests/       pytest suite
frontend/            React + Vite + Tailwind UI (built into frontend/dist and served by the API)
config/              default.yaml (user.yaml is created by the UI)
reports/             strategy report cards (.md/.json), confidence model report, index.json
docs/                DECISIONS.md, VALIDATION.md, FINAL_REPORT.md
```
