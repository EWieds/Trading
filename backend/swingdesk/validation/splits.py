"""Chronological splits with purging and embargo.

A trade "occupies" [entry_date, exit_date]. Its label (outcome) is only known at
exit_date, so a trade belongs to a window only if it both enters and exits
inside it (purging). Training data for a test window must end `embargo` business
days before the test window starts (embargo), which removes serial-correlation
leakage from overlapping holding periods.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from pandas.tseries.offsets import BDay

from ..config import SplitsCfg


@dataclass(frozen=True)
class Window:
    name: str
    start: pd.Timestamp
    end: pd.Timestamp


def windows(cfg: SplitsCfg, data_end: pd.Timestamp | None = None) -> dict[str, Window]:
    he = pd.Timestamp(cfg.holdout_end) if cfg.holdout_end else (data_end or pd.Timestamp.today().normalize())
    return {
        "train": Window("train", pd.Timestamp(cfg.train_start), pd.Timestamp(cfg.train_end)),
        "validation": Window("validation", pd.Timestamp(cfg.validation_start), pd.Timestamp(cfg.validation_end)),
        "holdout": Window("holdout", pd.Timestamp(cfg.holdout_start), he),
    }


def in_window(trades: pd.DataFrame, w: Window, embargo_days: int = 0) -> pd.DataFrame:
    """Trades fully inside the window. With embargo, entries in the first `embargo_days`
    business days are dropped too (their signals may overlap the previous window's labels)."""
    if trades is None or trades.empty:
        return trades
    start = w.start + BDay(embargo_days) if embargo_days else w.start
    m = (trades["entry_date"] >= start) & (trades["exit_date"] <= w.end)
    return trades[m]


def purged_train(trades: pd.DataFrame, test_start: pd.Timestamp, embargo_days: int,
                 train_start: pd.Timestamp | None = None) -> pd.DataFrame:
    """Everything whose label is known `embargo_days` before the test window starts."""
    if trades is None or trades.empty:
        return trades
    cutoff = test_start - BDay(embargo_days)
    m = trades["exit_date"] < cutoff
    if train_start is not None:
        m &= trades["entry_date"] >= train_start
    return trades[m]


def walk_forward_folds(first_test_year: int, last_test_year: int, years: int = 1) -> list[Window]:
    out = []
    y = first_test_year
    while y <= last_test_year:
        out.append(Window(f"wf_{y}", pd.Timestamp(f"{y}-01-01"), pd.Timestamp(f"{min(y + years - 1, last_test_year)}-12-31")))
        y += years
    return out
