"""Execution, modes, kill switch, reconciliation, live gates, alerts and the Alpaca client."""
import json
from datetime import date, timedelta

import httpx
import pandas as pd
import pytest

from swingdesk.alerts.dispatcher import AlertDispatcher
from swingdesk.config import AlertsCfg, Mode, get_settings
from swingdesk.db import EquitySnapshot, Notification, Order, Signal, StrategyStatus, Trade, session_scope, set_state
from swingdesk.execution.alpaca_broker import AlpacaBroker
from swingdesk.execution.live_gate import live_allowed
from swingdesk.execution.mock_broker import MockBroker
from swingdesk.execution.service import TradingService, client_order_id


def bar(o, h, l, c):  # noqa: E741
    return {"open": o, "high": h, "low": l, "close": c}


# ---------------------------------------------------------------- mock broker
def test_bracket_idempotent_and_fills():
    b = MockBroker("swingdesk")
    o1 = b.submit_bracket("sd-1", "AAA", 10, 95.0, 110.0)
    o2 = b.submit_bracket("sd-1", "AAA", 10, 95.0, 110.0)
    assert o1.id == o2.id and len([o for o in b.all_orders() if o.side == "buy"]) == 1
    ev = b.process_day("2025-01-02", {"AAA": bar(100, 101, 99, 100)})
    assert ev[0]["type"] == "entry_fill" and b.positions()[0].qty == 10
    assert {o.type for o in b.open_orders()} == {"stop", "limit"}  # protective legs live at the broker
    ev = b.process_day("2025-01-03", {"AAA": bar(100, 112, 99, 111)})
    assert ev[0]["type"] == "exit_fill" and ev[0]["reason"] == "target"
    assert not b.positions() and not b.open_orders()  # OCO: the other leg is cancelled


def test_mock_stop_gap_fills_at_open():
    b = MockBroker("swingdesk", slippage_bps=0)
    b.submit_bracket("sd-2", "BBB", 10, 95.0, 110.0)
    b.process_day("d1", {"BBB": bar(100, 101, 99, 100)})
    ev = b.process_day("d2", {"BBB": bar(90, 91, 88, 89)})
    assert ev[0]["reason"] == "stop" and ev[0]["price"] == pytest.approx(90)


def test_partial_fill_resizes_legs():
    b = MockBroker("swingdesk", partial_fill_ratio=0.5)
    b.submit_bracket("sd-3", "CCC", 10, 95.0, 110.0)
    b.process_day("d1", {"CCC": bar(100, 101, 99, 100)})
    assert b.positions()[0].qty == 5
    assert all(o.qty == 5 for o in b.open_orders())


# ---------------------------------------------------------------- service fixtures
@pytest.fixture
def svc():
    s = get_settings().model_copy(deep=True)
    s.demo_mode = False
    alerts = AlertDispatcher(s.alerts, "swingdesk")
    return TradingService(s, demo=False, broker=MockBroker("swingdesk"), dispatcher=alerts)


def _approved_signal(svc, sym="AAA", d="2025-01-02"):
    coid = client_order_id(d, "pullback_uptrend", sym)
    with session_scope(svc.db) as s:
        s.add(StrategyStatus(strategy="pullback_uptrend", status="ACCEPTED", params={}, gates_passed=True, holdout_passed=True))
        sig = Signal(client_order_id=coid, signal_date=d, symbol=sym, strategy="pullback_uptrend", strategy_status="ACCEPTED",
                     entry_ref=100.0, stop=95.0, target=110.0, r_multiple=2.0, max_hold=10, probability=0.5,
                     probability_source="model", cost_r=0.02, decision="APPROVED", shares=50,
                     features={"dollar_volume": 5e8, "avg_volume": 5e6})
        s.add(sig)
        set_state(s, "last_scan", {"date": d})
    svc._earnings = lambda sym: []
    svc._sector = lambda sym: "Tech"
    return coid


def test_alerts_only_never_submits(svc):
    _approved_signal(svc)
    assert svc.mode == Mode.ALERTS_ONLY
    assert svc.submit() == []
    assert svc.broker.open_orders() == []


def test_paper_submit_is_idempotent_across_restarts(svc):
    coid = _approved_signal(svc)
    svc.set_mode("PAPER")
    out = svc.submit()
    assert out[0]["submitted"] and out[0]["shares"] > 0
    # simulate a crash + restart: a brand-new service instance on the same DB re-runs submit
    svc2 = TradingService(svc.s, demo=False, broker=svc.broker, dispatcher=svc.alerts)
    svc2._earnings, svc2._sector = svc._earnings, svc._sector
    assert svc2.submit() == []  # signal already SUBMITTED
    with session_scope(svc.db) as s:
        s.get(Signal, 1).status = "ALERTED"  # even if the DB forgot, the broker dedupes on client_order_id
    svc2.submit()
    assert len([o for o in svc.broker.all_orders() if o.client_order_id == coid]) == 1


