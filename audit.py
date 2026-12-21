"""Sensitivity and reproducibility checks. Same arguments as the weekly runner."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import clock as c


def omissions(scores, points):
    """Remove one input from just the three-month reading. Hold reference history fixed."""
    shifted = {str(month): [] for month in points.index}
    for block, is_growth, minimum, axis in (
        (scores.iloc[:, :c.SPLIT], True, 6, "x"),
        (scores.iloc[:, c.SPLIT:], False, 3, "y"),
    ):
        base = c.average(block, is_growth, minimum)
        trial = pd.DataFrame({sid: c.average(block.drop(columns=sid), is_growth, minimum - 1)
                              for sid in block.columns})
        # A lagged release can contribute to the smoothed reading through
        # either of the earlier months even if its newest value is absent.
        used = block.notna().rolling(3).sum().gt(0)
        for month in points.index:
            past = base.loc[:month - 1].dropna().to_numpy(copy=True)
            past.sort()
            v = trial.loc[month].to_numpy()
            left, right = np.searchsorted(past, v), np.searchsorted(past, v, side="right")
            ranks = (left + right) * 50. / len(past)
            for sid, alt in zip(block.columns, ranks):
                if not used.at[month, sid]:
                    continue
                if not np.isfinite(trial.at[month, sid]):
                    raise ValueError(f"Could not test {sid} at {month}")
                if c.band(round(alt, 4)) != c.band(points.at[month, axis]):
                    shifted[str(month)].append([sid, round(float(alt), 4)])
    return shifted


def run(directory="data", output="output/audit.json"):
    data = json.loads(Path(output).with_name("clock.json").read_text())
    last = pd.Period(data["latest_month"], freq="M")
    values, scores = c.components(directory, last)
    points = c.positions(scores)
    assert len(points) == len(data["series"])
    for m, p in zip(points.index, data["series"]):
        assert str(m) == p["m"] and p["z"] == c.classify(*points.loc[m])
        assert p["v"] == c.numbers(values.loc[m], 3) and p["r"] == c.numbers(scores.loc[m], 1)
    # Re-run with later observations physically absent. Revised vintages can
    # still alter earlier values on future downloads.
    for stop in ("1983-07", "2001-09", "2020-03"):
        pd.testing.assert_frame_equal(c.positions(c.components(directory, stop)[1]),
                                      points.loc[:stop], check_exact=True)
    changes = omissions(scores, points)
    c.save(output, {"model": data["model"], "latest_month": str(last), "switches": changes})
    print("Inputs changing the latest zone when omitted", changes[str(last)])


if __name__ == "__main__":
    run(*sys.argv[1:])
