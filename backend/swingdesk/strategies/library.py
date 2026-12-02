"""The strategy library: simple, transparent, long-only swing setups.

Each strategy states its idea in one sentence, has at most three tunable
parameters on a coarse grid, an ATR- or structure-based stop, an R-based
target and a max holding period.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..features.indicators import bollinger, prior_high, prior_low
from .base import Strategy, atr_stop_target, frame, register


def _fmt(x: float, nd: int = 2) -> str:
    return f"{x:.{nd}f}"


@register
class TrendBreakout(Strategy):
    name = "trend_breakout"
    title = "Trend-following breakout"
    family = "trend"
    description = ("Buy when the close breaks above the highest close of the last N days while the "
                   "stock is above its 200-day average. Ride the new trend; exit on an ATR stop, an R-target or time.")
    param_grid = {"lookback": [20, 55, 100], "stop_atr": [2.0, 3.0], "target_r": [2.0, 3.0]}
    default_params = {"lookback": 55, "stop_atr": 2.0, "target_r": 3.0, "max_hold": 25}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        brk = prior_high(c, p["lookback"])
        sig = (c > brk) & (c.shift(1) <= brk.shift(1)) & (c > f["sma200"]) & (f["sma50"] > f["sma200"])
        stop, target = atr_stop_target(c, f["atr14"], p["stop_atr"], p["target_r"])
        why = ("Close " + c.round(2).astype(str) + f" broke the {p['lookback']}-day high; above rising 50/200-day averages")
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class PullbackUptrend(Strategy):
    name = "pullback_uptrend"
    title = "Pullback in an uptrend"
    family = "trend"
    description = ("In an established uptrend (50-day above 200-day average, price above the 200-day), "
                   "buy a short-term oversold dip measured by 2-day RSI.")
    param_grid = {"rsi2_max": [5, 10, 20], "stop_atr": [2.0, 3.0], "target_r": [1.5, 2.0]}
    default_params = {"rsi2_max": 10, "stop_atr": 2.0, "target_r": 1.5, "max_hold": 10}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        sig = (f["rsi2"] < p["rsi2_max"]) & (c > f["sma200"]) & (f["sma50"] > f["sma200"]) & (f["sma50_slope"] > 0)
        stop, target = atr_stop_target(c, f["atr14"], p["stop_atr"], p["target_r"])
        why = "RSI(2)=" + f["rsi2"].round(1).astype(str) + " oversold dip inside an uptrend (50d > 200d, price > 200d)"
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class BollingerReversion(Strategy):
    name = "bollinger_reversion"
    title = "Mean reversion: Bollinger + RSI"
    family = "mean_reversion"
    description = ("Buy a close below the lower Bollinger band with RSI(14) below 35, only when the "
                   "long-term trend is up (price above 200-day). Bet on a snap-back.")
    param_grid = {"band_k": [2.0, 2.5], "stop_atr": [1.5, 2.5], "target_r": [1.0, 1.5, 2.0]}
    default_params = {"band_k": 2.0, "stop_atr": 2.5, "target_r": 1.5, "max_hold": 10}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        lower, _, _ = bollinger(c, 20, p["band_k"])
        sig = (c < lower) & (f["rsi14"] < 35) & (c > f["sma200"])
        stop, target = atr_stop_target(c, f["atr14"], p["stop_atr"], p["target_r"])
        why = "Close below lower Bollinger band (k=" + str(p["band_k"]) + "), RSI(14)=" + f["rsi14"].round(1).astype(str)
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class ZScoreReversion(Strategy):
    name = "zscore_reversion"
    title = "Mean reversion: z-score extreme"
    family = "mean_reversion"
    description = ("Buy when price is an extreme number of standard deviations below its 20-day mean "
                   "(no trend filter) in liquid large caps; exit quickly.")
    param_grid = {"z_max": [-2.0, -2.5, -3.0], "stop_atr": [2.0, 3.0], "target_r": [1.0, 1.5]}
    default_params = {"z_max": -2.5, "stop_atr": 2.0, "target_r": 1.0, "max_hold": 7}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        sig = (f["z20"] < p["z_max"]) & (f["z20"].shift(1) >= p["z_max"])
        stop, target = atr_stop_target(c, f["atr14"], p["stop_atr"], p["target_r"])
        why = "20-day z-score " + f["z20"].round(2).astype(str) + " (stretched below mean)"
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class MomentumRS(Strategy):
    name = "momentum_rs"
    title = "Momentum / relative strength"
    family = "momentum"
    description = ("Buy stocks in the top slice of 6-month return across the point-in-time S&P 500 "
                   "when they make a fresh 10-day closing high above a rising 50-day average.")
    param_grid = {"min_rank": [0.8, 0.9], "stop_atr": [2.0, 3.0], "target_r": [2.0, 3.0]}
    default_params = {"min_rank": 0.9, "stop_atr": 2.5, "target_r": 3.0, "max_hold": 25}
    needs_cross_section = True

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        rank = ctx.get("rs_rank")
        if rank is None:
            rank = pd.Series(np.nan, index=df.index)
        rank = rank.reindex(df.index)
        trig = (c > prior_high(c, 10)) & (c.shift(1) <= prior_high(c, 10).shift(1))
        sig = (rank >= p["min_rank"]) & trig & (c > f["sma50"]) & (f["sma50_slope"] > 0)
        stop, target = atr_stop_target(c, f["atr14"], p["stop_atr"], p["target_r"])
        why = ("6-month return percentile " + (rank * 100).round(0).astype(str) + " in the S&P 500; fresh 10-day high")
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class VolumeBreakout(Strategy):
    name = "volume_breakout"
    title = "Volume-confirmed base breakout"
    family = "pattern"
    description = ("Find a tight 15-day base (range small relative to ATR), then buy a close above the "
                   "base high on volume well above average. Stop goes under the base (structure).")
    param_grid = {"max_base_atr": [3.0, 4.5], "min_vol_ratio": [1.5, 2.0], "target_r": [2.0, 3.0]}
    default_params = {"max_base_atr": 4.5, "min_vol_ratio": 1.5, "target_r": 2.0, "max_hold": 20, "base_len": 15}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        n = p["base_len"]
        base_hi = prior_high(df["high"], n)
        base_lo = prior_low(df["low"], n)
        tight = (base_hi - base_lo) / f["atr14"].shift(1) <= p["max_base_atr"]
        sig = tight & (c > base_hi) & (f["vol_ratio"] >= p["min_vol_ratio"]) & (c > f["sma200"])
        # structure stop: below the base low, but never tighter than 1 ATR nor wider than 3 ATR
        dist = (c - base_lo).clip(lower=1.0 * f["atr14"], upper=3.0 * f["atr14"])
        stop = c - dist
        target = c + p["target_r"] * dist
        why = ("Broke out of a tight " + str(n) + "-day base on " + f["vol_ratio"].round(1).astype(str) + "x average volume")
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class GapAndGo(Strategy):
    name = "gap_and_go"
    title = "Gap-and-go continuation"
    family = "gap"
    description = ("A stock gaps up strongly on heavy volume and closes near its high: buy next open "
                   "expecting continuation. Stop under the gap day's low (structure).")
    param_grid = {"min_gap": [0.03, 0.05], "min_vol_ratio": [2.0, 3.0], "target_r": [1.5, 2.5]}
    default_params = {"min_gap": 0.03, "min_vol_ratio": 2.0, "target_r": 2.0, "max_hold": 10}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        sig = (f["gap"] >= p["min_gap"]) & (f["vol_ratio"] >= p["min_vol_ratio"]) & (f["close_loc"] >= 0.7) & (c > df["open"])
        dist = (c - df["low"]).clip(lower=0.75 * f["atr14"], upper=3.0 * f["atr14"])
        stop = c - dist
        target = c + p["target_r"] * dist
        why = ("Gapped up " + (f["gap"] * 100).round(1).astype(str) + "% on " + f["vol_ratio"].round(1).astype(str)
               + "x volume, closed near the high")
        return frame(df, sig, stop, target, p["max_hold"], why)


@register
class GapFill(Strategy):
    name = "gap_fill"
    title = "Gap-down fill in an uptrend"
    family = "gap"
    description = ("A stock in a long-term uptrend gaps down and stays down: buy next open expecting "
                   "the gap to fill back to the prior close. Target is the pre-gap close.")
    param_grid = {"min_gap": [0.02, 0.04], "stop_atr": [1.5, 2.5]}
    default_params = {"min_gap": 0.03, "stop_atr": 2.0, "max_hold": 7}

    def setups(self, df, f, ctx):
        p = self.params
        c = df["close"]
        prev_close = c.shift(1)
        sig = (f["gap"] <= -p["min_gap"]) & (c < prev_close * (1 - p["min_gap"] / 2)) & (c > f["sma200"])
        stop = c - p["stop_atr"] * f["atr14"]
        target = prev_close
        why = ("Gapped down " + (f["gap"] * 100).round(1).astype(str) + "% in an uptrend; target = pre-gap close "
               + prev_close.round(2).astype(str))
        return frame(df, sig, stop, target, p["max_hold"], why)


ALL_STRATEGIES = [TrendBreakout, PullbackUptrend, BollingerReversion, ZScoreReversion, MomentumRS,
                  VolumeBreakout, GapAndGo, GapFill]
