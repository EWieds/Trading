"""Validation pipeline for ranked-portfolio strategies (pre-registered in docs/RESEARCH_LOG.md).

Same discipline as the swing pipeline: research data truncated at the holdout, every config in
the trial registry, selection on TRAIN only (plateau-smoothed alpha t-stat), walk-forward,
validation gates, one holdout evaluation per configuration through HoldoutGuard.
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from ..backtest.costs import CostModel
from ..backtest.rank_portfolio import (build_panel_context, equity_points, month_end_dates, portfolio_stats,
                                       simulate_rank)
from ..backtest.runner import load_dataset
from ..config import REPO_ROOT, Settings, get_settings
from ..db import StrategyStatus, session_scope
from ..logging_setup import get_logger
from ..strategies.base import StrategySpec
from ..strategies.rank import RANK_REGISTRY
from .holdout import HoldoutAlreadyUsed, HoldoutGuard, assert_research_view
from .pipeline import _clean
from .regimes import label_regimes
from .registry import TrialRegistry
from .stats import bootstrap_ci, deflated_sharpe

log = get_logger("portfolio_pipeline")
GATES = {"alpha_t": 1.96, "dsr": 0.95, "dd_vs_spy_pp": 0.10, "year_share": 0.5, "pos_share": 0.6,
         "neighbour_ratio": 0.5, "random_p": 0.05, "holdout_sharpe_ratio": 0.5}


def _key(p: dict, grid: dict) -> tuple:
    return tuple(p[k] for k in grid)


def _neighbours(p: dict, grid: dict) -> list[tuple]:
    out = []
    for k, vals in grid.items():
        i = vals.index(p[k])
        for j in (i - 1, i + 1):
            if 0 <= j < len(vals):
                out.append(_key({**p, k: vals[j]}, grid))
    return out


def _plateau(stats: dict[tuple, dict], params: dict[tuple, dict], grid: dict, metric: str = "alpha_t") -> dict:
    sc = {}
    for k, st in stats.items():
        v = st.get(metric)
        if v is None:
            sc[k] = -np.inf
            continue
        vals = [v] + [stats[n][metric] for n in _neighbours(params[k], grid) if stats.get(n, {}).get(metric) is not None]
        sc[k] = float(np.mean(vals))
    return sc


def _slice(r: pd.Series, a, b) -> pd.Series:
    return r[(r.index >= pd.Timestamp(a)) & (r.index <= pd.Timestamp(b))]


def _yearly_excess(r: pd.Series, spy: pd.Series) -> dict:
    out = {}
    for y, g in r.groupby(r.index.year):
        s = spy.reindex(g.index).fillna(0)
        out[int(y)] = {"strategy": float((1 + g).prod() - 1), "spy": float((1 + s).prod() - 1)}
    return out


def _random_picker(ctx, top_n: int, seed: int):
    rng = np.random.default_rng(seed)

    def pick(d):
        el = ctx.eligible.loc[d]
        names = list(el[el].index)
        return list(rng.choice(names, size=min(top_n, len(names)), replace=False)) if names else []
    return pick


def _ew_picker(ctx):
    def pick(d):
        el = ctx.eligible.loc[d]
        return list(el[el].index)
    return pick


def run_portfolio_research(settings: Settings | None = None, families: list[str] | None = None,
                           random_runs: int = 100, evaluate_holdout: bool = True,
                           reports_dir: Path = REPO_ROOT / "reports", run_id: str | None = None) -> dict:
    s = settings or get_settings()
    run_id = run_id or time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    costs = CostModel.from_cfg(s.costs)
    reg = TrialRegistry()
    rv = load_dataset(s, cutoff=s.splits.holdout_start)
    assert_research_view(rv, s)
    ctx = build_panel_context(rv, costs)
    spy_ret = rv.spy["close"].pct_change().fillna(0)
    sp = s.splits
    val_a, val_b = pd.Timestamp(sp.validation_start), pd.Timestamp(sp.validation_end)
    regimes = label_regimes(rv.spy)
    guard = HoldoutGuard(s, lambda: load_dataset(s))
    summary = []
    # benchmarks on the validation window (shared)
    ew_val = simulate_rank(ctx, None, 0, val_a, val_b, picker=_ew_picker(ctx))
    ew_stats = portfolio_stats(ew_val["returns"], spy_ret, ew_val["turnover"], ew_val["costs"])
    spy_val_stats = portfolio_stats(_slice(spy_ret, val_a, val_b), spy_ret)

    for name in (families or list(RANK_REGISTRY)):
        cls = RANK_REGISTRY[name]
        strat = cls()
        t0 = time.time()
        scores = strat.scores(ctx)
        start = max(pd.Timestamp(sp.train_start), pd.Timestamp(cls.first_date))
        grid = cls.param_grid
        params = {_key(p, grid): p for p in cls.grid()}
        runs = {}
        for k, p in params.items():
            runs[k] = simulate_rank(ctx, scores, p["top_n"], start, val_b, weighting=p.get("weighting", "equal"),
                                    market_filter=p["market_filter"])
        train_stats = {}
        for k, p in params.items():
            r = _slice(runs[k]["returns"], start, sp.train_end)
            st = portfolio_stats(r, spy_ret)
            train_stats[k] = st
            reg.log(run_id, StrategySpec(name, p), "train",
                    {"n_trades": st.get("months") or 0, "expectancy_r": None, "sharpe": st["sharpe"]},
                    notes=json.dumps({"alpha_annual": st.get("alpha_annual"), "alpha_t": st.get("alpha_t"),
                                      "engine": "rank_portfolio"}))
        scores_pl = _plateau(train_stats, params, grid)
        chosen = max(scores_pl, key=lambda k: scores_pl[k])
        cp = params[chosen]
        spec = StrategySpec(name, cp)
        r_all = runs[chosen]["returns"]
        # walk-forward re-selection (yearly), one-month embargo on the selection data
        wf, wf_parts = [], []
        for y in range(max(s.walk_forward.first_test_year, start.year + 3), val_b.year + 1):
            fs = pd.Timestamp(f"{y}-01-01")
            cut = fs - pd.tseries.offsets.BDay(21)
            st_y = {k: portfolio_stats(_slice(runs[k]["returns"], start, cut), spy_ret) for k in params}
            pl = _plateau(st_y, params, grid)
            ky = max(pl, key=lambda k: pl[k])
            oos = _slice(runs[ky]["returns"], fs, f"{y}-12-31")
            wf_parts.append(oos)
            spy_y = _slice(spy_ret, fs, f"{y}-12-31")
            wf.append({"fold": y, "params": {g: params[ky][g] for g in grid},
                       "return": float((1 + oos).prod() - 1), "spy": float((1 + spy_y).prod() - 1)})
        wf_r = pd.concat(wf_parts) if wf_parts else pd.Series(dtype=float)
        # validation (fixed chosen config)
        val_r = _slice(r_all, val_a, val_b)
        v = portfolio_stats(val_r, spy_ret, _slice(runs[chosen]["turnover"], val_a, val_b),
                            _slice(runs[chosen]["costs"], val_a, val_b))
        rnd = []
        for i in range(random_runs):
            rr = simulate_rank(ctx, None, cp["top_n"], val_a, val_b, market_filter=cp["market_filter"],
                               weighting=cp.get("weighting", "equal"), picker=_random_picker(ctx, cp["top_n"], i))
            rnd.append(portfolio_stats(rr["returns"], spy_ret)["sharpe"])
        rnd = np.array(rnd)
        p_rand = float(((rnd >= v["sharpe"]).sum() + 1) / (len(rnd) + 1))
        n_trials = reg.n_distinct()
        trial_sr = reg.sharpe_values("train") / np.sqrt(252)
        dsr = deflated_sharpe(_slice(r_all, start, sp.train_end).to_numpy(), n_trials, trial_sr)
        pre = _slice(r_all, start, val_b)
        years = _yearly_excess(pre, spy_ret)
        beat_share = float(np.mean([y["strategy"] > y["spy"] for y in years.values()])) if years else 0.0
        ex = (pre - spy_ret.reindex(pre.index).fillna(0))
        reg_lab = regimes.reindex(pre.index)
        regime_tbl = {k: {"days": int((reg_lab == k).sum()),
                          "excess_annual": float(ex[reg_lab == k].mean() * 252) if (reg_lab == k).any() else None}
                      for k in ["bull_quiet", "bull_volatile", "bear", "chop"]}
        monthly_ex = (1 + ex).resample("ME").prod() - 1
        boot = bootstrap_ci(monthly_ex.to_numpy(), block=3)
        alphas = {k: st.get("alpha_annual") for k, st in train_stats.items()}
        pos_share = float(np.mean([a is not None and a > 0 for a in alphas.values()]))
        nb = [alphas[n] for n in _neighbours(cp, grid) if alphas.get(n) is not None]
        ca = alphas[chosen]
        nratio = (float(np.mean(nb)) / ca) if (nb and ca and ca > 0) else None
        gates = [
            {"name": "alpha_significant", "passed": bool(v.get("alpha_t") is not None and v["alpha_annual"] > 0 and v["alpha_t"] >= GATES["alpha_t"]),
             "value": {"alpha_annual": v.get("alpha_annual"), "t": v.get("alpha_t")}, "threshold": f"alpha > 0, t >= {GATES['alpha_t']}",
             "explanation": "Return beyond what its market exposure explains, and statistically distinguishable from luck.", "stage": "validation"},
            {"name": "beats_spy_sharpe", "passed": v["sharpe"] > spy_val_stats["sharpe"], "value": {"strategy": v["sharpe"], "spy": spy_val_stats["sharpe"]},
             "threshold": "strategy > SPY", "explanation": "Better risk-adjusted return than holding SPY.", "stage": "validation"},
            {"name": "beats_equal_weight", "passed": v["sharpe"] > ew_stats["sharpe"], "value": {"strategy": v["sharpe"], "equal_weight": ew_stats["sharpe"]},
             "threshold": "strategy > equal-weight universe", "explanation": "Better than owning every eligible stock equally (the 'average stock').", "stage": "validation"},
            {"name": "beats_random_portfolios", "passed": p_rand < GATES["random_p"], "value": p_rand, "threshold": f"< {GATES['random_p']}",
             "explanation": "Better than random portfolios of the same size and rebalancing.", "stage": "validation"},
            {"name": "deflated_sharpe", "passed": dsr["dsr"] >= GATES["dsr"], "value": dsr["dsr"], "threshold": GATES["dsr"],
             "explanation": f"Probability the train Sharpe is real given {n_trials} configurations ever tried.", "stage": "validation"},
            {"name": "drawdown", "passed": v["max_drawdown"] <= spy_val_stats["max_drawdown"] + GATES["dd_vs_spy_pp"],
             "value": {"strategy": v["max_drawdown"], "spy": spy_val_stats["max_drawdown"]}, "threshold": "<= SPY + 10pp",
             "explanation": "Worst decline no more than 10 points deeper than SPY's.", "stage": "validation"},
            {"name": "year_consistency", "passed": beat_share >= GATES["year_share"], "value": beat_share, "threshold": GATES["year_share"],
             "explanation": "Beats SPY in at least half the calendar years (train + validation).", "stage": "validation"},
            {"name": "parameter_stability", "passed": pos_share >= GATES["pos_share"] and nratio is not None and nratio >= GATES["neighbour_ratio"],
             "value": {"positive_share": pos_share, "neighbour_ratio": nratio}, "threshold": {"positive_share": 0.6, "neighbour_ratio": 0.5},
             "explanation": "Nearby settings must work too.", "stage": "validation"},
        ]
        val_pass = all(g["passed"] for g in gates)
        card = {"kind": "portfolio", "strategy": name, "title": cls.title, "family": cls.family, "description": cls.description,
                "run_id": run_id, "generated": time.strftime("%Y-%m-%d %H:%M"), "params": cp, "config_hash": spec.hash,
                "selection": {"method": "plateau-smoothed train alpha t-stat", "train_window": [str(start.date()), sp.train_end],
                              "train_stats": train_stats[chosen]},
                "grid": [{"params": params[k], **{m: train_stats[k].get(m) for m in ("sharpe", "alpha_annual", "alpha_t", "cagr")}} for k in params],
                "walk_forward": {"folds": wf, "oos": portfolio_stats(wf_r, spy_ret) if len(wf_r) > 30 else {}},
                "validation": {**v, "window": [sp.validation_start, sp.validation_end], "equity_curve": equity_points(val_r),
                               "bootstrap_monthly_excess": boot},
                "benchmarks": {"spy": spy_val_stats, "equal_weight": ew_stats,
                               "random": {"runs": int(len(rnd)), "mean_sharpe": float(rnd.mean()), "p95_sharpe": float(np.quantile(rnd, 0.95)),
                                          "p_value": p_rand}},
                "multiple_testing": {**dsr, "explanation": f"Deflated Sharpe with N = {n_trials} configurations ever tried."},
                "robustness": {"years": years, "beat_spy_year_share": beat_share, "regimes": regime_tbl},
                "sensitivity": {"positive_alpha_share": pos_share, "neighbour_ratio": nratio},
                "gates": gates,
                "data_notes": ["Point-in-time S&P 500 universe (see VALIDATION.md for coverage).",
                               "Fundamentals: SEC EDGAR frames with 90-day (annual) / 60-day (balance sheet) availability lags; "
                               "frames carry last-filed values, so restatements leak in slightly; only symbols with a CIK in the "
                               "constituent tables have fundamentals." if cls.family in ("fundamental", "ml") else
                               "Price-only strategy.",
                               "Execution at the next open after month-end; costs on turnover; cash earns 0%."]}
        hres = None
        if evaluate_holdout:
            def fn(full, cls=cls, cp=cp):
                fctx = build_panel_context(full, costs)
                sc = cls().scores(fctx)
                ha, hb = pd.Timestamp(sp.holdout_start), full.calendar.max()
                rr = simulate_rank(fctx, sc, cp["top_n"], ha, hb, weighting=cp.get("weighting", "equal"),
                                   market_filter=cp["market_filter"])
                fspy = full.spy["close"].pct_change().fillna(0)
                ew = simulate_rank(fctx, None, 0, ha, hb, picker=_ew_picker(fctx))
                return _clean({"window": [str(ha.date()), str(hb.date())],
                               "portfolio": portfolio_stats(rr["returns"], fspy, rr["turnover"], rr["costs"]),
                               "spy": portfolio_stats(_slice(fspy, ha, hb), fspy),
                               "equal_weight": portfolio_stats(ew["returns"], fspy),
                               "equity_curve": equity_points(rr["returns"]),
                               "years": _yearly_excess(rr["returns"], fspy)})
            try:
                hres = guard.evaluate(spec, fn)
            except HoldoutAlreadyUsed:
                hres = guard.stored_result(spec)
                card["holdout_note"] = "Holdout already evaluated for this configuration; stored result shown."
        card["holdout"] = hres
        if hres:
            hp = hres["portfolio"]
            ok = (hp.get("alpha_annual") or -1) > 0 and hp["sharpe"] >= GATES["holdout_sharpe_ratio"] * max(v["sharpe"], 0)
            card["gates"].append({"name": "holdout_consistent", "passed": bool(ok),
                                  "value": {"alpha_annual": hp.get("alpha_annual"), "sharpe": hp["sharpe"], "val_sharpe": v["sharpe"]},
                                  "threshold": "alpha > 0 and Sharpe >= 0.5 x validation", "stage": "holdout",
                                  "explanation": "The untouched final period must confirm it."})
        hold_pass = bool(hres) and card["gates"][-1]["passed"]
        status = "ACCEPTED" if (val_pass and hold_pass) else "REJECTED"
        failed = [g["name"] for g in card["gates"] if not g["passed"]]
        card["status"] = status
        card["verdict"] = (f"{status}. Validation: CAGR {v['cagr']:.1%}, Sharpe {v['sharpe']:.2f} (SPY {spy_val_stats['sharpe']:.2f}), "
                           f"alpha {v['alpha_annual']:+.1%}/yr (t={v['alpha_t']:.2f}). "
                           + ("Every gate passed." if not failed else "Failed: " + ", ".join(f.replace('_', ' ') for f in failed) + "."))
        if not val_pass and hres:
            card["holdout_status"] = "informational only: strategy already failed validation gates"
        card = _clean(card)
        (reports_dir / f"{name}.json").write_text(json.dumps(card, indent=1))
        (reports_dir / f"{name}.md").write_text(render_portfolio_md(card))
        with session_scope() as ses:
            row = ses.get(StrategyStatus, name) or StrategyStatus(strategy=name)
            ses.add(row)
            if row.status != "USER_REJECTED":
                row.status = status
            row.params, row.config_hash, row.report_path = cp, spec.hash, f"reports/{name}.json"
            row.gates_passed, row.holdout_passed = val_pass, hold_pass
            row.summary = _clean({"kind": "portfolio", "validation_sharpe": v["sharpe"], "validation_alpha": v.get("alpha_annual"),
                                  "validation_alpha_t": v.get("alpha_t"), "validation_cagr": v["cagr"],
                                  "holdout_sharpe": (hres or {}).get("portfolio", {}).get("sharpe"),
                                  "holdout_cagr": (hres or {}).get("portfolio", {}).get("cagr"),
                                  "dsr": dsr["dsr"], "failed_gates": failed})
        summary.append({"strategy": name, "status": status, "failed": failed, "verdict": card["verdict"],
                        "seconds": round(time.time() - t0)})
        log.info(f"{name}: {status}", extra={"data": {"failed": failed}})
    _merge_index(reports_dir, summary)
    return {"run_id": run_id, "strategies": summary}


def _merge_index(reports_dir: Path, rows: list[dict]) -> None:
    p = reports_dir / "index.json"
    idx = json.loads(p.read_text()) if p.exists() else {"strategies": []}
    by = {x["strategy"]: x for x in idx.get("strategies", [])}
    for r in rows:
        by[r["strategy"]] = {**by.get(r["strategy"], {}), "strategy": r["strategy"], "status": r["status"],
                             "failed_gates": r["failed"], "verdict": r["verdict"], "kind": "portfolio"}
    idx["strategies"] = list(by.values())
    idx["accepted"] = [x["strategy"] for x in idx["strategies"] if x["status"] == "ACCEPTED"]
    idx["headline"] = (f"{len(idx['accepted'])} of {len(idx['strategies'])} strategies passed every gate."
                       if idx["accepted"] else
                       "No strategy passed every gate. The platform will not approve trades from any strategy.")
    from .registry import TrialRegistry as _TR
    idx["n_trials_total"] = _TR().n_distinct()
    p.write_text(json.dumps(idx, indent=1))


def render_portfolio_md(c: dict) -> str:
    v, b = c["validation"], c["benchmarks"]
    f = lambda x, pct=False, nd=2: "n/a" if x is None else (f"{x * 100:.1f}%" if pct else f"{x:.{nd}f}")  # noqa: E731
    L = [f"# Report card: {c['title']} (`{c['strategy']}`)", "", f"**Status: {c['status']}**", "", f"> {c['verdict']}", "",
         f"_{c['description']}_", "", f"Run `{c['run_id']}` · params `{c['params']}`", "",
         "## Gates", "", "| Gate | Stage | Result | Value | Needs |", "|---|---|---|---|---|"]
    for g in c["gates"]:
        L.append(f"| {g['name']} | {g['stage']} | {'PASS' if g['passed'] else 'FAIL'} | {g['value']} | {g['threshold']} |")
    L += ["", f"## Validation {v['window'][0]} → {v['window'][1]} (costs included)", "",
          "| | Strategy | SPY | Equal-weight universe |", "|---|---|---|---|",
          f"| CAGR | {f(v['cagr'], True)} | {f(b['spy']['cagr'], True)} | {f(b['equal_weight']['cagr'], True)} |",
          f"| Sharpe | {f(v['sharpe'])} | {f(b['spy']['sharpe'])} | {f(b['equal_weight']['sharpe'])} |",
          f"| Max drawdown | {f(v['max_drawdown'], True)} | {f(b['spy']['max_drawdown'], True)} | {f(b['equal_weight']['max_drawdown'], True)} |",
          f"| Alpha vs SPY (t) | {f(v.get('alpha_annual'), True)} ({f(v.get('alpha_t'))}) | — | {f(b['equal_weight'].get('alpha_annual'), True)} ({f(b['equal_weight'].get('alpha_t'))}) |",
          f"| Beta | {f(v.get('beta'))} | 1.00 | {f(b['equal_weight'].get('beta'))} |", "",
          f"- Turnover {f(v.get('turnover_annual'), True)}/yr, cost drag {f(v.get('cost_drag_annual'), True)}/yr",
          f"- Random portfolios ({b['random']['runs']}): mean Sharpe {f(b['random']['mean_sharpe'])}, 95th pct {f(b['random']['p95_sharpe'])}, p = {f(b['random']['p_value'], nd=3)}",
          f"- Deflated Sharpe {f(c['multiple_testing']['dsr'], nd=3)} (N = {c['multiple_testing']['n_trials']})", "",
          "## Walk-forward (yearly re-selection)", "", "| Year | Params | Strategy | SPY |", "|---|---|---|---|"]
    for w in c["walk_forward"]["folds"]:
        L.append(f"| {w['fold']} | {w['params']} | {f(w['return'], True)} | {f(w['spy'], True)} |")
    L += ["", "## Calendar years (train + validation)", "", "| Year | Strategy | SPY |", "|---|---|---|"]
    for y, r in c["robustness"]["years"].items():
        L.append(f"| {y} | {f(r['strategy'], True)} | {f(r['spy'], True)} |")
    h = c.get("holdout")
    L += ["", "## Final holdout (single evaluation)", ""]
    if h:
        hp = h["portfolio"]
        L += [f"- {h['window'][0]} → {h['window'][1]}: CAGR {f(hp['cagr'], True)}, Sharpe {f(hp['sharpe'])}, max DD {f(hp['max_drawdown'], True)}, "
              f"alpha {f(hp.get('alpha_annual'), True)} (t {f(hp.get('alpha_t'))})",
              f"- SPY: CAGR {f(h['spy']['cagr'], True)}, Sharpe {f(h['spy']['sharpe'])} · equal-weight: CAGR {f(h['equal_weight']['cagr'], True)}, Sharpe {f(h['equal_weight']['sharpe'])}"]
        if c.get("holdout_status"):
            L.append(f"- {c['holdout_status']}")
    L += ["", "## Data notes", ""] + [f"- {n}" for n in c["data_notes"]]
    return "\n".join(L) + "\n"
