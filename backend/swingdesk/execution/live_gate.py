"""LIVE_RESTRICTED eligibility. Every condition must hold, every time, or live mode is refused:

 1. at least one strategy is ACCEPTED (passed every gate, including the final holdout);
 2. >= live.min_paper_days (60, hard floor) trading days of PAPER results;
 3. paper results within tolerance of the backtest (drift report);
 4. config flag live.enabled is true;
 5. the exact confirmation phrase is typed in the UI/CLI for this request;
 6. live Alpaca credentials are configured;
 7. a non-empty symbol whitelist.
"""
from __future__ import annotations

from sqlalchemy import select

from ..config import Settings
from ..db import EquitySnapshot, StrategyStatus, session_scope
from .alpaca_broker import alpaca_credentials
from .drift import drift_report


def live_conditions(s: Settings, confirmation: str | None, db_name: str = "swingdesk") -> list[dict]:
    with session_scope(db_name) as ses:
        accepted = [r.strategy for r in ses.scalars(select(StrategyStatus).where(StrategyStatus.status == "ACCEPTED"))
                    if r.holdout_passed and r.gates_passed]
        paper_days = len({r.date for r in ses.scalars(select(EquitySnapshot).where(EquitySnapshot.mode == "PAPER"))})
    drift = drift_report(db_name, s)
    conds = [
        {"name": "validated_strategy", "passed": bool(accepted),
         "detail": f"accepted strategies: {', '.join(accepted)}" if accepted else
         "no strategy has passed every validation gate and the final holdout"},
        {"name": "paper_track_record", "passed": paper_days >= s.live.min_paper_days,
         "detail": f"{paper_days} paper trading days recorded (need {s.live.min_paper_days})"},
        {"name": "paper_matches_backtest", "passed": bool(drift.get("within_tolerance")),
         "detail": drift.get("verdict", "no closed paper trades yet")},
        {"name": "config_flag", "passed": bool(s.live.enabled),
         "detail": "live.enabled is true" if s.live.enabled else "set live.enabled: true in config/user.yaml"},
        {"name": "confirmation_phrase", "passed": confirmation is not None and confirmation.strip() == s.live.confirmation_phrase,
         "detail": f'type exactly: "{s.live.confirmation_phrase}"'},
        {"name": "live_credentials", "passed": alpaca_credentials(live=True) is not None,
         "detail": "ALPACA_LIVE_KEY_ID / ALPACA_LIVE_SECRET_KEY present" if alpaca_credentials(live=True)
         else "live Alpaca keys not configured"},
        {"name": "symbol_whitelist", "passed": bool(s.live.symbol_whitelist),
         "detail": f"{len(s.live.symbol_whitelist)} whitelisted symbols" if s.live.symbol_whitelist
         else "live.symbol_whitelist is empty"},
    ]
    return conds


def live_allowed(s: Settings, confirmation: str | None, db_name: str = "swingdesk") -> tuple[bool, list[dict]]:
    c = live_conditions(s, confirmation, db_name)
    return all(x["passed"] for x in c), c
