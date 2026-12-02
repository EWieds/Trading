"""Transaction-cost model: spread + volatility/liquidity-scaled slippage + fees.

All costs are expressed as a fraction of price per side and are computed
from information available at the signal bar (ADV and realized vol).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import CostsCfg


@dataclass(frozen=True)
class CostModel:
    commission_per_share: float = 0.0
    regulatory_fee_bps: float = 0.3
    min_half_spread_bps: float = 1.0
    spread_coef: float = 12.0
    slippage_vol_coef: float = 0.05
    stop_slippage_mult: float = 2.0
    max_participation: float = 0.01

    @classmethod
    def from_cfg(cls, c: CostsCfg) -> "CostModel":
        return cls(**c.model_dump())

    def half_spread_bps(self, dollar_volume: np.ndarray | float) -> np.ndarray:
        adv_m = np.maximum(np.asarray(dollar_volume, dtype=float) / 1e6, 1e-3)
        return np.maximum(self.min_half_spread_bps, self.spread_coef / np.sqrt(adv_m))

    def slippage_bps(self, daily_vol: np.ndarray | float) -> np.ndarray:
        return self.slippage_vol_coef * np.asarray(daily_vol, dtype=float) * 1e4

    def side_costs(self, price, dollar_volume, daily_vol) -> dict[str, np.ndarray]:
        """Per-side cost fractions: entry (buy), normal exit (sell), stop exit (sell)."""
        hs = self.half_spread_bps(dollar_volume)
        sl = self.slippage_bps(np.nan_to_num(daily_vol, nan=0.02))
        comm = self.commission_per_share / np.asarray(price, dtype=float) * 1e4
        entry = (hs + sl + comm) / 1e4
        exit_ = (hs + sl + comm + self.regulatory_fee_bps) / 1e4
        stop = (hs + sl * self.stop_slippage_mult + comm + self.regulatory_fee_bps) / 1e4
        return {"entry": entry, "exit": exit_, "stop": stop}
