"""Round 3, R3-1 (docs/RESEARCH_LOG.md): market-relative test of the fixed earnings-drift config.

Per trade: % return (net fills) minus SPY's % return over the same entry-open -> exit-close window.
Compared with random entries (same universe, period, exit geometry), train + validation only."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.runner import load_dataset, run_specs
from ..config import REPO_ROOT, get_settings
from ..strategies.base import StrategySpec
from .holdout import assert_research_view
from .splits import Window
from .stats import bootstrap_ci


def excess(trades: pd.DataFrame, spy: pd.DataFrame) -> np.ndarray:
    if trades is None or trades.empty:
        return np.array([])
    so = spy["open"].reindex(trades["entry_date"]).to_numpy()
    sc = spy["close"].reindex(trades["exit_date"]).to_numpy()
    stock = trades["exit_price"].to_numpy() / trades["entry_price"].to_numpy() - 1
    return stock - (sc / so - 1)


def run(runs: int = 100) -> dict:
    s = get_settings()
    rv = load_dataset(s, cutoff=s.splits.holdout_start)
    assert_research_view(rv, s)
    card = json.loads((REPO_ROOT / "reports" / "earnings_drift.json").read_text())
    p = card["params"]
    w = Window("pre_holdout", pd.Timestamp(s.splits.train_start), pd.Timestamp(s.splits.validation_end))
    costs = CostModel.from_cfg(s.costs)
    spec = StrategySpec("earnings_drift", p)
    tr = run_specs(rv, [spec], costs)[spec.key]["trades"]
    tr = tr[(tr["entry_date"] >= w.start) & (tr["exit_date"] <= w.end)]
    ex = excess(tr, rv.spy)
    # random entries with identical exits and a matching number of trades
    probe = StrategySpec("random", {"prob": 0.002, "stop_atr": p["stop_atr"], "target_r": p["target_r"],
                                    "max_hold": p["max_hold"], "seed": -1, "of": "r3probe"})
    pt = run_specs(rv, [probe], costs)[probe.key]["trades"]
    n0 = int(((pt["entry_date"] >= w.start) & (pt["exit_date"] <= w.end)).sum())
    prob = min(0.5, 0.002 * len(tr) / max(n0, 1))
    specs = [StrategySpec("random", {"prob": prob, "stop_atr": p["stop_atr"], "target_r": p["target_r"],
                                     "max_hold": p["max_hold"], "seed": i, "of": "r3"}) for i in range(runs)]
    res = run_specs(rv, specs, costs)
    rnd = []
    for sp in specs:
        t = res[sp.key]["trades"]
        t = t[(t["entry_date"] >= w.start) & (t["exit_date"] <= w.end)]
        e = excess(t, rv.spy)
        if len(e):
            rnd.append(float(np.nanmean(e)))
    rnd = np.array(rnd)
    m = float(np.nanmean(ex))
    by_year = {int(y): float(np.nanmean(g)) for y, g in pd.Series(ex, index=pd.to_datetime(tr["entry_date"]).dt.year).groupby(level=0)}
    out = {"config": p, "window": [str(w.start.date()), str(w.end.date())], "trades": int(len(ex)),
           "mean_excess_return": m, "median_excess_return": float(np.nanmedian(ex)),
           "bootstrap_ci": bootstrap_ci(ex[np.isfinite(ex)], block=5),
           "random_runs": int(len(rnd)), "random_mean_excess": float(rnd.mean()),
           "random_p95_excess": float(np.quantile(rnd, 0.95)),
           "p_value": float(((rnd >= m).sum() + 1) / (len(rnd) + 1)),
           "share_of_years_positive": float(np.mean([v > 0 for v in by_year.values()])), "by_year": by_year,
           "avg_hold_days": float(tr["bars_held"].mean())}
    out["passes_decision_rule"] = out["p_value"] <= 0.05
    (REPO_ROOT / "reports" / "round3_earnings_drift_excess.json").write_text(json.dumps(out, indent=1))
    return out
