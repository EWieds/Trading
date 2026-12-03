"""FastAPI application: JSON API for the UI + static hosting of the built frontend."""
from __future__ import annotations

import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from sqlalchemy import select

from ..alerts.dispatcher import email_configured, telegram_configured
from ..config import HARD_LIMITS, REPO_ROOT, RISK_PRESETS, Mode, apply_risk_preset, get_settings, save_user_overrides
from ..db import (AuditLog, EquitySnapshot, Notification, Signal, StrategyStatus, Trade, audit, get_state,
                  session_scope, set_state)
from ..execution.alpaca_broker import alpaca_credentials
from ..execution.drift import drift_report
from ..execution.live_gate import live_conditions
from ..execution.service import TradingService
from ..logging_setup import get_logger, setup_logging
from .glossary import GLOSSARY

log = get_logger("api")
REPORTS = REPO_ROOT / "reports"
DIST = REPO_ROOT / "frontend" / "dist"
_jobs: dict[str, dict] = {"research": {"running": False}, "demo": {"running": False}}
_scheduler = None


def service() -> TradingService:
    s = get_settings()
    if s.demo_mode:
        from ..demo import demo_model
        return TradingService(s, demo=True, dataset_loader=_demo_ds_cached, model=demo_model())
    return TradingService(s, demo=False)


_demo_cache: dict = {}


def _demo_ds_cached():
    from ..demo import demo_dataset
    if "ds" not in _demo_cache:
        _demo_cache["ds"] = demo_dataset()
    return _demo_cache["ds"]


def _ensure_demo_seeded():
    from ..demo import demo_is_seeded, seed_demo
    if demo_is_seeded() or _jobs["demo"]["running"]:
        return
    _jobs["demo"]["running"] = True

    def run():
        try:
            seed_demo(get_settings())
        except Exception:
            log.exception("demo seeding failed")
        finally:
            _jobs["demo"]["running"] = False
    threading.Thread(target=run, daemon=True).start()


def _start_background():
    global _scheduler
    s = get_settings()
    if s.demo_mode:
        _ensure_demo_seeded()
        return
    try:
        rep = service().reconcile()
        log.info("startup reconcile", extra={"data": rep})
    except Exception:
        log.exception("startup reconcile failed")
    if _scheduler is None:
        from ..scheduler.jobs import start_scheduler
        _scheduler = start_scheduler(s, service)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    _start_background()
    yield
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)


app = FastAPI(title="SwingDesk", version="0.1.0", lifespan=lifespan)


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text()) if p.exists() else None


# ------------------------------------------------------------------ status / dashboard
@app.get("/api/status")
def status():
    svc = service()
    st = svc.status()
    st["demo_preparing"] = _jobs["demo"]["running"]
    st["research_running"] = _jobs["research"]["running"]
    idx = _read_json(REPORTS / "index.json")
    st["research_headline"] = idx.get("headline") if idx else "No research run yet."
    st["accepted_strategies"] = idx.get("accepted", []) if idx else []
    st["alpaca_paper_configured"] = alpaca_credentials(False) is not None
    return st


@app.get("/api/dashboard")
def dashboard():
    svc = service()
    with session_scope(svc.db) as s:
        eq = [{"date": r.date, "equity": round(r.equity, 2)} for r in
              s.scalars(select(EquitySnapshot).where(EquitySnapshot.mode == svc.mode.value).order_by(EquitySnapshot.date))]
        if not eq:
            eq = [{"date": r.date, "equity": round(r.equity, 2)} for r in
                  s.scalars(select(EquitySnapshot).order_by(EquitySnapshot.date))]
        last = (get_state(s, "last_scan") or {}).get("date")
        sigs = [_sig(x) for x in s.scalars(select(Signal).where(Signal.signal_date == last)
                                           .order_by(Signal.decision, Signal.expected_value_r.desc()))] if last else []
        notes = [_note(n) for n in s.scalars(select(Notification).order_by(Notification.id.desc()).limit(8))]
        trades = {t.symbol: t for t in s.scalars(select(Trade).where(Trade.status == "OPEN"))}
        tdata = {k: {"strategy": v.strategy, "stop": v.stop, "target": v.target, "entry_date": v.entry_date,
                     "max_hold": v.max_hold} for k, v in trades.items()}
    try:
        ps = svc.portfolio_state()
        positions = []
        for p in ps.positions:
            t = tdata.get(p.symbol, {})
            last_px = p.last_price or p.entry_price
            positions.append({"symbol": p.symbol, "qty": p.qty, "entry": p.entry_price, "last": last_px,
                              "stop": p.stop, "target": t.get("target"), "strategy": t.get("strategy"),
                              "sector": p.sector, "pnl": (last_px - p.entry_price) * p.qty,
                              "r_open": (last_px - p.entry_price) / max(p.entry_price - p.stop, 1e-9),
                              "risk": p.open_risk, "entry_date": t.get("entry_date")})
        from ..risk.engine import effective_limits
        lim = effective_limits(svc.s.risk, svc.s.live, svc.mode)
        risk = {"equity": ps.equity, "cash": ps.cash, "heat": ps.heat, "heat_pct": ps.heat / ps.equity if ps.equity else 0,
                "max_heat_pct": lim["max_portfolio_heat"], "positions": len(ps.positions), "max_positions": lim["max_positions"],
                "gross_exposure_pct": ps.gross_exposure / ps.equity if ps.equity else 0,
                "day_change_pct": (ps.equity / ps.start_of_day_equity - 1) if ps.start_of_day_equity else None,
                "week_change_pct": (ps.equity / ps.start_of_week_equity - 1) if ps.start_of_week_equity else None,
                "max_daily_loss": lim["max_daily_loss"], "max_weekly_loss": lim["max_weekly_loss"]}
    except Exception as e:  # broker down: still render the page
        positions, risk = [], {"error": str(e)[:200]}
    return {"status": status(), "equity": eq, "positions": positions, "signals": sigs, "risk": risk,
            "notifications": notes, "signal_date": last}


