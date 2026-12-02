import os
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """Every test gets its own SWINGDESK_HOME (DBs, cache, logs) and no real credentials."""
    monkeypatch.setenv("SWINGDESK_HOME", str(tmp_path / "home"))
    for k in list(os.environ):
        if k.startswith(("ALPACA_", "TELEGRAM_", "SMTP_")) or k == "SWINGDESK_PROXY_CREDENTIALS":
            monkeypatch.delenv(k, raising=False)
    from swingdesk import config, db
    from swingdesk.data import providers

    def _no_network(*a, **k):
        raise RuntimeError("market-data network access is disabled in tests")

    monkeypatch.setattr(providers.YFinanceProvider, "daily_bars", _no_network)
    monkeypatch.setattr(providers.YFinanceProvider, "earnings_dates", lambda self, s: [])
    monkeypatch.setattr(providers.AlpacaDataProvider, "daily_bars", _no_network)
    monkeypatch.setattr(config, "USER_CONFIG", tmp_path / "user.yaml")
    config.get_settings(reload=True)
    db.reset_engines()
    yield
    db.reset_engines()
    config._cached = None


def make_synthetic_dataset(n_symbols: int = 12, start: str = "2004-01-01", end: str = "2026-06-30"):
    from swingdesk.backtest.runner import Dataset
    from swingdesk.data.providers import synthetic_bars
    from swingdesk.data.universe import Universe

    spy = synthetic_bars("SPY", start, end, seed=1, drift=0.0004, vol=0.011)
    bars = {}
    intervals = {}
    for i in range(n_symbols):
        sym = f"SYN{i:02d}"
        df = synthetic_bars(sym, start, end, seed=100 + i)
        df["volume"] = df["volume"] * 50  # ensure liquidity filter passes
        bars[sym] = df
        intervals[sym] = [(pd.Timestamp(start), pd.Timestamp("2100-01-01"))]
    univ = Universe(intervals=intervals, sectors={s: ["Tech", "Health", "Energy"][i % 3] for i, s in enumerate(bars)},
                    current=list(bars), notes=["synthetic test universe"])
    return Dataset(bars, univ, spy, None, 5.0, 1e6, 260)


@pytest.fixture
def synth():
    return make_synthetic_dataset
