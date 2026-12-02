"""Robustness statistics: bootstrap CIs, Monte Carlo trade reshuffles,
probabilistic & deflated Sharpe ratio (Bailey & López de Prado, 2012/2014)."""
from __future__ import annotations

import numpy as np
from scipy import stats as st

EULER_GAMMA = 0.5772156649015329


def bootstrap_ci(x: np.ndarray, fn=np.mean, n: int = 2000, alpha: float = 0.05, seed: int = 7,
                 block: int = 1) -> dict:
    """Percentile bootstrap. `block`>1 uses a moving-block bootstrap for serial dependence."""
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 5:
        return {"estimate": float(fn(x)) if len(x) else None, "lo": None, "hi": None, "n": int(len(x))}
    rng = np.random.default_rng(seed)
    m = len(x)
    vals = np.empty(n)
    if block <= 1:
        idx = rng.integers(0, m, size=(n, m))
        for i in range(n):
            vals[i] = fn(x[idx[i]])
    else:
        nb = int(np.ceil(m / block))
        for i in range(n):
            starts = rng.integers(0, m - block + 1, size=nb)
            sample = np.concatenate([x[s:s + block] for s in starts])[:m]
            vals[i] = fn(sample)
    return {"estimate": float(fn(x)), "lo": float(np.quantile(vals, alpha / 2)),
            "hi": float(np.quantile(vals, 1 - alpha / 2)), "n": int(m)}


def per_trade_sharpe(r: np.ndarray) -> float:
    r = np.asarray(r, dtype=float)
    return float(r.mean() / r.std(ddof=1)) if len(r) > 1 and r.std(ddof=1) > 0 else 0.0


def monte_carlo_drawdowns(r_multiples: np.ndarray, risk: float = 0.005, n: int = 1000, seed: int = 11) -> dict:
    """Reshuffle trade order: distribution of max drawdown and final return under fixed-fractional risk."""
    r = np.asarray(r_multiples, dtype=float)
    if len(r) < 5:
        return {}
    rng = np.random.default_rng(seed)
    dds, finals = np.empty(n), np.empty(n)
    for i in range(n):
        seq = rng.permutation(r)
        eq = np.cumprod(1 + risk * seq)
        peak = np.maximum.accumulate(np.r_[1.0, eq])[1:]
        dds[i] = np.max(1 - eq / peak)
        finals[i] = eq[-1] - 1
    # bootstrap (with replacement) for the probability of losing money over the same number of trades
    boots = np.array([np.prod(1 + risk * rng.choice(r, size=len(r))) - 1 for _ in range(n)])
    return {
        "risk_per_trade": risk, "runs": n,
        "max_dd_median": float(np.median(dds)), "max_dd_p95": float(np.quantile(dds, 0.95)),
        "max_dd_p99": float(np.quantile(dds, 0.99)),
        "final_return_median": float(np.median(finals)),
        "prob_loss_bootstrap": float((boots < 0).mean()),
        "final_return_p05_bootstrap": float(np.quantile(boots, 0.05)),
    }


def probabilistic_sharpe(sr: float, t: int, skew: float, kurt: float, sr_benchmark: float = 0.0) -> float:
    """PSR: probability the true (per-period) Sharpe exceeds sr_benchmark. kurt is NON-excess kurtosis."""
    if t < 3:
        return 0.0
    denom = np.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4.0 * sr ** 2))
    return float(st.norm.cdf((sr - sr_benchmark) * np.sqrt(t - 1) / denom))


def expected_max_sharpe(n_trials: int, var_sr: float) -> float:
    """Expected maximum per-period Sharpe among n_trials unskilled strategies."""
    if n_trials <= 1 or var_sr <= 0:
        return 0.0
    n = float(n_trials)
    return float(np.sqrt(var_sr) * ((1 - EULER_GAMMA) * st.norm.ppf(1 - 1 / n)
                                   + EULER_GAMMA * st.norm.ppf(1 - 1 / (n * np.e))))


def deflated_sharpe(returns: np.ndarray, n_trials: int, trial_sharpes_per_period: np.ndarray) -> dict:
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    if len(r) < 10 or r.std(ddof=1) == 0:
        return {"dsr": 0.0, "psr": 0.0, "sr": 0.0, "sr0": None, "n_trials": n_trials, "t": int(len(r))}
    sr = r.mean() / r.std(ddof=1)
    skew = float(st.skew(r))
    kurt = float(st.kurtosis(r, fisher=False))
    v = float(np.var(trial_sharpes_per_period, ddof=1)) if len(trial_sharpes_per_period) > 1 else 0.0
    sr0 = expected_max_sharpe(n_trials, v)
    return {
        "sr": float(sr), "sr_annual": float(sr * np.sqrt(252)), "skew": skew, "kurtosis": kurt, "t": int(len(r)),
        "n_trials": int(n_trials), "trial_sr_var": v, "sr0": sr0, "sr0_annual": float(sr0 * np.sqrt(252)),
        "psr": probabilistic_sharpe(sr, len(r), skew, kurt, 0.0),
        "dsr": probabilistic_sharpe(sr, len(r), skew, kurt, sr0),
    }
