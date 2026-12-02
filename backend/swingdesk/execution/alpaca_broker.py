"""Alpaca Trading API v2 broker (paper or live).

* Entries are bracket orders: market entry + GTC stop-loss + GTC take-profit.
  GTC matters: a DAY bracket's legs would expire at the close and leave the
  position unprotected overnight.
* Idempotent: client_order_id is deterministic per signal; before submitting we
  look the id up, and a 422 "client_order_id must be unique" is treated as success.
* Retries with exponential backoff on network errors, 429 and 5xx.
"""
from __future__ import annotations

import os
import time

import httpx

from ..logging_setup import get_logger
from .broker import Account, Broker, BrokerError, BrokerOrder, BrokerPosition

log = get_logger("alpaca")
PAPER_URL = "https://paper-api.alpaca.markets"
LIVE_URL = "https://api.alpaca.markets"


def alpaca_credentials(live: bool) -> tuple[str, str] | None:
    pre = "ALPACA_LIVE" if live else "ALPACA_PAPER"
    k, s = os.environ.get(f"{pre}_KEY_ID"), os.environ.get(f"{pre}_SECRET_KEY")
    if k and s:
        return k, s
    if not live and os.environ.get("SWINGDESK_PROXY_CREDENTIALS"):
        return "proxy-injected", "proxy-injected"  # a network proxy substitutes the real headers
    return None


class AlpacaBroker(Broker):
    name = "alpaca"

    def __init__(self, live: bool = False, key_id: str | None = None, secret: str | None = None,
                 client: httpx.Client | None = None, max_retries: int = 4):
        creds = (key_id, secret) if key_id and secret else alpaca_credentials(live)
        if not creds:
            raise BrokerError(f"Alpaca {'live' if live else 'paper'} credentials not configured")
        self.is_live = live
        self.base = LIVE_URL if live else PAPER_URL
        self.max_retries = max_retries
        self.client = client or httpx.Client(base_url=self.base, timeout=20, headers={
            "APCA-API-KEY-ID": creds[0], "APCA-API-SECRET-KEY": creds[1]})

    def _req(self, method: str, path: str, **kw) -> httpx.Response:
        delay = 0.5
        for attempt in range(self.max_retries + 1):
            try:
                r = self.client.request(method, path, **kw)
            except httpx.TransportError as e:
                if attempt == self.max_retries:
                    raise BrokerError(f"network error talking to Alpaca: {e}") from e
                time.sleep(delay)
                delay *= 2
                continue
            if r.status_code == 429 or r.status_code >= 500:
                if attempt == self.max_retries:
                    raise BrokerError(f"Alpaca {method} {path} failed: HTTP {r.status_code}")
                time.sleep(delay)
                delay *= 2
                continue
            return r
        raise BrokerError("unreachable")

    def _json(self, r: httpx.Response):
        if r.status_code >= 400:
            raise BrokerError(f"Alpaca HTTP {r.status_code}: {r.text[:300]}")
        return r.json() if r.content else None

    @staticmethod
    def _order(o: dict) -> BrokerOrder:
        f = lambda k: float(o[k]) if o.get(k) not in (None, "") else None  # noqa: E731
        return BrokerOrder(id=o["id"], client_order_id=o.get("client_order_id", ""), symbol=o["symbol"], side=o["side"],
                           qty=int(float(o.get("qty") or 0)), filled_qty=int(float(o.get("filled_qty") or 0)),
                           type=o.get("type") or o.get("order_type", ""), status=o["status"],
                           filled_avg_price=f("filled_avg_price"), stop_price=f("stop_price"), limit_price=f("limit_price"),
                           order_class=o.get("order_class") or "simple",
                           legs=[AlpacaBroker._order(x) for x in (o.get("legs") or [])], filled_at=o.get("filled_at"))

    def account(self) -> Account:
        a = self._json(self._req("GET", "/v2/account"))
        return Account(equity=float(a["equity"]), cash=float(a["cash"]), buying_power=float(a["buying_power"]),
                       status=a.get("status", ""), trading_blocked=bool(a.get("trading_blocked")))

    def positions(self) -> list[BrokerPosition]:
        return [BrokerPosition(p["symbol"], int(float(p["qty"])), float(p["avg_entry_price"]),
                               float(p["current_price"]) if p.get("current_price") else None)
                for p in self._json(self._req("GET", "/v2/positions"))]

    def open_orders(self) -> list[BrokerOrder]:
        rows = self._json(self._req("GET", "/v2/orders", params={"status": "open", "nested": "true", "limit": 500}))
        out = []
        for o in rows:
            bo = self._order(o)
            out.append(bo)
            out.extend(x for x in bo.legs if x.is_open)
        return out

    def get_order_by_client_id(self, client_order_id: str) -> BrokerOrder | None:
        r = self._req("GET", "/v2/orders:by_client_order_id", params={"client_order_id": client_order_id})
        if r.status_code == 404:
            return None
        return self._order(self._json(r))

    def submit_bracket(self, client_order_id, symbol, qty, stop_price, take_profit):
        existing = self.get_order_by_client_id(client_order_id)
        if existing is not None:
            return existing
        body = {"symbol": symbol, "qty": str(int(qty)), "side": "buy", "type": "market", "time_in_force": "gtc",
                "order_class": "bracket", "client_order_id": client_order_id,
                "take_profit": {"limit_price": f"{take_profit:.2f}"}, "stop_loss": {"stop_price": f"{stop_price:.2f}"}}
        r = self._req("POST", "/v2/orders", json=body)
        if r.status_code == 422 and "unique" in r.text.lower():
            got = self.get_order_by_client_id(client_order_id)
            if got:
                return got
        o = self._order(self._json(r))
        log.info("bracket submitted", extra={"data": {"symbol": symbol, "qty": qty, "stop": stop_price,
                                                      "tp": take_profit, "coid": client_order_id}})
        return o

    def submit_stop(self, client_order_id, symbol, qty, stop_price):
        existing = self.get_order_by_client_id(client_order_id)
        if existing is not None:
            return existing
        body = {"symbol": symbol, "qty": str(int(qty)), "side": "sell", "type": "stop", "time_in_force": "gtc",
                "stop_price": f"{stop_price:.2f}", "client_order_id": client_order_id}
        return self._order(self._json(self._req("POST", "/v2/orders", json=body)))

    def cancel_order(self, order_id):
        r = self._req("DELETE", f"/v2/orders/{order_id}")
        if r.status_code not in (200, 204, 404, 422):
            raise BrokerError(f"cancel failed: HTTP {r.status_code}")

    def close_position(self, symbol):
        r = self._req("DELETE", f"/v2/positions/{symbol}", params={"cancel_orders": "true"})
        if r.status_code == 404:
            return None
        j = self._json(r)
        return self._order(j) if j and "id" in j else None

    def market_open(self) -> bool:
        try:
            return bool(self._json(self._req("GET", "/v2/clock")).get("is_open"))
        except BrokerError:
            return False
