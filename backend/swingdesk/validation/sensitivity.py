"""Parameter-sensitivity analysis: plateau scoring and fragility checks.

Selection uses a plateau-smoothed objective: the mean expectancy of a
configuration AND its grid neighbours (one parameter moved one step). A sharp
isolated optimum scores worse than a broad region of decent results.
"""
from __future__ import annotations

import itertools

import numpy as np


def neighbours(params: dict, grid: dict) -> list[dict]:
    out = []
    for k, vals in grid.items():
        if k not in params or params[k] not in vals:
            continue
        i = vals.index(params[k])
        for j in (i - 1, i + 1):
            if 0 <= j < len(vals):
                out.append({**params, k: vals[j]})
    return out


def _key(params: dict, grid: dict) -> tuple:
    return tuple(params[k] for k in grid)


def plateau_scores(results: dict[tuple, dict], grid: dict, full_params: dict[tuple, dict],
                   min_trades: int = 50) -> dict[tuple, float]:
    """results: {grid-key: stats with expectancy_r, n_trades}. Returns smoothed score per key."""
    scores = {}
    for key, stats in results.items():
        if (stats.get("n_trades") or 0) < min_trades or stats.get("expectancy_r") is None:
            scores[key] = -np.inf
            continue
        vals = [stats["expectancy_r"]]
        for nb in neighbours(full_params[key], grid):
            nk = _key(nb, grid)
            if nk in results and results[nk].get("expectancy_r") is not None:
                vals.append(results[nk]["expectancy_r"])
        scores[key] = float(np.mean(vals))
    return scores


def sensitivity_report(results: dict[tuple, dict], grid: dict, full_params: dict[tuple, dict],
                       chosen: tuple) -> dict:
    exps = {k: v.get("expectancy_r") for k, v in results.items() if v.get("expectancy_r") is not None}
    pos_share = float(np.mean([e > 0 for e in exps.values()])) if exps else 0.0
    ch = exps.get(chosen)
    nb_vals = [exps.get(_key(nb, grid)) for nb in neighbours(full_params[chosen], grid)]
    nb_vals = [v for v in nb_vals if v is not None]
    nb_mean = float(np.mean(nb_vals)) if nb_vals else None
    ratio = (nb_mean / ch) if (ch is not None and ch > 0 and nb_mean is not None) else None
    keys = list(grid)
    heat = None
    if len(keys) >= 2:
        a, b = keys[0], keys[1]
        cells = []
        for va, vb in itertools.product(grid[a], grid[b]):
            vs = [exps[k] for k in exps if full_params[k][a] == va and full_params[k][b] == vb]
            cells.append({"x": va, "y": vb, "expectancy_r": float(np.mean(vs)) if vs else None})
        heat = {"x_param": a, "y_param": b, "averaged_over": keys[2:], "cells": cells}
    return {
        "grid_size": len(results), "positive_share": pos_share, "chosen_expectancy_r": ch,
        "neighbour_mean_expectancy_r": nb_mean, "neighbour_ratio": ratio,
        "best_expectancy_r": max(exps.values()) if exps else None,
        "worst_expectancy_r": min(exps.values()) if exps else None,
        "heatmap": heat,
        "all": [{"params": full_params[k], **{kk: results[k].get(kk) for kk in ("n_trades", "expectancy_r", "sharpe")}}
                for k in results],
    }
