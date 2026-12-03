"""Historical earnings announcements with EPS surprise (yfinance), cached per symbol.

Point-in-time rule: an announcement's information is first tradable on its
*reaction day*: the same session if released before the open (timestamp before
09:30 ET), otherwise the next session. Strategies may only use an event from
the close of its reaction day onward.
"""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from ..config import swingdesk_home
from ..logging_setup import get_logger
from .providers import yahoo_symbol

log = get_logger("earnings")


def cache_dir():
    d = swingdesk_home() / "cache" / "earnings"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fetch_earnings(symbols: list[str], refresh: bool = False, pause: float = 0.3) -> dict[str, int]:
    import yfinance as yf

    got = {}
    for i, sym in enumerate(symbols):
        p = cache_dir() / f"{sym}.parquet"
        if p.exists() and not refresh:
            continue
        for attempt in range(3):
            try:
                ed = yf.Ticker(yahoo_symbol(sym)).get_earnings_dates(limit=100)
                break
            except Exception as e:  # pragma: no cover - network
                ed = None
                time.sleep(2 * (attempt + 1))
                log.warning(f"earnings fetch failed for {sym}: {e}")
        if ed is None or ed.empty:
            pd.DataFrame(columns=["ts", "eps_est", "eps_rep", "surprise_pct"]).to_parquet(p)
            continue
        idx = pd.to_datetime(ed.index)
        ts = idx.tz_convert("America/New_York").tz_localize(None) if idx.tz is not None else idx
        df = pd.DataFrame({"ts": ts, "eps_est": ed.get("EPS Estimate"), "eps_rep": ed.get("Reported EPS"),
                           "surprise_pct": ed.get("Surprise(%)")}).reset_index(drop=True)
        df.to_parquet(p)
        got[sym] = len(df)
        if i % 50 == 0:
            log.info(f"earnings {i}/{len(symbols)}")
        time.sleep(pause)
    return got


def load_events(sym: str, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Announcements with a known surprise, mapped to their reaction trading day on `calendar`."""
    p = cache_dir() / f"{sym}.parquet"
    if not p.exists():
        return pd.DataFrame(columns=["reaction_date", "surprise"])
    df = pd.read_parquet(p).dropna(subset=["surprise_pct"])
    if df.empty:
        return pd.DataFrame(columns=["reaction_date", "surprise"])
    ts = pd.to_datetime(df["ts"])
    before_open = (ts.dt.hour + ts.dt.minute / 60.0) < 9.5
    day = ts.dt.normalize() + pd.to_timedelta(np.where(before_open, 0, 1), unit="D")
    pos = calendar.searchsorted(day.to_numpy())
    ok = pos < len(calendar)
    out = pd.DataFrame({"reaction_date": calendar[pos[ok]], "surprise": df["surprise_pct"].to_numpy()[ok] / 100.0})
    return out.drop_duplicates("reaction_date", keep="first").sort_values("reaction_date").reset_index(drop=True)


def available_symbols() -> list[str]:
    return sorted(p.stem for p in cache_dir().glob("*.parquet"))


def refresh_recent(symbols: list[str], lookback_days: int = 4) -> list[str]:
    """Re-download only symbols with a scheduled/recorded report in the last few days (cheap daily update)."""
    now = pd.Timestamp.now().normalize()
    todo = []
    for sym in symbols:
        p = cache_dir() / f"{sym}.parquet"
        if not p.exists():
            todo.append(sym)
            continue
        ts = pd.to_datetime(pd.read_parquet(p)["ts"])
        if ((ts >= now - pd.Timedelta(days=lookback_days)) & (ts <= now + pd.Timedelta(days=1))).any():
            todo.append(sym)
    if todo:
        fetch_earnings(todo, refresh=True, pause=0.2)
    return todo
