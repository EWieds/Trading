"""SQLite persistence (SQLAlchemy 2.x ORM).

Two databases: `swingdesk.db` (real) and `demo.db` (demo mode), so demo
activity never mixes with real research/trading records. The research
artefacts (trial registry, holdout log) always live in the real DB.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from sqlalchemy import (JSON, Boolean, DateTime, Float, Integer, String, Text, create_engine,
                        event, select)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import swingdesk_home


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Trial(Base):
    """Every strategy/parameter variant ever evaluated (multiple-testing registry)."""
    __tablename__ = "trials"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    strategy: Mapped[str] = mapped_column(String(64), index=True)
    params: Mapped[dict] = mapped_column(JSON)
    config_hash: Mapped[str] = mapped_column(String(64), index=True)
    phase: Mapped[str] = mapped_column(String(32))  # train | walk_forward | validation
    n_trades: Mapped[int] = mapped_column(Integer, default=0)
    expectancy_r: Mapped[float | None] = mapped_column(Float, nullable=True)
    sharpe: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class HoldoutAccess(Base):
    """Append-only log of every holdout access attempt (granted or denied)."""
    __tablename__ = "holdout_access"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    config_hash: Mapped[str] = mapped_column(String(64), index=True)
    strategy: Mapped[str] = mapped_column(String(64))
    params: Mapped[dict] = mapped_column(JSON)
    granted: Mapped[bool] = mapped_column(Boolean)
    caller: Mapped[str] = mapped_column(String(128))
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class StrategyStatus(Base):
    __tablename__ = "strategy_status"
    strategy: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), default="PENDING")  # ACCEPTED|REJECTED|PENDING|USER_REJECTED
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    config_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    report_path: Mapped[str | None] = mapped_column(String(256), nullable=True)
    gates_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    holdout_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Signal(Base):
    __tablename__ = "signals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    signal_date: Mapped[str] = mapped_column(String(10), index=True)
    symbol: Mapped[str] = mapped_column(String(16), index=True)
    strategy: Mapped[str] = mapped_column(String(64))
    strategy_status: Mapped[str] = mapped_column(String(32), default="PENDING")
    entry_ref: Mapped[float] = mapped_column(Float)
    stop: Mapped[float] = mapped_column(Float)
    target: Mapped[float] = mapped_column(Float)
    r_multiple: Mapped[float] = mapped_column(Float)
    max_hold: Mapped[int] = mapped_column(Integer)
    probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    probability_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    expected_value_r: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_r: Mapped[float | None] = mapped_column(Float, nullable=True)
    decision: Mapped[str] = mapped_column(String(16), default="BLOCKED")  # APPROVED | BLOCKED
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    why: Mapped[list] = mapped_column(JSON, default=list)
    shares: Mapped[int] = mapped_column(Integer, default=0)
    risk_dollars: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(16), default="NEW")  # NEW|ALERTED|SUBMITTED|EXPIRED|SKIPPED
    client_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    features: Mapped[dict] = mapped_column(JSON, default=dict)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_order_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    broker_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    signal_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mode: Mapped[str] = mapped_column(String(16))
    symbol: Mapped[str] = mapped_column(String(16))
    side: Mapped[str] = mapped_column(String(8))
    qty: Mapped[int] = mapped_column(Integer)
    filled_qty: Mapped[int] = mapped_column(Integer, default=0)
    avg_fill_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    order_class: Mapped[str] = mapped_column(String(16), default="bracket")
    stop_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    take_profit: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="new")
    created: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Trade(Base):
    """Trade journal: one row per position lifecycle, auto-logged."""
    __tablename__ = "trades"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    mode: Mapped[str] = mapped_column(String(16))
    symbol: Mapped[str] = mapped_column(String(16), index=True)
    strategy: Mapped[str] = mapped_column(String(64))
    signal_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    client_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(16), default="OPEN")  # OPEN | CLOSED
    entry_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    modeled_entry_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)
    stop: Mapped[float] = mapped_column(Float)
    target: Mapped[float] = mapped_column(Float)
    max_hold: Mapped[int] = mapped_column(Integer, default=10)
    exit_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    exit_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    exit_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)
    pnl: Mapped[float | None] = mapped_column(Float, nullable=True)
    r_multiple: Mapped[float | None] = mapped_column(Float, nullable=True)
    backtest_r: Mapped[float | None] = mapped_column(Float, nullable=True)
    entry_slippage_bps: Mapped[float | None] = mapped_column(Float, nullable=True)
    probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class EquitySnapshot(Base):
    __tablename__ = "equity"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    date: Mapped[str] = mapped_column(String(10), index=True)
    mode: Mapped[str] = mapped_column(String(16))
    equity: Mapped[float] = mapped_column(Float)
    cash: Mapped[float] = mapped_column(Float)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    level: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(256))
    body: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    channels: Mapped[dict] = mapped_column(JSON, default=dict)


class SystemState(Base):
    __tablename__ = "system_state"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict] = mapped_column(JSON, default=dict)


_engines: dict[str, Engine] = {}
_sessionmakers: dict[str, sessionmaker] = {}


def db_path(name: str = "swingdesk") -> Path:
    return swingdesk_home() / f"{name}.db"


def get_engine(name: str = "swingdesk", path: Path | None = None) -> Engine:
    key = str(path) if path else name
    if key not in _engines:
        p = path or db_path(name)
        eng = create_engine(f"sqlite:///{p}", future=True, connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(eng, "connect")
        def _pragma(dbapi_conn, _rec):  # noqa: ANN001
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        Base.metadata.create_all(eng)
        _engines[key] = eng
        _sessionmakers[key] = sessionmaker(bind=eng, expire_on_commit=False)
    return _engines[key]


def reset_engines() -> None:
    for e in _engines.values():
        e.dispose()
    _engines.clear()
    _sessionmakers.clear()


@contextmanager
def session_scope(name: str = "swingdesk", path: Path | None = None) -> Iterator[Session]:
    get_engine(name, path)
    key = str(path) if path else name
    s: Session = _sessionmakers[key]()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_state(s: Session, key: str, default: Any = None) -> Any:
    row = s.get(SystemState, key)
    return default if row is None else row.value


def set_state(s: Session, key: str, value: Any) -> None:
    row = s.get(SystemState, key)
    if row is None:
        s.add(SystemState(key=key, value=value))
    else:
        row.value = json.loads(json.dumps(value, default=str))


def audit(s: Session, actor: str, action: str, **details: Any) -> None:
    s.add(AuditLog(actor=actor, action=action, details=json.loads(json.dumps(details, default=str))))


def all_rows(s: Session, model, *where, order_by=None, limit: int | None = None) -> list:
    q = select(model)
    for w in where:
        q = q.where(w)
    if order_by is not None:
        q = q.order_by(order_by)
    if limit:
        q = q.limit(limit)
    return list(s.scalars(q))
