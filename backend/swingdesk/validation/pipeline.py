"""End-to-end validation pipeline producing a report card per strategy.

Order of operations (each step only sees what it is allowed to see):
 1. Load data truncated at the holdout start (holdout prices are not in memory).
 2. Evaluate every grid point of every strategy; log each one in the trial registry.
 3. Select ONE configuration per strategy on the TRAIN window using a
    plateau-smoothed objective (no peeking at validation).
 4. Walk-forward (anchored, yearly, purged + embargoed) re-selection to measure
    how stable the selection is and what truly out-of-sample results look like.
 5. Validation window analysis of the chosen configuration: costs-in expectancy,
    bootstrap CIs, portfolio simulation, Monte Carlo, regimes, sectors, deflated
    Sharpe, SPY + random-entry benchmarks, sensitivity -> validation gates.
 6. Final holdout: exactly one evaluation per configuration via HoldoutGuard.
 7. Status: ACCEPTED only if every validation AND holdout gate passes.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.metrics import buy_and_hold, perf_stats, trade_stats
from ..backtest.portfolio import simulate_portfolio
from ..backtest.runner import Dataset, closes_map, load_dataset, run_specs
from ..config import REPO_ROOT, Settings, get_settings
from ..data.universe import coverage_report
from ..db import StrategyStatus, session_scope
from ..logging_setup import get_logger
from ..strategies import REGISTRY
from ..strategies.base import StrategySpec
from .gates import holdout_gates, validation_gates
from .holdout import HoldoutAlreadyUsed, HoldoutGuard, assert_research_view
from .regimes import by_episode, by_group, by_regime, by_year, label_regimes
from .registry import TrialRegistry
from .report import render_markdown
from .sensitivity import plateau_scores, sensitivity_report
from .splits import in_window, purged_train, walk_forward_folds, windows
from .stats import bootstrap_ci, deflated_sharpe, monte_carlo_drawdowns

log = get_logger("pipeline")
REPORTS = REPO_ROOT / "reports"


def _clean(o):
    """JSON-safe conversion (numpy, timestamps, NaN)."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp,)):
        return str(o.date())
    return o


def _curve(eq: pd.Series, every: int = 5) -> list[dict]:
    if eq is None or len(eq) == 0:
        return []
    e = eq.iloc[::every]
    if e.index[-1] != eq.index[-1]:
        e = pd.concat([e, eq.iloc[[-1]]])
    return [{"date": str(d.date()), "equity": round(float(v), 2)} for d, v in e.items()]


def _window_cal(cal: pd.DatetimeIndex, a, b) -> pd.DatetimeIndex:
    return cal[(cal >= pd.Timestamp(a)) & (cal <= pd.Timestamp(b))]


def _portfolio(trades: pd.DataFrame, closes, cal, s: Settings) -> dict:
    b = s.backtest
    return simulate_portfolio(trades, closes, cal, b.initial_equity, b.risk_per_trade, b.max_positions,
                              b.max_position_pct, s.costs.max_participation)


def _spec_for(cls, p: dict) -> StrategySpec:
    return StrategySpec(cls.name, {**cls.default_params, **p})


def _select(trades_by_key: dict[tuple, pd.DataFrame], grid: dict, full_params: dict[tuple, dict],
            min_trades: int) -> tuple[tuple, dict, dict]:
    stats = {k: trade_stats(t) for k, t in trades_by_key.items()}
    scores = plateau_scores(stats, grid, full_params, min_trades)
    best = max(scores, key=lambda k: (scores[k], stats[k].get("n_trades") or 0))
    return best, stats, scores


