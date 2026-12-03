"""Lookahead prevention: signals/features at bar t must not change when future bars are removed
or altered, and trades must enter strictly after the signal bar."""
import numpy as np
import pandas as pd
import pytest

from swingdesk.backtest.costs import CostModel
from swingdesk.backtest.engine import simulate_symbol
from swingdesk.data.providers import synthetic_bars
from swingdesk.features.indicators import base_features, market_features
from swingdesk.strategies import REGISTRY


@pytest.fixture(scope="module")
def bars():
    df = synthetic_bars("LOOK", "2010-01-01", "2016-12-31", seed=42)
    df["volume"] *= 50
    return df


def test_features_are_causal(bars):
    full = base_features(bars)
    cut = 900
    part = base_features(bars.iloc[:cut])
    a = full.iloc[:cut]
    pd.testing.assert_frame_equal(a, part, check_exact=False, rtol=1e-9, atol=1e-12)


def test_features_ignore_future_shocks(bars):
    shocked = bars.copy()
    shocked.iloc[1000:, :4] *= 3.0  # wild future prices
    a = base_features(bars).iloc[:1000]
    b = base_features(shocked).iloc[:1000]
    pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-9, atol=1e-12)


def test_market_features_causal(bars):
    a = market_features(bars).iloc[:800]
    b = market_features(bars.iloc[:800])
    pd.testing.assert_frame_equal(a, b, check_exact=False, rtol=1e-9, atol=1e-12)


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_strategy_signals_causal(bars, name):
    strat = REGISTRY[name]()
    rank = pd.Series(np.abs(np.sin(np.arange(len(bars)) / 7.0)), index=bars.index)  # fake cross-sectional rank
    mkt = market_features(bars)

    def ctx(n=None):
        sl = slice(None, n)
        return {"rs_rank": rank.iloc[sl], "rev_rank": rank.iloc[sl], "ml_rank": rank.iloc[sl], "market": mkt.iloc[sl]}

    full = strat.signals(bars, base_features(bars), ctx())
    for cut in (700, 1100, 1500):
        part_df = bars.iloc[:cut]
        part = strat.signals(part_df, base_features(part_df), ctx(cut))
        expected = full[full.index < bars.index[cut]]
        pd.testing.assert_frame_equal(expected, part, check_exact=False, rtol=1e-9, check_freq=False)


@pytest.mark.parametrize("name", sorted(REGISTRY))
def test_entries_strictly_after_signal(bars, name):
    strat = REGISTRY[name]()
    f = base_features(bars)
    sig = strat.signals(bars, f, {"rs_rank": pd.Series(0.95, index=bars.index)})
    res = simulate_symbol("LOOK", bars, sig, CostModel(), f["dollar_vol20"], f["vol20"])
    t = res.trades
    if len(t):
        assert (t["entry_date"] > t["signal_date"]).all()
        assert (t["exit_date"] >= t["entry_date"]).all()
        # entry price is the next bar's open (+costs), never the signal bar's close
        nxt_open = bars["open"].reindex(t["entry_date"]).to_numpy()
        np.testing.assert_allclose(t["entry_raw"].to_numpy(), nxt_open)


def test_engine_gap_through_stop_fills_at_open():
    idx = pd.bdate_range("2020-01-01", periods=6)
    df = pd.DataFrame({"open": [100, 100, 100, 90, 90, 90], "high": [101, 101, 101, 91, 91, 91],
                       "low": [99, 99, 99, 89, 89, 89], "close": [100, 100, 100, 90, 90, 90],
                       "volume": [1e7] * 6}, index=idx)
    sig = pd.DataFrame({"entry_ref": [100.0], "stop": [95.0], "target": [110.0], "max_hold": [5], "r_multiple": [2.0],
                        "stop_atr": [2.0], "why": ["x"], "strategy": ["t"]}, index=[idx[1]])
    dv = pd.Series(1e9, index=idx)
    vol = pd.Series(0.0, index=idx)
    t = simulate_symbol("X", df, sig, CostModel(min_half_spread_bps=0, spread_coef=0, slippage_vol_coef=0,
                                                regulatory_fee_bps=0), dv, vol).trades
    assert len(t) == 1
    row = t.iloc[0]
    assert row["exit_reason"] == "stop_gap"
    assert row["exit_raw"] == 90  # filled at the gap open, worse than the stop
    assert row["r_gross"] == pytest.approx(-2.0)


