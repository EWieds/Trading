"""Trial registry: every strategy/parameter variant ever evaluated is logged.

The count of distinct configurations and the dispersion of their Sharpe ratios
feed the deflated Sharpe ratio (multiple-testing correction).
"""
from __future__ import annotations

import numpy as np
from sqlalchemy import func, select

from ..db import Trial, session_scope
from ..strategies.base import StrategySpec


class TrialRegistry:
    def __init__(self, db_name: str = "swingdesk", db_path=None):
        self.db_name, self.db_path = db_name, db_path

    def log(self, run_id: str, spec: StrategySpec, phase: str, stats: dict, notes: str | None = None) -> None:
        with session_scope(self.db_name, self.db_path) as s:
            s.add(Trial(run_id=run_id, strategy=spec.name, params=spec.params, config_hash=spec.hash, phase=phase,
                        n_trades=int(stats.get("n_trades") or 0), expectancy_r=stats.get("expectancy_r"),
                        sharpe=stats.get("sharpe"), notes=notes))

    def n_distinct(self, strategy: str | None = None) -> int:
        with session_scope(self.db_name, self.db_path) as s:
            q = select(func.count(func.distinct(Trial.config_hash)))
            if strategy:
                q = q.where(Trial.strategy == strategy)
            return int(s.scalar(q) or 0)

    def sharpe_values(self, phase: str = "train") -> np.ndarray:
        """One Sharpe per distinct configuration (latest record)."""
        with session_scope(self.db_name, self.db_path) as s:
            rows = s.execute(select(Trial.config_hash, Trial.sharpe).where(Trial.phase == phase)
                             .order_by(Trial.id)).all()
        latest = {h: sr for h, sr in rows if sr is not None}
        return np.array(list(latest.values()), dtype=float)

    def all(self, limit: int = 2000) -> list[dict]:
        with session_scope(self.db_name, self.db_path) as s:
            rows = s.scalars(select(Trial).order_by(Trial.id.desc()).limit(limit)).all()
            return [{"id": r.id, "ts": r.ts.isoformat(), "run_id": r.run_id, "strategy": r.strategy, "params": r.params,
                     "config_hash": r.config_hash, "phase": r.phase, "n_trades": r.n_trades,
                     "expectancy_r": r.expectancy_r, "sharpe": r.sharpe, "notes": r.notes} for r in rows]
