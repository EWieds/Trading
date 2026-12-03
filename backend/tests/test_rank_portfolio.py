"""Ranked-portfolio engine: execution timing, costs, causality, alpha/beta, fundamentals lags."""
import numpy as np
import pandas as pd
import pytest

from swingdesk.backtest.rank_portfolio import PanelContext, alpha_beta, month_end_dates, simulate_rank
from swingdesk.strategies.rank import momentum_12_1


def _ctx(close: pd.DataFrame, open_: pd.DataFrame | None = None, cost: float = 0.0) -> PanelContext:
    cal = close.index
    open_ = close.copy() if open_ is None else open_
    spy = pd.DataFrame({"open": 100.0, "close": 100.0}, index=cal)
    market = pd.DataFrame({"mkt_above_200": 1.0}, index=cal)
    return PanelContext(cal, close, open_, pd.DataFrame(True, index=cal, columns=close.columns),
                        pd.DataFrame(cost, index=cal, columns=close.columns), pd.DataFrame(0.02, index=cal, columns=close.columns),
                        spy, market)


def test_new_holding_does_not_earn_overnight_gap_before_purchase():
    cal = pd.bdate_range("2024-01-01", "2024-03-29")
    close = pd.DataFrame({"A": 100.0, "B": 100.0}, index=cal)
    open_ = close.copy()
    me = month_end_dates(cal)[0]               # signal at Jan month-end close
    nxt = cal[cal.get_loc(me) + 1]
    open_.loc[nxt:, "B"] = 110.0                  # B gaps up overnight into the execution open
    close.loc[nxt:, "B"] = 110.0
    scores = pd.DataFrame({"A": 0.0, "B": 1.0}, index=cal)  # B ranked top
    res = simulate_rank(_ctx(close, open_), scores, 1, cal[0], cal[-1])
    # bought at the 110 open: the 10% gap belongs to the previous holder (cash), not to the new position
    assert res["returns"].loc[nxt] == pytest.approx(0.0)
    assert (1 + res["returns"]).prod() == pytest.approx(1.0)


def test_holding_earns_moves_after_purchase_and_pays_costs():
    cal = pd.bdate_range("2024-01-01", "2024-03-29")
    close = pd.DataFrame({"A": 100.0}, index=cal)
    me = month_end_dates(cal)[0]
    later = cal[cal.get_loc(me) + 5]
    close.loc[later:, "A"] = 120.0
    scores = pd.DataFrame({"A": 1.0}, index=cal)
    res = simulate_rank(_ctx(close, cost=0.001), scores, 1, cal[0], cal[-1])
    total = (1 + res["returns"]).prod() - 1
    assert total == pytest.approx(1.2 * (1 - 0.001) - 1, rel=1e-6)  # one buy at 10bp, no sells
    assert res["costs"].sum() == pytest.approx(0.001)


def test_momentum_scores_are_causal():
    rng = np.random.default_rng(0)
    cal = pd.bdate_range("2015-01-01", periods=700)
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.01, (700, 5)), axis=0)), index=cal, columns=list("ABCDE"))
    full = momentum_12_1(_ctx(close))
    part = momentum_12_1(_ctx(close.iloc[:500]))
    pd.testing.assert_frame_equal(full.iloc[:500], part, check_freq=False)


def test_alpha_beta_of_the_market_itself():
    rng = np.random.default_rng(1)
    cal = pd.bdate_range("2015-01-01", periods=1500)
    m = pd.Series(rng.normal(0.0004, 0.01, 1500), index=cal)
    ab = alpha_beta(m, m)
    assert ab["beta"] == pytest.approx(1.0, abs=1e-9) and abs(ab["alpha_annual"]) < 1e-9
    lev = alpha_beta(2 * m, m)
    assert lev["beta"] == pytest.approx(2.0, abs=0.05)


def test_fundamentals_respect_filing_lag(monkeypatch):
    from swingdesk.data import fundamentals as F

    frames = {"annual_net_income": pd.DataFrame({"cik": [1], "start": ["2019-01-01"], "end": ["2019-12-31"], "val": [100.0]})}
    monkeypatch.setattr(F, "_frames", lambda kind, key: frames.get(f"{kind}_{key}", pd.DataFrame(columns=["cik", "end", "val"])))
    s = F._series("annual", "net_income", 1, F.LAG_DAYS["annual"])
    assert s.index[0] == pd.Timestamp("2019-12-31") + pd.Timedelta(days=90)
