"""Point-in-time company fundamentals from SEC EDGAR XBRL "frames".

A frame returns one value per company for one calendar-aligned period. We use:
  * annual duration frames (CY2009..): net income, diluted EPS, operating income, gross profit, revenue;
  * quarterly instant frames (CY2009Q1I..): stockholders' equity, total assets, shares outstanding.

Availability lag (no lookahead): an annual figure is usable 90 days after its fiscal period end
(10-K deadline 60-90 days); a balance-sheet instant 60 days after its date (10-Q deadline 40-45
days); the cover-page share count 10 days after its as-of date.
Limitations (disclosed): frames report the LAST-filed value, so later restatements leak in;
companies are mapped to tickers by CIK from the S&P 500 constituent tables, so removed members
without a CIK there have no fundamentals.
"""
from __future__ import annotations

import json
import time
from datetime import date

import httpx
import numpy as np
import pandas as pd

from ..config import swingdesk_home
from ..logging_setup import get_logger

log = get_logger("fundamentals")
UA = {"User-Agent": "SwingDesk personal research tool (non-commercial)", "Accept-Encoding": "gzip, deflate"}
ANNUAL = {"net_income": ("us-gaap", "NetIncomeLoss", "USD"),
          "eps_diluted": ("us-gaap", "EarningsPerShareDiluted", "USD-per-shares"),
          "op_income": ("us-gaap", "OperatingIncomeLoss", "USD"),
          "gross_profit": ("us-gaap", "GrossProfit", "USD"),
          "revenue": ("us-gaap", "Revenues", "USD"),
          "revenue2": ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax", "USD")}
INSTANT = {"equity": ("us-gaap", "StockholdersEquity", "USD"),
           "assets": ("us-gaap", "Assets", "USD"),
           "shares": ("dei", "EntityCommonStockSharesOutstanding", "shares")}
LAG_DAYS = {"annual": 90, "instant": 60, "shares": 10}


def cache_dir():
    d = swingdesk_home() / "cache" / "sec"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _get(url: str) -> dict | None:
    for attempt in range(4):
        try:
            r = httpx.get(url, headers=UA, timeout=60)
            if r.status_code == 404:
                return None
            if r.status_code == 200:
                return r.json()
        except httpx.TransportError:
            pass
        time.sleep(1.5 * (attempt + 1))
    return None


def fetch_frames(first_year: int = 2009, refresh: bool = False) -> int:
    """Download frames into one parquet per metric. ~350 small requests (SEC limit is 10/s)."""
    today = date.today()
    n = 0
    for key, (tax, concept, unit) in ANNUAL.items():
        p = cache_dir() / f"annual_{key}.parquet"
        if p.exists() and not refresh:
            continue
        rows = []
        for y in range(first_year, today.year):
            j = _get(f"https://data.sec.gov/api/xbrl/frames/{tax}/{concept}/{unit}/CY{y}.json")
            n += 1
            for d in (j or {}).get("data", []):
                rows.append((d["cik"], d.get("start"), d["end"], d["val"], d.get("accn")))
            time.sleep(0.15)
        pd.DataFrame(rows, columns=["cik", "start", "end", "val", "accn"]).to_parquet(p)
        log.info(f"sec annual {key}: {len(rows)} facts")
    for key, (tax, concept, unit) in INSTANT.items():
        p = cache_dir() / f"instant_{key}.parquet"
        if p.exists() and not refresh:
            continue
        rows = []
        for y in range(first_year, today.year + 1):
            for q in range(1, 5):
                if date(y, 3 * q, 1) > today:
                    break
                j = _get(f"https://data.sec.gov/api/xbrl/frames/{tax}/{concept}/{unit}/CY{y}Q{q}I.json")
                n += 1
                for d in (j or {}).get("data", []):
                    rows.append((d["cik"], d["end"], d["val"], d.get("accn")))
                time.sleep(0.15)
        pd.DataFrame(rows, columns=["cik", "end", "val", "accn"]).to_parquet(p)
        log.info(f"sec instant {key}: {len(rows)} facts")
    return n


def split_dir():
    d = swingdesk_home() / "cache" / "splits"
    d.mkdir(parents=True, exist_ok=True)
    return d


def fetch_split_info(symbols: list[str], start: str = "2004-01-01", refresh: bool = False) -> int:
    """Split-adjusted (NOT dividend-adjusted) closes + split events, needed for correct market caps."""
    import yfinance as yf

    from .providers import yahoo_symbol
    todo = [s for s in symbols if refresh or not (split_dir() / f"{s}.parquet").exists()]
    n = 0
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        ys = {yahoo_symbol(s): s for s in chunk}
        raw = yf.download(list(ys), start=start, auto_adjust=False, actions=True, progress=False, group_by="ticker",
                          threads=True)
        for y, sym in ys.items():
            try:
                sub = raw[y] if isinstance(raw.columns, pd.MultiIndex) else raw
            except KeyError:
                continue
            sub = sub.dropna(subset=["Close"])
            if sub.empty:
                continue
            idx = pd.to_datetime(sub.index)
            idx = idx.tz_localize(None) if idx.tz is not None else idx
            out = pd.DataFrame({"close_split_adj": sub["Close"].to_numpy(dtype=float),
                                "split": sub.get("Stock Splits", pd.Series(0, index=sub.index)).fillna(0).to_numpy(dtype=float)},
                               index=idx.normalize())
            out.to_parquet(split_dir() / f"{sym}.parquet")
            n += 1
        time.sleep(1)
    return n


def _split_info(sym: str) -> pd.DataFrame | None:
    p = split_dir() / f"{sym}.parquet"
    return pd.read_parquet(p) if p.exists() else None


def cik_map() -> dict[str, int]:
    from .universe import REF
    out: dict[str, int] = {}
    for f in ("sp500_constituents_2026-08.csv", "sp500_constituents_2026-12.csv"):
        df = pd.read_csv(REF / f)
        for s, c in zip(df["Symbol"], df["CIK"]):
            if pd.notna(c):
                out[str(s).strip().upper()] = int(c)
    return out


def _series(kind: str, key: str, cik: int, lag: int) -> pd.Series:
    """Value indexed by the date it became available (end + lag)."""
    df = _frames(kind, key)
    sub = df[df["cik"] == cik]
    if sub.empty:
        return pd.Series(dtype=float)
    avail = pd.to_datetime(sub["end"]) + pd.Timedelta(days=lag)
    s = pd.Series(sub["val"].to_numpy(dtype=float), index=avail).sort_index()
    return s[~s.index.duplicated(keep="last")]


_cache: dict[str, pd.DataFrame] = {}


def _frames(kind: str, key: str) -> pd.DataFrame:
    k = f"{kind}_{key}"
    if k not in _cache:
        p = cache_dir() / f"{k}.parquet"
        _cache[k] = pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=["cik", "end", "val"])
    return _cache[k]


