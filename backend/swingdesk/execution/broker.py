"""Broker abstraction. Every entry is a bracket order (entry + stop-loss + take-profit)
so protective stops live at the broker even if SwingDesk is down."""
from __future__ import annotations

import abc
from dataclasses import dataclass, field


@dataclass
class Account:
    equity: float
    cash: float
    buying_power: float
    status: str = "ACTIVE"
    trading_blocked: bool = False


@dataclass
class BrokerPosition:
    symbol: str
    qty: int
    avg_entry_price: float
    market_price: float | None = None


@dataclass
class BrokerOrder:
    id: str
    client_order_id: str
    symbol: str
    side: str
    qty: int
    filled_qty: int
    type: str              # market | limit | stop
    status: str            # new | accepted | partially_filled | filled | canceled | expired | rejected | held
    filled_avg_price: float | None = None
    stop_price: float | None = None
    limit_price: float | None = None
    order_class: str = "simple"
    legs: list["BrokerOrder"] = field(default_factory=list)
    parent_client_order_id: str | None = None
    filled_at: str | None = None

    @property
    def is_open(self) -> bool:
        return self.status in ("new", "accepted", "partially_filled", "held", "pending_new", "accepted_for_bidding")


class BrokerError(RuntimeError):
    pass


class Broker(abc.ABC):
    name = "base"
    is_live = False

    @abc.abstractmethod
    def account(self) -> Account: ...

    @abc.abstractmethod
    def positions(self) -> list[BrokerPosition]: ...

    @abc.abstractmethod
    def open_orders(self) -> list[BrokerOrder]: ...

    @abc.abstractmethod
    def get_order_by_client_id(self, client_order_id: str) -> BrokerOrder | None: ...

    @abc.abstractmethod
    def submit_bracket(self, client_order_id: str, symbol: str, qty: int, stop_price: float,
                       take_profit: float) -> BrokerOrder:
        """Market entry + GTC stop-loss + GTC take-profit (OCO). Must be idempotent on client_order_id."""

    @abc.abstractmethod
    def submit_stop(self, client_order_id: str, symbol: str, qty: int, stop_price: float) -> BrokerOrder:
        """Stand-alone protective GTC stop (used by reconciliation for unprotected positions)."""

    @abc.abstractmethod
    def cancel_order(self, order_id: str) -> None: ...

    @abc.abstractmethod
    def close_position(self, symbol: str) -> BrokerOrder | None: ...

    def cancel_entry_orders(self) -> int:
        """Cancel orders that would OPEN risk (unfilled bracket parents). Protective stops on filled
        positions are left in place on purpose."""
        n = 0
        for o in self.open_orders():
            if o.side == "buy" and o.filled_qty == 0:
                self.cancel_order(o.id)
                n += 1
        return n

    def market_open(self) -> bool:
        return True
