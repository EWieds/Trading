"""TradingService: the operational loop shared by the scheduler, API and CLI.

    scan()           after close: data -> signals -> confidence -> risk -> persist -> alerts
    submit()         before open (PAPER/LIVE): bracket orders for approved signals (idempotent)
    reconcile()      on start + every N minutes: broker is the source of truth
    time_exits()     close positions past their max holding period
    check_limits()   daily/weekly loss -> halt; in LIVE any breach -> ALERTS_ONLY + alert
    kill()/unkill()  global kill switch
    set_mode()       ALERTS_ONLY | PAPER | LIVE_RESTRICTED (live gated by live_gate)
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import select

from ..alerts.dispatcher import AlertDispatcher
from ..backtest.costs import CostModel
from ..backtest.engine import simulate_symbol
from ..config import Mode, Settings, get_settings
from ..db import (EquitySnapshot, Order, Signal, StrategyStatus, Trade, audit, get_state, session_scope, set_state)
from ..features.indicators import base_features
from ..logging_setup import get_logger
from ..models.confidence import ConfidenceModel
from ..risk.engine import Candidate, PortfolioState, Position, RiskEngine, effective_limits, loss_limit_breach
from ..strategies import REGISTRY
from .alpaca_broker import AlpacaBroker, alpaca_credentials
from .broker import Broker, BrokerError
from .live_gate import live_allowed
from .mock_broker import MockBroker
from .signals import StrategyConfig, candidates_for_dates, explain

log = get_logger("service")


def make_broker(mode: Mode, demo: bool, db_name: str) -> Broker:
    if demo:
        return MockBroker(db_name)
    if mode == Mode.LIVE_RESTRICTED:
        return AlpacaBroker(live=True)
    if alpaca_credentials(live=False):
        return AlpacaBroker(live=False)
    return MockBroker(db_name)


def client_order_id(signal_date: str, strategy: str, symbol: str) -> str:
    return f"sd-{signal_date.replace('-', '')}-{strategy[:14]}-{symbol}"[:48]


class TradingService:
    def __init__(self, settings: Settings | None = None, demo: bool | None = None, broker: Broker | None = None,
                 dispatcher: AlertDispatcher | None = None, dataset_loader=None, model: ConfidenceModel | None = None):
        self.s = settings or get_settings()
        self.demo = self.s.demo_mode if demo is None else demo
        self.db = "demo" if self.demo else "swingdesk"
        self.alerts = dispatcher or AlertDispatcher(self.s.alerts, self.db)
        self.costs = CostModel.from_cfg(self.s.costs)
        self._dataset_loader = dataset_loader
        self._model = model
        self._broker = broker
        self.risk = RiskEngine(self.s.risk, self.s.confidence, self.s.live)

    # ------------------------------------------------------------------ state
    def _state(self, key, default=None):
        with session_scope(self.db) as s:
            return get_state(s, key, default)

    def _set(self, key, value):
        with session_scope(self.db) as s:
            set_state(s, key, value)

    @property
    def mode(self) -> Mode:
        return Mode(self._state("mode", self.s.mode.value))

    @property
    def broker(self) -> Broker:
        if self._broker is None:
            try:
                self._broker = make_broker(self.mode, self.demo, self.db)
            except BrokerError as e:
                log.warning(f"broker unavailable ({e}); using mock broker")
                self._broker = MockBroker(self.db)
        return self._broker

    @property
    def kill_switch(self) -> bool:
        return bool(self._state("kill_switch", False))

    def halt(self) -> dict | None:
        h = self._state("halt")
        if h and h.get("until") and pd.Timestamp(h["until"]) <= pd.Timestamp.now():
            self._set("halt", None)
            return None
        return h

    def model(self) -> ConfidenceModel | None:
        if self._model is None:
            self._model = ConfidenceModel.load()
        return self._model

    def strategy_configs(self) -> list[StrategyConfig]:
        with session_scope(self.db) as s:
            rows = {r.strategy: r for r in s.scalars(select(StrategyStatus))}
        out = []
        for name, cls in REGISTRY.items():
            r = rows.get(name)
            out.append(StrategyConfig(name, dict(r.params) if r and r.params else dict(cls.default_params),
                                      r.status if r else "PENDING",
                                      (r.summary or {}).get("validation_expectancy_r") if r else None))
        return out

    # ------------------------------------------------------------------ mode / kill switch
    def set_mode(self, new: Mode | str, confirmation: str | None = None, actor: str = "user") -> dict:
        new = Mode(new)
        if new == Mode.LIVE_RESTRICTED:
            if self.demo:
                return {"ok": False, "error": "LIVE_RESTRICTED is not available in demo mode"}
            ok, conds = live_allowed(self.s, confirmation, self.db)
            if not ok:
                with session_scope(self.db) as s:
                    audit(s, actor, "live_mode_refused", failed=[c["name"] for c in conds if not c["passed"]])
                return {"ok": False, "error": "live mode refused: not every condition is met", "conditions": conds}
        old = self.mode
        self._set("mode", new.value)
        self._broker = None
        with session_scope(self.db) as s:
            audit(s, actor, "mode_change", old=old.value, new=new.value)
        self.alerts.send(f"Mode changed to {new.value}", f"Mode changed from {old.value} to {new.value} by {actor}.",
                         "warning" if new != Mode.ALERTS_ONLY else "info")
        return {"ok": True, "mode": new.value}

    def kill(self, flatten: bool = False, actor: str = "user") -> dict:
        self._set("kill_switch", True)
        cancelled, closed = 0, []
        try:
            cancelled = self.broker.cancel_entry_orders()
            if flatten:
                for p in self.broker.positions():
                    self.broker.close_position(p.symbol)
                    closed.append(p.symbol)
        except BrokerError as e:
            log.error(f"kill switch broker action failed: {e}")
        with session_scope(self.db) as s:
            audit(s, actor, "kill_switch_on", cancelled=cancelled, flattened=closed)
            for o in s.scalars(select(Order).where(Order.status.in_(["submitted", "accepted", "new"]))):
                o.status = "canceled"
        self.alerts.send("KILL SWITCH ENGAGED", f"New trades halted. Cancelled {cancelled} pending entry orders."
                         + (f" Closed positions: {', '.join(closed)}." if closed else
                            " Open positions keep their broker-side stop-loss and take-profit orders."), "critical")
        return {"ok": True, "cancelled_orders": cancelled, "closed_positions": closed}

    def unkill(self, actor: str = "user") -> dict:
        self._set("kill_switch", False)
        with session_scope(self.db) as s:
            audit(s, actor, "kill_switch_off")
        self.alerts.send("Kill switch released", "New trades may resume (subject to all risk checks).", "warning")
        return {"ok": True}

    # ------------------------------------------------------------------ portfolio state
    def portfolio_state(self) -> PortfolioState:
        acct = self.broker.account()
        today = date.today().isoformat()
        with session_scope(self.db) as s:
            open_trades = {t.symbol: t for t in s.scalars(select(Trade).where(Trade.status.in_(["OPEN", "PENDING"]),
                                                                              Trade.mode == self.mode.value))}
            snaps = list(s.scalars(select(EquitySnapshot).where(EquitySnapshot.mode == self.mode.value)
                                   .order_by(EquitySnapshot.date)))
            orders_today = sum(1 for o in s.scalars(select(Order).where(Order.mode == self.mode.value))
                               if o.created.date().isoformat() == today)
        sod = next((x.equity for x in reversed(snaps) if x.date < today), None)
        monday = (date.today() - timedelta(days=date.today().weekday())).isoformat()
        sow = next((x.equity for x in reversed(snaps) if x.date < monday), None)
        positions = []
        for p in self.broker.positions():
            t = open_trades.get(p.symbol)
            positions.append(Position(p.symbol, p.qty, p.avg_entry_price, t.stop if t else p.avg_entry_price * 0.9,
                                      self._sector(p.symbol), p.market_price))
        pending = {o.symbol for o in self.broker.open_orders() if o.side == "buy" and o.filled_qty == 0}
        st = PortfolioState(equity=acct.equity, cash=acct.cash, positions=positions, start_of_day_equity=sod,
                            start_of_week_equity=sow, orders_today=int(orders_today or 0), pending_symbols=pending,
                            kill_switch=self.kill_switch, halted_reason=(self.halt() or {}).get("reason"), mode=self.mode)
        if self.mode == Mode.LIVE_RESTRICTED:
            st.live_deployed = sum(p.market_value for p in positions)
        return st

    def _sector(self, symbol: str) -> str:
        if self.demo:
            from ..demo import DEMO_SYMBOLS
            return DEMO_SYMBOLS.get(symbol, "Unknown")
        try:
            from ..data.universe import build_sp500_pit
            return build_sp500_pit().sector(symbol)
        except Exception:
            return "Unknown"

    # ------------------------------------------------------------------ data
    def dataset(self):
        if self._dataset_loader:
            return self._dataset_loader()
        from ..backtest.runner import load_dataset
        return load_dataset(self.s)

    def refresh_data(self) -> None:
        if self.demo or self._dataset_loader:
            return
        from ..backtest.runner import load_dataset
        load_dataset(self.s, refresh=True, symbols=None)

    # ------------------------------------------------------------------ daily scan
    def scan(self, asof: pd.Timestamp | None = None, ds=None, send_alerts: bool = True,
             precomputed: pd.DataFrame | None = None) -> list[dict]:
        ds = ds or self.dataset()
        day = pd.Timestamp(asof) if asof is not None else ds.calendar.max()
        if precomputed is not None:
            cands = precomputed[precomputed["date"] == day] if len(precomputed) else precomputed
        else:
            cands = candidates_for_dates(ds, self.strategy_configs(), [day], self.costs, self.model(),
                                         symbols=[x for x in ds.symbols if ds.universe.is_member(x, day)])
        state = self.portfolio_state()
        self.check_limits(state)
        state = self.portfolio_state()
        results = []
        if cands.empty:
            self._set("last_scan", {"date": str(day.date()), "ts": datetime.now().isoformat(timespec="seconds"),
                                    "n": 0, "approved": 0})
            return results
        # best EV first so limited slots go to the strongest setups
        cands = cands.sort_values("expected_value_r", ascending=False)
        approved_syms: set[str] = set()
        for _, row in cands.iterrows():
            ed = self._earnings(row["symbol"]) if row["strategy_status"] in ("ACCEPTED", "PAPER_CANDIDATE") else []
            c = Candidate(symbol=row["symbol"], strategy=row["strategy"], strategy_status=row["strategy_status"],
                          signal_date=day.date(), entry_ref=row["entry_ref"], stop=row["stop"], target=row["target"],
                          max_hold=int(row["max_hold"]), probability=float(row["probability"]),
                          probability_source=str(row["probability_source"]), cost_r=float(row["cost_r"]),
                          sector=row["sector"], dollar_volume=row["dollar_volume"], avg_volume=row["avg_volume"],
                          earnings_dates=ed, returns=row["returns"],
                          empirical_expectancy_r=row.get("empirical_expectancy_r"))
            state.pending_symbols = state.pending_symbols | approved_syms
            d = self.risk.evaluate(c, state)
            if d.approved:
                approved_syms.add(c.symbol)
                state.positions = state.positions + [Position(c.symbol, d.shares, c.entry_ref, c.stop, c.sector)]
                state.pending_symbols = state.pending_symbols - {c.symbol}
                state.cash -= d.shares * c.entry_ref
            results.append(self._persist_signal(day, row, d))
        n_ok = sum(1 for r in results if r["decision"] == "APPROVED")
        self._set("last_scan", {"date": str(day.date()), "ts": datetime.now().isoformat(timespec="seconds"),
                                "n": len(results), "approved": n_ok})
        if send_alerts:
            self._alert_signals(results)
        return results

    def _earnings(self, symbol: str) -> list[date]:
        if self.demo:
            return []
        key = f"earnings:{symbol}"
        cached = self._state(key)
        if cached and (pd.Timestamp.now() - pd.Timestamp(cached["fetched"])).days < 3:
            return [date.fromisoformat(x) for x in cached["dates"]]
        from ..data.providers import YFinanceProvider
        ds = YFinanceProvider().earnings_dates(symbol)
        self._set(key, {"fetched": datetime.now().isoformat(), "dates": [d.isoformat() for d in ds]})
        return ds

    def _persist_signal(self, day: pd.Timestamp, row: pd.Series, d) -> dict:
        sd = str(day.date())
        coid = client_order_id(sd, row["strategy"], row["symbol"])
        why = explain(row)
        feats = {k: (None if pd.isna(v) else float(v)) for k, v in row.items()
                 if isinstance(v, (int, float, np.floating)) and k not in ("returns",)}
        with session_scope(self.db) as s:
            sig = s.scalars(select(Signal).where(Signal.client_order_id == coid)).first()
            if sig is None:
                sig = Signal(client_order_id=coid, signal_date=sd, symbol=row["symbol"], strategy=row["strategy"],
                             entry_ref=row["entry_ref"], stop=row["stop"], target=row["target"],
                             r_multiple=row["r_planned"], max_hold=int(row["max_hold"]))
                s.add(sig)
            sig.strategy_status = row["strategy_status"]
            sig.probability = float(row["probability"])
            sig.probability_source = str(row["probability_source"])
            sig.expected_value_r = float(d.expected_value_r)
            sig.cost_r = float(row["cost_r"])
            sig.decision = "APPROVED" if d.approved else "BLOCKED"
            sig.reasons = d.reasons
            sig.why = why
            sig.shares = d.shares
            sig.risk_dollars = d.risk_dollars
            sig.features = feats
            s.flush()
            out = {"id": sig.id, "symbol": sig.symbol, "strategy": sig.strategy, "decision": sig.decision,
                   "strategy_status": sig.strategy_status,
                   "shares": sig.shares, "entry_ref": sig.entry_ref, "stop": sig.stop, "target": sig.target,
                   "probability": sig.probability, "ev": sig.expected_value_r, "reasons": sig.reasons, "why": why,
                   "client_order_id": coid}
        return out

    def _alert_signals(self, results: list[dict]) -> None:
        ok = [r for r in results if r["decision"] == "APPROVED"]
        if not ok:
            return
        lines = []
        for r in ok:
            lines.append(f"{r['symbol']} ({r['strategy']}): buy ~{r['entry_ref']:.2f}, stop {r['stop']:.2f}, "
                         f"target {r['target']:.2f}, {r['shares']} sh, p={r['probability']:.2f}, EV {r['ev']:+.2f}R\n  "
                         + r["why"][0])
        mode = self.mode.value
        if any(r.get("strategy_status") == "PAPER_CANDIDATE" for r in ok):
            lines.append("Note: paper-candidate strategies are a forward test with simulated money, not validated strategies.")
        action = "No orders will be placed (ALERTS_ONLY)." if mode == "ALERTS_ONLY" else \
            f"Bracket orders will be submitted before the open ({mode})."
        self.alerts.send(f"{len(ok)} approved signal(s)", "\n".join(lines) + "\n\n" + action, "info")
        with session_scope(self.db) as s:
            for r in ok:
                sig = s.get(Signal, r["id"])
                if sig.status == "NEW":
                    sig.status = "ALERTED"

    # ------------------------------------------------------------------ order submission
    def is_trading_day(self) -> bool:
        if isinstance(self.broker, AlpacaBroker):
            try:
                clk = self.broker._json(self.broker._req("GET", "/v2/clock"))
                return bool(clk.get("is_open")) or str(clk.get("next_open", ""))[:10] == date.today().isoformat()
            except Exception:
                return False
        return date.today().weekday() < 5

    def submit(self, enforce_fresh: bool = False) -> list[dict]:
        if self.mode == Mode.ALERTS_ONLY:
            return []
        if self.kill_switch or self.halt():
            log.warning("submit skipped: kill switch or halt active")
            return []
        last = (self._state("last_scan") or {}).get("date")
        if not last:
            return []
        if not self.demo and enforce_fresh:
            age = (date.today() - date.fromisoformat(last)).days
            if age < 1 or age > 4 or not self.is_trading_day():
                log.warning(f"submit skipped: scan date {last} is not the previous session or market closed today")
                return []
        out = []
        with session_scope(self.db) as s:
            sigs = list(s.scalars(select(Signal).where(Signal.signal_date == last, Signal.decision == "APPROVED",
                                                       Signal.status.in_(["NEW", "ALERTED"]))))
            sig_data = [(x.id, x.client_order_id, x.symbol, x.strategy, x.strategy_status, x.entry_ref, x.stop,
                         x.target, x.max_hold, x.probability, x.probability_source, x.cost_r, x.features) for x in sigs]
        for (sid, coid, sym, strat, sstat, entry, stop, target, mh, p, psrc, cost, feats) in sig_data:
            # fresh risk check against the live portfolio right before sending
            state = self.portfolio_state()
            c = Candidate(sym, strat, sstat, date.fromisoformat(last), entry, stop, target, mh, p or 0.0, psrc or "",
                          cost or 0.0, self._sector(sym), (feats or {}).get("dollar_volume", 0.0),
                          (feats or {}).get("avg_volume", 0.0), self._earnings(sym),
                          empirical_expectancy_r=(feats or {}).get("empirical_expectancy_r"))
            d = self.risk.evaluate(c, state)
            if not d.approved:
                with session_scope(self.db) as s:
                    x = s.get(Signal, sid)
                    x.status, x.reasons = "SKIPPED", d.reasons
                out.append({"symbol": sym, "submitted": False, "reasons": d.reasons})
                continue
            try:
                bo = self.broker.submit_bracket(coid, sym, d.shares, round(stop, 2), round(target, 2))
            except BrokerError as e:
                self.alerts.send(f"Order failed: {sym}", str(e), "warning")
                out.append({"symbol": sym, "submitted": False, "reasons": [str(e)]})
                continue
            with session_scope(self.db) as s:
                if s.scalars(select(Order).where(Order.client_order_id == coid)).first() is None:
                    s.add(Order(client_order_id=coid, broker_order_id=bo.id, signal_id=sid, mode=self.mode.value,
                                symbol=sym, side="buy", qty=d.shares, stop_price=stop, take_profit=target,
                                status="submitted"))
                    s.add(Trade(mode=self.mode.value, symbol=sym, strategy=strat, signal_id=sid, client_order_id=coid,
                                status="PENDING", qty=d.shares, stop=stop, target=target, max_hold=mh, probability=p))
                x = s.get(Signal, sid)
                x.status, x.shares = "SUBMITTED", d.shares
            out.append({"symbol": sym, "submitted": True, "shares": d.shares, "client_order_id": coid})
            log.info("order submitted", extra={"data": {"symbol": sym, "shares": d.shares, "mode": self.mode.value}})
        if self.mode == Mode.LIVE_RESTRICTED:
            self._live_breach_check()
        return out

    # ------------------------------------------------------------------ reconciliation
    def reconcile(self, ds=None) -> dict:
        """Broker = source of truth. Updates journal from fills, protects naked positions, flags orphans."""
        report = {"filled": 0, "closed": 0, "cancelled": 0, "protected": [], "orphans": [], "errors": []}
        try:
            positions = {p.symbol: p for p in self.broker.positions()}
            open_orders = self.broker.open_orders()
        except BrokerError as e:
            report["errors"].append(str(e))
            return report
        with session_scope(self.db) as s:
            trades = list(s.scalars(select(Trade).where(Trade.status.in_(["PENDING", "OPEN"]),
                                                        Trade.mode == self.mode.value)))
            tdata = [(t.id, t.client_order_id, t.symbol, t.status) for t in trades]
        for tid, coid, sym, status in tdata:
            try:
                bo = self.broker.get_order_by_client_id(coid) if coid else None
            except BrokerError as e:
                report["errors"].append(str(e))
                continue
            with session_scope(self.db) as s:
                t = s.get(Trade, tid)
                o = s.scalars(select(Order).where(Order.client_order_id == coid)).first()
                if bo is None:
                    if status == "PENDING":
                        t.status, t.notes = "CANCELLED", "order not found at broker"
                        report["cancelled"] += 1
                    continue
                if o is not None:
                    o.status, o.filled_qty, o.avg_fill_price = bo.status, bo.filled_qty, bo.filled_avg_price
                if status == "PENDING":
                    if bo.filled_qty > 0:
                        t.status = "OPEN"
                        t.qty = bo.filled_qty
                        t.entry_price = bo.filled_avg_price
                        t.entry_date = (bo.filled_at or date.today().isoformat())[:10]
                        report["filled"] += 1
                    elif bo.status in ("canceled", "expired", "rejected"):
                        t.status, t.notes = "CANCELLED", f"entry {bo.status}"
                        report["cancelled"] += 1
                        continue
                if t.status == "OPEN":
                    exit_leg = next((x for x in bo.legs if x.status == "filled"), None)
                    if exit_leg is not None or (sym not in positions and t.entry_price):
                        if exit_leg is not None:
                            t.exit_price = exit_leg.filled_avg_price
                            t.exit_reason = "stop" if exit_leg.type == "stop" else "target"
                            t.exit_date = (exit_leg.filled_at or date.today().isoformat())[:10]
                        else:
                            last_close = self._state(f"close_fill:{sym}")
                            t.exit_price = (last_close or {}).get("price", t.entry_price)
                            t.exit_reason = (last_close or {}).get("reason", "closed_externally")
                            t.exit_date = (last_close or {}).get("date", date.today().isoformat())
                        t.status = "CLOSED"
                        t.pnl = (t.exit_price - t.entry_price) * t.qty
                        t.r_multiple = (t.exit_price - t.entry_price) / max(t.entry_price - t.stop, 1e-9)
                        report["closed"] += 1
        # positions with no protective stop at the broker -> place one (critical safety)
        stops = {o.symbol for o in open_orders if o.side == "sell" and o.type == "stop"}
        with session_scope(self.db) as s:
            known = {t.symbol: t for t in s.scalars(select(Trade).where(Trade.status == "OPEN", Trade.mode == self.mode.value))}
            known_data = {k: (v.stop, v.qty) for k, v in known.items()}
        for sym, p in positions.items():
            if sym not in stops:
                stop = known_data.get(sym, (round(p.avg_entry_price * 0.90, 2), p.qty))[0]
                try:
                    self.broker.submit_stop(f"protect-{sym}-{date.today():%Y%m%d}", sym, p.qty, round(stop, 2))
                    report["protected"].append(sym)
                    self.alerts.send(f"Protective stop placed: {sym}", f"{sym} had no stop at the broker; placed GTC stop at "
                                     f"{stop:.2f} for {p.qty} shares.", "critical")
                except BrokerError as e:
                    report["errors"].append(f"could not protect {sym}: {e}")
                    self.alerts.send(f"UNPROTECTED POSITION {sym}", str(e), "critical")
            if sym not in known_data:
                report["orphans"].append(sym)
        if report["orphans"]:
            self.alerts.send("Positions not opened by SwingDesk", ", ".join(report["orphans"]) +
                             " are held at the broker but not in the journal. They are protected but not managed.", "warning")
        self._backfill_backtest_r(ds)
        self._set("last_reconcile", {"ts": datetime.now().isoformat(timespec="seconds"), **{k: v for k, v in report.items()
                                                                                             if k != "errors"}})
        return report

    def _backfill_backtest_r(self, ds=None) -> None:
        """For closed trades, what would the backtester have recorded for the same signal? (drift report)"""
        with session_scope(self.db) as s:
            todo = [(t.id, t.signal_id, t.symbol) for t in
                    s.scalars(select(Trade).where(Trade.status == "CLOSED", Trade.backtest_r.is_(None)))]
        if not todo:
            return
        try:
            if ds is None:
                if self._dataset_loader:
                    ds = self._dataset_loader()
                else:  # cache only: reconciliation must never trigger a bulk download
                    from ..backtest.runner import load_dataset
                    ds = load_dataset(self.s, symbols=sorted({t[2] for t in todo}), allow_download=False)
        except Exception:
            return
        for tid, sid, sym in todo:
            with session_scope(self.db) as s:
                sig = s.get(Signal, sid) if sid else None
                t = s.get(Trade, tid)
                df = ds.bars.get(sym)
                if sig is None or df is None:
                    continue
                d = pd.Timestamp(sig.signal_date)
                if d not in df.index:
                    continue
                f = base_features(df)
                one = pd.DataFrame({"entry_ref": [sig.entry_ref], "stop": [sig.stop], "target": [sig.target],
                                    "max_hold": [sig.max_hold], "r_multiple": [sig.r_multiple], "stop_atr": [np.nan],
                                    "why": [""], "strategy": [sig.strategy]}, index=[d])
                tr = simulate_symbol(sym, df, one, self.costs, f["dollar_vol20"], f["vol20"]).trades
                if len(tr) and tr.iloc[0]["exit_reason"] != "end_of_data":
                    t.backtest_r = float(tr.iloc[0]["r_net"])
                    j = df.index.get_loc(d) + 1
                    if j < len(df) and t.entry_price:
                        mod = float(df["open"].iloc[j])
                        t.modeled_entry_price = float(tr.iloc[0]["entry_price"])
                        t.entry_slippage_bps = (t.entry_price / mod - 1) * 1e4

    # ------------------------------------------------------------------ exits, limits, equity
    def time_exits(self, today: date | None = None) -> list[str]:
        today = today or date.today()
        closed = []
        with session_scope(self.db) as s:
            trades = [(t.id, t.symbol, t.entry_date, t.max_hold) for t in
                      s.scalars(select(Trade).where(Trade.status == "OPEN", Trade.mode == self.mode.value))]
        for tid, sym, ed, mh in trades:
            if not ed:
                continue
            held = int(np.busday_count(date.fromisoformat(ed), today)) + 1
            if held >= mh:
                try:
                    o = self.broker.close_position(sym)
                except BrokerError as e:
                    self.alerts.send(f"Time exit failed: {sym}", str(e), "warning")
                    continue
                if o is not None and o.filled_avg_price:
                    self._set(f"close_fill:{sym}", {"price": o.filled_avg_price, "reason": "time", "date": today.isoformat()})
                closed.append(sym)
        return closed

    def snapshot_equity(self, day: str | None = None) -> float:
        acct = self.broker.account()
        d = day or date.today().isoformat()
        with session_scope(self.db) as s:
            row = s.scalars(select(EquitySnapshot).where(EquitySnapshot.date == d, EquitySnapshot.mode == self.mode.value)).first()
            if row is None:
                s.add(EquitySnapshot(date=d, mode=self.mode.value, equity=acct.equity, cash=acct.cash))
            else:
                row.equity, row.cash = acct.equity, acct.cash
        return acct.equity

    def check_limits(self, state: PortfolioState | None = None) -> str | None:
        state = state or self.portfolio_state()
        lim = effective_limits(self.s.risk, self.s.live, self.mode)
        breach = loss_limit_breach(state, lim)
        if breach and not self.halt():
            weekly = "weekly" in breach
            today = date.today()
            until = (today + timedelta(days=7 - today.weekday())) if weekly else (today + timedelta(days=1))
            self._set("halt", {"reason": breach, "until": until.isoformat(), "since": datetime.now().isoformat()})
            self.alerts.send("Trading halted: loss limit", breach + f". New trades blocked until {until}.", "critical")
            if self.mode == Mode.LIVE_RESTRICTED:
                self._drop_to_alerts(breach)
        return breach

    def _live_breach_check(self) -> None:
        st = self.portfolio_state()
        lim = effective_limits(self.s.risk, self.s.live, Mode.LIVE_RESTRICTED)
        problems = []
        if st.live_deployed > lim["capital_cap"] * 1.02:
            problems.append(f"deployed {st.live_deployed:,.0f} exceeds live capital cap {lim['capital_cap']:,.0f}")
        if st.orders_today > lim["max_orders_per_day"]:
            problems.append(f"{st.orders_today} orders today exceeds {lim['max_orders_per_day']}")
        bad = [p.symbol for p in st.positions if p.symbol not in self.s.live.symbol_whitelist]
        if bad:
            problems.append(f"non-whitelisted live positions: {', '.join(bad)}")
        if problems:
            self._drop_to_alerts("; ".join(problems))

    def _drop_to_alerts(self, why: str) -> None:
        self._set("mode", Mode.ALERTS_ONLY.value)
        self._broker = None
        with session_scope(self.db) as s:
            audit(s, "system", "live_breach_fallback", reason=why)
        self.alerts.send("LIVE trading stopped: limit breach", f"{why}. System switched to ALERTS_ONLY. "
                         "Existing positions keep their broker-side stops.", "critical")

    # ------------------------------------------------------------------ daily job wrappers
    def after_close(self) -> dict:
        """Daily job: (mock fills) -> refresh data -> reconcile -> snapshot -> time exits -> limits -> scan."""
        self.refresh_data()
        ds = self.dataset()
        if not self.demo:
            try:
                from ..data.earnings import refresh_recent
                refresh_recent([x for x in ds.symbols if ds.universe.is_member(x, ds.calendar.max())])
            except Exception as e:  # never block the daily loop on earnings data
                log.warning(f"earnings refresh failed: {e}")
        if isinstance(self.broker, MockBroker):
            day = ds.calendar.max()
            bars = {sym: {k: float(df.loc[day, k]) for k in ("open", "high", "low", "close")}
                    for sym, df in ds.bars.items() if day in df.index}
            for ev in self.broker.process_day(str(day.date()), bars):
                if ev["type"] == "exit_fill":
                    self._set(f"close_fill:{ev['symbol']}", {"price": ev["price"], "reason": ev["reason"], "date": str(day.date())})
        rec = self.reconcile(ds)
        self.snapshot_equity()
        exits = self.time_exits()
        res = self.scan(ds=ds)
        return {"reconcile": rec, "time_exits": exits, "signals": len(res),
                "approved": sum(1 for r in res if r["decision"] == "APPROVED")}

    def status(self) -> dict:
        try:
            acct = self.broker.account()
            acct_d = {"equity": acct.equity, "cash": acct.cash, "buying_power": acct.buying_power}
            broker_ok = True
        except Exception as e:
            acct_d, broker_ok = {"error": str(e)[:200]}, False
        m = self.model()
        return {"mode": self.mode.value, "demo": self.demo, "kill_switch": self.kill_switch, "halt": self.halt(),
                "broker": self.broker.name, "broker_live": self.broker.is_live, "broker_ok": broker_ok,
                "account": acct_d, "last_scan": self._state("last_scan"), "last_reconcile": self._state("last_reconcile"),
                "confidence_source": ("model" if m and m.use_model else "strategy_base_rate") if m else "none",
                "onboarding_done": bool(self._state("onboarding_done", False))}
