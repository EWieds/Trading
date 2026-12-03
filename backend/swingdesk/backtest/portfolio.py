"""Portfolio-level simulation of a trade list with fixed-fractional risk sizing,
position limits and daily mark-to-market.

Trades are considered in entry order (ties: alphabetical, deterministic). A trade
is taken only if a slot is free at the entry open. Shares = equity * risk / risk_ps,
capped by max_position_pct and by participation in average daily volume.
"""
from __future__ import annotations

import zlib

import numpy as np
import pandas as pd

from .metrics import perf_stats


def simulate_portfolio(trades: pd.DataFrame, closes: dict[str, pd.Series], calendar: pd.DatetimeIndex,
                       initial_equity: float = 100_000, risk_per_trade: float = 0.005, max_positions: int = 10,
                       max_position_pct: float = 0.15, max_participation: float = 0.01,
                       max_gross_exposure: float = 1.0) -> dict:
    cal = pd.DatetimeIndex(calendar)
    daily_pnl = np.zeros(len(cal))
    exposure = np.zeros(len(cal))
    taken = []
    open_pos: list[tuple[int, float]] = []  # (exit index, entry notional)
    if trades is None or trades.empty:
        eq = pd.Series(initial_equity, index=cal)
        return {"equity": eq, "trades": trades, "stats": perf_stats(eq, pd.DataFrame())}
    # Same-day ties broken by a deterministic hash (not alphabetically, which would bias toward A-tickers).
    t = trades.assign(_tb=[zlib.crc32(f"{a}|{b}".encode()) for a, b in zip(trades["symbol"], trades["entry_date"])])
    t = t.sort_values(["entry_date", "_tb"]).drop(columns="_tb").reset_index(drop=True)
    ent_i = cal.get_indexer(t["entry_date"])
    ex_i = cal.get_indexer(t["exit_date"])
    running_pnl = 0.0
    last_day = -1
    for k, row in enumerate(t.itertuples(index=False)):
        d, x = ent_i[k], ex_i[k]
        if d < 0 or x < 0:
            continue
        open_pos = [(e, v) for e, v in open_pos if e >= d]
        if len(open_pos) >= max_positions:
            continue
        if d != last_day:
            running_pnl = float(daily_pnl[:d].sum())
            last_day = d
        equity = initial_equity + running_pnl
        if equity <= 0:
            break
        shares = np.floor(equity * risk_per_trade / row.risk_ps)
        shares = min(shares, np.floor(equity * max_position_pct / row.entry_price))
        if np.isfinite(row.adv) and row.adv > 0:
            shares = min(shares, np.floor(max_participation * row.adv / row.entry_price))
        room = max_gross_exposure * equity - sum(v for _, v in open_pos)
        shares = min(shares, np.floor(max(room, 0) / row.entry_price))
        if shares < 1:
            continue
        cs = closes[row.symbol]
        path = cs.reindex(cal[d:x + 1]).ffill().to_numpy()
        marks = path.copy()
        marks[-1] = row.exit_price
        prev = np.r_[row.entry_price, marks[:-1]]
        daily_pnl[d:x + 1] += shares * (marks - prev)
        exposure[d:x + 1] += shares * path
        open_pos.append((x, shares * row.entry_price))
        taken.append({**row._asdict(), "shares": int(shares), "pnl": float(shares * (row.exit_price - row.entry_price))})
    equity = pd.Series(initial_equity + np.cumsum(daily_pnl), index=cal)
    tk = pd.DataFrame(taken)
    stats = perf_stats(equity, tk)
    stats["avg_exposure"] = float(np.mean(exposure / equity.to_numpy())) if len(equity) else 0.0
    return {"equity": equity, "trades": tk, "stats": stats, "exposure": pd.Series(exposure, index=cal),
            "daily_pnl": pd.Series(daily_pnl, index=cal)}
