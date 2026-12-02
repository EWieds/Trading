"""Final-holdout guard.

* Research code receives datasets truncated before `holdout_start`
  (`assert_research_view` enforces it).
* The only way to obtain un-truncated data for evaluation is
  `HoldoutGuard.evaluate(spec, fn)`, which allows exactly ONE evaluation per
  configuration hash and logs every attempt (granted or denied) to the
  append-only `holdout_access` table.
The configuration hash covers the strategy, its parameters, the cost model,
the split dates and the universe filters, so changing any of them is a new
configuration — and shows up as another access for the same strategy family,
which report cards disclose.
"""
from __future__ import annotations

import hashlib
import inspect
import json
from typing import Any, Callable

import pandas as pd
from sqlalchemy import func, select

from ..config import Settings
from ..db import HoldoutAccess, session_scope
from ..logging_setup import get_logger
from ..strategies.base import StrategySpec

log = get_logger("holdout")


class HoldoutAlreadyUsed(RuntimeError):
    pass


class HoldoutLeak(RuntimeError):
    pass


def assert_research_view(ds, settings: Settings) -> None:
    hs = pd.Timestamp(settings.splits.holdout_start)
    if ds.cutoff is None or ds.cutoff > hs or ds.calendar.max() >= hs:
        raise HoldoutLeak("research code received data at/after the holdout start; use Dataset.view(holdout_start)")


def config_hash(spec: StrategySpec, settings: Settings, extra: dict | None = None) -> str:
    payload = {
        "strategy": spec.name, "params": spec.params,
        "costs": settings.costs.model_dump(), "splits": settings.splits.model_dump(),
        "universe": settings.universe.model_dump(), "extra": extra or {},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


class HoldoutGuard:
    def __init__(self, settings: Settings, full_dataset_loader: Callable[[], Any], db_name: str = "swingdesk",
                 db_path=None):
        self.settings = settings
        self._loader = full_dataset_loader
        self.db_name, self.db_path = db_name, db_path

    def _caller(self) -> str:
        st = inspect.stack()
        return f"{st[2].filename.split('/')[-1]}:{st[2].lineno}" if len(st) > 2 else "unknown"

    def already_evaluated(self, h: str) -> HoldoutAccess | None:
        with session_scope(self.db_name, self.db_path) as s:
            return s.scalars(select(HoldoutAccess).where(HoldoutAccess.config_hash == h,
                                                         HoldoutAccess.granted.is_(True))).first()

    def family_evaluations(self, strategy: str) -> int:
        with session_scope(self.db_name, self.db_path) as s:
            return int(s.scalar(select(func.count()).select_from(HoldoutAccess).where(
                HoldoutAccess.strategy == strategy, HoldoutAccess.granted.is_(True))) or 0)

    def access_log(self, limit: int = 500) -> list[dict]:
        with session_scope(self.db_name, self.db_path) as s:
            rows = s.scalars(select(HoldoutAccess).order_by(HoldoutAccess.id.desc()).limit(limit)).all()
            return [{"id": r.id, "ts": r.ts.isoformat(), "strategy": r.strategy, "params": r.params,
                     "config_hash": r.config_hash[:16], "granted": r.granted, "caller": r.caller,
                     "reason": r.reason} for r in rows]

    def evaluate(self, spec: StrategySpec, fn: Callable[[Any], dict], extra: dict | None = None) -> dict:
        """Run `fn(full_dataset)` once for this configuration. Second call raises."""
        h = config_hash(spec, self.settings, extra)
        caller = self._caller()
        prior = self.already_evaluated(h)
        if prior is not None:
            with session_scope(self.db_name, self.db_path) as s:
                s.add(HoldoutAccess(config_hash=h, strategy=spec.name, params=spec.params, granted=False,
                                    caller=caller, reason=f"denied: already evaluated at {prior.ts.isoformat()}"))
            log.warning("holdout access denied", extra={"data": {"strategy": spec.name, "hash": h[:16]}})
            raise HoldoutAlreadyUsed(f"holdout already evaluated for {spec.name} {spec.params} at {prior.ts}")
        # Record the grant BEFORE running so a crash mid-evaluation still consumes the one shot.
        with session_scope(self.db_name, self.db_path) as s:
            row = HoldoutAccess(config_hash=h, strategy=spec.name, params=spec.params, granted=True, caller=caller,
                                reason="granted: first evaluation")
            s.add(row)
            s.flush()
            row_id = row.id
        log.info("holdout access granted", extra={"data": {"strategy": spec.name, "hash": h[:16]}})
        result = fn(self._loader())
        with session_scope(self.db_name, self.db_path) as s:
            r = s.get(HoldoutAccess, row_id)
            r.result = json.loads(json.dumps(result, default=str))
        return result

    def stored_result(self, spec: StrategySpec, extra: dict | None = None) -> dict | None:
        prior = self.already_evaluated(config_hash(spec, self.settings, extra))
        return None if prior is None else prior.result