def test_reconcile_fill_close_and_r(svc):
    _approved_signal(svc)
    svc.set_mode("PAPER")
    svc.submit()
    svc.broker.process_day("2025-01-03", {"AAA": bar(100, 101, 99, 100)})
    rep = svc.reconcile()
    assert rep["filled"] == 1
    svc.broker.process_day("2025-01-06", {"AAA": bar(100, 111, 99, 110)})
    rep = svc.reconcile()
    assert rep["closed"] == 1
    with session_scope(svc.db) as s:
        t = s.query(Trade).one()
        assert t.status == "CLOSED" and t.exit_reason == "target"
        assert t.r_multiple == pytest.approx((110 - t.entry_price) / (t.entry_price - 95))


def test_reconcile_protects_naked_positions_and_flags_orphans(svc):
    b = svc.broker
    st = b._load()
    st["positions"]["ZZZ"] = {"qty": 7, "avg": 50.0}
    b._save(st)
    rep = svc.reconcile()
    assert "ZZZ" in rep["protected"] and "ZZZ" in rep["orphans"]
    assert any(o.symbol == "ZZZ" and o.type == "stop" for o in b.open_orders())
    assert svc.reconcile()["protected"] == []  # idempotent: already protected


def test_kill_switch_cancels_entries_keeps_stops_and_blocks(svc):
    _approved_signal(svc, "AAA")
    svc.set_mode("PAPER")
    svc.submit()
    svc.broker.process_day("d1", {"AAA": bar(100, 101, 99, 100)})  # AAA filled -> has stop legs
    svc.broker.submit_bracket("sd-x", "BBB", 5, 45.0, 60.0)       # pending entry
    r = svc.kill()
    assert r["cancelled_orders"] == 1
    open_ = svc.broker.open_orders()
    assert any(o.symbol == "AAA" and o.type == "stop" for o in open_)   # protection kept
    assert not any(o.symbol == "BBB" for o in open_)
    assert svc.portfolio_state().kill_switch
    with session_scope(svc.db) as s:
        assert s.query(Notification).filter(Notification.level == "critical").count() >= 1
    svc.kill(flatten=True)
    assert svc.broker.positions() == []


def test_loss_limit_halts_and_live_breach_falls_back(svc):
    with session_scope(svc.db) as s:
        s.add(EquitySnapshot(date=(date.today() - timedelta(days=1)).isoformat(), mode="ALERTS_ONLY",
                             equity=110_000, cash=110_000))
    assert "daily loss" in svc.check_limits()
    assert svc.halt() is not None
    # LIVE breach -> ALERTS_ONLY
    svc._set("mode", "LIVE_RESTRICTED")
    svc._set("halt", None)
    with session_scope(svc.db) as s:
        s.add(EquitySnapshot(date=(date.today() - timedelta(days=1)).isoformat(), mode="LIVE_RESTRICTED",
                             equity=110_000, cash=110_000))
    svc.check_limits()
    assert svc.mode == Mode.ALERTS_ONLY


def test_live_breach_on_non_whitelisted_position(svc):
    svc._set("mode", "LIVE_RESTRICTED")
    st = svc.broker._load()
    st["positions"]["NOPE"] = {"qty": 1, "avg": 10.0}
    svc.broker._save(st)
    svc._live_breach_check()
    assert svc.mode == Mode.ALERTS_ONLY


# ---------------------------------------------------------------- live gate
def _all_live_conditions(monkeypatch, s, db="swingdesk"):
    monkeypatch.setenv("ALPACA_LIVE_KEY_ID", "k")
    monkeypatch.setenv("ALPACA_LIVE_SECRET_KEY", "s")
    s.live.enabled = True
    s.live.symbol_whitelist = ["AAA"]
    with session_scope(db) as ses:
        ses.add(StrategyStatus(strategy="x", status="ACCEPTED", params={}, gates_passed=True, holdout_passed=True))
        for i in range(61):
            ses.add(EquitySnapshot(date=(date(2025, 1, 1) + timedelta(days=i)).isoformat(), mode="PAPER", equity=1e5, cash=1e5))
        for i in range(25):
            ses.add(Trade(mode="PAPER", symbol="AAA", strategy="x", status="CLOSED", stop=95, target=110, r_multiple=0.3,
                          backtest_r=0.25, entry_slippage_bps=4.0, entry_price=100))


