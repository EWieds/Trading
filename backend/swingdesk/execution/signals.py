"""Signal engine: strategy setups on the latest closed bar -> scored candidates.

Signals are computed over each symbol's full history (causal; see
tests/test_lookahead.py) and the rows for the requested dates are kept, so the
same code serves the live daily scan and historical replays (demo seeding).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.engine import entry_cost_estimate_r
from ..backtest.runner import FEATURE_COLS, MARKET_COLS, Dataset
from ..features.indicators import base_features
from ..models.confidence import ConfidenceModel
from ..strategies import REGISTRY, get_strategy


@dataclass
class StrategyConfig:
    name: str
    params: dict
    status: str  # ACCEPTED | REJECTED | PENDING | USER_REJECTED | PAPER_CANDIDATE
    empirical_expectancy_r: float | None = None


def candidates_for_dates(ds: Dataset, configs: list[StrategyConfig], dates: list[pd.Timestamp],
                         costs: CostModel, model: ConfidenceModel | None, symbols: list[str] | None = None) -> pd.DataFrame:
    """One row per (date, symbol, strategy) setup on the given dates, with probability and cost estimates."""
    dates = pd.DatetimeIndex(dates)
    if any(REGISTRY[c.name].needs_ml for c in configs if c.name in REGISTRY):
        try:
            ds.ensure_ml()
        except Exception:  # ML ranker unavailable (e.g. too little data): its signals are simply absent
            pass
    rows = []
    for sym in (symbols or ds.symbols):
        df = ds.bars.get(sym)
        if df is None or len(df) < ds.min_history or not df.index.isin(dates).any():
            continue
        f = base_features(df)
        elig = ds.eligible(sym, df, f)
        ctx = {"rs_rank": _col(ds.rs_rank, sym), "rev_rank": _col(ds.rev_rank, sym), "ml_rank": _col(ds.ml_rank, sym),
               "market": ds.market, "market_close": ds.spy["close"]}
        if any(c.name in REGISTRY and REGISTRY[c.name].needs_earnings for c in configs):
            from ..data.earnings import load_events
            ctx["earnings"] = load_events(sym, ds.calendar)
        rets = df["close"].pct_change()
        for cfg in configs:
            if cfg.name not in REGISTRY:
                continue
            sig = get_strategy(cfg.name, **cfg.params).signals(df, f, ctx)
            sig = sig[sig.index.isin(dates)]
            for d, r in sig.iterrows():
                if not bool(elig.get(d, False)):
                    continue
                fr = f.loc[d]
                rows.append({
                    "date": d, "symbol": sym, "strategy": cfg.name, "strategy_status": cfg.status,
                    "empirical_expectancy_r": cfg.empirical_expectancy_r,
                    "entry_ref": float(r["entry_ref"]), "stop": float(r["stop"]), "target": float(r["target"]),
                    "max_hold": int(r["max_hold"]), "r_planned": float(r["r_multiple"]), "stop_atr": float(r["stop_atr"]),
                    "why": str(r["why"]), "sector": ds.universe.sector(sym),
                    "dollar_volume": float(fr["dollar_vol20"]), "avg_volume": float(df["volume"].rolling(20).mean().loc[d]),
                    "daily_vol": float(fr["vol20"]) if np.isfinite(fr["vol20"]) else 0.02,
                    **{c: float(fr[c]) for c in FEATURE_COLS},
                    "returns": rets.loc[:d].tail(80),
                })
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows)
    if ds.market is not None:
        mk = ds.market.reindex(out["date"])[MARKET_COLS].reset_index(drop=True)
        out = pd.concat([out.reset_index(drop=True), mk], axis=1)
    out["cost_r"] = [entry_cost_estimate_r(e, s, dv, v, costs) for e, s, dv, v in
                     zip(out["entry_ref"], out["stop"], out["dollar_volume"], out["daily_vol"])]
    if model is not None:
        p, src = model.predict(out)
    else:
        p, src = 1.0 / (1.0 + out["r_planned"].to_numpy()), "breakeven_no_model"
    out["probability"] = p
    out["probability_source"] = src
    out["expected_value_r"] = out["probability"] * out["r_planned"] - (1 - out["probability"]) - out["cost_r"]
    cand = out["strategy_status"] == "PAPER_CANDIDATE"
    out.loc[cand, "expected_value_r"] = out.loc[cand, "empirical_expectancy_r"].astype(float)
    return out


def _col(panel, sym):
    return panel[sym] if panel is not None and sym in panel else None


def explain(row: pd.Series) -> list[str]:
    """Plain-English 'why' bullets for a signal."""
    trend = "above" if row.get("dist_sma200", 0) > 0 else "below"
    out = [
        str(row["why"]),
        f"Price is {abs(row.get('dist_sma200', 0)) * 100:.1f}% {trend} its 200-day average; "
        f"6-month return {row.get('ret126', 0) * 100:+.1f}%.",
        f"Plan: buy next open near {row['entry_ref']:.2f}, stop {row['stop']:.2f} "
        f"({row['stop_atr']:.1f} ATR), target {row['target']:.2f} ({row['r_planned']:.2f}R), exit after {row['max_hold']} days at most.",
        f"Estimated chance of hitting the target first: {row['probability'] * 100:.0f}% (source: "
        f"{str(row['probability_source']).replace('_', ' ')}). Estimated costs {row['cost_r']:.3f}R. "
        f"Expected value {row['expected_value_r']:+.3f}R per trade.",
    ]
    if "mkt_above_200" in row and not pd.isna(row["mkt_above_200"]):
        out.append(f"Market backdrop: SPY {'above' if row['mkt_above_200'] > 0.5 else 'below'} its 200-day average, "
                   f"VIX {row.get('vix', float('nan')):.1f}.")
    return out
