"""Confidence layer: P(target before stop) for a signal, calibrated.

Training data: every pre-holdout trade of each strategy's selected configuration
(features at the signal bar, label = hit target). Evaluation is purged
walk-forward by year: each fold trains on trades whose outcome was known
`embargo` business days before the fold, holds out the most recent 20% of that
training span (purged) to fit an isotonic/Platt calibrator, then predicts the fold.

The model is USED only if, out-of-sample, it beats the strategy-level base rate
(Brier skill > threshold) and the trades it approves are at least as good as
all trades. Otherwise the platform falls back to per-strategy hit rates and says so.
"""
from __future__ import annotations

import json
import pickle
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from pandas.tseries.offsets import BDay
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score

from ..backtest.runner import FEATURE_COLS, MARKET_COLS
from ..config import REPO_ROOT, Settings, swingdesk_home
from ..logging_setup import get_logger

log = get_logger("confidence")
MODEL_VERSION = "v1"
NUM_COLS = FEATURE_COLS + MARKET_COLS + ["r_planned", "stop_atr"]


def model_path() -> Path:
    return swingdesk_home() / "models" / f"confidence_{MODEL_VERSION}.pkl"


def expected_value_r(p: float, r: float, cost_r: float) -> float:
    """EV in R units: win p*R, lose 1R with prob (1-p), minus estimated round-trip costs."""
    return p * r - (1 - p) - cost_r


def kelly_fraction(p: float, r: float) -> float:
    """Kelly-optimal fraction of equity to RISK for a bet paying R:1 with win prob p."""
    if r <= 0:
        return 0.0
    return max(0.0, p - (1 - p) / r)


@dataclass
class ConfidenceModel:
    strategies: list[str]
    base_rates: dict[str, float]
    use_model: bool = False
    reason: str = ""
    clf: object = None
    calibrator: object = None
    calibration: str = "isotonic"
    metrics: dict = field(default_factory=dict)

    def _x(self, df: pd.DataFrame) -> pd.DataFrame:
        x = df.reindex(columns=NUM_COLS).astype(float)
        for s in self.strategies:
            x[f"strat_{s}"] = (df["strategy"] == s).astype(float)
        return x

    def predict_raw(self, df: pd.DataFrame) -> np.ndarray:
        return self.clf.predict_proba(self._x(df))[:, 1]

    def predict(self, df: pd.DataFrame) -> tuple[np.ndarray, str]:
        """Calibrated probability per row and the source used ('model' or 'strategy_base_rate')."""
        base = df["strategy"].map(self.base_rates).fillna(np.mean(list(self.base_rates.values())) if self.base_rates else 0.4)
        if not self.use_model or self.clf is None:
            return base.to_numpy(dtype=float), "strategy_base_rate"
        raw = self.predict_raw(df)
        return np.clip(_apply_cal(self.calibrator, raw), 0.01, 0.99), "model"

    def save(self, path: Path | None = None) -> Path:
        p = path or model_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "wb") as f:
            pickle.dump(self, f)
        return p

    @staticmethod
    def load(path: Path | None = None) -> "ConfidenceModel | None":
        p = path or model_path()
        if not p.exists():
            return None
        with open(p, "rb") as f:
            return pickle.load(f)


def _make_clf(kind: str):
    if kind == "logistic":
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.impute import SimpleImputer

        return make_pipeline(SimpleImputer(), StandardScaler(), LogisticRegression(C=0.1, max_iter=500))
    import lightgbm as lgb

    return lgb.LGBMClassifier(n_estimators=300, learning_rate=0.03, num_leaves=15, min_child_samples=300,
                              subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=5.0,
                              verbose=-1, n_jobs=4, deterministic=True, force_col_wise=True)


def _fit_cal(kind: str, raw: np.ndarray, y: np.ndarray):
    if kind == "sigmoid":
        lr = LogisticRegression(C=1e6)
        lr.fit(raw.reshape(-1, 1), y)
        return lr
    iso = IsotonicRegression(out_of_bounds="clip", y_min=0.0, y_max=1.0)
    iso.fit(raw, y)
    return iso


def _apply_cal(cal, raw: np.ndarray) -> np.ndarray:
    if isinstance(cal, IsotonicRegression):
        return cal.predict(raw)
    return cal.predict_proba(raw.reshape(-1, 1))[:, 1]


def _fit_fold(train: pd.DataFrame, strategies: list[str], s: Settings) -> ConfidenceModel:
    train = train.sort_values("entry_date")
    cal_start = train["entry_date"].quantile(0.8)
    fit_part = train[train["exit_date"] < cal_start - BDay(s.splits.embargo_days)]
    cal_part = train[train["entry_date"] >= cal_start]
    base = train.groupby("strategy")["hit_target"].mean().to_dict()
    m = ConfidenceModel(strategies=strategies, base_rates=base, use_model=True, calibration=s.confidence.calibration)
    m.clf = _make_clf(s.confidence.model)
    m.clf.fit(m._x(fit_part), fit_part["hit_target"].astype(int))
    m.calibrator = _fit_cal(s.confidence.calibration, m.predict_raw(cal_part), cal_part["hit_target"].astype(int).to_numpy())
    return m


