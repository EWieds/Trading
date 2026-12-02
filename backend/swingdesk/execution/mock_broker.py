"""Persistent mock broker (demo mode and PAPER without Alpaca keys).

State is a JSON blob in the DB, so it survives restarts like a real broker.
Fills follow the same rules as the backtester (entry at the day's open plus
modelled slippage; stop-first; gaps fill at the open), driven by `process_day`.
"""
from __future__ import annotations

import uuid
from copy import deepcopy

from ..db import get_state, session_scope, set_state
from .broker import Account, Broker, BrokerError, BrokerOrder, BrokerPosition

KEY = "mock_broker"


class MockBroker(Broker):
    name = "mock"

    def __init__(self, db_name: str = "swingdesk", starting_cash: float = 100_000.0, slippage_bps: float = 5.0,
                 partial_fill_ratio: float | None = None):
        self.db_name = db_name
        self.slippage_bps = slippage_bps
        self.partial_fill_ratio = partial_fill_ratio
        with session_scope(db_name) as s:
            if get_state(s, KEY) is None:
                set_state(s, KEY, {"cash": starting_cash, "positions": {}, "orders": [], "prices": {}})

    # ---------------------------------------------------------------- state helpers
    def _load(self) -> dict:
        with session_scope(self.db_name) as s:
            return deepcopy(get_state(s, KEY))

    def _save(self, st: dict) -> None:
        with session_scope(self.db_name) as s:
            set_state(s, KEY, st)

    @staticmethod
    def _to_order(o: dict) -> BrokerOrder:
        legs = [MockBroker._to_order(x) for x in o.get("legs", [])]
        return BrokerOrder(id=o["id"], client_order_id=o["client_order_id"], symbol=o["symbol"], side=o["side"],
                           qty=o["qty"], filled_qty=o["filled_qty"], type=o["type"], status=o["status"],
                           filled_avg_price=o.get("filled_avg_price"), stop_price=o.get("stop_price"),
                           limit_price=o.get("limit_price"), order_class=o.get("order_class", "simple"), legs=legs,
                           parent_client_order_id=o.get("parent"), filled_at=o.get("filled_at"))

    # ---------------------------------------------------------------- Broker API
    def account(self) -> Account:
        st = self._load()
        mv = sum(p["qty"] * st["prices"].get(sym, p["avg"]) for sym, p in st["positions"].items())
        eq = st["cash"] + mv
        return Account(equity=eq, cash=st["cash"], buying_power=max(st["cash"], 0))

    def positions(self) -> list[BrokerPosition]:
        st = self._load()
        return [BrokerPosition(sym, p["qty"], p["avg"], st["prices"].get(sym)) for sym, p in st["positions"].items()
                if p["qty"] > 0]

    def _all_orders(self, st: dict) -> list[dict]:
        out = []
        for o in st["orders"]:
            out.append(o)
            out.extend(o.get("legs", []))
        return out

    def open_orders(self) -> list[BrokerOrder]:
        st = self._load()
        return [self._to_order(o) for o in self._all_orders(st) if o["status"] in ("new", "accepted", "partially_filled", "held")]

    def all_orders(self) -> list[BrokerOrder]:
        return [self._to_order(o) for o in self._all_orders(self._load())]

    def get_order_by_client_id(self, client_order_id: str) -> BrokerOrder | None:
        for o in self._all_orders(self._load()):
            if o["client_order_id"] == client_order_id:
                return self._to_order(o)
        return None

    def submit_bracket(self, client_order_id, symbol, qty, stop_price, take_profit):
        existing = self.get_order_by_client_id(client_order_id)
        if existing is not None:
            return existing  # idempotent
        if qty <= 0 or stop_price <= 0 or take_profit <= stop_price:
            raise BrokerError("invalid bracket")
        st = self._load()
        parent = {"id": uuid.uuid4().hex, "client_order_id": client_order_id, "symbol": symbol, "side": "buy",
                  "qty": int(qty), "filled_qty": 0, "type": "market", "status": "accepted", "order_class": "bracket",
                  "legs": [
                      {"id": uuid.uuid4().hex, "client_order_id": client_order_id + "-sl", "symbol": symbol, "side": "sell",
                       "qty": int(qty), "filled_qty": 0, "type": "stop", "status": "held", "stop_price": float(stop_price),
                       "parent": client_order_id},
                      {"id": uuid.uuid4().hex, "client_order_id": client_order_id + "-tp", "symbol": symbol, "side": "sell",
                       "qty": int(qty), "filled_qty": 0, "type": "limit", "status": "held", "limit_price": float(take_profit),
                       "parent": client_order_id}]}
        st["orders"].append(parent)
        self._save(st)
        return self._to_order(parent)

    def submit_stop(self, client_order_id, symbol, qty, stop_price):
        existing = self.get_order_by_client_id(client_order_id)
        if existing is not None:
            return existing
        st = self._load()
        o = {"id": uuid.uuid4().hex, "client_order_id": client_order_id, "symbol": symbol, "side": "sell", "qty": int(qty),
             "filled_qty": 0, "type": "stop", "status": "accepted", "stop_price": float(stop_price)}
        st["orders"].append(o)
        self._save(st)
        return self._to_order(o)

    def cancel_order(self, order_id):
        st = self._load()
        for o in st["orders"]:
            if o["id"] == order_id:
                if o["status"] in ("new", "accepted", "held", "partially_filled"):
                    o["status"] = "canceled"
                for leg in o.get("legs", []):
                    if leg["status"] in ("new", "accepted", "held"):
                        leg["status"] = "canceled"
            for leg in o.get("legs", []):
                if leg["id"] == order_id and leg["status"] in ("new", "accepted", "held"):
                    leg["status"] = "canceled"
        self._save(st)

    def close_position(self, symbol):
        st = self._load()
        pos = st["positions"].get(symbol)
        if not pos or pos["qty"] <= 0:
            return None
        for o in self._all_orders(st):
            if o["symbol"] == symbol and o["side"] == "sell" and o["status"] in ("new", "accepted", "held"):
                o["status"] = "canceled"
        px = st["prices"].get(symbol, pos["avg"]) * (1 - self.slippage_bps / 1e4)
        order = {"id": uuid.uuid4().hex, "client_order_id": f"close-{symbol}-{uuid.uuid4().hex[:6]}", "symbol": symbol,
                 "side": "sell", "qty": pos["qty"], "filled_qty": pos["qty"], "type": "market", "status": "filled",
                 "filled_avg_price": px}
        st["cash"] += pos["qty"] * px
        pos["qty"] = 0
        st["orders"].append(order)
        self._save(st)
        return self._to_order(order)

    # ---------------------------------------------------------------- simulation
    def process_day(self, day: str, bars: dict[str, dict]) -> list[dict]:
        """Advance one trading day. bars: {symbol: {open, high, low, close}}. Returns fill events."""
        st = self._load()
        events = []
        slip = self.slippage_bps / 1e4
        for o in st["orders"]:
            b = bars.get(o["symbol"])
            if b is None:
                continue
            # entries: market at the open
            if o["side"] == "buy" and o["status"] == "accepted":
                q = o["qty"] if not self.partial_fill_ratio else max(1, int(o["qty"] * self.partial_fill_ratio))
                px = b["open"] * (1 + slip)
                if px * q > st["cash"]:
                    o["status"] = "rejected"
                    for leg in o.get("legs", []):
                        leg["status"] = "canceled"
                    events.append({"type": "rejected", "symbol": o["symbol"], "client_order_id": o["client_order_id"]})
                    continue
                o["filled_qty"], o["filled_avg_price"], o["filled_at"] = q, px, day
                o["status"] = "filled" if q == o["qty"] else "partially_filled"
                st["cash"] -= q * px
                p = st["positions"].setdefault(o["symbol"], {"qty": 0, "avg": 0.0})
                p["avg"] = (p["avg"] * p["qty"] + px * q) / (p["qty"] + q)
                p["qty"] += q
                for leg in o.get("legs", []):
                    leg["status"], leg["qty"] = "accepted", q
                events.append({"type": "entry_fill", "symbol": o["symbol"], "qty": q, "price": px,
                               "client_order_id": o["client_order_id"]})
                if o["status"] == "partially_filled":
                    o["status"] = "filled"  # remainder cancelled at end of day (day-order semantics)
                    o["qty"] = q
        # exits: protective legs and stand-alone stops; stop first
        for o in st["orders"]:
            groups = [o.get("legs", [])] if o.get("legs") else ([[o]] if o["side"] == "sell" and o["type"] == "stop" else [])
            for legs in groups:
                active = [x for x in legs if x["status"] == "accepted"]
                if not active:
                    continue
                sym = active[0]["symbol"]
                b = bars.get(sym)
                pos = st["positions"].get(sym)
                if b is None or not pos or pos["qty"] <= 0:
                    continue
                fill = None
                for x in sorted(active, key=lambda z: 0 if z["type"] == "stop" else 1):
                    if x["type"] == "stop" and b["low"] <= x["stop_price"]:
                        raw = min(b["open"], x["stop_price"]) if b["open"] <= x["stop_price"] else x["stop_price"]
                        fill = (x, raw * (1 - 2 * slip), "stop")
                        break
                    if x["type"] == "limit" and b["high"] >= x["limit_price"]:
                        raw = max(b["open"], x["limit_price"])
                        fill = (x, raw, "target")
                        break
                if fill:
                    x, px, why = fill
                    q = min(x["qty"], pos["qty"])
                    x["status"], x["filled_qty"], x["filled_avg_price"], x["filled_at"] = "filled", q, px, day
                    for y in legs:
                        if y is not x and y["status"] == "accepted":
                            y["status"] = "canceled"
                    st["cash"] += q * px
                    pos["qty"] -= q
                    events.append({"type": "exit_fill", "reason": why, "symbol": sym, "qty": q, "price": px,
                                   "client_order_id": x.get("parent") or x["client_order_id"]})
        for sym, b in bars.items():
            st["prices"][sym] = b["close"]
        self._save(st)
        return events