def _sig(x: Signal) -> dict:
    return {"id": x.id, "date": x.signal_date, "symbol": x.symbol, "strategy": x.strategy,
            "strategy_status": x.strategy_status, "entry": x.entry_ref, "stop": x.stop, "target": x.target,
            "r": x.r_multiple, "max_hold": x.max_hold, "probability": x.probability, "probability_source": x.probability_source,
            "ev": x.expected_value_r, "cost_r": x.cost_r, "decision": x.decision, "reasons": x.reasons, "why": x.why,
            "shares": x.shares, "risk_dollars": x.risk_dollars, "status": x.status}


def _note(n: Notification) -> dict:
    return {"id": n.id, "ts": n.ts.isoformat(timespec="seconds"), "level": n.level, "title": n.title, "body": n.body,
            "read": n.read, "channels": n.channels}


# ------------------------------------------------------------------ signals / journal
@app.get("/api/signals")
def signals(limit: int = 300, decision: str | None = None):
    svc = service()
    with session_scope(svc.db) as s:
        q = select(Signal).order_by(Signal.signal_date.desc(), Signal.expected_value_r.desc()).limit(limit)
        if decision:
            q = q.where(Signal.decision == decision.upper())
        return [_sig(x) for x in s.scalars(q)]


@app.get("/api/journal")
def journal(limit: int = 500):
    svc = service()
    with session_scope(svc.db) as s:
        rows = s.scalars(select(Trade).order_by(Trade.id.desc()).limit(limit))
        return [{"id": t.id, "mode": t.mode, "symbol": t.symbol, "strategy": t.strategy, "status": t.status,
                 "entry_date": t.entry_date, "entry_price": t.entry_price, "qty": t.qty, "stop": t.stop,
                 "target": t.target, "exit_date": t.exit_date, "exit_price": t.exit_price, "exit_reason": t.exit_reason,
                 "pnl": t.pnl, "r": t.r_multiple, "backtest_r": t.backtest_r, "slippage_bps": t.entry_slippage_bps,
                 "probability": t.probability, "notes": t.notes} for t in rows]


@app.patch("/api/journal/{trade_id}")
def journal_note(trade_id: int, body: dict = Body(...)):
    svc = service()
    with session_scope(svc.db) as s:
        t = s.get(Trade, trade_id)
        if not t:
            raise HTTPException(404, "trade not found")
        t.notes = str(body.get("notes", ""))[:2000]
    return {"ok": True}


# ------------------------------------------------------------------ strategy lab
@app.get("/api/strategies")
def strategies():
    idx = _read_json(REPORTS / "index.json") or {"strategies": []}
    from ..strategies import REGISTRY
    from ..strategies.rank import RANK_REGISTRY
    with session_scope("swingdesk") as s:
        st = {r.strategy: r for r in s.scalars(select(StrategyStatus))}
        rows = []
        for name, cls in list(REGISTRY.items()) + list(RANK_REGISTRY.items()):
            r = st.get(name)
            card = next((x for x in idx["strategies"] if x["strategy"] == name), None)
            rows.append({"strategy": name, "title": cls.title, "family": cls.family, "description": cls.description,
                         "status": r.status if r else "PENDING", "params": r.params if r else cls.default_params,
                         "gates_passed": bool(r and r.gates_passed), "holdout_passed": bool(r and r.holdout_passed),
                         "summary": r.summary if r else {}, "verdict": (card or {}).get("verdict"),
                         "has_report": (REPORTS / f"{name}.json").exists(),
                         "kind": "portfolio" if name in RANK_REGISTRY else "swing"})
    return {"run_id": idx.get("run_id"), "generated": idx.get("generated"), "headline": idx.get("headline"),
            "n_trials_total": idx.get("n_trials_total"), "coverage": idx.get("coverage"), "strategies": rows}


