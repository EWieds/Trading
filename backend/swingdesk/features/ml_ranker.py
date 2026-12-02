"""Cross-sectional machine-learning ranker (walk-forward, no lookahead).

For each year Y a LightGBM regressor is trained ONLY on rows whose label
(10-day forward risk-adjusted return, entry at next open) was fully realized
more than `embargo` business days before Y-01-01, then used to score every
eligible stock-day in year Y. Hyperparameters are fixed a priori (not tuned).
Features are cross-sectionally ranked per date so the model learns relative
attractiveness, plus market-context features.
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

log = get_logger("ml_ranker")

HORIZON = 10
FEATS = ["atr_pct", "dist_sma50", "dist_sma200", "sma50_slope", "rsi14", "rsi2", "ret5", "ret20", "ret63", "ret126",
         "vol20", "vol_ratio", "z20", "dist_52w_high", "gap", "range_pct", "close_loc"]
MKT = ["mkt_above_200", "mkt_dist_200", "mkt_ret20", "mkt_ret63", "mkt_vol20", "vix", "mkt_rsi2"]
PARAMS = dict(n_estimators=200, learning_rate=0.05, num_leaves=15, min_child_samples=1000, subsample=0.8,
              subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0, verbose=-1, n_jobs=4, deterministic=True, force_col_wise=True)
VERSION = "v1"


def _panel(ds) -> pd.DataFrame:
    parts = []
    for sym, df in ds.bars.items():
        if len(df) < ds.min_history:
            continue
        f = base_features(df)
        elig = ds.eligible(sym, df, f)
        if not elig.any():
            continue
        x = f.loc[elig, FEATS].astype("float32")
        entry = df["open"].shift(-1)
        exit_ = df["close"].shift(-HORIZON)
        label = ((exit_ / entry - 1) / f["atr_pct"]).loc[elig]
        label_date = pd.Series(df.index, index=df.index).shift(-HORIZON).loc[elig]
        x = x.assign(symbol=sym, label=label.astype("float32"), label_date=label_date)
        parts.append(x)
    p = pd.concat(parts)
    p.index.name = "date"
    p = p.reset_index()
    # cross-sectional percentile ranks per date
    p[FEATS] = p.groupby("date")[FEATS].rank(pct=True).astype("float32")
    mk = ds.market.reindex(p["date"])[MKT].reset_index(drop=True).astype("float32")
    return pd.concat([p.reset_index(drop=True), mk], axis=1)


def _cache_key(ds, embargo: int) -> str:
    h = hashlib.sha256(json.dumps({"v": VERSION, "cut": str(ds.cutoff), "n": len(ds.bars), "emb": embargo,
                                   "end": str(ds.calendar.max()), "p": PARAMS}, sort_keys=True).encode()).hexdigest()
    return h[:16]


def compute_ml_scores(ds, embargo_days: int = 25, first_year: int = 2008, use_cache: bool = True,
                      min_train_rows: int = 20000) -> pd.DataFrame:
    """Return wide DataFrame (date x symbol) of walk-forward model scores (NaN where unscored)."""
    import lightgbm as lgb

    cache = swingdesk_home() / "research" / f"ml_scores_{_cache_key(ds, embargo_days)}.parquet"
    if use_cache and cache.exists():
        return pd.read_parquet(cache)
    p = _panel(ds)
    cols = FEATS + MKT
    train_mask_base = p["label"].notna() & p["label_date"].notna() & (p["date"].dt.day_of_week == 2)  # weekly sample
    last_year = int(ds.calendar.max().year)
    preds = []
    for y in range(first_year, last_year + 1):
        start = pd.Timestamp(f"{y}-01-01")
        cutoff = start - BDay(embargo_days)
        tr = p[train_mask_base & (p["label_date"] < cutoff)]
        te = p[(p["date"] >= start) & (p["date"] < pd.Timestamp(f"{y + 1}-01-01"))]
        if len(tr) < min_train_rows or te.empty:
            continue
        ylab = tr["label"].clip(tr["label"].quantile(0.01), tr["label"].quantile(0.99))
        m = lgb.LGBMRegressor(**PARAMS)
        m.fit(tr[cols], ylab)
        preds.append(pd.DataFrame({"date": te["date"].to_numpy(), "symbol": te["symbol"].to_numpy(),
                                   "score": m.predict(te[cols])}))
        log.info(f"ml ranker year {y}: trained on {len(tr)} rows, scored {len(te)}")
    if not preds:
        return pd.DataFrame()
    wide = pd.concat(preds).pivot(index="date", columns="symbol", values="score")
    cache.parent.mkdir(parents=True, exist_ok=True)
    wide.to_parquet(cache)
    return wide