def random_baseline(rv: Dataset, costs: CostModel, chosen_trades: pd.DataFrame, val_trades: pd.DataFrame, w,
                    s: Settings, max_hold: int, runs: int) -> dict:
    """Random entries on eligible (symbol, day) pairs with the strategy's exit geometry."""
    if val_trades is None or len(val_trades) < 5:
        return {"runs": 0, "p_value": None, "mean_expectancy_r": None}
    stop_atr = float(np.nanmedian(chosen_trades["stop_atr"])) if "stop_atr" in chosen_trades else 2.0
    target_r = float(np.nanmedian(chosen_trades["r_planned"]))
    probe = StrategySpec("random", {"prob": 0.01, "stop_atr": stop_atr, "target_r": target_r, "max_hold": max_hold,
                                    "seed": -1, "of": "probe"})
    pt = run_specs(rv, [probe], costs)[probe.key]["trades"]
    n0 = len(in_window(pt, w))
    prob = min(0.5, 0.01 * len(val_trades) / max(n0, 1))
    specs = [StrategySpec("random", {"prob": prob, "stop_atr": stop_atr, "target_r": target_r, "max_hold": max_hold,
                                     "seed": i, "of": "baseline"}) for i in range(runs)]
    res = run_specs(rv, specs, costs)
    exps = []
    for sp in specs:
        t = in_window(res[sp.key]["trades"], w)
        if len(t):
            exps.append(float(t["r_net"].mean()))
    exps = np.array(exps)
    strat = float(val_trades["r_net"].mean())
    return {
        "runs": int(len(exps)), "entry_probability": prob, "stop_atr": stop_atr, "target_r": target_r,
        "mean_expectancy_r": float(exps.mean()) if len(exps) else None,
        "p95_expectancy_r": float(np.quantile(exps, 0.95)) if len(exps) else None,
        "strategy_expectancy_r": strat,
        "p_value": float(((exps >= strat).sum() + 1) / (len(exps) + 1)) if len(exps) else None,
        "explanation": "Share of random-entry runs (same exits, same period, same universe) that did at least as well.",
    }


def _holdout_fn(spec: StrategySpec, s: Settings, costs: CostModel):
    def fn(full: Dataset) -> dict:
        w = windows(s.splits, full.calendar.max())["holdout"]
        res = run_specs(full, [spec], costs)[spec.key]
        tr = res["trades"]
        ht = in_window(tr, w)
        ht = ht[ht["exit_reason"] != "end_of_data"] if len(ht) else ht
        cal = _window_cal(full.calendar, w.start, w.end)
        pf = _portfolio(ht, closes_map(full), cal, s)
        spy = buy_and_hold(full.spy["close"], cal[0], cal[-1])
        return _clean({
            "window": {"start": str(w.start.date()), "end": str(cal[-1].date())},
            "trades": trade_stats(ht),
            "bootstrap_expectancy": bootstrap_ci(ht["r_net"].to_numpy() if len(ht) else np.array([])),
            "portfolio": {k: v for k, v in pf["stats"].items() if k != "exit_reasons"},
            "equity_curve": _curve(pf["equity"]),
            "spy": spy["stats"],
            "by_year": by_year(ht),
        })
    return fn


