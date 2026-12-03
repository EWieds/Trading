"""Research runner: dataset assembly + parallel strategy evaluation.

`Dataset.view(cutoff)` returns a copy with all bars at/after `cutoff` removed.
Research code only ever receives a view truncated at the holdout start; the
full dataset is reachable only through `validation.holdout.HoldoutGuard`.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import zlib
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..config import Settings
from ..data.providers import MarketData, ParquetCache
from ..data.universe import Universe, build_sp500_pit
from ..features.indicators import base_features, market_features
from ..logging_setup import get_logger
from ..strategies import get_strategy
from ..strategies.base import StrategySpec
from .costs import CostModel
from .engine import TRADE_COLS, simulate_symbol

log = get_logger("runner")

FEATURE_COLS = ["atr_pct", "dist_sma50", "dist_sma200", "sma50_slope", "rsi14", "rsi2", "ret5", "ret20", "ret63",
                "ret126", "vol20", "vol_ratio", "z20", "dist_52w_high", "gap", "range_pct", "close_loc"]
MARKET_COLS = ["mkt_above_200", "mkt_dist_200", "mkt_ret20", "mkt_ret63", "mkt_vol20", "vix"]


@dataclass
class Dataset:
    bars: dict[str, pd.DataFrame]
    universe: Universe
    spy: pd.DataFrame
    vix: pd.DataFrame | None
    min_price: float = 5.0
    min_dollar_volume: float = 20e6
    min_history: int = 260
    cutoff: pd.Timestamp | None = None
    rs_rank: pd.DataFrame | None = field(default=None, repr=False)
    rev_rank: pd.DataFrame | None = field(default=None, repr=False)
    ml_rank: pd.DataFrame | None = field(default=None, repr=False)
    market: pd.DataFrame | None = field(default=None, repr=False)
    embargo_days: int = 25

    @property
    def calendar(self) -> pd.DatetimeIndex:
        return self.spy.index

    @property
    def symbols(self) -> list[str]:
        return sorted(self.bars)

    def view(self, cutoff: str | pd.Timestamp | None) -> "Dataset":
        if cutoff is None:
            return self
        cut = pd.Timestamp(cutoff)
        bars = {s: df[df.index < cut] for s, df in self.bars.items()}
        bars = {s: df for s, df in bars.items() if len(df)}
        d = Dataset(bars, self.universe, self.spy[self.spy.index < cut],
                    None if self.vix is None else self.vix[self.vix.index < cut],
                    self.min_price, self.min_dollar_volume, self.min_history, cut, embargo_days=self.embargo_days)
        d.prepare()
        return d

    def prepare(self) -> "Dataset":
        """Cross-sectional percentiles among PIT members (causal: same-date values only):
        6-month return (momentum) and 5-day return (short-term reversal)."""
        cal = self.calendar
        r126, r5 = {}, {}
        for s, df in self.bars.items():
            c = df["close"]
            m = self.universe.membership_mask(s, cal)
            r126[s] = (c / c.shift(126) - 1).reindex(cal).where(m)
            r5[s] = (c / c.shift(5) - 1).reindex(cal).where(m)
        self.rs_rank = pd.DataFrame(r126, index=cal).rank(axis=1, pct=True)
        self.rev_rank = pd.DataFrame(r5, index=cal).rank(axis=1, pct=True)
        self.market = market_features(self.spy, self.vix)
        return self

    def ensure_ml(self) -> None:
        """Walk-forward ML scores -> per-date percentile rank among scored names (positive scores only kept)."""
        if self.ml_rank is not None:
            return
        from ..features.ml_ranker import compute_ml_scores

        sc = compute_ml_scores(self, self.embargo_days)
        if sc.empty:
            self.ml_rank = pd.DataFrame(index=self.calendar)
            return
        rk = sc.rank(axis=1, pct=True)
        self.ml_rank = rk.where(sc > 0).reindex(self.calendar)

    def eligible(self, sym: str, df: pd.DataFrame, f: pd.DataFrame) -> pd.Series:
        mem = self.universe.membership_mask(sym, df.index)
        hist = pd.Series(np.arange(len(df)) >= self.min_history, index=df.index)
        liq = (df["close"] >= self.min_price) & (f["dollar_vol20"] >= self.min_dollar_volume)
        return mem & hist & liq


def load_dataset(settings: Settings, refresh: bool = False, symbols: list[str] | None = None,
                 cutoff: str | pd.Timestamp | None = None, allow_download: bool = True) -> Dataset:
    """Load cached bars. Pass `cutoff` (research) to drop every bar at/after it at load time.
    With allow_download=False only the local cache is used (never hits the network)."""
    ds = _load_full(settings, refresh, symbols, allow_download)
    return ds.view(cutoff) if cutoff is not None else ds.prepare()


def _load_full(settings: Settings, refresh: bool = False, symbols: list[str] | None = None,
               allow_download: bool = True) -> Dataset:
    univ = build_sp500_pit(settings.data.start)
    md = MarketData(settings.data.provider)
    syms = symbols or univ.all_symbols
    if settings.universe.max_symbols:
        syms = syms[: settings.universe.max_symbols]
    bsyms = [settings.data.benchmark, settings.data.vix_symbol]
    if allow_download:
        bench = md.fetch(bsyms, settings.data.start, refresh=refresh)
        bars = md.fetch(syms, settings.data.start, refresh=refresh) if refresh else md.load_cached(syms)
        if not bars:
            bars = md.fetch(syms, settings.data.start)
    else:
        bench, bars = md.load_cached(bsyms), md.load_cached(syms)
    if settings.data.benchmark not in bench:
        raise RuntimeError(f"no {settings.data.benchmark} data available (run `swingdesk data`)")
    spy = bench[settings.data.benchmark]
    vix = bench.get(settings.data.vix_symbol)
    # align every symbol to the benchmark calendar (drop off-calendar prints)
    bars = {s: df[df.index.isin(spy.index)] for s, df in bars.items()}
    return Dataset(bars, univ, spy, vix, settings.universe.min_price, settings.universe.min_dollar_volume,
                   settings.data.min_history_bars, embargo_days=settings.splits.embargo_days)


# --------------------------------------------------------------------------- parallel evaluation
_DS: Dataset | None = None
_COSTS: CostModel | None = None


def _random_signals(sym: str, df: pd.DataFrame, f: pd.DataFrame, elig: pd.Series, p: dict) -> pd.DataFrame:
    rng = np.random.default_rng(zlib.crc32(f"{sym}|{p['seed']}".encode()))
    pick = (rng.random(len(df)) < p["prob"]) & elig.to_numpy()
    c, a = df["close"], f["atr14"]
    sig = pd.DataFrame(index=df.index[pick])
    sig["entry_ref"] = c[pick]
    sig["stop"] = c[pick] - p["stop_atr"] * a[pick]
    sig["target"] = c[pick] + p["target_r"] * p["stop_atr"] * a[pick]
    sig["max_hold"] = int(p["max_hold"])
    sig["r_multiple"] = p["target_r"]
    sig["stop_atr"] = p["stop_atr"]
    sig["why"] = "random entry"
    sig["strategy"] = f"random:{p['of']}"
    return sig.dropna()


def _symbol_job(args: tuple[str, list[StrategySpec], bool]) -> list[tuple[str, pd.DataFrame, int, int]]:
    from ..strategies import REGISTRY

    sym, specs, with_features = args
    ds, costs = _DS, _COSTS
    df = ds.bars[sym]
    if len(df) < ds.min_history:
        return []
    f = base_features(df)
    elig = ds.eligible(sym, df, f)
    if not elig.any():
        return []
    def col(panel):
        return panel[sym] if panel is not None and sym in panel else None

    ctx = {"rs_rank": col(ds.rs_rank), "rev_rank": col(ds.rev_rank), "ml_rank": col(ds.ml_rank), "market": ds.market,
           "market_close": ds.spy["close"]}
    if any(sp.name in REGISTRY and REGISTRY[sp.name].needs_earnings for sp in specs):
        from ..data.earnings import load_events
        ctx["earnings"] = load_events(sym, ds.calendar)
    out = []
    for spec in specs:
        if spec.name == "random":
            sig = _random_signals(sym, df, f, elig, spec.params)
        else:
            sig = get_strategy(spec.name, **spec.params).signals(df, f, ctx)
        res = simulate_symbol(sym, df, sig, costs, f["dollar_vol20"], f["vol20"], elig)
        tr = res.trades
        if with_features and len(tr):
            fr = f.reindex(tr["signal_date"])[FEATURE_COLS].reset_index(drop=True)
            tr = pd.concat([tr.reset_index(drop=True), fr], axis=1)
            tr["sector"] = ds.universe.sector(sym)
        out.append((spec.key, tr, res.skipped_gap, res.pending))
    return out


def run_specs(ds: Dataset, specs: list[StrategySpec], costs: CostModel, with_features: bool = False,
              processes: int | None = None) -> dict[str, dict]:
    """Evaluate many strategy specs over all symbols. Returns {spec.key: {trades, skipped_gap, pending}}."""
    global _DS, _COSTS
    from ..strategies import REGISTRY

    if any(sp.name in REGISTRY and REGISTRY[sp.name].needs_ml for sp in specs):
        ds.ensure_ml()
    _DS, _COSTS = ds, costs
    jobs = [(s, specs, with_features) for s in ds.symbols]
    procs = processes or max(1, (os.cpu_count() or 2))
    results: dict[str, dict] = {sp.key: {"parts": [], "skipped_gap": 0, "pending": 0} for sp in specs}
    if procs > 1 and len(jobs) > 8:
        ctx = mp.get_context("fork")
        with ctx.Pool(procs) as pool:
            it = pool.imap_unordered(_symbol_job, jobs, chunksize=4)
            for part in it:
                for key, tr, sk, pe in part:
                    _acc(results[key], tr, sk, pe)
    else:
        for j in jobs:
            for key, tr, sk, pe in _symbol_job(j):
                _acc(results[key], tr, sk, pe)
    out = {}
    for key, r in results.items():
        parts = [p for p in r["parts"] if len(p)]
        tr = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=TRADE_COLS)
        if len(tr):
            tr = tr.sort_values(["entry_date", "symbol"]).reset_index(drop=True)
            if ds.market is not None and with_features:
                mk = ds.market.reindex(tr["signal_date"])[MARKET_COLS].reset_index(drop=True)
                tr = pd.concat([tr, mk], axis=1)
        out[key] = {"trades": tr, "skipped_gap": r["skipped_gap"], "pending": r["pending"]}
    return out


def _acc(r: dict, tr: pd.DataFrame, sk: int, pe: int) -> None:
    r["parts"].append(tr)
    r["skipped_gap"] += sk
    r["pending"] += pe


def closes_map(ds: Dataset) -> dict[str, pd.Series]:
    return {s: df["close"] for s, df in ds.bars.items()}
