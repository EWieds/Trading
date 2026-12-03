"""Risk & sizing engine — the final, non-overridable gate for every order.

Nothing upstream (strategies, the confidence model, the UI) can bypass it:
execution only ever submits the share count returned in an approved Decision,
and every limit is re-clamped against code-level HARD_LIMITS here even if the
configuration was tampered with.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

import numpy as np
import pandas as pd

from ..config import HARD_LIMITS, ConfidenceCfg, LiveCfg, Mode, RiskCfg
from ..models.confidence import expected_value_r, kelly_fraction


@dataclass
class Position:
    symbol: str
    qty: int
    entry_price: float
    stop: float
    sector: str = "Unknown"
    last_price: float | None = None

    @property
    def market_value(self) -> float:
        return self.qty * (self.last_price or self.entry_price)

    @property
    def open_risk(self) -> float:
        return max(0.0, self.qty * ((self.last_price or self.entry_price) - self.stop))


@dataclass
class PortfolioState:
    equity: float
    cash: float
    positions: list[Position] = field(default_factory=list)
    start_of_day_equity: float | None = None
    start_of_week_equity: float | None = None
    orders_today: int = 0
    pending_symbols: set[str] = field(default_factory=set)
    kill_switch: bool = False
    halted_reason: str | None = None
    mode: Mode = Mode.ALERTS_ONLY
    live_deployed: float = 0.0  # notional currently deployed by LIVE_RESTRICTED
    returns: dict[str, pd.Series] = field(default_factory=dict)  # daily returns of held symbols (correlation check)

    @property
    def heat(self) -> float:
        return sum(p.open_risk for p in self.positions)

    @property
    def gross_exposure(self) -> float:
        return sum(p.market_value for p in self.positions)

    def sector_value(self, sector: str) -> float:
        return sum(p.market_value for p in self.positions if p.sector == sector)


@dataclass
class Candidate:
    symbol: str
    strategy: str
    strategy_status: str
    signal_date: date
    entry_ref: float
    stop: float
    target: float
    max_hold: int
    probability: float
    probability_source: str
    cost_r: float
    sector: str = "Unknown"
    dollar_volume: float = 0.0
    avg_volume: float = 0.0
    earnings_dates: list[date] = field(default_factory=list)
    returns: pd.Series | None = None
    empirical_expectancy_r: float | None = None  # PAPER_CANDIDATE: validated-period net expectancy

    @property
    def is_paper_candidate(self) -> bool:
        return self.strategy_status == "PAPER_CANDIDATE"

    @property
    def r_multiple(self) -> float:
        risk = self.entry_ref - self.stop
        return (self.target - self.entry_ref) / risk if risk > 0 else 0.0

    @property
    def risk_per_share(self) -> float:
        return self.entry_ref - self.stop


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


@dataclass
class Decision:
    approved: bool
    shares: int = 0
    risk_dollars: float = 0.0
    risk_fraction: float = 0.0
    expected_value_r: float = 0.0
    checks: list[Check] = field(default_factory=list)

    @property
    def reasons(self) -> list[str]:
        return [f"{c.name}: {c.detail}" for c in self.checks if not c.passed]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["reasons"] = self.reasons
        return d


def effective_limits(risk: RiskCfg, live: LiveCfg, mode: Mode) -> dict:
    """Limits in force for the mode, re-clamped to HARD_LIMITS (defence in depth)."""
    lim = {
        "risk_per_trade": min(risk.risk_per_trade, HARD_LIMITS["risk_per_trade"]),
        "kelly_fraction": min(risk.kelly_fraction, HARD_LIMITS["kelly_fraction"]),
        "max_position_pct": min(risk.max_position_pct, HARD_LIMITS["max_position_pct"]),
        "max_sector_pct": min(risk.max_sector_pct, HARD_LIMITS["max_sector_pct"]),
        "max_positions": min(risk.max_positions, HARD_LIMITS["max_positions"]),
        "max_portfolio_heat": min(risk.max_portfolio_heat, HARD_LIMITS["max_portfolio_heat"]),
        "max_daily_loss": min(risk.max_daily_loss, HARD_LIMITS["max_daily_loss"]),
        "max_weekly_loss": min(risk.max_weekly_loss, HARD_LIMITS["max_weekly_loss"]),
    }
    if mode == Mode.LIVE_RESTRICTED:
        lim["risk_per_trade"] = min(lim["risk_per_trade"], live.risk_per_trade, HARD_LIMITS["live_risk_per_trade"])
        lim["max_daily_loss"] = min(lim["max_daily_loss"], live.max_daily_loss, HARD_LIMITS["live_max_daily_loss"])
        lim["max_weekly_loss"] = min(lim["max_weekly_loss"], live.max_weekly_loss, HARD_LIMITS["live_max_weekly_loss"])
        lim["capital_cap"] = min(live.capital_cap, HARD_LIMITS["live_capital_cap"])
        lim["max_orders_per_day"] = min(live.max_orders_per_day, HARD_LIMITS["live_max_orders_per_day"])
    return lim


def loss_limit_breach(state: PortfolioState, lim: dict) -> str | None:
    if state.start_of_day_equity and state.equity <= state.start_of_day_equity * (1 - lim["max_daily_loss"]):
        return (f"daily loss limit hit: equity {state.equity:,.0f} vs start of day {state.start_of_day_equity:,.0f} "
                f"(limit {lim['max_daily_loss']:.1%})")
    if state.start_of_week_equity and state.equity <= state.start_of_week_equity * (1 - lim["max_weekly_loss"]):
        return (f"weekly loss limit hit: equity {state.equity:,.0f} vs start of week {state.start_of_week_equity:,.0f} "
                f"(limit {lim['max_weekly_loss']:.1%})")
    return None


def confidence_scale(p: float, risk: RiskCfg) -> float:
    """Modest confidence scaling around 1.0: p=0.5 -> 1.0, clipped to [min, max]."""
    return float(np.clip(p / 0.5, risk.confidence_scale_min, risk.confidence_scale_max))


def size_position(c: Candidate, state: PortfolioState, risk: RiskCfg, lim: dict) -> tuple[int, float, list[Check]]:
    """Shares and risk fraction. Fixed-fractional risk, scaled by confidence, capped by quarter Kelly
    and by position-size, buying-power and liquidity limits."""
    checks: list[Check] = []
    rps = c.risk_per_share
    if rps <= 0 or state.equity <= 0:
        return 0, 0.0, [Check("sizing", False, "invalid stop or non-positive equity")]
    if c.is_paper_candidate:
        # binary-outcome Kelly is meaningless for time-exit strategies: fixed HALF of base risk, no scaling
        rf = min(0.5 * lim["risk_per_trade"], HARD_LIMITS["risk_per_trade"])
        checks.append(Check("risk_fraction", True, f"paper candidate: fixed {rf:.3%} of equity (half of base risk)"))
    else:
        k = kelly_fraction(c.probability, c.r_multiple) * lim["kelly_fraction"]
        base = lim["risk_per_trade"] * confidence_scale(c.probability, risk)
        rf = min(base, k, lim["risk_per_trade"] * risk.confidence_scale_max, HARD_LIMITS["risk_per_trade"])
        if rf <= 0:
            return 0, 0.0, [Check("kelly", False, f"Kelly fraction is zero at p={c.probability:.2f}, R={c.r_multiple:.2f}")]
        checks.append(Check("risk_fraction", True, f"risking {rf:.3%} of equity (base {base:.3%}, quarter-Kelly cap {k:.3%})"))
    shares = math.floor(state.equity * rf / rps)
    caps = {
        "max_position_pct": math.floor(state.equity * lim["max_position_pct"] / c.entry_ref),
        "buying_power": math.floor(max(state.cash, 0) / c.entry_ref),
        "gross_exposure": math.floor(max(state.equity - state.gross_exposure, 0) / c.entry_ref),
    }
    if c.avg_volume > 0:
        caps["liquidity_1pct_adv"] = math.floor(0.01 * c.avg_volume)
    if "capital_cap" in lim:
        caps["live_capital_cap"] = math.floor(max(lim["capital_cap"] - state.live_deployed, 0) / c.entry_ref)
    for name, cap in caps.items():
        if cap < shares:
            checks.append(Check(f"cap_{name}", True, f"size reduced from {shares} to {cap} shares by {name}"))
            shares = cap
    return max(shares, 0), rf, checks


class RiskEngine:
    def __init__(self, risk: RiskCfg, conf: ConfidenceCfg, live: LiveCfg):
        self.risk, self.conf, self.live = risk, conf, live

    def evaluate(self, c: Candidate, state: PortfolioState) -> Decision:
        lim = effective_limits(self.risk, self.live, state.mode)
        checks: list[Check] = []

        def chk(name: str, ok: bool, detail: str) -> bool:
            checks.append(Check(name, bool(ok), detail))
            return bool(ok)

        ev = expected_value_r(c.probability, c.r_multiple, c.cost_r)
        if c.is_paper_candidate:
            ev = c.empirical_expectancy_r if c.empirical_expectancy_r is not None else -1.0
        chk("kill_switch", not state.kill_switch, "kill switch is ON: no new trades" if state.kill_switch else "off")
        chk("trading_halt", state.halted_reason is None, state.halted_reason or "none")
        breach = loss_limit_breach(state, lim)
        chk("loss_limits", breach is None, breach or "within daily/weekly loss limits")
        if c.is_paper_candidate:
            chk("strategy_validated", state.mode == Mode.PAPER,
                "paper-trading candidate: allowed in PAPER mode only (forward test, simulated money)"
                if state.mode == Mode.PAPER else
                f"paper-trading candidate: never traded or alerted as a trade in {state.mode.value}")
            chk("expected_value", ev > self.conf.min_edge_r,
                f"historical net expectancy {ev:+.3f}R (paper candidate; need > {self.conf.min_edge_r:+.2f}R)")
        else:
            chk("strategy_validated", c.strategy_status == "ACCEPTED",
                f"strategy status is {c.strategy_status}" + ("" if c.strategy_status == "ACCEPTED" else
                                                             " (only strategies that passed every validation gate may trade)"))
            chk("expected_value", ev > self.conf.min_edge_r,
                f"EV {ev:+.3f}R = {c.probability:.2f}x{c.r_multiple:.2f} - {1 - c.probability:.2f} - costs {c.cost_r:.3f} "
                f"(need > {self.conf.min_edge_r:+.2f}R)")
            chk("confidence", c.probability >= self.conf.min_confidence,
                f"probability {c.probability:.2f} from {c.probability_source} (need >= {self.conf.min_confidence})")
        chk("reward_risk", c.r_multiple >= self.conf.min_r_multiple,
            f"R-multiple {c.r_multiple:.2f} (need >= {self.conf.min_r_multiple})")
        chk("liquidity", c.entry_ref >= self.risk.min_price and c.dollar_volume >= self.risk.min_dollar_volume,
            f"price {c.entry_ref:.2f}, 20d avg $ volume {c.dollar_volume / 1e6:,.1f}M "
            f"(need >= {self.risk.min_price} and >= {self.risk.min_dollar_volume / 1e6:.0f}M)")
        horizon_end = c.signal_date + timedelta(days=int(c.max_hold * 7 / 5) + 1 + self.risk.earnings_buffer_days)
        upcoming = [d for d in c.earnings_dates if c.signal_date <= d <= horizon_end]
        chk("earnings", not upcoming, f"earnings on {upcoming[0]} inside the holding window" if upcoming else
            "no earnings expected within holding period + buffer")
        held = {p.symbol for p in state.positions} | state.pending_symbols
        chk("no_duplicate", c.symbol not in held, "already holding or ordering this symbol" if c.symbol in held else "ok")
        chk("max_positions", len(state.positions) + len(state.pending_symbols) < lim["max_positions"],
            f"{len(state.positions) + len(state.pending_symbols)} open/pending of max {lim['max_positions']}")
        if state.mode == Mode.LIVE_RESTRICTED:
            wl = [s.upper() for s in self.live.symbol_whitelist]
            chk("live_whitelist", c.symbol.upper() in wl, f"{c.symbol} {'is' if c.symbol.upper() in wl else 'is NOT'} on the live whitelist")
            chk("live_orders_per_day", state.orders_today < lim["max_orders_per_day"],
                f"{state.orders_today} orders today of max {lim['max_orders_per_day']}")
        if c.returns is not None and len(state.positions):
            corr_max, corr_sym = self._max_corr(c, state)
            chk("correlation", corr_max is None or corr_max <= self.risk.max_correlation,
                f"highest {self.risk.correlation_lookback}d correlation {corr_max:.2f} with {corr_sym}" if corr_max is not None
                else "insufficient history")

        if not all(x.passed for x in checks):
            return Decision(False, 0, 0.0, 0.0, ev, checks)

        shares, rf, size_checks = size_position(c, state, self.risk, lim)
        checks += size_checks
        rps = c.risk_per_share
        # portfolio heat: shrink to fit, reject if nothing fits
        room = lim["max_portfolio_heat"] * state.equity - state.heat
        if shares * rps > room:
            fit = math.floor(max(room, 0) / rps)
            checks.append(Check("portfolio_heat", fit >= 1,
                                f"open risk {state.heat:,.0f} + new {shares * rps:,.0f} exceeds "
                                f"{lim['max_portfolio_heat']:.1%} of equity; {'reduced to ' + str(fit) if fit >= 1 else 'no room'}"))
            shares = fit
        # sector exposure
        sroom = lim["max_sector_pct"] * state.equity - state.sector_value(c.sector)
        if shares * c.entry_ref > sroom:
            fit = math.floor(max(sroom, 0) / c.entry_ref)
            checks.append(Check("sector_exposure", fit >= 1,
                                f"{c.sector} exposure would exceed {lim['max_sector_pct']:.0%}; "
                                f"{'reduced to ' + str(fit) if fit >= 1 else 'no room'}"))
            shares = fit
        ok = chk("final_size", shares >= 1, f"{shares} shares, risking ${shares * rps:,.2f}")
        if not ok:
            return Decision(False, 0, 0.0, rf, ev, checks)
        return Decision(True, int(shares), float(shares * rps), float(shares * rps / state.equity), ev, checks)

    def _max_corr(self, c: Candidate, state: PortfolioState) -> tuple[float | None, str | None]:
        best, sym = None, None
        rets = state.returns
        for p in state.positions:
            r = rets.get(p.symbol)
            if r is None:
                continue
            j = pd.concat([c.returns, r], axis=1, join="inner").dropna().tail(self.risk.correlation_lookback)
            if len(j) < 20:
                continue
            v = float(j.corr().iloc[0, 1])
            if best is None or v > best:
                best, sym = v, p.symbol
        return best, sym