@app.get("/api/strategies/{name}")
def strategy_report(name: str):
    card = _read_json(REPORTS / f"{name}.json")
    if card is None:
        raise HTTPException(404, "no report card yet: run research first")
    return card


@app.post("/api/strategies/{name}/decision")
def strategy_decision(name: str, body: dict = Body(...)):
    action = body.get("action")
    with session_scope("swingdesk") as s:
        r = s.get(StrategyStatus, name)
        if r is None:
            raise HTTPException(404, "strategy has not been researched yet")
        if action == "reject":
            r.status = "USER_REJECTED"
        elif action == "accept":
            if not (r.gates_passed and r.holdout_passed):
                raise HTTPException(400, "cannot accept: the strategy did not pass every validation and holdout gate")
            r.status = "ACCEPTED"
        elif action == "paper_candidate":
            if r.status == "ACCEPTED":
                raise HTTPException(400, "strategy is already accepted")
            r.status = "PAPER_CANDIDATE"
        elif action == "reset":
            r.status = "ACCEPTED" if (r.gates_passed and r.holdout_passed) else "REJECTED"
        else:
            raise HTTPException(400, "action must be accept, reject, paper_candidate or reset")
        audit(s, "user", "strategy_decision", strategy=name, decision=action)
        return {"ok": True, "status": r.status}


@app.get("/api/trials")
def trials():
    from ..validation.registry import TrialRegistry
    reg = TrialRegistry()
    return {"n_distinct": reg.n_distinct(), "trials": reg.all()}


@app.get("/api/holdout-log")
def holdout_log():
    from ..validation.holdout import HoldoutGuard
    return HoldoutGuard(get_settings(), lambda: None).access_log()


@app.get("/api/experiments/leverage")
def leverage_experiment():
    return _read_json(REPORTS / "leverage_experiment.json") or {"missing": True}


@app.get("/api/confidence")
def confidence():
    return _read_json(REPORTS / "confidence_model.json") or {"missing": True}


@app.post("/api/research/run")
def research_run(body: dict = Body(default={})):
    if _jobs["research"]["running"]:
        raise HTTPException(409, "research already running")
    strategies = body.get("strategies") or None
    holdout = bool(body.get("holdout", False))
    _jobs["research"] = {"running": True, "started": True, "strategies": strategies, "holdout": holdout}

    def run():
        from ..validation.pipeline import run_research
        try:
            out = run_research(get_settings(), strategies=strategies, evaluate_holdout=holdout)
            _jobs["research"] = {"running": False, "result": out.get("headline")}
        except Exception as e:  # noqa: BLE001
            log.exception("research failed")
            _jobs["research"] = {"running": False, "error": str(e)[:500]}
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True}


@app.get("/api/research/status")
def research_status():
    return _jobs["research"]


# ------------------------------------------------------------------ drift / live
@app.get("/api/drift")
def drift():
    svc = service()
    return drift_report(svc.db, svc.s)


@app.get("/api/live/conditions")
def live_conds(confirmation: str | None = None):
    svc = service()
    return {"conditions": live_conditions(svc.s, confirmation, svc.db), "phrase": svc.s.live.confirmation_phrase}


@app.post("/api/mode")
def set_mode(body: dict = Body(...)):
    svc = service()
    try:
        mode = Mode(body.get("mode"))
    except ValueError:
        raise HTTPException(400, "mode must be ALERTS_ONLY, PAPER or LIVE_RESTRICTED")
    res = svc.set_mode(mode, body.get("confirmation"))
    if not res.get("ok"):
        return JSONResponse(res, status_code=400)
    return res


@app.post("/api/killswitch")
def killswitch(body: dict = Body(...)):
    svc = service()
    if body.get("engage", True):
        return svc.kill(flatten=bool(body.get("flatten", False)))
    return svc.unkill()


@app.post("/api/scan")
def scan_now():
    svc = service()
    if svc.demo:
        ds = svc.dataset()
        res = svc.scan(ds=ds)
    else:
        res = svc.scan()
    return {"signals": len(res), "approved": sum(1 for r in res if r["decision"] == "APPROVED")}


@app.post("/api/reconcile")
def reconcile_now():
    return service().reconcile()


