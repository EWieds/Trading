"""Acceptance gates. A strategy is ACCEPTED only if every gate passes."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from ..config import GatesCfg


@dataclass
class Gate:
    name: str
    passed: bool
    value: object
    threshold: object
    explanation: str
    stage: str = "validation"   # validation | holdout

    def to_dict(self) -> dict:
        return asdict(self)


def _f(x, nd=3):
    return None if x is None else round(float(x), nd)


def validation_gates(card: dict, g: GatesCfg) -> list[Gate]:
    v = card["validation"]["trades"]
    pf = card["validation"]["portfolio"]
    out: list[Gate] = []
    n = v.get("n_trades", 0)
    out.append(Gate("enough_trades", n >= g.min_trades_validation, n, g.min_trades_validation,
                    "Enough validation trades for the statistics to mean anything."))
    e = v.get("expectancy_r")
    out.append(Gate("positive_expectancy", e is not None and e >= g.min_expectancy_r, _f(e), g.min_expectancy_r,
                    "Average net R per trade after all costs on the validation period."))
    ci = card["validation"]["bootstrap_expectancy"]
    if g.require_bootstrap_ci_positive:
        out.append(Gate("expectancy_ci_above_zero", ci.get("lo") is not None and ci["lo"] > 0, _f(ci.get("lo")), "> 0",
                        "Lower end of the 95% bootstrap confidence interval for expectancy must be above zero."))
    dsr = card["multiple_testing"]["dsr"]
    out.append(Gate("deflated_sharpe", dsr >= g.min_deflated_sharpe_prob, _f(dsr), g.min_deflated_sharpe_prob,
                    "Probability the selection-period Sharpe is real after accounting for every variant ever tried."))
    dd = pf.get("max_drawdown")
    out.append(Gate("max_drawdown", dd is not None and dd <= g.max_drawdown, _f(dd), g.max_drawdown,
                    "Worst peak-to-trough loss of the simulated portfolio during validation."))
    reg = card["robustness"]["regimes"]
    with_n = {k: r for k, r in reg.items() if r["n"] >= 30}
    pos = [r["expectancy_r"] > 0 for r in with_n.values()]
    share = sum(pos) / len(pos) if pos else 0.0
    worst = min((r["expectancy_r"] for r in with_n.values()), default=None)
    out.append(Gate("regime_consistency", share >= g.min_positive_regime_share and
                    (worst is None or worst >= g.worst_regime_expectancy_r),
                    {"positive_share": _f(share), "worst": _f(worst)},
                    {"positive_share": g.min_positive_regime_share, "worst": g.worst_regime_expectancy_r},
                    "Must make money in most market regimes and not collapse in any one."))
    sec = card["robustness"]["sectors"]
    sp = [r["expectancy_r"] > 0 for r in sec.values() if r["n"] >= 20]
    sshare = sum(sp) / len(sp) if sp else 0.0
    out.append(Gate("sector_breadth", sshare >= g.min_positive_sector_share, _f(sshare), g.min_positive_sector_share,
                    "Edge must show up across sectors, not just one corner of the market."))
    sens = card["sensitivity"]
    ratio = sens.get("neighbour_ratio")
    out.append(Gate("parameter_stability", sens["positive_share"] >= g.sensitivity_min_positive_share and
                    ratio is not None and ratio >= g.sensitivity_min_neighbor_ratio,
                    {"positive_share": _f(sens["positive_share"]), "neighbour_ratio": _f(ratio)},
                    {"positive_share": g.sensitivity_min_positive_share, "neighbour_ratio": g.sensitivity_min_neighbor_ratio},
                    "Nearby parameter settings must work too (a broad plateau, not a fragile spike)."))
    rb = card["benchmarks"]["random"]
    out.append(Gate("beats_random_entries", rb.get("p_value") is not None and rb["p_value"] < g.must_beat_random_pvalue,
                    _f(rb.get("p_value")), f"< {g.must_beat_random_pvalue}",
                    "Must beat random entries that use the same stops, targets and holding period."))
    if g.must_beat_spy_sharpe:
        s, b = pf.get("sharpe"), card["benchmarks"]["spy"]["validation"].get("sharpe")
        out.append(Gate("beats_spy_risk_adjusted", s is not None and b is not None and s > b,
                        {"strategy_sharpe": _f(s), "spy_sharpe": _f(b)}, "strategy > SPY",
                        "Risk-adjusted return (Sharpe) must beat simply holding SPY over the same period."))
    return out


def holdout_gates(card: dict, g: GatesCfg) -> list[Gate]:
    h = card.get("holdout") or {}
    t = h.get("trades") or {}
    n = t.get("n_trades", 0)
    e = t.get("expectancy_r")
    ve = card["validation"]["trades"].get("expectancy_r")
    out = [Gate("holdout_enough_trades", n >= g.min_trades_holdout, n, g.min_trades_holdout,
                "Enough trades in the untouched final holdout.", "holdout")]
    band_ok = e is not None and e > 0 and ve is not None and ve > 0 and e >= g.holdout_band * ve
    out.append(Gate("holdout_consistent", band_ok, {"holdout": _f(e), "validation": _f(ve)},
                    f"> 0 and >= {g.holdout_band} x validation",
                    "Holdout expectancy must be positive and not collapse versus validation.", "holdout"))
    return out
