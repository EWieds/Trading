"""Trade simulator for daily-bar swing setups (no lookahead by construction).

Timeline for a signal on bar t (computed from data up to and including t's close):
  * entry at the OPEN of bar t+1 (+ entry costs). If that open is already at/below
    the stop or at/above the target, the setup is void and no trade is taken
    (a bracket order would be pointless), recorded as `skipped_gap`.
  * from the entry bar on, each bar is checked in this order (conservative):
      1. open <= stop (bars after entry)  -> exit at open (gap through stop)
      2. low  <= stop                     -> exit at stop
      3. open >= target (bars after entry)-> exit at open
      4. high >= target                   -> exit at target
    If stop and target are both touched in one bar, the stop is assumed first.
  * otherwise exit at the close of the max_hold-th bar (time exit).
One open trade per symbol per strategy: new signals are ignored until the
previous trade has exited.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .costs import CostModel

TRADE_COLS = ["symbol", "strategy", "signal_date", "entry_date", "exit_date", "entry_price", "exit_price",
              "entry_raw", "exit_raw", "stop", "target", "risk_ps", "r_planned", "r_gross", "r_net", "cost_r",
              "exit_reason", "bars_held", "hit_target", "adv", "stop_atr"]


@dataclass
class SimResult:
    trades: pd.DataFrame
    skipped_gap: int
    pending: int


def simulate_symbol(symbol: str, df: pd.DataFrame, signals: pd.DataFrame, costs: CostModel,
                    dollar_vol: pd.Series, daily_vol: pd.Series, eligible: pd.Series | None = None) -> SimResult:
    """Simulate trades for one symbol. `signals` index = signal dates (subset of df.index)."""
    if signals is None or signals.empty:
        return SimResult(pd.DataFrame(columns=TRADE_COLS), 0, 0)
    idx = df.index
    o = df["open"].to_numpy()
    h = df["high"].to_numpy()
    lo = df["low"].to_numpy()
    c = df["close"].to_numpy()
    n = len(idx)
    pos = idx.get_indexer(signals.index)
    adv = dollar_vol.reindex(signals.index).to_numpy()
    vol = daily_vol.reindex(signals.index).to_numpy()
    cst = costs.side_costs(signals["entry_ref"].to_numpy(), adv, vol)
    elig = np.ones(len(signals), dtype=bool) if eligible is None else eligible.reindex(signals.index).fillna(False).to_numpy()

    rows = []
    skipped = pending = 0
    busy_until = -1
    stops = signals["stop"].to_numpy()
    targets = signals["target"].to_numpy()
    holds = signals["max_hold"].to_numpy().astype(int)
    strat = signals["strategy"].to_numpy()
    stop_atr = signals["stop_atr"].to_numpy() if "stop_atr" in signals else np.full(len(signals), np.nan)
    for k in range(len(signals)):
        i = pos[k]
        if i < 0 or not elig[k] or i <= busy_until or not np.isfinite(adv[k]):
            continue
        j = i + 1
        if j >= n:
            pending += 1
            continue
        stop, target = stops[k], targets[k]
        if o[j] <= stop or o[j] >= target:
            skipped += 1
            continue
        last = min(j + holds[k] - 1, n - 1)
        hh, ll, oo = h[j:last + 1], lo[j:last + 1], o[j:last + 1]
        gap_stop = oo <= stop
        gap_stop[0] = False
        gap_tgt = oo >= target
        gap_tgt[0] = False
        stop_hit = gap_stop | (ll <= stop)
        tgt_hit = gap_tgt | (hh >= target)
        s_i = int(np.argmax(stop_hit)) if stop_hit.any() else 10**9
        t_i = int(np.argmax(tgt_hit)) if tgt_hit.any() else 10**9
        entry_raw = o[j]
        if s_i <= t_i and s_i < 10**9:
            e = j + s_i
            exit_raw = oo[s_i] if gap_stop[s_i] else stop
            reason = "stop_gap" if gap_stop[s_i] else "stop"
            exit_cost = cst["stop"][k]
        elif t_i < 10**9:
            e = j + t_i
            exit_raw = oo[t_i] if gap_tgt[t_i] else target
            reason = "target_gap" if gap_tgt[t_i] else "target"
            exit_cost = cst["exit"][k]
        else:
            e = last
            exit_raw = c[last]
            reason = "time" if last == j + holds[k] - 1 else "end_of_data"
            exit_cost = cst["exit"][k]
        entry_px = entry_raw * (1 + cst["entry"][k])
        exit_px = exit_raw * (1 - exit_cost)
        risk_ps = entry_px - stop
        if risk_ps <= 0:
            skipped += 1
            continue
        r_gross = (exit_raw - entry_raw) / (entry_raw - stop)
        r_net = (exit_px - entry_px) / risk_ps
        rows.append((symbol, strat[k], idx[i], idx[j], idx[e], entry_px, exit_px, entry_raw, exit_raw, stop, target,
                     risk_ps, (target - entry_raw) / (entry_raw - stop), r_gross, r_net, r_gross - r_net, reason,
                     e - j + 1, reason.startswith("target"), adv[k], stop_atr[k]))
        busy_until = e
    return SimResult(pd.DataFrame(rows, columns=TRADE_COLS), skipped, pending)


def entry_cost_estimate_r(entry_ref: float, stop: float, adv: float, daily_vol: float, costs: CostModel) -> float:
    """Expected round-trip cost in R units for a planned trade (used by the trade gate)."""
    cst = costs.side_costs(np.array([entry_ref]), np.array([adv]), np.array([daily_vol]))
    risk = entry_ref - stop
    if risk <= 0:
        return float("inf")
    rt = entry_ref * (cst["entry"][0] + 0.5 * (cst["exit"][0] + cst["stop"][0]))
    return float(rt / risk)