# ------------------------------------------------------------------ settings
@app.get("/api/settings")
def get_settings_api():
    s = get_settings()
    return {"mode": s.mode.value, "demo_mode": s.demo_mode, "risk": s.risk.model_dump(), "confidence": s.confidence.model_dump(),
            "alerts": s.alerts.model_dump(), "live": s.live.model_dump(), "presets": RISK_PRESETS, "hard_limits": HARD_LIMITS,
            "channels": {"telegram_configured": telegram_configured(), "email_configured": email_configured(),
                         "alpaca_paper": alpaca_credentials(False) is not None,
                         "alpaca_live": alpaca_credentials(True) is not None}}


def _save(patch: dict):
    try:
        save_user_overrides(patch)
    except ValidationError as e:
        msgs = [f"{'.'.join(str(x) for x in err['loc'])}: {err['msg']}" for err in e.errors()]
        raise HTTPException(422, "; ".join(msgs))
    with session_scope("swingdesk") as s:
        audit(s, "user", "settings_change", patch=patch)
    return get_settings_api()


@app.put("/api/settings/risk")
def put_risk(body: dict = Body(...)):
    allowed = set(get_settings().risk.model_dump())
    return _save({"risk": {k: v for k, v in body.items() if k in allowed}})


@app.post("/api/settings/risk/preset")
def put_preset(body: dict = Body(...)):
    try:
        return _save(apply_risk_preset(body.get("preset", "")))
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.put("/api/settings/confidence")
def put_conf(body: dict = Body(...)):
    allowed = {"min_edge_r", "min_r_multiple", "min_confidence"}
    return _save({"confidence": {k: v for k, v in body.items() if k in allowed}})


@app.put("/api/settings/alerts")
def put_alerts(body: dict = Body(...)):
    allowed = set(get_settings().alerts.model_dump())
    return _save({"alerts": {k: v for k, v in body.items() if k in allowed}})


@app.put("/api/settings/live")
def put_live(body: dict = Body(...)):
    allowed = {"capital_cap", "symbol_whitelist", "max_orders_per_day", "max_daily_loss", "max_weekly_loss",
               "risk_per_trade", "enabled"}
    return _save({"live": {k: v for k, v in body.items() if k in allowed}})


@app.post("/api/alerts/test")
def alerts_test():
    return service().alerts.test()


@app.get("/api/notifications")
def notifications(limit: int = 100):
    svc = service()
    with session_scope(svc.db) as s:
        return [_note(n) for n in s.scalars(select(Notification).order_by(Notification.id.desc()).limit(limit))]


@app.post("/api/notifications/read")
def notifications_read():
    svc = service()
    with session_scope(svc.db) as s:
        for n in s.scalars(select(Notification).where(Notification.read.is_(False))):
            n.read = True
    return {"ok": True}


@app.get("/api/audit")
def audit_log(limit: int = 200):
    with session_scope("swingdesk") as s:
        return [{"ts": a.ts.isoformat(timespec="seconds"), "actor": a.actor, "action": a.action, "details": a.details}
                for a in s.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))]


# ------------------------------------------------------------------ onboarding
@app.get("/api/onboarding")
def onboarding_state():
    s = get_settings()
    with session_scope("swingdesk") as ses:
        done = bool(get_state(ses, "onboarding_done", False))
    return {"done": done, "demo_mode": s.demo_mode, "mode": s.mode.value, "preset": s.risk.preset,
            "alpaca_paper": alpaca_credentials(False) is not None, "telegram": telegram_configured(),
            "email": email_configured()}


@app.post("/api/onboarding")
def onboarding(body: dict = Body(...)):
    """Finish onboarding: choose demo vs real, mode (no LIVE here) and a risk preset."""
    mode = Mode(body.get("mode", "ALERTS_ONLY"))
    if mode == Mode.LIVE_RESTRICTED:
        raise HTTPException(400, "live mode cannot be chosen during onboarding; it unlocks after 60+ days of paper trading")
    preset = body.get("preset", "balanced")
    use_demo = bool(body.get("demo_mode", False))
    _save({**apply_risk_preset(preset), "demo_mode": use_demo})
    with session_scope("swingdesk") as ses:
        set_state(ses, "onboarding_done", True)
        set_state(ses, "mode", mode.value)
        audit(ses, "user", "onboarding", mode=mode.value, preset=preset, demo=use_demo)
    if not use_demo:
        _start_background()
    return {"ok": True, **onboarding_state()}


@app.post("/api/demo")
def toggle_demo(body: dict = Body(...)):
    res = _save({"demo_mode": bool(body.get("enabled"))})
    _start_background()
    return res


@app.get("/api/glossary")
def glossary():
    return GLOSSARY


# ------------------------------------------------------------------ frontend
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = DIST / path
    if path and f.exists() and f.is_file():
        return FileResponse(f)
    index = DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return JSONResponse({"message": "SwingDesk API is running. Build the UI with `make ui` (make setup does this)."})
