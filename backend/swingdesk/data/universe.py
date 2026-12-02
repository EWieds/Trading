"""Point-in-time S&P 500 universe reconstruction.

Source: Wikipedia "List of S&P 500 companies" — constituents table (two
snapshots: 2026-08 and 2026-12) and the "Selected changes" table from
revision 1368675864 (2026-08-10), the last revision containing it.

Method: start from the 2026-08 constituent set and walk the change log
backwards (undo each addition/removal) to obtain the member set on any date.
Limitations (quantified by `coverage_report`):
  * the change log is "selected" changes, not exhaustive;
  * delisted/acquired members often have no free price history, so they
    silently drop out (residual survivorship bias);
  * reused tickers: if price history starts after the membership period ended,
    the symbol is treated as a different entity and excluded for that period.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd

REF = Path(__file__).parent / "reference"
ANCHOR_DATE = pd.Timestamp("2026-08-10")
LATE_CHANGES_EFFECTIVE = pd.Timestamp("2026-10-01")  # Aug->Dec diff, exact dates unknown


def _norm(t: object) -> str | None:
    if not isinstance(t, str):
        return None
    t = t.strip().upper()
    return t or None


@lru_cache(maxsize=1)
def _load() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    cur = pd.read_csv(REF / "sp500_constituents_2026-12.csv")
    aug = pd.read_csv(REF / "sp500_constituents_2026-08.csv")
    ch = pd.read_csv(REF / "sp500_changes_raw.csv")
    ch["date"] = pd.to_datetime(ch["date"], format="mixed", errors="coerce")
    ch = ch.dropna(subset=["date"])
    ch["added_ticker"] = ch["added_ticker"].map(_norm)
    ch["removed_ticker"] = ch["removed_ticker"].map(_norm)
    return cur, aug, ch


@dataclass
class Universe:
    """Membership intervals per symbol: list of (start, end) with end exclusive."""
    intervals: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]]
    sectors: dict[str, str]
    current: list[str]
    notes: list[str] = field(default_factory=list)

    @property
    def all_symbols(self) -> list[str]:
        return sorted(self.intervals)

    def members_on(self, d: pd.Timestamp) -> set[str]:
        return {s for s, iv in self.intervals.items() if any(a <= d < b for a, b in iv)}

    def is_member(self, symbol: str, d: pd.Timestamp) -> bool:
        return any(a <= d < b for a, b in self.intervals.get(symbol, []))

    def membership_mask(self, symbol: str, index: pd.DatetimeIndex) -> pd.Series:
        m = pd.Series(False, index=index)
        for a, b in self.intervals.get(symbol, []):
            m[(index >= a) & (index < b)] = True
        return m

    def sector(self, symbol: str) -> str:
        return self.sectors.get(symbol, "Unknown")


def build_sp500_pit(start: str = "2004-01-01") -> Universe:
    cur, aug, ch = _load()
    far_future = pd.Timestamp("2100-01-01")
    t0 = pd.Timestamp(start)

    events: list[tuple[pd.Timestamp, str | None, str | None]] = [
        (r.date, _norm(r.added_ticker), _norm(r.removed_ticker)) for r in ch.itertuples() if r.date <= ANCHOR_DATE
    ]
    cur_set = {_norm(s) for s in cur["Symbol"]}
    aug_set = {_norm(s) for s in aug["Symbol"]}
    for s in sorted(cur_set - aug_set):
        events.append((LATE_CHANGES_EFFECTIVE, s, None))
    for s in sorted(aug_set - cur_set):
        events.append((LATE_CHANGES_EFFECTIVE, None, s))

    # Walk backwards from the newest state (current list) through every event.
    events.sort(key=lambda e: e[0], reverse=True)
    members = set(cur_set)
    # intervals built as open "end" markers then closed going back in time
    end_of: dict[str, pd.Timestamp] = {s: far_future for s in members}
    intervals: dict[str, list[tuple[pd.Timestamp, pd.Timestamp]]] = {}
    for d, added, removed in events:
        if d < t0:
            break
        if added and added in members:
            intervals.setdefault(added, []).append((d, end_of.pop(added)))
            members.discard(added)
        if removed and removed not in members:
            members.add(removed)
            end_of[removed] = d
    for s in members:
        intervals.setdefault(s, []).append((t0, end_of.get(s, far_future)))

    sectors: dict[str, str] = {}
    for df in (aug, cur):
        sectors.update(dict(zip(df["Symbol"].map(_norm), df["GICS Sector"])))
    notes = [
        "Point-in-time membership reconstructed from Wikipedia 'Selected changes' (not exhaustive).",
        f"{len(intervals)} symbols were S&P 500 members at some point since {start}.",
        "Changes between 2026-08 and 2026-12 snapshots assigned effective date 2026-10-01 (exact dates unknown).",
    ]
    return Universe(intervals=intervals, sectors=sectors, current=sorted(cur_set), notes=notes)


def coverage_report(univ: Universe, data: dict[str, pd.DataFrame], dates: pd.DatetimeIndex) -> dict:
    """Share of point-in-time members with usable price data, sampled yearly."""
    rows = []
    for d in dates:
        mem = univ.members_on(d)
        have = [s for s in mem if s in data and len(data[s]) and data[s].index.min() <= d <= data[s].index.max()]
        rows.append({"date": str(d.date()), "members": len(mem), "with_data": len(have),
                     "coverage": round(len(have) / max(1, len(mem)), 4)})
    cov = [r["coverage"] for r in rows]
    missing = sorted(s for s in univ.all_symbols if s not in data)
    return {
        "by_year": rows,
        "mean_coverage": round(sum(cov) / max(1, len(cov)), 4),
        "min_coverage": round(min(cov), 4) if cov else None,
        "symbols_without_data": len(missing),
        "symbols_without_data_sample": missing[:40],
        "interpretation": (
            "Members without price data are mostly companies that were acquired, went bankrupt or "
            "were delisted. Their absence biases results upward (survivorship bias), most strongly in "
            "early years where coverage is lowest. Treat early-period results as optimistic."
        ),
    }
