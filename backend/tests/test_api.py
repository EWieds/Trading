"""API smoke tests in demo mode (no network, no keys)."""
import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch, tmp_path):
    from swingdesk import demo
    from swingdesk.api import app as appmod

    monkeypatch.setattr(demo, "REPLAY_DAYS", 40)
    demo.seed_demo(days=40)
    monkeypatch.setattr(appmod, "REPORTS", tmp_path / "reports")
    with TestClient(appmod.app) as c:
        yield c


def test_status_and_dashboard(client):
    st = client.get("/api/status").json()
    assert st["demo"] is True and st["mode"] == "PAPER" and st["broker"] == "mock"
    d = client.get("/api/dashboard").json()
    assert len(d["equity"]) == 40
    assert "heat_pct" in d["risk"]
    assert isinstance(d["signals"], list)


def test_signals_journal_glossary(client):
    assert isinstance(client.get("/api/signals").json(), list)
    j = client.get("/api/journal").json()
    assert all("r" in t for t in j)
    assert "R" in client.get("/api/glossary").json()


def test_kill_switch_roundtrip(client):
    r = client.post("/api/killswitch", json={"engage": True}).json()
    assert r["ok"]
    assert client.get("/api/status").json()["kill_switch"] is True
    client.post("/api/killswitch", json={"engage": False})
    assert client.get("/api/status").json()["kill_switch"] is False


def test_risk_settings_validation(client):
    r = client.put("/api/settings/risk", json={"risk_per_trade": 0.05})
    assert r.status_code == 422 and "hard limit" in r.json()["detail"]
    r = client.put("/api/settings/risk", json={"risk_per_trade": 0.004})
    assert r.status_code == 200 and r.json()["risk"]["risk_per_trade"] == 0.004
    r = client.post("/api/settings/risk/preset", json={"preset": "conservative"})
    assert r.json()["risk"]["risk_per_trade"] == 0.0025


def test_live_mode_refused(client):
    r = client.post("/api/mode", json={"mode": "LIVE_RESTRICTED", "confirmation": "I ACCEPT REAL MONEY RISK"})
    assert r.status_code == 400
    conds = client.get("/api/live/conditions").json()["conditions"]
    assert not all(c["passed"] for c in conds)


def test_onboarding_rejects_live(client):
    r = client.post("/api/onboarding", json={"mode": "LIVE_RESTRICTED"})
    assert r.status_code == 400


def test_cannot_accept_failed_strategy(client):
    from swingdesk.db import StrategyStatus, session_scope
    with session_scope() as s:
        s.add(StrategyStatus(strategy="gap_fill", status="REJECTED", params={}, gates_passed=False))
    r = client.post("/api/strategies/gap_fill/decision", json={"action": "accept"})
    assert r.status_code == 400
    assert client.post("/api/strategies/gap_fill/decision", json={"action": "reject"}).json()["status"] == "USER_REJECTED"


def test_manual_scan_demo(client):
    r = client.post("/api/scan").json()
    assert "approved" in r
