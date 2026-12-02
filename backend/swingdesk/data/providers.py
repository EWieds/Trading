"""Pluggable market-data providers + parquet cache.

All providers return daily bars indexed by tz-naive date with columns
open, high, low, close, volume (split- and dividend-adjusted).
"""
from __future__ import annotations

import abc
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import swingdesk_home
from ..logging_setup import get_logger

log = get_logger("data")
COLS = ["open", "high", "low", "close", "volume"]


def yahoo_symbol(sym: str) -> str:
    return sym.replace(".", "-")


class DataProvider(abc.ABC):
    name: str = "base"

    @abc.abstractmethod
    def daily_bars(self, symbols: list[str], start: str, end: str | None = None) -> dict[str, pd.DataFrame]:
        ...

    def earnings_dates(self, symbol: str) -> list[date]:
        return []


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=COLS)
    df = df.rename(columns=str.lower)
    df = df[[c for c in COLS if c in df.columns]].copy()
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    df.index = df.index.normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["open", "high", "low", "close"])
    df = df[(df["close"] > 0) & (df["open"] > 0)]
    # repair occasional bad prints: high/low must bracket open/close
    df["high"] = df[["high", "open", "close"]].max(axis=1)
    df["low"] = df[["low", "open", "close"]].min(axis=1)
    df["volume"] = df["volume"].fillna(0).astype(float)
    return df.astype(float)


class YFinanceProvider(DataProvider):
    name = "yfinance"

    def daily_bars(self, symbols, start, end=None):
        import yfinance as yf

        out: dict[str, pd.DataFrame] = {}
        ysyms = {yahoo_symbol(s): s for s in symbols}
        chunks = [list(ysyms)[i:i + 50] for i in range(0, len(ysyms), 50)]
        for chunk in chunks:
            for attempt in range(3):
                try:
                    raw = yf.download(chunk, start=start, end=end, auto_adjust=True, progress=False,
                                      group_by="ticker", threads=True)
                    break
                except Exception as e:  # pragma: no cover - network
                    log.warning(f"yfinance download failed ({e}); retry {attempt + 1}")
                    time.sleep(2 * (attempt + 1))
            else:
                continue
            for ys in chunk:
                try:
                    sub = raw[ys] if isinstance(raw.columns, pd.MultiIndex) else raw
                except KeyError:
                    continue
                df = _clean(sub)
                if len(df):
                    out[ysyms[ys]] = df
        return out

    def earnings_dates(self, symbol):
        import yfinance as yf

        try:
            ed = yf.Ticker(yahoo_symbol(symbol)).get_earnings_dates(limit=12)
            if ed is None or ed.empty:
                return []
            return sorted({pd.Timestamp(x).tz_localize(None).date() if pd.Timestamp(x).tzinfo else pd.Timestamp(x).date()
                           for x in ed.index})
        except Exception as e:  # pragma: no cover - network
            log.warning(f"earnings lookup failed for {symbol}: {e}")
            return []


class AlpacaDataProvider(DataProvider):
    """Alpaca market data v2 (daily bars, all adjustments)."""
    name = "alpaca"
    BASE = "https://data.alpaca.markets/v2/stocks/bars"

    def __init__(self, key_id: str | None = None, secret: str | None = None, feed: str | None = None):
        self.key_id = key_id or os.environ.get("ALPACA_PAPER_KEY_ID") or ""
        self.secret = secret or os.environ.get("ALPACA_PAPER_SECRET_KEY") or ""
        self.feed = feed or os.environ.get("ALPACA_DATA_FEED", "iex")
        if os.environ.get("SWINGDESK_PROXY_CREDENTIALS") and not self.key_id:
            self.key_id, self.secret = "proxy-injected", "proxy-injected"

    @property
    def available(self) -> bool:
        return bool(self.key_id and self.secret)

    def daily_bars(self, symbols, start, end=None):
        import httpx

        if not self.available:
            raise RuntimeError("Alpaca data credentials not configured")
        headers = {"APCA-API-KEY-ID": self.key_id, "APCA-API-SECRET-KEY": self.secret}
        out: dict[str, list] = {}
        for i in range(0, len(symbols), 100):
            chunk = symbols[i:i + 100]
            params = {"symbols": ",".join(chunk), "timeframe": "1Day", "start": start, "adjustment": "all",
                      "limit": 10000, "feed": self.feed}
            if end:
                params["end"] = end
            token = None
            while True:
                if token:
                    params["page_token"] = token
                r = httpx.get(self.BASE, params=params, headers=headers, timeout=30)
                r.raise_for_status()
                j = r.json()
                for sym, bars in (j.get("bars") or {}).items():
                    out.setdefault(sym, []).extend(bars)
                token = j.get("next_page_token")
                if not token:
                    break
        res = {}
        for sym, bars in out.items():
            df = pd.DataFrame(bars).rename(columns={"t": "date", "o": "open", "h": "high", "l": "low",
                                                    "c": "close", "v": "volume"})
            df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
            res[sym] = _clean(df.set_index("date"))
        return res


