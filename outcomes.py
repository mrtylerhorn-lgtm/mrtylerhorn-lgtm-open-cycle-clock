"""Descriptive U.S. stock outcomes, conditioned on the clock's monthly readings.

For a reading in t, reserve t+1 for publication. The first return is t+2.
Successive windows overlap. Spell counts describe how often the clock entered
a group, not how many statistically independent observations it supplies.
Only summary statistics leave this module.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HORIZONS = (3, 6, 12)
CELLS = tuple(f"{i}{g}" for i in range(3) for g in range(3))
SAMPLES = {"all": None, "2000": pd.Period("2000-01", freq="M")}


def _check_months(index: pd.Index, label: str) -> None:
    if not isinstance(index, pd.PeriodIndex) or index.freqstr != "M":
        raise ValueError(f"{label} must use a monthly PeriodIndex")
    if not index.is_unique or index.hasnans:
        raise ValueError(f"{label} month is duplicated or missing")


def _windows(market, dates, h):
    # Reindex by *calendar* month. Positional shifts could silently bridge a
    # missing month, align a stale reading, or count an unfinished interval.
    panel = np.stack([
        market.reindex(dates + offset).to_numpy(dtype=float, na_value=np.nan)
        for offset in range(2, h + 2)
    ], axis=1)
    complete = np.isfinite(panel).all(axis=(1, 2))
    panel[~complete] = np.nan
    stock = np.cumprod(1 + panel[:, :, 0], axis=1)
    cash = np.prod(1 + panel[:, :, 1], axis=1)
    # The initial dollar is a potential peak even if the first month is down.
    peaks = np.maximum.accumulate(np.maximum(1.0, stock), axis=1)
    # Tolerate floating-point noise at exact ties and the 10% boundary.
    fell = (stock / peaks <= 0.9 + 1e-12).any(axis=1)
    return complete, stock[:, -1] - 1, cash - 1, fell


def _pct(x):
    return round(float(x) * 100, 2)


def _summary(dates, mask, future, windows):
    complete, returns, cash, fell = windows
    selected = mask & complete
    values = returns[selected]
    # A spell is a consecutive run in the group with at least one measured
    # outcome. Absent readings interrupt spells. Missing market data alone do not.
    members = dates[mask].asi8
    runs = np.cumsum(np.diff(members, prepend=0) != 1)
    spells = len(np.unique(runs[complete[mask]]))

    # Transition counts use the reading at t+h even when returns through
    # t+h+1 are unavailable. Their denominator is deliberately separate.
    counts = future[mask].value_counts()
    next_counts = {key: int(counts.get(key, 0)) for key in CELLS}
    results = {
        "n": len(values), "spells": spells,
        "next": next_counts, "nextN": sum(next_counts.values()),
    }
    if not len(values):
        results.update(dict.fromkeys(
            ("p10", "median", "p90", "mean", "positive", "beatCash", "drawdown")
        ))
    else:
        low, median, high = np.quantile(values, (0.1, 0.5, 0.9))
        results.update(
            p10=_pct(low), median=_pct(median), p90=_pct(high),
            mean=_pct(values.mean()),
            positive=_pct((values > 1e-12).mean()),
            beatCash=_pct((values - cash[selected] > 1e-12).mean()),
            drawdown=_pct(fell[selected].mean()),
        )
    return results


def compute(market: pd.DataFrame, zones: pd.Series) -> dict:
    """Return summaries by reading sample, horizon in months, and clock group.

    Inputs use monthly PeriodIndexes and decimal mkt/rf total returns. The
    output uses percentages (11.4 is +11.4%) and null for unavailable rates.
    Tables in each sample group by all readings, inflation row and named cell.
    """
    _check_months(market.index, "market")
    _check_months(zones.index, "zones")
    market = market[["mkt", "rf"]].astype(float)
    if (market < -1).any().any():
        raise ValueError("Invalid monthly return below -100%")
    zones = zones.dropna().sort_index()
    if not zones.isin(CELLS).all():
        raise ValueError("Unknown clock zone")
    dates = zones.index
    groups = {"all": np.ones(len(zones), dtype=bool)}
    for row in range(3):
        groups[f"row{row}"] = zones.isin([key for key in CELLS if key.startswith(str(row))]).to_numpy(dtype=bool)
    groups.update({key: zones.eq(key).to_numpy(dtype=bool) for key in CELLS})

    result = {sample: {} for sample in SAMPLES}
    for horizon in HORIZONS:
        windows = _windows(market, dates, horizon)
        future = zones.reindex(dates + horizon)
        for sample, start in SAMPLES.items():
            keep = dates >= start if start is not None else groups["all"]
            result[sample][str(horizon)] = {
                key: _summary(dates, mask & keep, future, windows)
                for key, mask in groups.items()
            }
    return result