def calibration_bins(p: np.ndarray, y: np.ndarray, n: int = 10) -> list[dict]:
    if len(p) == 0:
        return []
    qs = np.unique(np.quantile(p, np.linspace(0, 1, n + 1)))
    idx = np.clip(np.searchsorted(qs, p, side="right") - 1, 0, len(qs) - 2)
    out = []
    for b in range(len(qs) - 1):
        m = idx == b
        if m.sum():
            out.append({"bin": b, "predicted": float(p[m].mean()), "observed": float(y[m].mean()), "n": int(m.sum())})
    return out


def ece(bins: list[dict]) -> float:
    n = sum(b["n"] for b in bins)
    return float(sum(b["n"] * abs(b["predicted"] - b["observed"]) for b in bins) / n) if n else float("nan")


def score_block(p: np.ndarray, base: np.ndarray, y: np.ndarray) -> dict:
    bm, bb = brier_score_loss(y, p), brier_score_loss(y, base)
    bins = calibration_bins(p, y)
    out = {"n": int(len(y)), "brier_model": float(bm), "brier_baseline": float(bb),
           "brier_skill": float(1 - bm / bb) if bb > 0 else 0.0,
           "log_loss_model": float(log_loss(y, np.clip(p, 1e-4, 1 - 1e-4))),
           "log_loss_baseline": float(log_loss(y, np.clip(base, 1e-4, 1 - 1e-4))),
           "auc": float(roc_auc_score(y, p)) if len(np.unique(y)) > 1 else None,
           "ece": ece(bins), "calibration_bins": bins, "base_rate": float(y.mean())}
    return out


def load_research_trades(strategies: list[str] | None = None) -> pd.DataFrame:
    d = REPO_ROOT / "var" / "research"
    parts = []
    for f in sorted(d.glob("trades_*.parquet")):
        name = f.stem.replace("trades_", "")
        if strategies and name not in strategies:
            continue
        parts.append(pd.read_parquet(f))
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def train_and_evaluate(trades: pd.DataFrame, s: Settings, cost_r_col: str = "cost_r") -> tuple[ConfidenceModel, dict]:
    """Purged walk-forward evaluation, decision to use or fall back, and final fit on all pre-holdout data."""
    hs = pd.Timestamp(s.splits.holdout_start)
    t = trades[(trades["entry_date"] >= pd.Timestamp(s.splits.train_start)) & (trades["exit_date"] < hs)].copy()
    t = t.dropna(subset=["hit_target"]).sort_values("entry_date").reset_index(drop=True)
    t["hit_target"] = t["hit_target"].astype(int)
    strategies = sorted(t["strategy"].unique())
    oos = []
    first = s.walk_forward.first_test_year
    last = pd.Timestamp(s.splits.validation_end).year
    for y in range(first, last + 1):
        start, end = pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{y}-12-31")
        tr = t[t["exit_date"] < start - BDay(s.splits.embargo_days)]
        te = t[(t["entry_date"] >= start) & (t["entry_date"] <= end) & (t["exit_date"] <= end + BDay(30))]
        if len(tr) < 2000 or te.empty:
            continue
        m = _fit_fold(tr, strategies, s)
        p, _ = m.predict(te)
        base = te["strategy"].map(m.base_rates).fillna(tr["hit_target"].mean()).to_numpy()
        oos.append(te.assign(p_model=p, p_base=base, fold=y))
        log.info(f"confidence fold {y}: train {len(tr)} test {len(te)}")
    if not oos:
        raise RuntimeError("not enough trades to evaluate the confidence model")
    o = pd.concat(oos, ignore_index=True)
    y = o["hit_target"].to_numpy()
    overall = score_block(o["p_model"].to_numpy(), o["p_base"].to_numpy(), y)
    val = o[o["entry_date"] >= pd.Timestamp(s.splits.validation_start)]
    val_block = score_block(val["p_model"].to_numpy(), val["p_base"].to_numpy(), val["hit_target"].to_numpy()) if len(val) else {}
    # Does the trade gate (EV filter) select better trades when fed model vs base-rate probabilities?
    c = s.confidence

    def gate(pcol):
        ev = o[pcol] * o["r_planned"] - (1 - o[pcol]) - o[cost_r_col]
        return (ev > c.min_edge_r) & (o["r_planned"] >= c.min_r_multiple) & (o[pcol] >= c.min_confidence)

    sel_m, sel_b = gate("p_model"), gate("p_base")
    selection = {
        "all_trades": {"n": int(len(o)), "expectancy_r": float(o["r_net"].mean())},
        "approved_by_model": {"n": int(sel_m.sum()), "expectancy_r": float(o.loc[sel_m, "r_net"].mean()) if sel_m.any() else None},
        "approved_by_base_rate": {"n": int(sel_b.sum()), "expectancy_r": float(o.loc[sel_b, "r_net"].mean()) if sel_b.any() else None},
    }
    by_strategy = {}
    for st, g in o.groupby("strategy"):
        if len(g) > 50 and g["hit_target"].nunique() > 1:
            by_strategy[st] = {k: v for k, v in score_block(g["p_model"].to_numpy(), g["p_base"].to_numpy(),
                                                            g["hit_target"].to_numpy()).items() if k != "calibration_bins"}
    bss = overall["brier_skill"]
    am = selection["approved_by_model"]["expectancy_r"]
    ab = selection["approved_by_base_rate"]["expectancy_r"]
    improves_selection = am is not None and (ab is None or am >= ab) and am >= selection["all_trades"]["expectancy_r"]
    use = bss > c.min_brier_skill and improves_selection and overall["ece"] < 0.05
    reasons = []
    if bss <= c.min_brier_skill:
        reasons.append(f"Brier skill {bss:.4f} does not beat per-strategy base rates out-of-sample")
    if not improves_selection:
        reasons.append("trades approved using model probabilities were not better than the alternatives")
    if overall["ece"] >= 0.05:
        reasons.append(f"calibration error {overall['ece']:.3f} too high")
    reason = ("Model used: it beat strategy base rates out-of-sample (Brier skill "
              f"{bss:.4f}) and improved trade selection." if use else
              "Model NOT used, falling back to per-strategy hit rates: " + "; ".join(reasons) + ".")
    # final fit on all pre-holdout data
    final = _fit_fold(t, strategies, s)
    final.base_rates = t.groupby("strategy")["hit_target"].mean().to_dict()
    final.use_model = bool(use)
    final.reason = reason
    report = {"version": MODEL_VERSION, "model": s.confidence.model, "calibration": s.confidence.calibration,
              "n_training_trades": int(len(t)), "strategies": strategies, "walk_forward_oos": overall,
              "validation_era_oos": val_block, "selection": selection, "by_strategy": by_strategy,
              "decision": {"use_model": bool(use), "reason": reason}, "base_rates": final.base_rates,
              "folds": sorted(o["fold"].unique().tolist())}
    final.metrics = report
    return final, report


