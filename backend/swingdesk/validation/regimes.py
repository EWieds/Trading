"""Market-regime labelling (causal, from SPY) and named historical episodes."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..features.indicators import realized_vol, sma

EPISODES = {
    "2008 financial crisis": ("2007-10-09", "2009-03-09"),
    "2011 debt-ceiling selloff": ("2011-07-22", "2011-10-03"),
    "2015-16 chop": ("2015-05-21", "2016-02-11"),
    "2018 Q4 selloff": ("2018-09-20", "2018-12-24"),
    "2020 COVID crash": ("2020-02-19", "2020-04-30"),
    "2022 bear market": ("2022-01-03", "2022-10-12"),
    "Bull year 2013": ("2013-01-01", "2013-12-31"),
    "Bull year 2017": ("2017-01-01", "2017-12-31"),
    "Bull year 2019": ("2019-01-01", "2019-12-31"),
    "Bull year 2021": ("2021-01-01", "2021-12-31"),
    "Bull year 2023": ("2023-01-01", "2023-12-31"),
}

REGIME_HELP = {
    "bull_quiet": "SPY above its 200-day average with annualized 20-day volatility under 18%",
    "bull_volatile": "SPY above its 200-day average but volatility of 18% or more",
    "bear": "SPY below its 200-day average and not range-bound",
    "chop": "SPY's 3-month return within +/-3% (range-bound)",
}


def label_regimes(spy: pd.DataFrame) -> pd.Series:
    c = spy["close"]
    above = c > sma(c, 200)
    r63 = c / c.shift(63) - 1
    vol = realized_vol(c, 20) * np.sqrt(252)
    lab = np.where(r63.abs() < 0.03, "chop",
                   np.where(above & (vol < 0.18), "bull_quiet", np.where(above, "bull_volatile", "bear")))
    out = pd.Series(lab, index=spy.index)
    out[sma(c, 200).isna() | r63.isna()] = "unknown"
    return out


def by_regime(trades: pd.DataFrame, regimes: pd.Series) -> dict:
    if trades is None or trades.empty:
        return {}
    lab = regimes.reindex(trades["signal_date"]).to_numpy()
    out = {}
    for name in ["bull_quiet", "bull_volatile", "bear", "chop"]:
        r = trades["r_net"].to_numpy()[lab == name]
        out[name] = {"n": int(len(r)), "expectancy_r": float(r.mean()) if len(r) else None,
                     "win_rate": float((r > 0).mean()) if len(r) else None, "help": REGIME_HELP[name]}
    return out


def by_episode(trades: pd.DataFrame) -> dict:
    out = {}
    if trades is None or trades.empty:
        return out
    for name, (a, b) in EPISODES.items():
        m = (trades["signal_date"] >= a) & (trades["signal_date"] <= b)
        r = trades.loc[m, "r_net"].to_numpy()
        out[name] = {"n": int(len(r)), "expectancy_r": float(r.mean()) if len(r) else None,
                     "win_rate": float((r > 0).mean()) if len(r) else None}
    return out


def by_group(trades: pd.DataFrame, col: str, min_n: int = 1) -> dict:
    if trades is None or trades.empty or col not in trades:
        return {}
    g = trades.groupby(col)["r_net"].agg(["count", "mean"])
    return {str(k): {"n": int(v["count"]), "expectancy_r": float(v["mean"])} for k, v in g.iterrows() if v["count"] >= min_n}


def by_year(trades: pd.DataFrame) -> dict:
    if trades is None or trades.empty:
        return {}
    y = pd.to_datetime(trades["entry_date"]).dt.year
    g = trades.assign(year=y).groupby("year")["r_net"].agg(["count", "mean", "sum"])
    return {int(k): {"n": int(v["count"]), "expectancy_r": float(v["mean"]), "total_r": float(v["sum"])}
            for k, v in g.iterrows()}