def run_research(settings: Settings | None = None, strategies: list[str] | None = None,
                 evaluate_holdout: bool = True, random_runs: int | None = None, processes: int | None = None,
                 reports_dir: Path = REPORTS, db_name: str = "swingdesk", db_path=None) -> dict:
    s = settings or get_settings()
    t0 = time.time()
    run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    costs = CostModel.from_cfg(s.costs)
    reg = TrialRegistry(db_name, db_path)
    reports_dir.mkdir(parents=True, exist_ok=True)

    rv = load_dataset(s, cutoff=s.splits.holdout_start)        # research view: no holdout bars in memory
    assert_research_view(rv, s)
    guard = HoldoutGuard(s, lambda: load_dataset(s), db_name, db_path)
    W = windows(s.splits)
    cal = rv.calendar
    closes = closes_map(rv)
    regimes = label_regimes(rv.spy)
    cov = coverage_report(rv.universe, rv.bars, pd.DatetimeIndex([pd.Timestamp(f"{y}-06-30") for y in range(2005, 2024)]))

    classes = [REGISTRY[n] for n in (strategies or list(REGISTRY))]
    specs_by_strat: dict[str, dict[tuple, StrategySpec]] = {}
    all_specs = []
    for cls in classes:
        d = {}
        for p in cls.grid():
            sp = _spec_for(cls, p)
            d[tuple(p[k] for k in cls.param_grid)] = sp
            all_specs.append(sp)
        specs_by_strat[cls.name] = d
    log.info(f"evaluating {len(all_specs)} configurations over {len(rv.bars)} symbols")
    results = run_specs(rv, all_specs, costs, with_features=True, processes=processes)

    # ---- trial registry: every configuration, train-window stats + train portfolio Sharpe
    train_cal = _window_cal(cal, W["train"].start, W["train"].end)
    train_pf_returns: dict[str, np.ndarray] = {}
    for sp in all_specs:
        tr = in_window(results[sp.key]["trades"], W["train"])
        pf = _portfolio(tr, closes, train_cal, s)
        st = {**trade_stats(tr), "sharpe": pf["stats"].get("sharpe")}
        train_pf_returns[sp.key] = pf["equity"].pct_change().dropna().to_numpy()
        reg.log(run_id, sp, "train", st)
    n_trials = reg.n_distinct()
    trial_sr = reg.sharpe_values("train") / np.sqrt(252)

    summary = {"run_id": run_id, "generated": time.strftime("%Y-%m-%d %H:%M"), "strategies": []}
    research_dir = REPO_ROOT / "var" / "research"
    research_dir.mkdir(parents=True, exist_ok=True)

    for cls in classes:
        grid = cls.param_grid
        keyed = specs_by_strat[cls.name]
        full_params = {k: sp.params for k, sp in keyed.items()}
        trades = {k: results[sp.key]["trades"] for k, sp in keyed.items()}

        # ---- selection on TRAIN only
        train_tr = {k: in_window(t, W["train"]) for k, t in trades.items()}
        chosen_key, train_stats, scores = _select(train_tr, grid, full_params, min_trades=50)
        spec = keyed[chosen_key]
        chosen_all = trades[chosen_key]

        # ---- walk-forward re-selection (anchored, purged + embargoed)
        folds = walk_forward_folds(s.walk_forward.first_test_year, W["validation"].end.year, s.walk_forward.test_window_years)
        wf_parts, wf_choices = [], []
        for f in folds:
            ptr = {k: purged_train(t, f.start, s.splits.embargo_days, W["train"].start) for k, t in trades.items()}
            fk, _, _ = _select(ptr, grid, full_params, min_trades=30)
            oos = in_window(trades[fk], f)
            wf_parts.append(oos)
            wf_choices.append({"fold": f.name, "params": {p: full_params[fk][p] for p in grid},
                               "oos_n": int(len(oos)), "oos_expectancy_r": float(oos["r_net"].mean()) if len(oos) else None})
        wf = pd.concat([p for p in wf_parts if len(p)], ignore_index=True) if any(len(p) for p in wf_parts) else chosen_all.iloc[:0]
        wf_val = in_window(wf, W["validation"])
        n_distinct_choices = len({json.dumps(c["params"], sort_keys=True) for c in wf_choices})

        # ---- validation window (fixed chosen config)
        val = in_window(chosen_all, W["validation"], s.splits.embargo_days)
        val_cal = _window_cal(cal, W["validation"].start, W["validation"].end)
        pf_val = _portfolio(val, closes, val_cal, s)
        spy_val = buy_and_hold(rv.spy["close"], val_cal[0], val_cal[-1])
        spy_train = buy_and_hold(rv.spy["close"], train_cal[0], train_cal[-1])
        rb = random_baseline(rv, costs, chosen_all, val, W["validation"], s, int(spec.params["max_hold"]),
                             random_runs if random_runs is not None else s.backtest.random_baseline_runs)
        dsr = deflated_sharpe(train_pf_returns[spec.key], n_trials, trial_sr)
        pre = chosen_all[(chosen_all["entry_date"] >= W["train"].start) & (chosen_all["exit_date"] <= W["validation"].end)]
        sens = sensitivity_report({k: {**v, "sharpe": None} for k, v in train_stats.items()}, grid, full_params, chosen_key)
        val_sorted = val.sort_values("entry_date") if len(val) else val

        card = {
            "strategy": cls.name, "title": cls.title, "family": cls.family, "description": cls.description,
            "run_id": run_id, "generated": summary["generated"], "params": spec.params, "config_hash": spec.hash,
            "selection": {"method": "plateau-smoothed train expectancy (config + grid neighbours), min 50 trades",
                          "train_window": [str(W["train"].start.date()), str(W["train"].end.date())],
                          "train_stats": train_stats[chosen_key], "score": scores[chosen_key]},
            "walk_forward": {"folds": wf_choices, "oos_all": trade_stats(wf), "oos_validation_era": trade_stats(wf_val),
                             "distinct_param_choices": n_distinct_choices,
                             "note": "Parameters re-selected each year using only data whose outcomes were known "
                                     f"{s.splits.embargo_days} business days before the test year."},
            "validation": {
                "window": [str(W["validation"].start.date()), str(W["validation"].end.date())],
                "trades": trade_stats(val),
                "bootstrap_expectancy": bootstrap_ci(val_sorted["r_net"].to_numpy() if len(val) else np.array([]), block=5),
                "bootstrap_trade_sharpe": bootstrap_ci(val_sorted["r_net"].to_numpy() if len(val) else np.array([]),
                                                       fn=lambda x: x.mean() / x.std(ddof=1) if x.std(ddof=1) > 0 else 0.0, block=5),
                "portfolio": {k: v for k, v in pf_val["stats"].items() if k != "exit_reasons"},
                "equity_curve": _curve(pf_val["equity"]),
                "monte_carlo": monte_carlo_drawdowns(val["r_net"].to_numpy() if len(val) else np.array([]),
                                                     s.backtest.risk_per_trade),
                "skipped_gap_entries": int(results[spec.key]["skipped_gap"]),
            },
            "multiple_testing": {**dsr, "explanation": (
                "Deflated Sharpe ratio: probability that the train-period Sharpe of the selected configuration "
                f"beats the best Sharpe expected by luck among {n_trials} configurations ever tried.")},
            "robustness": {"regimes": by_regime(pre, regimes), "episodes": by_episode(pre),
                           "sectors": by_group(pre, "sector"), "by_year": by_year(pre),
                           "scope": "train + validation trades of the selected configuration (holdout excluded)"},
            "sensitivity": sens,
            "benchmarks": {"spy": {"validation": spy_val["stats"], "train": spy_train["stats"]}, "random": rb},
            "data_disclosure": {"universe": rv.universe.notes, "coverage": cov,
                                "costs": s.costs.model_dump(), "execution": "Signals on daily close; entry next open; "
                                "stop-first when both levels touched in one bar; stop gaps fill at the open."},
        }
        vg = validation_gates(card, s.gates)
        card["gates"] = [g.to_dict() for g in vg]
        val_pass = all(g.passed for g in vg)

        # ---- final holdout (one shot per configuration)
        hres = None
        if evaluate_holdout:
            try:
                hres = guard.evaluate(spec, _holdout_fn(spec, s, costs))
            except HoldoutAlreadyUsed:
                hres = guard.stored_result(spec)
                card["holdout_note"] = "Holdout was already evaluated for this exact configuration; showing the stored first result."
        card["holdout"] = hres
        card["holdout_family_evaluations"] = guard.family_evaluations(cls.name)
        hg = holdout_gates(card, s.gates) if hres else []
        card["gates"] += [g.to_dict() for g in hg]
        hold_pass = bool(hres) and all(g.passed for g in hg)
        if not val_pass:
            card["holdout_status"] = "informational only: strategy already failed validation gates"
        status = "ACCEPTED" if (val_pass and hold_pass) else "REJECTED"
        card["status"] = status
        card["verdict"] = _verdict(card, val_pass, hold_pass)
        card = _clean(card)

        (reports_dir / f"{cls.name}.json").write_text(json.dumps(card, indent=1))
        (reports_dir / f"{cls.name}.md").write_text(render_markdown(card))
        keep = chosen_all.copy()
        keep.to_parquet(research_dir / f"trades_{cls.name}.parquet")

        with session_scope(db_name, db_path) as ses:
            row = ses.get(StrategyStatus, cls.name)
            if row is None:
                row = StrategyStatus(strategy=cls.name)
                ses.add(row)
            if row.status != "USER_REJECTED":
                row.status = status
            row.params = spec.params
            row.config_hash = spec.hash
            row.report_path = f"reports/{cls.name}.json"
            row.gates_passed = val_pass
            row.holdout_passed = hold_pass
            row.summary = _clean({"validation_expectancy_r": card["validation"]["trades"].get("expectancy_r"),
                                  "validation_trades": card["validation"]["trades"].get("n_trades"),
                                  "holdout_expectancy_r": (hres or {}).get("trades", {}).get("expectancy_r"),
                                  "holdout_trades": (hres or {}).get("trades", {}).get("n_trades"),
                                  "dsr": dsr.get("dsr"), "failed_gates": [g["name"] for g in card["gates"] if not g["passed"]]})
        summary["strategies"].append({"strategy": cls.name, "title": cls.title, "status": status,
                                      "params": spec.params, "validation": card["validation"]["trades"],
                                      "holdout": (hres or {}).get("trades"),
                                      "failed_gates": [g["name"] for g in card["gates"] if not g["passed"]],
                                      "verdict": card["verdict"]})
        log.info(f"{cls.name}: {status}", extra={"data": {"failed": [g['name'] for g in card['gates'] if not g['passed']]}})

    summary["n_trials_total"] = n_trials
    summary["coverage"] = {"mean": cov["mean_coverage"], "min": cov["min_coverage"]}
    summary["seconds"] = round(time.time() - t0, 1)
    summary["accepted"] = [x["strategy"] for x in summary["strategies"] if x["status"] == "ACCEPTED"]
    summary["headline"] = (f"{len(summary['accepted'])} of {len(summary['strategies'])} strategies passed every gate."
                           if summary["accepted"] else
                           "No strategy passed every gate. The platform will not approve trades from any strategy.")
    summary = _clean(summary)
    idx_path = reports_dir / "index.json"
    prev = json.loads(idx_path.read_text()) if idx_path.exists() else {}
    if strategies and prev.get("strategies"):
        merged = {x["strategy"]: x for x in prev["strategies"]}
        merged.update({x["strategy"]: x for x in summary["strategies"]})
        summary["strategies"] = list(merged.values())
        summary["accepted"] = [x["strategy"] for x in summary["strategies"] if x["status"] == "ACCEPTED"]
    idx_path.write_text(json.dumps(summary, indent=1))
    return summary


def _verdict(card: dict, val_pass: bool, hold_pass: bool) -> str:
    failed = [g["name"].replace("_", " ") for g in card["gates"] if not g["passed"]]
    e = card["validation"]["trades"].get("expectancy_r")
    es = "n/a" if e is None else f"{e:+.3f}R"
    if val_pass and hold_pass:
        h = card["holdout"]["trades"]["expectancy_r"]
        return (f"ACCEPTED. Validation expectancy {es} per trade after costs, holdout {h:+.3f}R. Every gate passed. "
                "This is evidence, not a guarantee: expect live results to be worse than backtests.")
    if val_pass and not hold_pass:
        return (f"REJECTED at the final holdout. It passed validation ({es}) but the untouched holdout did not "
                f"confirm it ({', '.join(failed)}). This is exactly the overfitting the holdout exists to catch.")
    return f"REJECTED. Validation expectancy {es} per trade after costs. Failed: {', '.join(failed)}."
