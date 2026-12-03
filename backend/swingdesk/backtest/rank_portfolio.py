"""Cross-sectional ranked-portfolio backtester (monthly rebalance).

Timeline: scores are read at the CLOSE of the last trading day of each month
(signal date d, using only data <= d). Trades execute at the OPEN of the next
session e: the old portfolio earns close(d)->open(e), the new one open(e)->close(e).
Between rebalances weights drift with prices. Turnover pays the same per-side
spread + volatility-scaled slippage as the swing backtester. Cash earns 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..features.indicators import base_features
from .costs import CostModel
from .metrics import max_drawdown, sharpe


@dataclass
class PanelContext:
    calendar: pd.DatetimeIndex
    close: pd.DataFrame
    open: pd.DataFrame
    eligible: pd.DataFrame
    side_cost: pd.DataFrame          # per-side cost fraction at each date (spread + slippage)
    vol20: pd.DataFrame
    spy: pd.DataFrame
    market: pd.DataFrame
    extra: dict = field(default_factory=dict)  # lazily attached panels (fundamentals, ml scores, ...)

    @property
    def symbols(self) -> list[str]:
        return list(self.close.columns)


def build_panel_context(ds, costs: CostModel) -> PanelContext:
    cal = ds.calendar
    close, open_, elig, cost, vol = {}, {}, {}, {}, {}
    for sym, df in ds.bars.items():
        if len(df) < ds.min_history:
            continue
        f = base_features(df)
        e = ds.eligible(sym, df, f)
        if not e.any():
            continue
        close[sym] = df["close"]
        open_[sym] = df["open"]
        elig[sym] = e
        sc = costs.side_costs(df["close"].to_numpy(), f["dollar_vol20"].to_numpy(), f["vol20"].to_numpy())
        cost[sym] = pd.Series(sc["entry"], index=df.index)
        vol[sym] = f["vol20"]
    mk = lambda d: pd.DataFrame(d).reindex(cal)  # noqa: E731
    return PanelContext(cal, mk(close), mk(open_), mk(elig).fillna(False).astype(bool), mk(cost).ffill(),
                        mk(vol), ds.spy, ds.market, extra={"bars": ds.bars})


def month_end_dates(cal: pd.DatetimeIndex, start=None, end=None) -> pd.DatetimeIndex:
    s = pd.Series(cal, index=cal)
    me = pd.DatetimeIndex(s.groupby([cal.year, cal.month]).max().to_numpy())
    if start is not None:
        me = me[me >= pd.Timestamp(start)]
    if end is not None:
        me = me[me <= pd.Timestamp(end)]
    return me


def select(scores_row: pd.Series, elig_row: pd.Series, top_n: int) -> list[str]:
    s = scores_row[elig_row.reindex(scores_row.index).fillna(False).to_numpy()].dropna()
    if s.empty:
        return []
    return list(s.nlargest(top_n).index)


def simulate_rank(ctx: PanelContext, scores: pd.DataFrame | None, top_n: int, start, end,
                  weighting: str = "equal", market_filter: bool = False, picker=None, rebalance_every: int = 1) -> dict:
    """Daily returns of a monthly-rebalanced top-N portfolio. `picker(d) -> list[str]` overrides scores
    (used for random and equal-weight-universe benchmarks)."""
    cal = ctx.calendar
    i0, i1 = cal.searchsorted(pd.Timestamp(start)), cal.searchsorted(pd.Timestamp(end), side="right")
    days = cal[i0:i1]
    C = ctx.close.reindex(columns=ctx.symbols).to_numpy()
    O = ctx.open.reindex(columns=ctx.symbols).to_numpy()
    col = {s: k for k, s in enumerate(ctx.symbols)}
    rebal = set(month_end_dates(cal, start, end)[::rebalance_every])
    spy_above = (ctx.market["mkt_above_200"] > 0.5).reindex(cal).fillna(False)
    w: dict[int, float] = {}
    rets = np.zeros(len(days))
    turnover = np.zeros(len(days))
    costs_paid = np.zeros(len(days))
    nhold = np.zeros(len(days))
    pending: dict[int, float] | None = None
    for t, d in enumerate(days):
        gi = i0 + t
        if pending is not None:
            # execution day: overnight on old weights, intraday on new weights, pay turnover
            r_on = sum(wi * _r(O[gi, k], C[gi - 1, k]) for k, wi in w.items())
            w_open = {k: wi * (1 + _r(O[gi, k], C[gi - 1, k])) / (1 + r_on) for k, wi in w.items()}
            keys = set(w_open) | set(pending)
            to = sum(abs(pending.get(k, 0.0) - w_open.get(k, 0.0)) for k in keys)
            cst = sum(abs(pending.get(k, 0.0) - w_open.get(k, 0.0)) * _c(ctx.side_cost.iat[gi, k]) for k in keys)
            r_id = sum(wi * _r(C[gi, k], O[gi, k]) for k, wi in pending.items())
            rets[t] = (1 + r_on) * (1 + r_id) - 1 - cst
            turnover[t], costs_paid[t] = to, cst
            # weights are fractions of equity; cash = 1 - sum(w) drifts correctly with this update
            w = {k: wi * (1 + _r(C[gi, k], O[gi, k])) / (1 + r_id) for k, wi in pending.items()}
            pending = None
        elif t > 0 and w:
            r = {k: _r(C[gi, k], C[gi - 1, k]) for k in w}
            rp = sum(wi * r[k] for k, wi in w.items())
            rets[t] = rp
            w = {k: wi * (1 + r[k]) / (1 + rp) for k, wi in w.items()}
        nhold[t] = len(w)
        if d in rebal and t < len(days) - 1:
            if market_filter and not bool(spy_above.get(d, False)):
                names = []
            elif picker is not None:
                names = picker(d)
            else:
                names = select(scores.loc[d] if d in scores.index else pd.Series(dtype=float),
                               ctx.eligible.loc[d], top_n)
            ks = [col[s] for s in names if s in col]
            if not ks:
                pending = {}
            elif weighting == "inv_vol":
                v = np.array([ctx.vol20.iat[gi, k] for k in ks], dtype=float)
                v = np.where(np.isfinite(v) & (v > 0), v, np.nanmedian(v[np.isfinite(v)]) if np.isfinite(v).any() else 0.02)
                inv = 1 / v
                pending = {k: float(x) for k, x in zip(ks, inv / inv.sum())}
            else:
                pending = {k: 1.0 / len(ks) for k in ks}
    r = pd.Series(rets, index=days)
    return {"returns": r, "turnover": pd.Series(turnover, index=days), "costs": pd.Series(costs_paid, index=days),
            "holdings": pd.Series(nhold, index=days)}


def _r(a, b) -> float:
    if not (np.isfinite(a) and np.isfinite(b)) or b <= 0:
        return 0.0
    return a / b - 1


def _c(x) -> float:
    return float(x) if np.isfinite(x) else 0.002


def alpha_beta(r: pd.Series, m: pd.Series) -> dict:
    """OLS of monthly portfolio returns on monthly SPY returns; Newey-West (lag 3) t-stat for alpha."""
    pm = (1 + r).resample("ME").prod() - 1
    mm = (1 + m.reindex(r.index).fillna(0)).resample("ME").prod() - 1
    j = pd.concat([pm, mm], axis=1).dropna()
    if len(j) < 12:
        return {"alpha_annual": None, "beta": None, "alpha_t": None, "months": int(len(j))}
    y, x = j.iloc[:, 0].to_numpy(), j.iloc[:, 1].to_numpy()
    X = np.column_stack([np.ones(len(x)), x])
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    e = y - X @ b
    n, L = len(y), 3
    S = (X * e[:, None]).T @ (X * e[:, None])
    for lag in range(1, L + 1):
        wgt = 1 - lag / (L + 1)
        G = (X[lag:] * e[lag:, None]).T @ (X[:-lag] * e[:-lag, None])
        S += wgt * (G + G.T)
    XtX_inv = np.linalg.inv(X.T @ X)
    V = XtX_inv @ S @ XtX_inv
    se = float(np.sqrt(max(V[0, 0], 1e-18)))
    return {"alpha_annual": float((1 + b[0]) ** 12 - 1), "beta": float(b[1]), "alpha_t": float(b[0] / se),
            "months": int(n)}


def portfolio_stats(r: pd.Series, spy_ret: pd.Series, turnover: pd.Series | None = None,
                    costs: pd.Series | None = None) -> dict:
    eq = (1 + r).cumprod()
    years = max((r.index[-1] - r.index[0]).days / 365.25, 1e-9)
    out = {"start": str(r.index[0].date()), "end": str(r.index[-1].date()),
           "cagr": float(eq.iloc[-1] ** (1 / years) - 1), "sharpe": sharpe(r), "max_drawdown": max_drawdown(eq),
           "vol_annual": float(r.std() * np.sqrt(252)), "total_return": float(eq.iloc[-1] - 1)}
    out.update(alpha_beta(r, spy_ret))
    if turnover is not None:
        out["turnover_annual"] = float(turnover.sum() / years)
    if costs is not None:
        out["cost_drag_annual"] = float(costs.sum() / years)
    return out


def equity_points(r: pd.Series, every: int = 5, base: float = 100_000) -> list[dict]:
    eq = base * (1 + r).cumprod()
    e = eq.iloc[::every]
    return [{"date": str(d.date()), "equity": round(float(v), 2)} for d, v in e.items()]