def test_engine_stop_first_when_both_touched():
    idx = pd.bdate_range("2020-01-01", periods=4)
    df = pd.DataFrame({"open": [100, 100, 100, 100], "high": [101, 101, 120, 101], "low": [99, 99, 80, 99],
                       "close": [100] * 4, "volume": [1e7] * 4}, index=idx)
    sig = pd.DataFrame({"entry_ref": [100.0], "stop": [95.0], "target": [110.0], "max_hold": [3], "r_multiple": [2.0],
                        "stop_atr": [2.0], "why": ["x"], "strategy": ["t"]}, index=[idx[0]])
    z = pd.Series(0.0, index=idx)
    t = simulate_symbol("X", df, sig, CostModel(), pd.Series(1e9, index=idx), z).trades
    assert t.iloc[0]["exit_reason"] == "stop"


def test_engine_costs_reduce_r():
    idx = pd.bdate_range("2020-01-01", periods=5)
    df = pd.DataFrame({"open": [100] * 5, "high": [100, 100, 111, 100, 100], "low": [99] * 5,
                       "close": [100] * 5, "volume": [1e6] * 5}, index=idx)
    sig = pd.DataFrame({"entry_ref": [100.0], "stop": [95.0], "target": [110.0], "max_hold": [3], "r_multiple": [2.0],
                        "stop_atr": [2.0], "why": ["x"], "strategy": ["t"]}, index=[idx[0]])
    t = simulate_symbol("X", df, sig, CostModel(), pd.Series(5e7, index=idx), pd.Series(0.02, index=idx)).trades
    r = t.iloc[0]
    assert r["exit_reason"] == "target"
    assert r["r_gross"] == pytest.approx(2.0)
    assert r["r_net"] < r["r_gross"]
    assert r["cost_r"] > 0


def test_ml_ranker_walk_forward_has_no_lookahead(synth):
    """Scores for years before a cutoff must be identical whether or not later data exists."""
    from swingdesk.features.ml_ranker import compute_ml_scores

    ds = synth(10, start="2004-01-01", end="2014-12-31").prepare()
    full = compute_ml_scores(ds, embargo_days=25, first_year=2009, use_cache=False, min_train_rows=300)
    part = compute_ml_scores(ds.view("2012-01-01"), embargo_days=25, first_year=2009, use_cache=False,
                             min_train_rows=300)
    assert len(part) > 100
    a = full[full.index < pd.Timestamp("2012-01-01")].dropna(how="all")
    b = part.dropna(how="all")
    pd.testing.assert_frame_equal(a, b.reindex(index=a.index, columns=a.columns), check_freq=False,
                                  check_names=False, rtol=1e-6)


def test_earnings_drift_signals_only_on_reaction_days_and_causal(bars):
    from swingdesk.data.earnings import load_events  # noqa: F401  (module import check)
    strat = REGISTRY["earnings_drift"](min_surprise=0.05, min_reaction=-1.0)
    rd = bars.index[[300, 600, 900, 1200]]
    ev = pd.DataFrame({"reaction_date": rd, "surprise": [0.10, 0.02, 0.20, 0.08]})
    spy = bars["close"] * 0 + 100.0
    ctx = lambda n=None: {"earnings": ev[ev["reaction_date"] < (bars.index[n] if n else bars.index[-1] + pd.Timedelta(days=1))],  # noqa: E731
                          "market_close": spy.iloc[:n] if n else spy}
    full = strat.signals(bars, base_features(bars), ctx())
    assert set(full.index) <= {rd[0], rd[2], rd[3]}          # 2% surprise is below the 5% threshold
    part = strat.signals(bars.iloc[:1000], base_features(bars.iloc[:1000]), ctx(1000))
    pd.testing.assert_frame_equal(full[full.index < bars.index[1000]], part, check_freq=False)


def test_earnings_reaction_day_mapping():
    from swingdesk.data import earnings as E
    cal = pd.bdate_range("2024-01-01", periods=30)
    df = pd.DataFrame({"ts": pd.to_datetime(["2024-01-03 16:00", "2024-01-10 07:00", "2024-01-12 16:05"]),
                       "eps_est": 1.0, "eps_rep": 1.1, "surprise_pct": [10.0, 5.0, -3.0]})
    import tempfile, pathlib
    d = pathlib.Path(tempfile.mkdtemp())
    df.to_parquet(d / "XYZ.parquet")
    orig = E.cache_dir
    E.cache_dir = lambda: d
    try:
        ev = E.load_events("XYZ", cal)
    finally:
        E.cache_dir = orig
    # after-close report -> next session; pre-market report -> same session; Friday after close -> Monday
    assert list(ev["reaction_date"].dt.strftime("%Y-%m-%d")) == ["2024-01-04", "2024-01-10", "2024-01-15"]
