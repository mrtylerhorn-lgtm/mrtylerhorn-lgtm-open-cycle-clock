"""U.S. Market Cycle Clock. All windows use calendar months and prior observations only.

The readings are reconstructions using revised releases. Run fetch_data.py first.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


# Each observation is for month t, except the two slower series that use t−1.
# Changes in unemployment and claims contribute with the opposite sign.
# The factory survey gets one vote even though it has two questions.
SPECS = [
    # FRED id, label, evaluation, sign, delay, subject
    ("INDPRO", "Industrial production", "annual", 1, 0, "Factory, mine and utility output"),
    ("PAYEMS", "Payroll jobs", "annual", 1, 0, "Total nonfarm employment"),
    ("W875RX1", "Real income", "annual", 1, 1, "Inflation-adjusted personal income excluding transfers"),
    ("CMRMTSPL", "Real sales", "annual", 1, 1, "Inflation-adjusted manufacturing and trade sales"),
    ("HOUST", "Housing starts", "homes", 1, 0, "New residential construction"),
    ("UNRATE", "Unemployment rate", "rate", -1, 0, "Civilian unemployment rate"),
    ("ICSA", "Jobless claims", "annual", -1, 0, "Average initial claims across all weeks ending in the month"),
    ("GACDFSA066MSFRBPHI", "Factory activity", "survey", 1, 0, "Philadelphia Fed survey of general business activity"),
    ("NOCDFSA066MSFRBPHI", "Factory orders", "survey", 1, 0, "Philadelphia Fed survey of new orders"),
    ("CPIAUCSL", "Consumer prices", "pressure", 1, 0, "All items, seasonally adjusted"),
    ("CPILFESL", "Core consumer prices", "pressure", 1, 0, "Excludes food and energy, seasonally adjusted"),
    ("PPIACO", "Producer prices", "pressure", 1, 0, "All commodities"),
    ("AHETPI", "Hourly earnings", "pressure", 1, 0, "Private production and nonsupervisory workers"),
    ("WTISPLC", "Crude oil", "annual", 1, 0, "West Texas Intermediate spot price"),
]
SPLIT = 9
NAMES = [
    ["Cool slowdown", "Goldilocks", "Cool boom"],
    ["Soft patch", "Steady state", "Expansion"],
    ["Squeeze", "Price pressure", "Overheating"],
]
ZONES = {f"{r}{c}": {"name": name} for r, row in enumerate(NAMES) for c, name in enumerate(row)}
START = pd.Period("1973-01", "M")
MODEL = "prior-ranks-1"


def load_fred(directory, sid):
    frame = pd.read_csv(Path(directory) / "fred" / (sid + ".csv"), index_col=0, parse_dates=True)
    if list(frame.columns) != [sid] or frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
        raise ValueError("Unexpected time series " + sid)
    s = pd.to_numeric(frame[sid], errors="raise")
    if sid == "ICSA":
        # Include every Saturday of each month, including ones beyond the last
        # available release. A single missing week invalidates the monthly mean.
        if not (s.index.day_of_week == 5).all():
            raise ValueError("Claims must be weekly, ending on Saturdays")
        s = s.reindex(pd.date_range(s.index.min().replace(day=1),
                                    s.index.max() + pd.offsets.MonthEnd(0), freq="W-SAT"))
        by_month = s.resample("MS")
        s = by_month.mean().where(by_month.size() == by_month.count())
    s.index = s.index.to_period("M")
    return s.reindex(pd.period_range(s.index.min(), s.index.max(), freq="M"))


def transform(s, kind, delay):
    if kind == "homes":
        s = s.rolling(3).mean()
    if kind == "survey":
        change = s.rolling(3).mean()
    elif kind == "rate":
        change = s.diff(12)
    elif kind in ("annual", "homes", "pressure"):
        change = 100 * (s / s.shift(12) - 1)
        if kind == "pressure":
            change = change.diff(6)
    else:
        raise ValueError(kind)
    # Move the calendar index, so the newest late release remains usable.
    return change.shift(freq=delay * s.index.freq) if delay else change


def rank(s, minimum):
    """Percent of earlier values below this one, counting ties as halves."""
    exp = s.expanding(min_periods=minimum + 1)
    return (100 * (exp.rank(method="average") - 1) / (exp.count() - 1)).round(4)


def components(directory, until):
    values, scores = {}, {}
    for sid, _, kind, sign, delay, _ in SPECS:
        raw = load_fred(directory, sid)
        v = transform(raw.loc[:until], kind, delay).loc[:until].round(6)
        values[sid] = v
        scores[sid] = rank(sign * v, 36)
    return pd.DataFrame(values), pd.DataFrame(scores)


def average(block, growth, min_count, smooth=3):
    weight = pd.Series(1., index=block.columns)
    if growth:
        weight.loc[weight.index.str.endswith("MSFRBPHI")] = .5
    weighted = block.mul(weight).sum(axis=1) / block.notna().mul(weight).sum(axis=1)
    minimum = np.where((block.index < START) & growth, 5, min_count)
    signal = weighted.where(block.count(axis=1) >= minimum).rolling(smooth).mean()
    return signal.round(6)


def hand(block, growth, min_count, smooth=3):
    return rank(average(block, growth, min_count, smooth), 60)


def positions(scores):
    # A minimum breadth is required in each of the three smoothed months.
    g = hand(scores.iloc[:, :SPLIT], True, 6)
    i = hand(scores.iloc[:, SPLIT:], False, 3)
    return pd.DataFrame({"x": g, "y": i}).loc[START:].dropna()


def band(v):
    return min(2, int(v * 3 / 100))


def classify(x, y):
    return str(band(y)) + str(band(x))


def numbers(row, digits):
    return [None if pd.isna(x) else round(float(x), digits) for x in row]


def load_market(directory):
    frame = pd.read_csv(Path(directory) / "french_monthly.csv", dtype={"ym": str})
    frame.index = pd.PeriodIndex(pd.to_datetime(frame.pop("ym"), format="%Y%m"), freq="M")
    market = frame[["mkt", "rf"]].astype(float)
    if (market.empty or market.index.has_duplicates or not market.index.is_monotonic_increasing
            or len(market) != market.index[-1].ordinal - market.index[0].ordinal + 1
            or not np.isfinite(market.to_numpy()).all() or (market <= -99.99).any().any()):
        raise ValueError("Invalid or incomplete monthly market file")
    return market / 100


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n")


def run(directory="data", output="output/clock.json"):
    from outcomes import compute, compute_monthly

    today = datetime.now(timezone.utc).date()
    until = pd.Period(today, "M") - 1
    values, scores = components(directory, until)
    points = positions(scores)
    if points.empty or points.index[0] != START or not points.index.equals(pd.period_range(START, points.index[-1], freq="M")):
        raise ValueError("The cycle series has a gap or insufficient history")
    last = points.index[-1]
    market = load_market(directory).loc[:until]
    rec = load_fred(directory, "USREC")
    series = []
    for month, point in points.iterrows():
        x, y = float(point.x), float(point.y)
        flag = rec.get(month, np.nan)
        series.append(dict(m=str(month), x=x, y=y, z=classify(x, y),
                           rec=None if pd.isna(flag) else int(flag),
                           v=numbers(values.loc[month], 3), r=numbers(scores.loc[month], 1)))
    cells = pd.Series([p["z"] for p in series], index=points.index)
    inputs = []
    for sid, label, kind, sign, delay, desc in SPECS:
        end = load_fred(directory, sid).last_valid_index()
        inputs.append(dict(id=sid, label=label, kind=kind, sign=sign, delay=delay,
                           desc=desc, asof=str(end)))
    out = dict(model=MODEL, generated=today.isoformat(), latest_month=str(last),
               returns_through=str(market.index[-1]), current=series[-1], zones=ZONES,
               inputs={"growth": inputs[:SPLIT], "inflation": inputs[SPLIT:]},
               outcomes=compute(market, cells), monthly=compute_monthly(market, cells),
               series=series)
    save(output, out)
    print("Market Cycle Clock", series[-1], len(series), "months")
    return out


if __name__ == "__main__":
    run(*sys.argv[1:])