def test_live_gate_refuses_by_default():
    ok, conds = live_allowed(get_settings(), None)
    assert not ok
    assert {c["name"] for c in conds if not c["passed"]} >= {"validated_strategy", "paper_track_record",
                                                              "config_flag", "confirmation_phrase", "live_credentials"}


def test_live_gate_all_conditions(monkeypatch):
    s = get_settings().model_copy(deep=True)
    _all_live_conditions(monkeypatch, s)
    ok, conds = live_allowed(s, s.live.confirmation_phrase)
    assert ok, [c for c in conds if not c["passed"]]
    assert not live_allowed(s, "i accept")[0]  # wrong phrase
    s.live.enabled = False
    assert not live_allowed(s, s.live.confirmation_phrase)[0]


def test_live_gate_requires_drift_within_tolerance(monkeypatch):
    s = get_settings().model_copy(deep=True)
    _all_live_conditions(monkeypatch, s)
    with session_scope() as ses:
        for t in ses.query(Trade).all():
            t.r_multiple = -0.6  # paper badly underperforms backtest
    ok, conds = live_allowed(s, s.live.confirmation_phrase)
    assert not ok and not next(c for c in conds if c["name"] == "paper_matches_backtest")["passed"]


def test_set_mode_live_refused_and_audited(svc):
    r = svc.set_mode("LIVE_RESTRICTED", confirmation="nope")
    assert not r["ok"] and svc.mode == Mode.ALERTS_ONLY


# ---------------------------------------------------------------- alerts
def test_alert_channel_failure_is_isolated():
    calls = []

    def bad(t, b):
        raise RuntimeError("telegram down token=123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ")

    d = AlertDispatcher(AlertsCfg(telegram=True, email=True), "swingdesk",
                        senders={"telegram": bad, "email": lambda t, b: calls.append(t)})
    st = d.send("hello", "body")
    assert st["in_app"] == "ok" and st["email"] == "ok" and st["telegram"].startswith("failed")
    assert calls == ["[SwingDesk] hello"]
    with session_scope() as s:
        assert s.query(Notification).count() == 1


# ---------------------------------------------------------------- Alpaca client (no network)
def _alpaca(handler):
    client = httpx.Client(base_url="https://paper-api.alpaca.markets", transport=httpx.MockTransport(handler))
    return AlpacaBroker(live=False, key_id="k", secret="s", client=client, max_retries=2)


def test_alpaca_bracket_payload_and_idempotency():
    sent = []

    def handler(req: httpx.Request):
        if req.url.path == "/v2/orders:by_client_order_id":
            return httpx.Response(404, json={"message": "not found"})
        if req.url.path == "/v2/orders" and req.method == "POST":
            body = json.loads(req.content)
            sent.append(body)
            return httpx.Response(200, json={"id": "o1", "client_order_id": body["client_order_id"], "symbol": "AAA",
                                             "side": "buy", "qty": body["qty"], "filled_qty": "0", "type": "market",
                                             "status": "accepted", "order_class": "bracket", "legs": []})
        return httpx.Response(500)

    b = _alpaca(handler)
    o = b.submit_bracket("sd-1", "AAA", 10, 95.0, 110.0)
    assert o.id == "o1"
    p = sent[0]
    assert p["order_class"] == "bracket" and p["time_in_force"] == "gtc"
    assert p["stop_loss"]["stop_price"] == "95.00" and p["take_profit"]["limit_price"] == "110.00"


def test_alpaca_existing_client_id_not_resubmitted():
    def handler(req):
        if req.url.path == "/v2/orders:by_client_order_id":
            return httpx.Response(200, json={"id": "o9", "client_order_id": "sd-1", "symbol": "AAA", "side": "buy",
                                             "qty": "10", "filled_qty": "10", "type": "market", "status": "filled"})
        raise AssertionError("must not POST a duplicate order")

    assert _alpaca(handler).submit_bracket("sd-1", "AAA", 10, 95.0, 110.0).id == "o9"


def test_alpaca_retries_on_server_error(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda s: None)
    n = {"c": 0}

    def handler(req):
        n["c"] += 1
        if n["c"] < 3:
            return httpx.Response(503)
        return httpx.Response(200, json={"equity": "100000", "cash": "100000", "buying_power": "200000", "status": "ACTIVE"})

    assert _alpaca(handler).account().equity == 100000
    assert n["c"] == 3


def test_paper_candidate_never_unlocks_live(monkeypatch):
    s = get_settings().model_copy(deep=True)
    _all_live_conditions(monkeypatch, s)
    with session_scope() as ses:
        ses.get(StrategyStatus, "x").status = "PAPER_CANDIDATE"
    ok, conds = live_allowed(s, s.live.confirmation_phrase)
    assert not ok and not next(c for c in conds if c["name"] == "validated_strategy")["passed"]