class ParquetCache:
    """One parquet file per symbol under $SWINGDESK_HOME/cache/bars."""

    def __init__(self, root: Path | None = None):
        self.root = root or (swingdesk_home() / "cache" / "bars")
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, symbol: str) -> Path:
        return self.root / f"{symbol.replace('^', '_').replace('/', '_')}.parquet"

    def load(self, symbol: str) -> pd.DataFrame | None:
        p = self.path(symbol)
        if not p.exists():
            return None
        return pd.read_parquet(p)

    def save(self, symbol: str, df: pd.DataFrame) -> None:
        df.to_parquet(self.path(symbol))

    def symbols(self) -> list[str]:
        return sorted(p.stem.replace("_", "^", 1) if p.stem.startswith("_") else p.stem for p in self.root.glob("*.parquet"))

    def age_days(self, symbol: str) -> float:
        p = self.path(symbol)
        if not p.exists():
            return float("inf")
        return (time.time() - p.stat().st_mtime) / 86400


def get_provider(name: str) -> DataProvider:
    if name == "alpaca":
        return AlpacaDataProvider()
    return YFinanceProvider()


class MarketData:
    """Facade: cached daily bars with provider fallback."""

    def __init__(self, provider: str = "yfinance", cache: ParquetCache | None = None):
        self.cache = cache or ParquetCache()
        primary = get_provider(provider)
        fallback = get_provider("yfinance" if provider == "alpaca" else "alpaca")
        self.providers = [primary, fallback]

    def fetch(self, symbols: list[str], start: str, refresh: bool = False,
              end: str | None = None) -> dict[str, pd.DataFrame]:
        """Cached bars; `refresh=True` re-downloads the full history.

        Full re-download (not append) because adjusted prices are restated
        after every dividend/split; appending would mix adjustment bases.
        """
        result: dict[str, pd.DataFrame] = {}
        need: list[str] = []
        for s in symbols:
            df = None if refresh else self.cache.load(s)
            if df is not None and len(df):
                result[s] = df
            else:
                need.append(s)
        if need:
            got: dict[str, pd.DataFrame] = {}
            for prov in self.providers:
                remaining = [s for s in need if s not in got]
                if not remaining:
                    break
                if isinstance(prov, AlpacaDataProvider) and not prov.available:
                    continue
                try:
                    got.update(prov.daily_bars(remaining, start, end))
                except Exception as e:
                    log.warning(f"provider {prov.name} failed: {e}")
            for s, df in got.items():
                self.cache.save(s, df)
                result[s] = df
            missing = [s for s in need if s not in got]
            if missing:
                log.info(f"no data for {len(missing)} symbols (delisted or unknown)", extra={"data": {"sample": missing[:20]}})
        return result

    def load_cached(self, symbols: list[str]) -> dict[str, pd.DataFrame]:
        out = {}
        for s in symbols:
            df = self.cache.load(s)
            if df is not None and len(df):
                out[s] = df
        return out


def synthetic_bars(symbol: str, start: str = "2015-01-01", end: str | None = None, seed: int | None = None,
                   drift: float = 0.0003, vol: float = 0.018) -> pd.DataFrame:
    """Deterministic synthetic OHLCV (demo mode and tests). Not market data."""
    rng = np.random.default_rng(seed if seed is not None else abs(hash(symbol)) % (2**32))
    idx = pd.bdate_range(start, end or pd.Timestamp.today().normalize())
    n = len(idx)
    regime = np.sin(np.linspace(0, 6 * np.pi, n)) * 0.0006
    rets = rng.standard_t(4, n) * vol / np.sqrt(2) + drift + regime
    close = 50 * np.exp(np.cumsum(rets))
    gap = rng.normal(0, vol * 0.35, n)
    open_ = np.r_[close[0], close[:-1]] * np.exp(gap)
    rng_hi = np.abs(rng.normal(0, vol * 0.6, n))
    rng_lo = np.abs(rng.normal(0, vol * 0.6, n))
    high = np.maximum(open_, close) * np.exp(rng_hi)
    low = np.minimum(open_, close) * np.exp(-rng_lo)
    volume = rng.lognormal(15, 0.4, n) * (1 + 3 * np.abs(rets) / vol * 0.2)
    return pd.DataFrame({"open": open_, "high": high, "low": low, "close": close, "volume": volume}, index=idx)
