"""Demo mode: synthetic market + mock broker, so the platform works on first launch
with no keys and no downloads. Everything is clearly labelled DEMO.

Seeding replays ~120 synthetic trading days through the real PAPER loop
(scan -> risk -> bracket orders -> mock fills -> reconcile -> journal), so the
demo exercises the same code paths as paper trading.
"""
from __future__ import annotations

import json

import pandas as pd
from sqlalchemy import select

from .backtest.runner import Dataset
from .config import REPO_ROOT, Mode, Settings, get_settings
from .data.providers import synthetic_bars
from .data.universe import Universe
from .db import Signal, StrategyStatus, db_path, get_state, reset_engines, session_scope, set_state
from .logging_setup import get_logger
from .models.confidence import ConfidenceModel
from .strategies import REGISTRY

log = get_logger("demo")
DEMO_SYMBOLS = {
    "ACME": "Industrials", "BOLT": "Information Technology", "CRUX": "Health Care", "DUNE": "Energy",
    "ECHO": "Communication Services", "FERN": "Consumer Staples", "GLOW": "Consumer Discretionary",
    "HALO": "Information Technology", "IRIS": "Health Care", "JADE": "Materials", "KITE": "Industrials",
    "LUMA": "Information Technology", "MOSS": "Utilities", "NOVA": "Energy", "ONYX": "Financials",
    "PIKE": "Financials", "QUIL": "Real Estate", "RUNE": "Consumer Discretionary", "SAGE": "Health Care",
    "TIDE": "Utilities", "UMBR": "Materials", "VALE": "Consumer Staples", "WISP": "Communication Services",
    "XENO": "Information Technology", "YARN": "Consumer Discretionary", "ZEST": "Financials",
}
DEMO_ACCEPTED = ["pullback_uptrend", "trend_breakout", "bollinger_reversion"]
REPLAY_DAYS = 120


def demo_dataset(end: str | None = None) -> Dataset:
    end = end or str(pd.Timestamp.today().normalize().date())
    spy = synthetic_bars("SPY", "2016-01-01", end, seed=1, drift=0.0005, vol=0.010)
    bars, intervals = {}, {}
    for i, sym in enumerate(DEMO_SYMBOLS):
        df = synthetic_bars(sym, "2016-01-01", end, seed=1000 + i, drift=0.0003 + 0.00005 * (i % 5),
                            vol=0.014 + 0.002 * (i % 4))
        df["volume"] *= 60
        bars[sym] = df
        intervals[sym] = [(pd.Timestamp("2016-01-01"), pd.Timestamp("2100-01-01"))]
    univ = Universe(intervals, dict(DEMO_SYMBOLS), list(DEMO_SYMBOLS), ["DEMO: synthetic tickers and prices"])
    return Dataset(bars, univ, spy, None, 5.0, 1e6, 260).prepare()


def demo_model() -> ConfidenceModel:
    rates = {n: 0.45 for n in REGISTRY}
    return ConfidenceModel(strategies=list(REGISTRY), base_rates=rates, use_model=False,
                           reason="DEMO: fixed illustrative hit rates, not a trained model")


def demo_is_seeded() -> bool:
    if not db_path("demo").exists():
        return False
    with session_scope("demo") as s:
        return bool(get_state(s, "demo_seeded", False))


def seed_demo(settings: Settings | None = None, days: int = REPLAY_DAYS, force: bool = False) -> dict:
    from .execution.mock_broker import MockBroker
    from .execution.service import TradingService
    from .execution.signals import candidates_for_dates

    s = settings or get_settings()
    if demo_is_seeded() and not force:
        return {"seeded": False, "reason": "already seeded"}
    if force and db_path("demo").exists():
        reset_engines()
        db_path("demo").unlink()
    ds = demo_dataset()
    real = {}
    idx = REPO_ROOT / "reports" / "index.json"
    if idx.exists():
        real = {x["strategy"]: x for x in json.loads(idx.read_text()).get("strategies", [])}
    with session_scope("demo") as ses:
        for name, cls in REGISTRY.items():
            st = "ACCEPTED" if name in DEMO_ACCEPTED else "REJECTED"
            params = real.get(name, {}).get("params") or dict(cls.default_params)
            ses.add(StrategyStatus(strategy=name, status=st, params=params, gates_passed=st == "ACCEPTED",
                                   holdout_passed=st == "ACCEPTED",
                                   summary={"demo": True, "note": "DEMO status for illustration only; see Strategy Lab for real results"}))
        set_state(ses, "mode", Mode.PAPER.value)
    broker = MockBroker("demo", starting_cash=100_000.0)
    svc = TradingService(s, demo=True, broker=broker, dataset_loader=lambda: ds, model=demo_model())
    cal = ds.calendar
    replay = cal[-days:]
    cands = candidates_for_dates(ds, svc.strategy_configs(), list(replay), svc.costs, svc.model())
    for i, day in enumerate(replay):
        bars = {sym: {k: float(df.loc[day, k]) for k in ("open", "high", "low", "close")}
                for sym, df in ds.bars.items() if day in df.index}
        for ev in broker.process_day(str(day.date()), bars):
            if ev["type"] == "exit_fill":
                svc._set(f"close_fill:{ev['symbol']}", {"price": ev["price"], "reason": ev["reason"], "date": str(day.date())})
        svc.reconcile(ds)
        svc.snapshot_equity(str(day.date()))
        svc.time_exits(day.date())
        svc.scan(asof=day, ds=ds, send_alerts=False, precomputed=cands)
        if i < len(replay) - 1:
            svc.submit()
    with session_scope("demo") as ses:
        # signals from earlier days that were never submitted are history, not "today"
        last = str(replay[-1].date())
        for sig in ses.scalars(select(Signal).where(Signal.signal_date != last, Signal.status.in_(["NEW", "ALERTED"]))):
            sig.status = "EXPIRED"
        set_state(ses, "demo_seeded", True)
        set_state(ses, "onboarding_done", False)
    svc.alerts.send("Welcome to SwingDesk (demo)", "You are looking at DEMO data: synthetic tickers, a mock broker and "
                    "illustrative strategy statuses. Finish onboarding to switch to real data.", "info")
    log.info("demo seeded")
    return {"seeded": True, "days": days}
