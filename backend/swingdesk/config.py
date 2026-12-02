"""Configuration: YAML defaults + user overrides, validated with pydantic.

HARD_LIMITS are code-level ceilings. No YAML file, UI request, or model output
can raise them: the validators clamp/reject values beyond them.
"""
from __future__ import annotations

import copy
import os
from enum import Enum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"
DEFAULT_CONFIG = CONFIG_DIR / "default.yaml"
USER_CONFIG = CONFIG_DIR / "user.yaml"


def swingdesk_home() -> Path:
    home = os.environ.get("SWINGDESK_HOME") or str(REPO_ROOT / "var")
    p = Path(home)
    p.mkdir(parents=True, exist_ok=True)
    return p


# Code-level safety ceilings. These are deliberately not configurable.
HARD_LIMITS = {
    "risk_per_trade": 0.01,
    "kelly_fraction": 0.25,
    "max_position_pct": 0.25,
    "max_sector_pct": 0.50,
    "max_positions": 20,
    "max_portfolio_heat": 0.08,
    "max_daily_loss": 0.05,
    "max_weekly_loss": 0.10,
    "live_risk_per_trade": 0.005,
    "live_capital_cap": 25_000.0,
    "live_max_orders_per_day": 10,
    "live_max_daily_loss": 0.02,
    "live_max_weekly_loss": 0.04,
}


class Mode(str, Enum):
    ALERTS_ONLY = "ALERTS_ONLY"
    PAPER = "PAPER"
    LIVE_RESTRICTED = "LIVE_RESTRICTED"


class DataCfg(BaseModel):
    provider: str = "yfinance"
    start: str = "2004-01-01"
    benchmark: str = "SPY"
    vix_symbol: str = "^VIX"
    min_history_bars: int = 260


class UniverseCfg(BaseModel):
    name: str = "sp500_pit"
    min_price: float = 5.0
    min_dollar_volume: float = 20e6
    max_symbols: int | None = None


class SplitsCfg(BaseModel):
    train_start: str
    train_end: str
    validation_start: str
    validation_end: str
    holdout_start: str
    holdout_end: str | None = None
    embargo_days: int = 25

    @model_validator(mode="after")
    def _ordered(self) -> "SplitsCfg":
        import pandas as pd

        a = [pd.Timestamp(x) for x in (self.train_start, self.train_end, self.validation_start,
                                        self.validation_end, self.holdout_start)]
        if not all(a[i] < a[i + 1] for i in range(len(a) - 1)):
            raise ValueError("splits must be strictly chronological: train < validation < holdout")
        return self


class WalkForwardCfg(BaseModel):
    first_test_year: int = 2011
    test_window_years: int = 1


class CostsCfg(BaseModel):
    commission_per_share: float = 0.0
    regulatory_fee_bps: float = 0.3
    min_half_spread_bps: float = 1.0
    spread_coef: float = 12.0
    slippage_vol_coef: float = 0.05
    stop_slippage_mult: float = 2.0
    max_participation: float = 0.01


class BacktestCfg(BaseModel):
    initial_equity: float = 100_000
    risk_per_trade: float = 0.005
    max_positions: int = 10
    max_position_pct: float = 0.15
    random_baseline_runs: int = 100


class GatesCfg(BaseModel):
    min_trades_validation: int = 100
    min_trades_holdout: int = 30
    min_expectancy_r: float = 0.05
    require_bootstrap_ci_positive: bool = True
    min_deflated_sharpe_prob: float = 0.95
    max_drawdown: float = 0.25
    holdout_band: float = 0.5
    min_positive_regime_share: float = 0.5
    worst_regime_expectancy_r: float = -0.25
    min_positive_sector_share: float = 0.5
    sensitivity_min_positive_share: float = 0.6
    sensitivity_min_neighbor_ratio: float = 0.5
    must_beat_random_pvalue: float = 0.05
    must_beat_spy_sharpe: bool = True


class ConfidenceCfg(BaseModel):
    model: str = "lightgbm"
    calibration: str = "isotonic"
    min_edge_r: float = 0.10
    min_r_multiple: float = 1.5
    min_confidence: float = 0.35
    min_brier_skill: float = 0.0


RISK_PRESETS: dict[str, dict[str, float]] = {
    "conservative": {"risk_per_trade": 0.0025, "max_positions": 5, "max_portfolio_heat": 0.02,
                     "max_daily_loss": 0.01, "max_weekly_loss": 0.02, "max_position_pct": 0.10},
    "balanced": {"risk_per_trade": 0.005, "max_positions": 8, "max_portfolio_heat": 0.04,
                 "max_daily_loss": 0.02, "max_weekly_loss": 0.04, "max_position_pct": 0.15},
    "aggressive": {"risk_per_trade": 0.0075, "max_positions": 12, "max_portfolio_heat": 0.06,
                   "max_daily_loss": 0.03, "max_weekly_loss": 0.06, "max_position_pct": 0.20},
}


