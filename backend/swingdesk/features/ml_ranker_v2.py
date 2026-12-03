"""ML ranker v2: next-month return in excess of SPY, yearly walk-forward (no lookahead).

Differences from v1 (pre-registered in docs/RESEARCH_LOG.md, H5):
  * label = 21-day return (entry next open -> close 21 sessions later) MINUS SPY over the same window;
  * extra features: 12-1 momentum, fundamentals (earnings yield, book-to-market, profitability, ROE),
    earnings-surprise context (days since last report, last surprise, reaction-day excess return);
  * monthly-rebalanced portfolio use; hyperparameters fixed a priori (same as v1).
A year-Y model trains only on rows whose label was realized >= `embargo` business days before Y-01-01.
"""
from __future__ import annotations

import hashlib
import json

import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay

from ..config import swingdesk_home
from ..logging_setup import get_logger
from .indicators import base_features
from .ml_ranker import FEATS, MKT, PARAMS

log = get_logger("ml_v2")
HORIZON = 21
VERSION = "v2.0"


def _earnings_feats(sym: str, idx: pd.DatetimeIndex, close: pd.Series, spy: pd.Series) -> pd.DataFrame:
    from ..data.earnings import load_events

    ev = load_events(sym, idx)
    out = pd.DataFrame(index=idx, columns=["days_since_er", "last_surprise", "er_reaction"], dtype=float)
    if ev.empty:
        return out
    r = close.pct_change() - spy.reindex(idx).pct_change()
    s = pd.Series(np.nan, index=idx)
    s.loc[ev["reaction_date"].to_numpy()] = ev["surprise"].clip(-1, 1).to_numpy()
    rr = pd.Series(np.nan, index=idx)
    rr.loc[ev["reaction_date"].to_numpy()] = r.reindex(ev["reaction_date"]).to_numpy()
    pos = pd.Series(np.where(s.notna(), np.arange(len(idx)), np.nan), index=idx).ffill()
    out["days_since_er"] = (np.arange(len(idx)) - pos).clip(upper=120)
    out["last_surprise"] = s.ffill()
    out["er_reaction"] = rr.ffill()
    return out


def compute_ml_v2_scores(ctx, embargo_days: int = 25, first_year: int = 2010, use_cache: bool = True,
                         min_train_rows: int = 20000) -> pd.DataFrame:
    import lightgbm as lgb

    from ..strategies.rank import fundamentals_factors, momentum_12_1

    cal = ctx.calendar
    key = hashlib.sha256(json.dumps({"v": VERSION, "end": str(cal.max()), "n": len(ctx.symbols), "emb": embargo_days,
                                     "p": PARAMS}, sort_keys=True).encode()).hexdigest()[:16]
    cache = swingdesk_home() / "research" / f"ml_v2_scores_{key}.parquet"
    if use_cache and cache.exists():
        return pd.read_parquet(cache)
    facs = fundamentals_factors(ctx)
    mom = momentum_12_1(ctx)
    spy = ctx.spy["close"].reindex(cal)
    spy_fwd = spy.shift(-HORIZON) / ctx.spy["open"].reindex(cal).shift(-1) - 1
    weekly = cal[cal.dayofweek == 2]
    month_ends = cal[pd.Series(cal, index=cal).groupby([cal.year, cal.month]).transform("max").to_numpy() == cal]
    keep_dates = weekly.union(month_ends)
    parts = []
    for sym in ctx.symbols:
        el = ctx.eligible[sym]
        if not el.any():
            continue
        c, o = ctx.close[sym], ctx.open[sym]
        bars = ctx.extra["bars"].get(sym)
        if bars is None or len(bars) < 300:
            continue
        f = base_features(bars).reindex(cal)
        x = f[FEATS].copy()
        x["mom_12_1"] = mom[sym]
        for k in ("earnings_yield", "book_to_market", "profitability", "roe"):
            x[k] = facs[k][sym]
        x = pd.concat([x, _earnings_feats(sym, cal, c, spy)], axis=1)
        label = (c.shift(-HORIZON) / o.shift(-1) - 1) - spy_fwd
        label_date = pd.Series(cal, index=cal).shift(-HORIZON)
        m = el & cal.isin(keep_dates)
        x = x[m].assign(symbol=sym, label=label[m], label_date=label_date[m])
        parts.append(x)
    p = pd.concat(parts)
    p.index.name = "date"
    p = p.reset_index()
    rank_cols = FEATS + ["mom_12_1", "earnings_yield", "book_to_market", "profitability", "roe"]
    p[rank_cols] = p.groupby("date")[rank_cols].rank(pct=True)
    mk = ctx.market.reindex(p["date"])[MKT].reset_index(drop=True)
    p = pd.concat([p.reset_index(drop=True), mk], axis=1)
    cols = rank_cols + ["days_since_er", "last_surprise", "er_reaction"] + MKT
    p[cols] = p[cols].astype("float32")
    train_base = p["label"].notna() & p["label_date"].notna() & p["date"].isin(weekly)
    preds = []
    for y in range(first_year, int(cal.max().year) + 1):
        start = pd.Timestamp(f"{y}-01-01")
        tr = p[train_base & (p["label_date"] < start - BDay(embargo_days))]
        te = p[(p["date"] >= start) & (p["date"] < pd.Timestamp(f"{y + 1}-01-01")) & p["date"].isin(month_ends)]
        if len(tr) < min_train_rows or te.empty:
            continue
        lab = tr["label"].clip(tr["label"].quantile(0.01), tr["label"].quantile(0.99))
        mdl = lgb.LGBMRegressor(**PARAMS)
        mdl.fit(tr[cols], lab)
        preds.append(pd.DataFrame({"date": te["date"].to_numpy(), "symbol": te["symbol"].to_numpy(),
                                   "score": mdl.predict(te[cols])}))
        log.info(f"ml v2 year {y}: trained on {len(tr)} rows")
    if not preds:
        return pd.DataFrame(index=cal, columns=ctx.symbols, dtype=float)
    wide = pd.concat(preds).pivot(index="date", columns="symbol", values="score").reindex(index=cal, columns=ctx.symbols)
    cache.parent.mkdir(parents=True, exist_ok=True)
    wide.to_parquet(cache)
    return wide
