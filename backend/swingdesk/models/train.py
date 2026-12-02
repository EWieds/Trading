"""Train the confidence model on research trades, evaluate walk-forward OOS, then one
holdout evaluation through the HoldoutGuard, and publish the report."""
from __future__ import annotations

import json

import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.runner import load_dataset, run_specs
from ..config import REPO_ROOT, Settings, get_settings
from ..db import StrategyStatus, session_scope
from ..strategies.base import StrategySpec
from ..validation.holdout import HoldoutAlreadyUsed, HoldoutGuard
from ..validation.splits import in_window, windows
from .confidence import MODEL_VERSION, load_research_trades, score_block, train_and_evaluate, write_report


def train_confidence(s: Settings | None = None) -> dict:
    s = s or get_settings()
    trades = load_research_trades()
    if trades.empty:
        raise RuntimeError("no research trades found: run `swingdesk research` first")
    model, report = train_and_evaluate(trades, s)
    model.save()
    # one-shot holdout evaluation of the frozen model on every strategy's selected config
    with session_scope() as ses:
        specs = [StrategySpec(r.strategy, r.params) for r in ses.query(StrategyStatus).all() if r.params]
    guard = HoldoutGuard(s, lambda: load_dataset(s))
    spec = StrategySpec("confidence_model", {"version": MODEL_VERSION, "model": s.confidence.model,
                                             "calibration": s.confidence.calibration,
                                             "strategies": sorted(x.name for x in specs)})

    def fn(full):
        costs = CostModel.from_cfg(s.costs)
        res = run_specs(full, specs, costs, with_features=True)
        w = windows(s.splits, full.calendar.max())["holdout"]
        ht = pd.concat([in_window(v["trades"], w) for v in res.values() if len(v["trades"])], ignore_index=True)
        ht = ht[ht["exit_reason"] != "end_of_data"]
        raw_model = model.use_model
        model.use_model = True
        p, _ = model.predict(ht)
        model.use_model = raw_model
        base = ht["strategy"].map(model.base_rates).fillna(0.4).to_numpy()
        out = score_block(p, base, ht["hit_target"].astype(int).to_numpy())
        return json.loads(json.dumps(out, default=float))

    try:
        report["holdout"] = guard.evaluate(spec, fn)
    except HoldoutAlreadyUsed:
        report["holdout"] = guard.stored_result(spec)
        report["holdout_note"] = "holdout already evaluated for this exact model configuration; stored result shown"
    write_report(report, REPO_ROOT / "reports")
    return report