class RiskCfg(BaseModel):
    preset: str = "balanced"
    risk_per_trade: float = Field(0.005, gt=0)
    confidence_scale_min: float = 0.75
    confidence_scale_max: float = 1.25
    kelly_fraction: float = Field(0.25, gt=0)
    max_position_pct: float = Field(0.15, gt=0)
    max_sector_pct: float = Field(0.30, gt=0)
    max_positions: int = Field(8, ge=1)
    max_portfolio_heat: float = Field(0.04, gt=0)
    max_correlation: float = Field(0.80, gt=0, le=1)
    correlation_lookback: int = 60
    max_daily_loss: float = Field(0.02, gt=0)
    max_weekly_loss: float = Field(0.04, gt=0)
    earnings_buffer_days: int = Field(5, ge=0)
    min_price: float = 5.0
    min_dollar_volume: float = 20e6

    @field_validator("risk_per_trade")
    @classmethod
    def _rpt(cls, v: float) -> float:
        if v > HARD_LIMITS["risk_per_trade"]:
            raise ValueError(f"risk_per_trade {v} exceeds hard limit {HARD_LIMITS['risk_per_trade']}")
        return v

    @field_validator("kelly_fraction")
    @classmethod
    def _kelly(cls, v: float) -> float:
        if v > HARD_LIMITS["kelly_fraction"]:
            raise ValueError("kelly_fraction may not exceed quarter Kelly (0.25)")
        return v

    @model_validator(mode="after")
    def _caps(self) -> "RiskCfg":
        for key in ("max_position_pct", "max_sector_pct", "max_positions", "max_portfolio_heat",
                    "max_daily_loss", "max_weekly_loss"):
            if getattr(self, key) > HARD_LIMITS[key]:
                raise ValueError(f"{key}={getattr(self, key)} exceeds hard limit {HARD_LIMITS[key]}")
        if self.confidence_scale_min > 1 or self.confidence_scale_max < 1 or self.confidence_scale_max > 1.5:
            raise ValueError("confidence scaling must bracket 1.0 and stay within [.., 1.5]")
        if self.max_weekly_loss < self.max_daily_loss:
            raise ValueError("max_weekly_loss must be >= max_daily_loss")
        return self


class LiveCfg(BaseModel):
    enabled: bool = False
    capital_cap: float = Field(2000, gt=0)
    symbol_whitelist: list[str] = []
    max_orders_per_day: int = Field(3, ge=0)
    max_daily_loss: float = 0.01
    max_weekly_loss: float = 0.02
    risk_per_trade: float = 0.0025
    min_paper_days: int = 60
    drift_tolerance_r: float = 0.25
    slippage_tolerance_bps: float = 15
    confirmation_phrase: str = "I ACCEPT REAL MONEY RISK"

    @model_validator(mode="after")
    def _caps(self) -> "LiveCfg":
        checks = {
            "risk_per_trade": "live_risk_per_trade", "capital_cap": "live_capital_cap",
            "max_orders_per_day": "live_max_orders_per_day", "max_daily_loss": "live_max_daily_loss",
            "max_weekly_loss": "live_max_weekly_loss",
        }
        for attr, lim in checks.items():
            if getattr(self, attr) > HARD_LIMITS[lim]:
                raise ValueError(f"live.{attr} exceeds hard limit {HARD_LIMITS[lim]}")
        if self.min_paper_days < 60:
            raise ValueError("live.min_paper_days cannot be below 60")
        self.symbol_whitelist = [s.upper().strip() for s in self.symbol_whitelist if s.strip()]
        return self


class ScheduleCfg(BaseModel):
    scan_time: str = "16:40"
    submit_time: str = "09:20"
    time_exit_time: str = "15:45"
    reconcile_minutes: int = 15


class AlertsCfg(BaseModel):
    in_app: bool = True
    telegram: bool = False
    email: bool = False
    min_level: str = "info"


class Settings(BaseModel):
    mode: Mode = Mode.ALERTS_ONLY
    demo_mode: bool = True
    timezone: str = "America/New_York"
    data: DataCfg = DataCfg()
    universe: UniverseCfg = UniverseCfg()
    splits: SplitsCfg
    walk_forward: WalkForwardCfg = WalkForwardCfg()
    costs: CostsCfg = CostsCfg()
    backtest: BacktestCfg = BacktestCfg()
    gates: GatesCfg = GatesCfg()
    confidence: ConfidenceCfg = ConfidenceCfg()
    risk: RiskCfg = RiskCfg()
    live: LiveCfg = LiveCfg()
    schedule: ScheduleCfg = ScheduleCfg()
    alerts: AlertsCfg = AlertsCfg()


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


_USE_DEFAULT = object()


def load_raw(default_path: Path = DEFAULT_CONFIG, user_path=_USE_DEFAULT) -> dict:
    if user_path is _USE_DEFAULT:
        user_path = USER_CONFIG
    with open(default_path) as f:
        raw = yaml.safe_load(f) or {}
    if user_path is not None and Path(user_path).exists():
        with open(user_path) as f:
            raw = _deep_merge(raw, yaml.safe_load(f) or {})
    return raw


_cached: Settings | None = None


def get_settings(reload: bool = False) -> Settings:
    global _cached
    if _cached is None or reload:
        _cached = Settings.model_validate(load_raw())
    return _cached


def save_user_overrides(patch: dict[str, Any], user_path: Path | None = None) -> Settings:
    """Validate a patch against the full config, then persist it. Raises on invalid values."""
    user_path = user_path or USER_CONFIG
    current_user: dict = {}
    if user_path.exists():
        with open(user_path) as f:
            current_user = yaml.safe_load(f) or {}
    merged_user = _deep_merge(current_user, patch)
    candidate = Settings.model_validate(_deep_merge(load_raw(user_path=None), merged_user))
    user_path.parent.mkdir(parents=True, exist_ok=True)
    with open(user_path, "w") as f:
        yaml.safe_dump(merged_user, f, sort_keys=False)
    global _cached
    _cached = candidate
    return candidate


def apply_risk_preset(name: str) -> dict:
    if name not in RISK_PRESETS:
        raise ValueError(f"unknown preset {name}")
    return {"risk": {"preset": name, **RISK_PRESETS[name]}}
