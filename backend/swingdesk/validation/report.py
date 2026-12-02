"""Markdown rendering of a strategy report card."""
from __future__ import annotations


def _n(x, nd=3, pct=False):
    if x is None:
        return "n/a"
    if pct:
        return f"{x * 100:.1f}%"
    return f"{x:.{nd}f}"


def render_markdown(c: dict) -> str:
    v, vt, pf = c["validation"], c["validation"]["trades"], c["validation"]["portfolio"]
    mt, rb = c["multiple_testing"], c["benchmarks"]["random"]
    spy = c["benchmarks"]["spy"]["validation"]
    L = [f"# Report card: {c['title']} (`{c['strategy']}`)", "",
         f"**Status: {c['status']}**", "", f"> {c['verdict']}", "",
         f"_{c['description']}_", "",
         f"Run `{c['run_id']}` · generated {c['generated']} · config hash `{c['config_hash']}`", "",
         "## Selected parameters (chosen on train window only)", "", "```", str(c["params"]), "```", "",
         "## Acceptance gates", "", "| Gate | Stage | Result | Value | Threshold |", "|---|---|---|---|---|"]
    for g in c["gates"]:
        L.append(f"| {g['name']} | {g['stage']} | {'PASS' if g['passed'] else 'FAIL'} | {g['value']} | {g['threshold']} |")
    L += ["", f"## Validation ({v['window'][0]} to {v['window'][1]}), costs included", "",
          f"- Trades: {vt.get('n_trades')} · expectancy {_n(vt.get('expectancy_r'))}R · win rate {_n(vt.get('win_rate'), pct=True)}"
          f" · profit factor {_n(vt.get('profit_factor'), 2)} · avg cost {_n(vt.get('avg_cost_r'))}R/trade",
          f"- 95% bootstrap CI on expectancy: [{_n(v['bootstrap_expectancy'].get('lo'))}, {_n(v['bootstrap_expectancy'].get('hi'))}]R",
          f"- Portfolio sim: CAGR {_n(pf.get('cagr'), pct=True)} · Sharpe {_n(pf.get('sharpe'), 2)} · max drawdown {_n(pf.get('max_drawdown'), pct=True)}"
          f" · avg exposure {_n(pf.get('avg_exposure'), pct=True)}",
          f"- SPY buy & hold, same window: CAGR {_n(spy.get('cagr'), pct=True)} · Sharpe {_n(spy.get('sharpe'), 2)} · max drawdown {_n(spy.get('max_drawdown'), pct=True)}",
          f"- Random entries with same exits ({rb.get('runs')} runs): mean {_n(rb.get('mean_expectancy_r'))}R, 95th pct {_n(rb.get('p95_expectancy_r'))}R, p-value {_n(rb.get('p_value'))}",
          ]
    mc = v.get("monte_carlo") or {}
    if mc:
        L.append(f"- Monte Carlo (trade order reshuffled {mc['runs']}x at {mc['risk_per_trade'] * 100:.2f}% risk): median max DD "
                 f"{_n(mc['max_dd_median'], pct=True)}, 95th pct {_n(mc['max_dd_p95'], pct=True)}; bootstrap P(loss) {_n(mc['prob_loss_bootstrap'], pct=True)}")
    L += ["", "## Multiple-testing control", "",
          f"- Configurations ever tried (all strategies): {mt.get('n_trials')}",
          f"- Train Sharpe (annualized) {_n(mt.get('sr_annual'), 2)} vs. luck threshold {_n(mt.get('sr0_annual'), 2)}",
          f"- Probabilistic Sharpe {_n(mt.get('psr'))} · **Deflated Sharpe {_n(mt.get('dsr'))}**", "",
          "## Walk-forward (yearly re-selection, purged + embargoed)", "",
          f"- Out-of-sample: {c['walk_forward']['oos_all'].get('n_trades')} trades, expectancy {_n(c['walk_forward']['oos_all'].get('expectancy_r'))}R",
          f"- Distinct parameter choices across folds: {c['walk_forward']['distinct_param_choices']} of {len(c['walk_forward']['folds'])}", "",
          "| Fold | Params | OOS trades | OOS expectancy |", "|---|---|---|---|"]
    for f in c["walk_forward"]["folds"]:
        L.append(f"| {f['fold']} | {f['params']} | {f['oos_n']} | {_n(f['oos_expectancy_r'])} |")
    L += ["", "## Regimes (train + validation)", "", "| Regime | Trades | Expectancy (R) | Win rate |", "|---|---|---|---|"]
    for k, r in c["robustness"]["regimes"].items():
        L.append(f"| {k} | {r['n']} | {_n(r['expectancy_r'])} | {_n(r['win_rate'], pct=True)} |")
    L += ["", "| Episode | Trades | Expectancy (R) |", "|---|---|---|"]
    for k, r in c["robustness"]["episodes"].items():
        L.append(f"| {k} | {r['n']} | {_n(r['expectancy_r'])} |")
    L += ["", "## Sectors (train + validation)", "", "| Sector | Trades | Expectancy (R) |", "|---|---|---|"]
    for k, r in sorted(c["robustness"]["sectors"].items(), key=lambda kv: -kv[1]["n"]):
        L.append(f"| {k} | {r['n']} | {_n(r['expectancy_r'])} |")
    sens = c["sensitivity"]
    L += ["", "## Parameter sensitivity (train)", "",
          f"- Grid points with positive expectancy: {_n(sens['positive_share'], pct=True)} of {sens['grid_size']}",
          f"- Chosen {_n(sens['chosen_expectancy_r'])}R vs. neighbour mean {_n(sens['neighbour_mean_expectancy_r'])}R "
          f"(ratio {_n(sens['neighbour_ratio'], 2)})", ""]
    h = c.get("holdout")
    L += ["## Final holdout (single evaluation)", ""]
    if h:
        ht, hp = h["trades"], h["portfolio"]
        L += [f"- Window {h['window']['start']} to {h['window']['end']}",
              f"- Trades {ht.get('n_trades')} · expectancy {_n(ht.get('expectancy_r'))}R · win rate {_n(ht.get('win_rate'), pct=True)}",
              f"- Portfolio: CAGR {_n(hp.get('cagr'), pct=True)} · Sharpe {_n(hp.get('sharpe'), 2)} · max DD {_n(hp.get('max_drawdown'), pct=True)}"
              f" (SPY: CAGR {_n(h['spy'].get('cagr'), pct=True)}, Sharpe {_n(h['spy'].get('sharpe'), 2)})",
              f"- Holdout evaluations ever run for this strategy family: {c.get('holdout_family_evaluations')}"]
        if c.get("holdout_status"):
            L.append(f"- Note: {c['holdout_status']}")
    else:
        L.append("- Not evaluated.")
    d = c["data_disclosure"]
    L += ["", "## Data limitations (read this)", ""] + [f"- {n}" for n in d["universe"]] + [
        f"- Point-in-time members with price data: mean {_n(d['coverage']['mean_coverage'], pct=True)}, "
        f"worst year {_n(d['coverage']['min_coverage'], pct=True)}. {d['coverage']['interpretation']}",
        f"- Execution model: {d['execution']}",
        "- Earnings dates are not filtered in backtests (the live risk engine does filter them).", ""]
    return "\n".join(L)
