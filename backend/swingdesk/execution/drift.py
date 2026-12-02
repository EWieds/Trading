"""Paper-vs-backtest drift report.

For every closed PAPER trade we know (a) what actually happened at the broker
and (b) what the backtester would have recorded for the same signal on the same
bars (`Trade.backtest_r`, computed at close). Drift = actual - backtest, in R,
plus entry slippage versus the cost model's assumption.
"""
from __future__ import annotations

import numpy as np
from sqlalchemy import select

from ..config import Settings
from ..db import Trade, session_scope


def drift_report(db_name: str, s: Settings, mode: str = "PAPER") -> dict:
    with session_scope(db_name) as ses:
        rows = list(ses.scalars(select(Trade).where(Trade.mode == mode, Trade.status == "CLOSED")))
        data = [{"symbol": t.symbol, "strategy": t.strategy, "entry_date": t.entry_date, "exit_date": t.exit_date,
                 "r": t.r_multiple, "backtest_r": t.backtest_r, "slip": t.entry_slippage_bps, "exit_reason": t.exit_reason}
                for t in rows]
    paired = [d for d in data if d["r"] is not None and d["backtest_r"] is not None]
    slips = [d["slip"] for d in data if d["slip"] is not None]
    out = {"mode": mode, "closed_trades": len(data), "paired_trades": len(paired), "trades": data[-200:],
           "tolerance_r": s.live.drift_tolerance_r, "slippage_tolerance_bps": s.live.slippage_tolerance_bps}
    if not paired:
        out.update({"within_tolerance": False, "verdict": "No closed paper trades with a backtest comparison yet."})
        return out
    a = np.array([d["r"] for d in paired])
    b = np.array([d["backtest_r"] for d in paired])
    diff = a - b
    out.update({
        "actual_expectancy_r": float(a.mean()), "backtest_expectancy_r": float(b.mean()),
        "mean_drift_r": float(diff.mean()), "median_drift_r": float(np.median(diff)),
        "drift_std_r": float(diff.std(ddof=1)) if len(diff) > 1 else 0.0,
        "avg_entry_slippage_bps": float(np.mean(slips)) if slips else None,
        "by_strategy": {},
    })
    for st in sorted({d["strategy"] for d in paired}):
        dd = [d for d in paired if d["strategy"] == st]
        out["by_strategy"][st] = {"n": len(dd), "actual_r": float(np.mean([d["r"] for d in dd])),
                                  "backtest_r": float(np.mean([d["backtest_r"] for d in dd]))}
    min_n = 20
    ok_r = abs(out["mean_drift_r"]) <= s.live.drift_tolerance_r
    ok_s = out["avg_entry_slippage_bps"] is None or out["avg_entry_slippage_bps"] <= s.live.slippage_tolerance_bps
    out["within_tolerance"] = bool(ok_r and ok_s and len(paired) >= min_n)
    msg = [f"{len(paired)} paired trades; actual {out['actual_expectancy_r']:+.3f}R vs backtest "
           f"{out['backtest_expectancy_r']:+.3f}R (drift {out['mean_drift_r']:+.3f}R, tolerance ±{s.live.drift_tolerance_r}R)"]
    if out["avg_entry_slippage_bps"] is not None:
        msg.append(f"avg entry slippage {out['avg_entry_slippage_bps']:.1f} bps (tolerance {s.live.slippage_tolerance_bps})")
    if len(paired) < min_n:
        msg.append(f"need at least {min_n} paired trades before drift can be judged")
    out["verdict"] = "; ".join(msg)
    return out
