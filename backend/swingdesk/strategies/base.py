"""Strategy plugin interface.

A strategy looks at a symbol's bars + causal features up to the close of
bar t and may emit a long setup at t with:
  * stop   – absolute price (ATR- or structure-based), must be < close
  * target – absolute price, must be > close
  * max_hold – trading days after entry before a time exit
Execution is modelled at the NEXT bar's open (see backtest/engine.py), so a
signal can never trade on information it did not have.
"""
from __future__ import annotations

import abc
import hashlib
import itertools
import json
from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class StrategySpec:
    name: str
    params: dict[str, Any]

    @property
    def key(self) -> str:
        return f"{self.name}|{json.dumps(self.params, sort_keys=True)}"

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.key.encode()).hexdigest()[:16]


class Strategy(abc.ABC):
    name: ClassVar[str]
    title: ClassVar[str]
    family: ClassVar[str]
    description: ClassVar[str]
    # Deliberately small grids: few parameters, coarse steps (plateaus over peaks).
    param_grid: ClassVar[dict[str, list]]
    default_params: ClassVar[dict[str, Any]]
    needs_cross_section: ClassVar[bool] = False
    needs_ml: ClassVar[bool] = False
    needs_earnings: ClassVar[bool] = False

    def __init__(self, **params: Any):
        p = dict(self.default_params)
        unknown = set(params) - set(p)
        if unknown:
            raise ValueError(f"{self.name}: unknown params {unknown}")
        p.update(params)
        self.params = p

    @property
    def spec(self) -> StrategySpec:
        return StrategySpec(self.name, dict(self.params))

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        keys = list(cls.param_grid)
        return [dict(zip(keys, vals)) for vals in itertools.product(*(cls.param_grid[k] for k in keys))]

    @abc.abstractmethod
    def setups(self, df: pd.DataFrame, f: pd.DataFrame, ctx: dict) -> pd.DataFrame:
        """Return DataFrame indexed like df with bool column `signal` and float columns
        `stop`, `target` (absolute prices), `max_hold` (int) and a `why` string column.
        Rows where signal is False are ignored."""

    def signals(self, df: pd.DataFrame, f: pd.DataFrame, ctx: dict | None = None) -> pd.DataFrame:
        ctx = ctx or {}
        s = self.setups(df, f, ctx)
        s = s[s["signal"].fillna(False).astype(bool)].copy()
        close = df["close"].reindex(s.index)
        ok = (s["stop"] < close) & (s["target"] > close) & np.isfinite(s["stop"]) & np.isfinite(s["target"])
        s = s[ok]
        s["entry_ref"] = close[ok]
        s["r_multiple"] = (s["target"] - s["entry_ref"]) / (s["entry_ref"] - s["stop"])
        s["stop_atr"] = (s["entry_ref"] - s["stop"]) / f["atr14"].reindex(s.index)
        s["strategy"] = self.name
        return s[["entry_ref", "stop", "target", "max_hold", "r_multiple", "stop_atr", "why", "strategy"]]

    def explain(self) -> dict:
        return {"name": self.name, "title": self.title, "family": self.family,
                "description": self.description, "params": self.params, "grid": self.param_grid}


REGISTRY: dict[str, type[Strategy]] = {}


def register(cls: type[Strategy]) -> type[Strategy]:
    REGISTRY[cls.name] = cls
    return cls


def get_strategy(name: str, **params: Any) -> Strategy:
    return REGISTRY[name](**params)


def atr_stop_target(close: pd.Series, atr: pd.Series, stop_atr: float, target_r: float) -> tuple[pd.Series, pd.Series]:
    stop = close - stop_atr * atr
    return stop, close + target_r * (close - stop)


def frame(df: pd.DataFrame, signal: pd.Series, stop: pd.Series, target: pd.Series, max_hold: int,
          why: pd.Series | str) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["signal"] = signal.fillna(False)
    out["stop"] = stop
    out["target"] = target
    out["max_hold"] = int(max_hold)
    out["why"] = why
    return out