def fundamentals_panel(symbols: list[str], calendar: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """Per symbol: daily (forward-filled, point-in-time) fundamentals on `calendar`."""
    ciks = cik_map()
    out = {}
    for sym in symbols:
        cik = ciks.get(sym)
        if cik is None:
            continue
        cols = {}
        for key in ANNUAL:
            cols[key] = _series("annual", key, cik, LAG_DAYS["annual"])
        cols["equity"] = _series("instant", "equity", cik, LAG_DAYS["instant"])
        cols["assets"] = _series("instant", "assets", cik, LAG_DAYS["instant"])
        cols.pop("eps_diluted", None)
        si = _split_info(sym)
        if si is None:
            continue
        # shares on TODAY's split basis: reported count x product of all splits after its as-of date
        sh = _frames("instant", "shares")
        sh = sh[sh["cik"] == cik]
        if len(sh):
            ends = pd.to_datetime(sh["end"])
            spl = si["split"][si["split"] > 0]
            factor = np.array([float(np.prod(spl[spl.index > e].to_numpy())) if len(spl) else 1.0 for e in ends])
            avail = ends + pd.Timedelta(days=LAG_DAYS["shares"])
            shs = pd.Series(sh["val"].to_numpy(dtype=float) * factor, index=avail).sort_index()
            cols["shares_today_basis"] = shs[~shs.index.duplicated(keep="last")]
        else:
            cols["shares_today_basis"] = pd.Series(dtype=float)
        if all(len(v) == 0 for v in cols.values()):
            continue
        df = pd.DataFrame({k: v.reindex(calendar.union(v.index)).ffill().reindex(calendar) for k, v in cols.items()})
        df["revenue"] = df["revenue"].fillna(df.pop("revenue2"))
        # market cap = split-adjusted (not dividend-adjusted) close x shares on today's split basis
        df["mcap"] = si["close_split_adj"].reindex(calendar) * df["shares_today_basis"]
        out[sym] = df
    return out


def value_quality_scores(fund: dict[str, pd.DataFrame], closes: dict[str, pd.Series] | None = None) -> dict[str, pd.DataFrame]:
    """Raw factor values per symbol per day: earnings yield, book-to-market, profitability, ROE.
    Valuation ratios use net income / equity over a split-consistent market cap (never EPS over
    adjusted prices, whose basis changes with later splits and dividends)."""
    out = {}
    for sym, f in fund.items():
        mcap = f["mcap"].where(f["mcap"] > 0)
        g = pd.DataFrame(index=f.index)
        g["earnings_yield"] = f["net_income"] / mcap
        g["book_to_market"] = f["equity"] / mcap
        prof = f["gross_profit"].fillna(f["op_income"])
        g["profitability"] = prof / f["assets"]
        g["roe"] = f["net_income"] / f["equity"].where(f["equity"] > 0)
        g = g.replace([np.inf, -np.inf], np.nan)
        out[sym] = g
    return out


def coverage(fund: dict[str, pd.DataFrame]) -> dict:
    return {"symbols_with_fundamentals": len(fund)}


def dump_meta() -> str:
    return json.dumps({k: str(v) for k, v in LAG_DAYS.items()})
