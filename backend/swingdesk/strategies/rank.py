"""Cross-sectional ranked-portfolio strategies (monthly rebalance).

Each strategy produces a score panel (dates x symbols, higher = better), computed
causally. Engine parameters (top_n, market_filter, weighting) form the grid.
"""
from __future__ import annotations

import itertools
from typing import ClassVar

import numpy as np
import pandas as pd

from ..backtest.rank_portfolio import PanelContext


def _xs_rank(panel: pd.DataFrame, elig: pd.DataFrame) -> pd.DataFrame:
    return panel.where(elig).rank(axis=1, pct=True)


def momentum_12_1(ctx: PanelContext) -> pd.DataFrame:
    c = ctx.close
    return c.shift(21) / c.shift(252) - 1


def fundamentals_factors(ctx: PanelContext) -> dict[str, pd.DataFrame]:
    if "factors" not in ctx.extra:
        from ..data.fundamentals import fundamentals_panel, value_quality_scores
        fund = fundamentals_panel(ctx.symbols, ctx.calendar)
        vq = value_quality_scores(fund, {s: ctx.close[s] for s in ctx.symbols})
        facs = {}
        for name in ("earnings_yield", "book_to_market", "profitability", "roe"):
            facs[name] = pd.DataFrame({s: g[name] for s, g in vq.items()}).reindex(index=ctx.calendar, columns=ctx.symbols)
        ctx.extra["factors"] = facs
        ctx.extra["fund_symbols"] = len(fund)
    return ctx.extra["factors"]


class RankStrategy:
    name: ClassVar[str]
    title: ClassVar[str]
    family: ClassVar[str]
    description: ClassVar[str]
    first_date: ClassVar[str] = "2005-01-01"
    param_grid: ClassVar[dict] = {"top_n": [20, 50], "market_filter": [False, True]}
    default_params: ClassVar[dict] = {"top_n": 20, "market_filter": False, "weighting": "equal"}

    @classmethod
    def grid(cls) -> list[dict]:
        keys = list(cls.param_grid)
        return [{**cls.default_params, **dict(zip(keys, v))} for v in itertools.product(*(cls.param_grid[k] for k in keys))]

    def scores(self, ctx: PanelContext) -> pd.DataFrame:
        raise NotImplementedError


class Momentum121(RankStrategy):
    name = "momentum_12_1"
    title = "Momentum 12-1 (monthly)"
    family = "momentum"
    description = ("Each month hold the S&P 500 stocks with the best return over the past 12 months excluding the most "
                   "recent month (Jegadeesh & Titman 1993; Carhart 1997). Rebalance monthly.")
    param_grid = {"top_n": [20, 50], "market_filter": [False, True], "weighting": ["equal", "inv_vol"]}

    def scores(self, ctx):
        return momentum_12_1(ctx)


class ValueQuality(RankStrategy):
    name = "value_quality"
    title = "Value + quality (SEC fundamentals)"
    family = "fundamental"
    description = ("Each month hold the stocks that rank best on a blend of cheapness (earnings yield, book-to-market) "
                   "and profitability (gross profit / assets), using SEC filings as they were known at the time.")
    first_date = "2010-01-01"

    def scores(self, ctx):
        f = fundamentals_factors(ctx)
        ranks = [_xs_rank(f[k], ctx.eligible) for k in ("earnings_yield", "book_to_market", "profitability")]
        return sum(ranks) / 3.0


class ValueQualityMomentum(RankStrategy):
    name = "value_quality_momentum"
    title = "Value + quality + momentum"
    family = "fundamental"
    description = ("Blend of cheapness, profitability and 12-1 momentum ranks. Combining factors that tend to work at "
                   "different times is the best-documented approach in the factor literature (Asness, Moskowitz & Pedersen 2013).")
    first_date = "2010-01-01"

    def scores(self, ctx):
        f = fundamentals_factors(ctx)
        ranks = [_xs_rank(f[k], ctx.eligible) for k in ("earnings_yield", "book_to_market", "profitability")]
        ranks.append(_xs_rank(momentum_12_1(ctx), ctx.eligible))
        return sum(ranks) / 4.0


class MLRankerV2(RankStrategy):
    name = "ml_ranker_v2"
    title = "ML ranker v2 (excess-return, monthly)"
    family = "ml"
    description = ("Iteration on round 1's best idea. A LightGBM model, retrained yearly on past data only, predicts each "
                   "stock's next-month return in excess of SPY from price, momentum, fundamentals and earnings-surprise "
                   "features. Hold the top-ranked names, rebalance monthly.")
    first_date = "2010-01-01"

    def scores(self, ctx):
        from ..features.ml_ranker_v2 import compute_ml_v2_scores
        return compute_ml_v2_scores(ctx)


RANK_REGISTRY: dict[str, type[RankStrategy]] = {c.name: c for c in (Momentum121, ValueQuality, ValueQualityMomentum,
                                                                     MLRankerV2)}
