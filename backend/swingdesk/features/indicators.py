"""Causal technical indicators.

Every function uses only information available at the close of bar t to
produce the value at t (rolling windows ending at t). Nothing here may use
`shift(-k)`; `tests/test_lookahead.py` enforces this by truncation tests.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def wilder(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    pc = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return wilder(true_range(df), n)


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = wilder(d.clip(lower=0), n)
    dn = wilder((-d).clip(lower=0), n)
    rs = up / dn.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(dn != 0, 100.0).where(up.notna())


def zscore(s: pd.Series, n: int) -> pd.Series:
    m = s.rolling(n, min_periods=n).mean()
    sd = s.rolling(n, min_periods=n).std()
    return (s - m) / sd


def bollinger(s: pd.Series, n: int = 20, k: float = 2.0) -> tuple[pd.Series, pd.Series, pd.Series]:
    m = sma(s, n)
    sd = s.rolling(n, min_periods=n).std()
    return m - k * sd, m, m + k * sd


def prior_high(s: pd.Series, n: int) -> pd.Series:
    """Highest value of the n bars *before* t (excludes t)."""
    return s.shift(1).rolling(n, min_periods=n).max()


def prior_low(s: pd.Series, n: int) -> pd.Series:
    return s.shift(1).rolling(n, min_periods=n).min()


def pct_return(s: pd.Series, n: int) -> pd.Series:
    return s / s.shift(n) - 1


def realized_vol(s: pd.Series, n: int = 20) -> pd.Series:
    return np.log(s).diff().rolling(n, min_periods=n).std()


def dollar_volume(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return (df["close"] * df["volume"]).rolling(n, min_periods=n).mean()


def volume_ratio(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return df["volume"] / df["volume"].shift(1).rolling(n, min_periods=n).mean()


def base_features(df: pd.DataFrame) -> pd.DataFrame:
    """Common per-symbol context features used by strategies and the confidence model."""
    c = df["close"]
    out = pd.DataFrame(index=df.index)
    out["atr14"] = atr(df, 14)
    out["atr_pct"] = out["atr14"] / c
    out["sma20"] = sma(c, 20)
    out["sma50"] = sma(c, 50)
    out["sma200"] = sma(c, 200)
    out["dist_sma50"] = c / out["sma50"] - 1
    out["dist_sma200"] = c / out["sma200"] - 1
    out["sma50_slope"] = out["sma50"] / out["sma50"].shift(10) - 1
    out["rsi14"] = rsi(c, 14)
    out["rsi2"] = rsi(c, 2)
    out["ret5"] = pct_return(c, 5)
    out["ret20"] = pct_return(c, 20)
    out["ret63"] = pct_return(c, 63)
    out["ret126"] = pct_return(c, 126)
    out["vol20"] = realized_vol(c, 20)
    out["dollar_vol20"] = dollar_volume(df, 20)
    out["vol_ratio"] = volume_ratio(df, 20)
    out["z20"] = zscore(c, 20)
    hi52 = c.rolling(252, min_periods=200).max()
    out["dist_52w_high"] = c / hi52 - 1
    out["gap"] = df["open"] / c.shift(1) - 1
    out["range_pct"] = (df["high"] - df["low"]) / c
    out["close_loc"] = ((c - df["low"]) / (df["high"] - df["low"]).replace(0, np.nan)).fillna(0.5)
    return out


def market_features(spy: pd.DataFrame, vix: pd.DataFrame | None = None) -> pd.DataFrame:
    """Market regime context from SPY (and VIX when available), causal."""
    c = spy["close"]
    out = pd.DataFrame(index=spy.index)
    out["mkt_above_200"] = (c > sma(c, 200)).astype(float)
    out["mkt_dist_200"] = c / sma(c, 200) - 1
    out["mkt_ret20"] = pct_return(c, 20)
    out["mkt_ret63"] = pct_return(c, 63)
    out["mkt_vol20"] = realized_vol(c, 20)
    out["mkt_ret63_raw"] = out["mkt_ret63"]
    if vix is not None and len(vix):
        out["vix"] = vix["close"].reindex(out.index).ffill()
    else:
        out["vix"] = out["mkt_vol20"] * np.sqrt(252) * 100
    return out
