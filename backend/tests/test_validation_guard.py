"""Holdout guard, splits/purging, trial registry, statistics, and the full pipeline on synthetic data."""
import json

import numpy as np
import pandas as pd
import pytest

from swingdesk.config import get_settings
from swingdesk.db import HoldoutAccess, session_scope
from swingdesk.strategies.base import StrategySpec
from swingdesk.validation.holdout import HoldoutAlreadyUsed, HoldoutGuard, HoldoutLeak, assert_research_view, config_hash
from swingdesk.validation.registry import TrialRegistry
from swingdesk.validation.splits import Window, in_window, purged_train
from swingdesk.validation.stats import bootstrap_ci, deflated_sharpe, expected_max_sharpe, probabilistic_sharpe


def test_holdout_single_evaluation_and_logging():
    s = get_settings()
    calls = []
    guard = HoldoutGuard(s, lambda: "FULL")
    spec = StrategySpec("trend_breakout", {"lookback": 55})
    r = guard.evaluate(spec, lambda ds: calls.append(ds) or {"x": 1})
    assert r == {"x": 1} and calls == ["FULL"]
    with pytest.raises(HoldoutAlreadyUsed):
        guard.evaluate(spec, lambda ds: calls.append(ds) or {"x": 2})
    assert len(calls) == 1  # second evaluation never ran
    with session_scope() as ses:
        rows = ses.query(HoldoutAccess).all()
        assert [x.granted for x in rows] == [True, False]
        assert rows[0].result == {"x": 1}
    assert guard.stored_result(spec) == {"x": 1}
    assert guard.family_evaluations("trend_breakout") == 1


def test_holdout_crash_still_consumes_shot():
    guard = HoldoutGuard(get_settings(), lambda: None)
    spec = StrategySpec("gap_fill", {"min_gap": 0.03})

    def boom(_):
        raise ValueError("crash")

    with pytest.raises(ValueError):
        guard.evaluate(spec, boom)
    with pytest.raises(HoldoutAlreadyUsed):
        guard.evaluate(spec, lambda d: {})


def test_config_hash_changes_with_costs_and_params():
    s = get_settings()
    a = config_hash(StrategySpec("x", {"p": 1}), s)
    b = config_hash(StrategySpec("x", {"p": 2}), s)
    s2 = s.model_copy(deep=True)
    s2.costs.spread_coef = 1.0
    c = config_hash(StrategySpec("x", {"p": 1}), s2)
    assert len({a, b, c}) == 3


def test_research_view_blocks_holdout(synth):
    s = get_settings()
    ds = synth(3).prepare()
    with pytest.raises(HoldoutLeak):
        assert_research_view(ds, s)
    view = ds.view(s.splits.holdout_start)
    assert_research_view(view, s)
    assert view.calendar.max() < pd.Timestamp(s.splits.holdout_start)
    assert all(df.index.max() < pd.Timestamp(s.splits.holdout_start) for df in view.bars.values())


def _trades(entries, exits):
    return pd.DataFrame({"entry_date": pd.to_datetime(entries), "exit_date": pd.to_datetime(exits), "r_net": 0.0})


def test_purging_and_embargo():
    t = _trades(["2018-12-01", "2018-12-20", "2019-01-05", "2019-03-01"],
                ["2018-12-10", "2019-01-10", "2019-01-20", "2019-03-10"])
    w = Window("v", pd.Timestamp("2019-01-01"), pd.Timestamp("2019-12-31"))
    inside = in_window(t, w)
    assert list(inside["entry_date"].dt.strftime("%m-%d")) == ["01-05", "03-01"]  # spanning trade purged
    emb = in_window(t, w, embargo_days=10)
    assert list(emb["entry_date"].dt.strftime("%m-%d")) == ["03-01"]
    tr = purged_train(t, pd.Timestamp("2019-01-01"), embargo_days=10)
    assert list(tr["exit_date"].dt.strftime("%m-%d")) == ["12-10"]  # label known before cutoff only


def test_trial_registry_counts_distinct():
    reg = TrialRegistry()
    for i in range(3):
        reg.log("r1", StrategySpec("a", {"p": i}), "train", {"n_trades": 10, "expectancy_r": 0.1, "sharpe": 0.5 + i})
    reg.log("r2", StrategySpec("a", {"p": 0}), "train", {"n_trades": 10, "expectancy_r": 0.1, "sharpe": 0.5})
    assert reg.n_distinct() == 3
    assert reg.n_distinct("a") == 3
    assert len(reg.sharpe_values()) == 3


def test_deflated_sharpe_penalises_many_trials():
    rng = np.random.default_rng(0)
    r = rng.normal(0.0005, 0.01, 2500)
    few = deflated_sharpe(r, 2, np.array([0.01, 0.03]))
    many = deflated_sharpe(r, 500, rng.normal(0.02, 0.02, 500))
    assert many["dsr"] < few["dsr"]
    assert expected_max_sharpe(1000, 0.0004) > expected_max_sharpe(10, 0.0004)
    assert probabilistic_sharpe(0.05, 1000, 0, 3) > 0.9


def test_bootstrap_ci_contains_mean():
    x = np.random.default_rng(1).normal(0.2, 1, 500)
    ci = bootstrap_ci(x)
    assert ci["lo"] < 0.2 < ci["hi"]


def test_pipeline_end_to_end_synthetic(tmp_path, monkeypatch, synth):
    """Full pipeline incl. one holdout evaluation; second run must reuse the stored holdout result."""
    from swingdesk.validation import pipeline

    ds = synth(8)
    monkeypatch.setattr(pipeline, "load_dataset", lambda s, cutoff=None, **kw: ds.view(cutoff) if cutoff else ds.prepare())
    monkeypatch.setattr(pipeline, "REPO_ROOT", tmp_path)
    s = get_settings().model_copy(deep=True)
    out = pipeline.run_research(s, strategies=["pullback_uptrend", "gap_fill"], random_runs=3, processes=1,
                                reports_dir=tmp_path / "reports")
    assert {x["strategy"] for x in out["strategies"]} == {"pullback_uptrend", "gap_fill"}
    card = json.loads((tmp_path / "reports" / "pullback_uptrend.json").read_text())
    assert card["holdout"] is not None
    assert {g["name"] for g in card["gates"]} >= {"deflated_sharpe", "beats_random_entries", "holdout_consistent"}
    assert (tmp_path / "reports" / "pullback_uptrend.md").read_text().startswith("# Report card")
    assert card["status"] in ("ACCEPTED", "REJECTED")
    # holdout window must not overlap validation
    assert card["holdout"]["window"]["start"] >= s.splits.holdout_start
    out2 = pipeline.run_research(s, strategies=["pullback_uptrend"], random_runs=3, processes=1,
                                 reports_dir=tmp_path / "reports")
    card2 = json.loads((tmp_path / "reports" / "pullback_uptrend.json").read_text())
    assert card2["holdout"] == card["holdout"]
    assert "already evaluated" in card2.get("holdout_note", "")
    assert out2["n_trials_total"] == out["n_trials_total"]  # same configs, no inflation
