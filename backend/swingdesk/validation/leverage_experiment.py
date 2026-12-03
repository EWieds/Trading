"""Side experiment (docs/RESEARCH_LOG.md): does a positive reward/risk ratio plus leverage make
RANDOM entries profitable? Random entries over the validation window (2019-2023), same engine and
costs as everything else, increasing risk per trade and gross exposure, with margin interest charged
on borrowed money. No trading decision depends on this; it answers a user question with data."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.metrics import max_drawdown, sharpe
from ..backtest.portfolio import simulate_portfolio
from ..backtest.runner import closes_map, load_dataset, run_specs
from ..config import REPO_ROOT, get_settings
from ..strategies.base import StrategySpec
from .splits import in_window, windows

LEVELS = [  # (label, risk per trade, max positions, max gross exposure)
    ("0.25% risk, no leverage", 0.0025, 10, 1.0),
    ("0.5% risk, no leverage", 0.005, 10, 1.0),
    ("1% risk, up to 1.5x", 0.01, 20, 1.5),
    ("2% risk, up to 2x", 0.02, 20, 2.0),
    ("4% risk, up to 3x", 0.04, 30, 3.0),
]


def run(seeds: int = 20, margin_rate: float = 0.06, targets=(2.0, 3.0)) -> dict:
    s = get_settings()
    rv = load_dataset(s, cutoff=s.splits.holdout_start)
    w = windows(s.splits)["validation"]
    cal = rv.calendar[(rv.calendar >= w.start) & (rv.calendar <= w.end)]
    closes = closes_map(rv)
    costs = CostModel.from_cfg(s.costs)
    spy = rv.spy["close"].reindex(cal)
    spy_eq = spy / spy.iloc[0]
    out = {"window": [str(cal[0].date()), str(cal[-1].date())], "margin_rate": margin_rate,
           "spy": {"cagr": float(spy_eq.iloc[-1] ** (252 / len(cal)) - 1), "max_drawdown": max_drawdown(spy_eq),
                   "sharpe": sharpe(spy.pct_change().dropna())}, "results": []}
    for tr in targets:
        specs = [StrategySpec("random", {"prob": 0.004, "stop_atr": 2.0, "target_r": tr, "max_hold": 15, "seed": i,
                                         "of": f"leverage_R{tr}"}) for i in range(seeds)]
        res = run_specs(rv, specs, costs)
        trades = {sp.key: in_window(res[sp.key]["trades"], w) for sp in specs}
        win = float(np.mean([t["hit_target"].mean() for t in trades.values() if len(t)]))
        exp_r = float(np.mean([t["r_net"].mean() for t in trades.values() if len(t)]))
        for label, rpt, mp, gross in LEVELS:
            cagrs, dds, shs, ruin = [], [], [], 0
            for sp in specs:
                pf = simulate_portfolio(trades[sp.key], closes, cal, 100_000, rpt, mp, 0.25, 0.01, gross)
                eq_v, pnl, expo = 100_000.0, pf["daily_pnl"].to_numpy(), pf["exposure"].to_numpy()
                path = []
                for k in range(len(cal)):
                    borrowed = max(expo[k] - eq_v, 0.0)
                    eq_v = eq_v + pnl[k] - borrowed * margin_rate / 252
                    path.append(max(eq_v, 0.0))
                    if eq_v <= 0:
                        path += [0.0] * (len(cal) - k - 1)
                        break
                e = np.array(path) / 100_000
                if e[-1] <= 0.5:
                    ruin += 1
                yrs = len(cal) / 252
                cagrs.append(float(max(e[-1], 1e-9) ** (1 / yrs) - 1))
                dds.append(max_drawdown(np.maximum(e, 1e-9)))
                shs.append(sharpe(pd.Series(e).pct_change().replace([np.inf, -np.inf], np.nan).dropna()))
            out["results"].append({"target_r": tr, "level": label, "risk_per_trade": rpt, "max_gross": gross,
                                   "target_hit_rate": win, "expectancy_r": exp_r,
                                   "cagr_median": float(np.median(cagrs)), "cagr_p10": float(np.quantile(cagrs, 0.1)),
                                   "cagr_p90": float(np.quantile(cagrs, 0.9)), "max_dd_median": float(np.median(dds)),
                                   "max_dd_worst": float(np.max(dds)), "sharpe_median": float(np.median(shs)),
                                   "lost_half_or_more": ruin, "runs": len(specs)})
    (REPO_ROOT / "reports" / "leverage_experiment.json").write_text(json.dumps(out, indent=1))
    return out


def render(out: dict) -> str:
    sp = out["spy"]
    L = ["# Leverage experiment: random entries with good reward/risk", "",
         f"Window {out['window'][0]} → {out['window'][1]} (validation period), costs included, margin interest "
         f"{out['margin_rate']:.0%}/yr on borrowed money, 20 random seeds per row.", "",
         f"**SPY buy & hold, same window:** CAGR {sp['cagr']:.1%}, Sharpe {sp['sharpe']:.2f}, max drawdown {sp['max_drawdown']:.1%}.", "",
         "| Target | Sizing | Target hit rate | Expectancy/trade | Median CAGR (10th–90th pct) | Median Sharpe | Median max DD (worst) | Runs losing ≥ 50% |",
         "|---|---|---|---|---|---|---|---|"]
    for r in out["results"]:
        L.append(f"| {r['target_r']:.0f}R | {r['level']} | {r['target_hit_rate']:.0%} | {r['expectancy_r']:+.3f}R | "
                 f"{r['cagr_median']:.1%} ({r['cagr_p10']:.1%} – {r['cagr_p90']:.1%}) | {r['sharpe_median']:.2f} | "
                 f"{r['max_dd_median']:.1%} ({r['max_dd_worst']:.1%}) | {r['lost_half_or_more']}/{r['runs']} |")
    return "\n".join(L) + "\n"
