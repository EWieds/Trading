"""Performance statistics for trade lists and equity curves."""
from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def max_drawdown(equity: pd.Series | np.ndarray) -> float:
    e = np.asarray(equity, dtype=float)
    if len(e) == 0:
        return 0.0
    peak = np.maximum.accumulate(e)
    return float(np.max(1 - e / peak))


def sharpe(returns: pd.Series | np.ndarray, periods: int = TRADING_DAYS) -> float:
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 2 or np.std(r, ddof=1) == 0:
        return 0.0
    return float(np.mean(r) / np.std(r, ddof=1) * np.sqrt(periods))


def trade_stats(trades: pd.DataFrame, col: str = "r_net") -> dict:
    if trades is None or trades.empty:
        return {"n_trades": 0, "expectancy_r": None, "win_rate": None, "profit_factor": None,
                "avg_win_r": None, "avg_loss_r": None, "avg_bars": None, "hit_target_rate": None,
                "avg_cost_r": None, "trade_sharpe": None}
    r = trades[col].to_numpy(dtype=float)
    wins, losses = r[r > 0], r[r <= 0]
    pf = float(wins.sum() / -losses.sum()) if losses.sum() < 0 else None
    return {
        "n_trades": int(len(r)),
        "expectancy_r": float(r.mean()),
        "median_r": float(np.median(r)),
        "std_r": float(r.std(ddof=1)) if len(r) > 1 else 0.0,
        "win_rate": float((r > 0).mean()),
        "profit_factor": pf,
        "avg_win_r": float(wins.mean()) if len(wins) else None,
        "avg_loss_r": float(losses.mean()) if len(losses) else None,
        "avg_bars": float(trades["bars_held"].mean()) if "bars_held" in trades else None,
        "hit_target_rate": float(trades["hit_target"].mean()) if "hit_target" in trades else None,
        "avg_cost_r": float(trades["cost_r"].mean()) if "cost_r" in trades else None,
        "trade_sharpe": float(r.mean() / r.std(ddof=1)) if len(r) > 1 and r.std(ddof=1) > 0 else None,
        "exit_reasons": trades["exit_reason"].value_counts().to_dict() if "exit_reason" in trades else {},
    }


def perf_stats(equity: pd.Series, trades: pd.DataFrame | None = None) -> dict:
    eq = equity.dropna()
    out: dict = {}
    if len(eq) > 1:
        rets = eq.pct_change().dropna()
        years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
        out.update({
            "start": str(eq.index[0].date()), "end": str(eq.index[-1].date()),
            "total_return": float(eq.iloc[-1] / eq.iloc[0] - 1),
            "cagr": float((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) if eq.iloc[-1] > 0 else -1.0,
            "sharpe": sharpe(rets), "max_drawdown": max_drawdown(eq),
            "vol_annual": float(rets.std() * np.sqrt(TRADING_DAYS)),
        })
    if trades is not None and len(trades):
        out.update(trade_stats(trades))
    return out


def buy_and_hold(close: pd.Series, start: str | pd.Timestamp, end: str | pd.Timestamp, equity: float = 100_000) -> dict:
    c = close[(close.index >= pd.Timestamp(start)) & (close.index <= pd.Timestamp(end))]
    eq = equity * c / c.iloc[0]
    return {"equity": eq, "stats": perf_stats(eq)}
