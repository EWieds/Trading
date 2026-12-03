"""Sizing math and every risk limit, including hard limits that config cannot raise."""
from datetime import date

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from swingdesk.config import HARD_LIMITS, ConfidenceCfg, LiveCfg, Mode, RiskCfg, Settings, load_raw
from swingdesk.models.confidence import expected_value_r, kelly_fraction
from swingdesk.risk.engine import (Candidate, PortfolioState, Position, RiskEngine, confidence_scale,
                                   effective_limits, size_position)


def cand(**kw):
    base = dict(symbol="AAA", strategy="s", strategy_status="ACCEPTED", signal_date=date(2025, 3, 3), entry_ref=100.0,
                stop=95.0, target=110.0, max_hold=10, probability=0.5, probability_source="model", cost_r=0.02,
                sector="Tech", dollar_volume=5e8, avg_volume=5e6)
    base.update(kw)
    return Candidate(**base)


def state(**kw):
    base = dict(equity=100_000.0, cash=100_000.0, start_of_day_equity=100_000.0, start_of_week_equity=100_000.0)
    base.update(kw)
    return PortfolioState(**base)


@pytest.fixture
def eng():
    return RiskEngine(RiskCfg(), ConfidenceCfg(), LiveCfg())


def test_ev_and_kelly_math():
    assert expected_value_r(0.5, 2.0, 0.0) == pytest.approx(0.5)
    assert expected_value_r(0.4, 1.5, 0.1) == pytest.approx(0.4 * 1.5 - 0.6 - 0.1)
    assert kelly_fraction(0.5, 2.0) == pytest.approx(0.25)
    assert kelly_fraction(0.3, 1.0) == 0.0


def test_base_sizing_fixed_fractional(eng):
    d = eng.evaluate(cand(), state())
    assert d.approved
    # p=0.5 -> scale 1.0 -> 0.5% of 100k = $500 risk / $5 per share = 100 shares; quarter-Kelly = 6.25% not binding
    assert d.shares == 100
    assert d.risk_dollars == pytest.approx(500)


def test_confidence_scaling_is_modest_and_capped():
    r = RiskCfg()
    assert confidence_scale(0.9, r) == r.confidence_scale_max
    assert confidence_scale(0.1, r) == r.confidence_scale_min
    assert confidence_scale(0.5, r) == 1.0


def test_quarter_kelly_caps_risk():
    r = RiskCfg(risk_per_trade=0.01, max_position_pct=0.25)
    lim = effective_limits(r, LiveCfg(), Mode.PAPER)
    c = cand(probability=0.36, target=110.0)  # R=2, Kelly=0.36-0.64/2=0.04 -> quarter=1.0%... scale=.75
    shares, rf, _ = size_position(c, state(), r, lim)
    assert rf <= 0.25 * kelly_fraction(0.36, 2.0) + 1e-12
    c2 = cand(probability=0.34, target=110.0)  # Kelly = 0.34-0.33 = 0.01 -> quarter 0.25%
    _, rf2, _ = size_position(c2, state(), r, lim)
    assert rf2 == pytest.approx(0.25 * kelly_fraction(0.34, 2.0))


def test_position_size_cap(eng):
    c = cand(stop=99.9, target=100.3, probability=0.9)  # tiny stop would imply a huge position
    d = eng.evaluate(c, state())
    assert d.shares * c.entry_ref <= 0.15 * 100_000 + 1e-6


def test_rejects_unvalidated_strategy(eng):
    d = eng.evaluate(cand(strategy_status="REJECTED"), state())
    assert not d.approved and any("strategy_validated" in r for r in d.reasons)


def test_ev_r_and_confidence_gates(eng):
    assert not eng.evaluate(cand(probability=0.30), state()).approved        # EV negative
    assert not eng.evaluate(cand(target=106.0, probability=0.7), state()).approved  # R=1.2 < 1.5
    d = eng.evaluate(cand(probability=0.34, target=125.0), state())           # EV ok, conf < 0.35
    assert not d.approved and any(r.startswith("confidence") for r in d.reasons)


def test_kill_switch_and_halt(eng):
    assert not eng.evaluate(cand(), state(kill_switch=True)).approved
    assert not eng.evaluate(cand(), state(halted_reason="weekly loss")).approved


def test_daily_and_weekly_loss_limits(eng):
    d = eng.evaluate(cand(), state(equity=97_900, cash=97_900))
    assert not d.approved and any("daily loss" in r for r in d.reasons)
    d = eng.evaluate(cand(), state(equity=95_900, cash=95_900, start_of_day_equity=95_900))
    assert not d.approved and any("weekly loss" in r for r in d.reasons)


def test_max_positions_and_duplicates(eng):
    pos = [Position(f"S{i}", 10, 100, 95) for i in range(8)]
    assert not eng.evaluate(cand(), state(positions=pos)).approved
    assert not eng.evaluate(cand(), state(positions=[Position("AAA", 10, 100, 95)])).approved
    assert not eng.evaluate(cand(), state(pending_symbols={"AAA"})).approved


def test_portfolio_heat_shrinks_then_blocks(eng):
    pos = [Position(f"S{i}", 700, 100, 95) for i in range(1)]  # heat 3500 of 4000 allowed
    d = eng.evaluate(cand(), state(positions=pos, cash=30_000))
    assert d.approved and d.shares == 100  # 500 fits exactly
    pos = [Position("S0", 790, 100, 95)]  # heat 3950 -> only 50 left -> 10 shares
    d = eng.evaluate(cand(), state(positions=pos, cash=30_000))
    assert d.approved and d.shares == 10
    pos = [Position("S0", 800, 100, 95)]  # full
    assert not eng.evaluate(cand(), state(positions=pos, cash=30_000)).approved