def render_markdown(r: dict) -> str:
    w = r["walk_forward_oos"]
    L = ["# Confidence model report", "", f"**Decision:** {r['decision']['reason']}", "",
         f"- Model: {r['model']} + {r['calibration']} calibration, version {r['version']}",
         f"- Training trades (pre-holdout, all strategies' selected configs): {r['n_training_trades']}",
         f"- Walk-forward folds: {r['folds'][0]}–{r['folds'][-1]} (purged, embargoed)", "",
         "## Out-of-sample (walk-forward)", "",
         f"- Brier score: model {w['brier_model']:.4f} vs strategy base rate {w['brier_baseline']:.4f} → **skill {w['brier_skill']:+.4f}**",
         f"- Log loss: model {w['log_loss_model']:.4f} vs base {w['log_loss_baseline']:.4f}",
         f"- AUC {w['auc']:.3f} · expected calibration error {w['ece']:.4f} · observed hit rate {w['base_rate']:.3f}", "",
         "### Calibration (predicted vs observed, deciles)", "", "| Predicted | Observed | Trades |", "|---|---|---|"]
    for b in w["calibration_bins"]:
        L.append(f"| {b['predicted']:.3f} | {b['observed']:.3f} | {b['n']} |")
    sel = r["selection"]
    L += ["", "## Does it pick better trades? (out-of-sample, after costs)", "",
          f"- All trades: {sel['all_trades']['n']}, expectancy {sel['all_trades']['expectancy_r']:+.3f}R"]
    for k in ("approved_by_model", "approved_by_base_rate"):
        e = sel[k]["expectancy_r"]
        L.append(f"- {k.replace('_', ' ').capitalize()}: {sel[k]['n']}, expectancy {('n/a' if e is None else f'{e:+.3f}R')}")
    if r.get("holdout"):
        h = r["holdout"]
        L += ["", "## Final holdout (single evaluation)", "",
              f"- Trades {h['n']} · Brier model {h['brier_model']:.4f} vs base {h['brier_baseline']:.4f} → skill {h['brier_skill']:+.4f}"
              f" · AUC {h['auc'] if h['auc'] is None else round(h['auc'], 3)} · ECE {h['ece']:.4f}"]
    L += ["", "## Per strategy (out-of-sample)", "", "| Strategy | Trades | Brier skill | AUC |", "|---|---|---|---|"]
    for st, b in r["by_strategy"].items():
        L.append(f"| {st} | {b['n']} | {b['brier_skill']:+.4f} | {b['auc'] if b['auc'] is None else round(b['auc'], 3)} |")
    return "\n".join(L) + "\n"


def write_report(report: dict, reports_dir: Path | None = None) -> None:
    d = reports_dir or (REPO_ROOT / "reports")
    d.mkdir(parents=True, exist_ok=True)
    (d / "confidence_model.json").write_text(json.dumps(report, indent=1, default=float))
    (d / "confidence_model.md").write_text(render_markdown(report))