def test_sector_exposure(eng):
    pos = [Position("T1", 290, 100, 99, sector="Tech")]  # 29k of 30k sector room
    d = eng.evaluate(cand(sector="Tech"), state(positions=pos, cash=70_000))
    assert d.approved and d.shares == 10
    pos = [Position("T1", 300, 100, 99, sector="Tech")]
    assert not eng.evaluate(cand(sector="Tech"), state(positions=pos, cash=70_000)).approved
    assert eng.evaluate(cand(sector="Energy"), state(positions=pos, cash=70_000)).approved


def test_correlation_check(eng):
    rng = np.random.default_rng(0)
    idx = pd.bdate_range("2025-01-01", periods=80)
    base = pd.Series(rng.normal(0, 0.01, 80), index=idx)
    st = state(positions=[Position("BBB", 10, 100, 95)], returns={"BBB": base})
    assert not eng.evaluate(cand(returns=base * 1.1 + 0.0001), st).approved
    assert eng.evaluate(cand(returns=pd.Series(rng.normal(0, 0.01, 80), index=idx)), st).approved


def test_earnings_avoidance(eng):
    assert not eng.evaluate(cand(earnings_dates=[date(2025, 3, 10)]), state()).approved
    assert eng.evaluate(cand(earnings_dates=[date(2025, 6, 10)]), state()).approved


def test_liquidity(eng):
    assert not eng.evaluate(cand(dollar_volume=1e6), state()).approved
    assert not eng.evaluate(cand(entry_ref=4.0, stop=3.8, target=4.4), state()).approved


def test_buying_power_cap(eng):
    d = eng.evaluate(cand(), state(cash=2_000))
    assert d.approved and d.shares == 20


def test_live_restrictions():
    live = LiveCfg(symbol_whitelist=["AAA"], capital_cap=1000, max_orders_per_day=1)
    eng = RiskEngine(RiskCfg(), ConfidenceCfg(), live)
    st = state(mode=Mode.LIVE_RESTRICTED)
    d = eng.evaluate(cand(), st)
    assert d.approved and d.shares * 100 <= 1000
    assert d.risk_fraction <= live.risk_per_trade + 1e-12
    assert not eng.evaluate(cand(symbol="ZZZ"), st).approved
    assert not eng.evaluate(cand(), state(mode=Mode.LIVE_RESTRICTED, orders_today=1)).approved
    # tighter live loss limit (1% daily)
    assert not eng.evaluate(cand(), state(mode=Mode.LIVE_RESTRICTED, equity=98_900, cash=98_900)).approved


def test_hard_limits_cannot_be_raised_by_config():
    with pytest.raises(ValidationError):
        RiskCfg(risk_per_trade=0.02)
    with pytest.raises(ValidationError):
        RiskCfg(kelly_fraction=0.5)
    with pytest.raises(ValidationError):
        RiskCfg(max_portfolio_heat=0.5)
    with pytest.raises(ValidationError):
        LiveCfg(capital_cap=1e6)
    with pytest.raises(ValidationError):
        LiveCfg(min_paper_days=10)
    raw = load_raw(user_path=None)
    raw["risk"]["risk_per_trade"] = 0.05
    with pytest.raises(ValidationError):
        Settings.model_validate(raw)


def test_engine_reclamps_even_if_config_tampered():
    r = RiskCfg()
    object.__setattr__(r, "risk_per_trade", 0.5)  # bypass validation (simulated tampering)
    lim = effective_limits(r, LiveCfg(), Mode.PAPER)
    assert lim["risk_per_trade"] == HARD_LIMITS["risk_per_trade"]
    eng = RiskEngine(r, ConfidenceCfg(), LiveCfg())
    d = eng.evaluate(cand(probability=0.9, target=120.0), state())
    assert d.risk_fraction <= HARD_LIMITS["risk_per_trade"] + 1e-12


# ---------------------------------------------------------------- paper candidates (round 3)
def test_paper_candidate_only_in_paper_mode_at_half_risk(eng):
    c = cand(strategy_status="PAPER_CANDIDATE", probability=0.05, target=120.0, empirical_expectancy_r=0.11)
    d = eng.evaluate(c, state(mode=Mode.PAPER))
    assert d.approved
    assert d.risk_fraction == pytest.approx(0.0025, rel=0.02)          # half of 0.5% base, no confidence/Kelly scaling
    assert not eng.evaluate(c, state(mode=Mode.ALERTS_ONLY)).approved   # never alerted as a trade
    live = RiskEngine(RiskCfg(), ConfidenceCfg(), LiveCfg(symbol_whitelist=["AAA"]))
    assert not live.evaluate(c, state(mode=Mode.LIVE_RESTRICTED)).approved


def test_paper_candidate_needs_empirical_edge(eng):
    weak = cand(strategy_status="PAPER_CANDIDATE", target=120.0, empirical_expectancy_r=0.05)
    assert not eng.evaluate(weak, state(mode=Mode.PAPER)).approved
    missing = cand(strategy_status="PAPER_CANDIDATE", target=120.0, empirical_expectancy_r=None)
    assert not eng.evaluate(missing, state(mode=Mode.PAPER)).approved
