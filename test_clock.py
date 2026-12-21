"""Offline checks for the clock. Uses the checked-in FRED inputs and synthetic returns."""
import contextlib
import io
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

import clock
from audit import omissions


DATA = Path(__file__).resolve().parent / "data"


def observations(sid, dates, values):
    """Exercise load_fred without writing fixtures into the source directory."""
    raw = pd.DataFrame({sid: values}, index=pd.to_datetime(dates))
    with patch.object(pd, "read_csv", return_value=raw):
        return clock.load_fred(DATA, sid)


class ClockTests(unittest.TestCase):
    def test_sensitivity_includes_earlier_months_in_the_window(self):
        months = pd.period_range("1964-01", "1973-01", freq="M")
        scores = pd.DataFrame(50., index=months, columns=[s[0] for s in clock.SPECS])
        # The January sales observation is unavailable. December still matters.
        scores.loc["1972-12", "CMRMTSPL"] = 83.
        scores.loc["1973-01", "CMRMTSPL"] = np.nan
        points = clock.positions(scores)
        self.assertGreater(points.loc["1973-01", "x"], 95.)
        alt = dict(omissions(scores, points)["1973-01"])
        self.assertAlmostEqual(alt["CMRMTSPL"], 50 * 105 / 106, places=4)

    def test_ranks_ignore_missing_values_and_share_ties(self):
        values = pd.Series([3, np.nan, 1, 1, np.nan, 2, 4, 0])
        expected = [np.nan, np.nan, np.nan, 25, np.nan, 66.6667, 100, 0]
        np.testing.assert_allclose(clock.rank(values, 2), expected, equal_nan=True)

    def test_calendar_holes_affect_every_required_observation(self):
        dates = pd.date_range("2000-01", periods=44, freq="MS")
        hole = 20
        raw = observations("CPIAUCSL", dates.delete(hole), np.arange(43) + 100.)
        self.assertTrue(pd.isna(raw.iloc[hole]))
        for kind, missing in [("annual", [0, 12]), ("rate", [0, 12]),
                              ("pressure", [0, 6, 12, 18]), ("survey", [0, 1, 2]),
                              ("homes", [0, 1, 2, 12, 13, 14])]:
            with self.subTest(kind=kind):
                values = clock.transform(raw, kind, 0).iloc[hole:]
                self.assertEqual(np.flatnonzero(values.isna()).tolist(), missing)

    def test_late_sales_release_keeps_final_observation(self):
        months = pd.period_range("2022-09", periods=13, freq="M")
        values = pd.Series(np.arange(100., 113.), index=months)
        delayed = clock.transform(values, "annual", 1).dropna()
        self.assertEqual(delayed.index.tolist(), [pd.Period("2023-10", "M")])
        self.assertAlmostEqual(delayed.iloc[0], 12)
        lags = {sid for sid, _, _, _, delay, _ in clock.SPECS if delay}
        self.assertEqual(lags, {"CMRMTSPL", "W875RX1"})

    def test_pressure_is_the_change_in_annual_percentage_points(self):
        months = pd.period_range("2021-01", periods=19, freq="M")
        prices = pd.Series(100., index=months)
        prices.iloc[6], prices.iloc[12], prices.iloc[18] = 110, 105, 121
        pressure = clock.transform(prices, "pressure", 0)
        self.assertTrue(pressure.iloc[:-1].isna().all())
        self.assertAlmostEqual(pressure.iloc[-1], 10 - 5)

    def test_claims_require_all_saturdays_even_at_the_edges(self):
        # January has five Saturdays. February lacks one week and March
        # ends before its final report. Neither has a valid monthly mean.
        dates = pd.date_range("2021-01-02", "2021-03-20", freq="W-SAT")
        claims = observations("ICSA", dates.delete(6), np.arange(len(dates) - 1) + 100)
        np.testing.assert_allclose(claims, [102, np.nan, np.nan], equal_nan=True)
        partial = observations("ICSA", dates[1:9], [100] * 8)
        np.testing.assert_allclose(partial, [np.nan, 100], equal_nan=True)
        with self.assertRaises(ValueError):
            observations("ICSA", ["2021-01-01"], [100])

    def test_duplicates_and_reversed_dates_fail(self):
        for dates in (["2020-01-01"] * 2, ["2020-02-01", "2020-01-01"]):
            with self.assertRaises(ValueError):
                observations("PAYEMS", dates, [1, 2])

    def test_market_percentages_and_invalid_cache(self):
        def load(rows):
            table = pd.DataFrame(rows, columns=["ym", "mkt", "rf"])
            with patch.object(pd, "read_csv", return_value=table):
                return clock.load_market(DATA)

        jan, feb = ("201001", 5., .1), ("201002", -2., .2)
        market = load([jan, feb])
        np.testing.assert_allclose(market.to_numpy(), [[.05, .001], [-.02, .002]])
        for rows in ([], [jan, jan], [feb, jan], [jan, ("201003", 1, 0)],
                     [("201001", -99.99, 0)], [("201001", 2, -999)],
                     [("201001", np.nan, 0)], [("201001", 2, np.inf)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                load(rows)

    def test_factory_survey_shares_one_weight(self):
        months = pd.period_range("1990-01", periods=61, freq="M")
        columns = [row[0] for row in clock.SPECS[:clock.SPLIT]]
        scores = pd.DataFrame(50., index=months, columns=columns)
        # Seven ordinary indicators at 44 and two survey answers at 92
        # produce 50 with half weights, above 50 with equal weights.
        scores.iloc[-1, :7] = 44
        scores.iloc[-1, 7:] = 92
        self.assertEqual(clock.hand(scores, True, 6, smooth=1).iloc[-1], 50)

    def test_insufficient_breadth_excludes_all_three_smoothed_months(self):
        months = pd.period_range("1990-01", periods=72, freq="M")
        for start, stop in [(0, clock.SPLIT), (clock.SPLIT, len(clock.SPECS))]:
            scores = pd.DataFrame(50., index=months, columns=[s[0] for s in clock.SPECS])
            minimum = 6 if start == 0 else 3
            scores.iloc[-6, start + minimum:stop] = np.nan
            scores.iloc[-5, start + minimum - 1:stop] = np.nan
            points = clock.positions(scores)
            self.assertIn(months[-6], points.index)
            self.assertEqual(months[-5:].difference(points.index).tolist(), months[-5:-2].tolist())

    def test_history_is_unchanged_when_later_data_arrive(self):
        cutoff = pd.Period("1999-12", "M")
        values, scores = clock.components(DATA, cutoff)
        later_values, later_scores = clock.components(DATA, pd.Period("2020-12", "M"))
        pd.testing.assert_frame_equal(values, later_values.loc[:cutoff], check_exact=True)
        pd.testing.assert_frame_equal(scores, later_scores.loc[:cutoff], check_exact=True)
        pd.testing.assert_frame_equal(clock.positions(scores),
                                      clock.positions(later_scores).loc[:cutoff], check_exact=True)
        for sid in ("UNRATE", "ICSA"):
            pd.testing.assert_series_equal(scores[sid], clock.rank(-values[sid], 36))

    def test_grid_uses_inflation_row_and_growth_column(self):
        for y, row in [(0, 0), (33.33, 0), (33.34, 1), (66.66, 1), (66.67, 2), (100, 2)]:
            for x, column in [(0, 0), (50, 1), (100, 2)]:
                self.assertEqual(clock.classify(x, y), f"{row}{column}")

    def test_build_uses_closed_months_and_same_zones_for_outcomes(self):
        # A reproducible historical cutoff with synthetic market inputs.
        # Include observations beyond the build date in both data sources.
        now = datetime(2020, 1, 15, tzinfo=timezone.utc)
        dates = pd.period_range(clock.START, "2021-01", freq="M")
        market = pd.DataFrame({"mkt": .01, "rf": 0.}, index=dates)
        with patch.object(clock, "datetime") as dt, patch.object(clock, "save") as save, \
                patch.object(clock, "load_market", return_value=market), \
                contextlib.redirect_stdout(io.StringIO()):
            dt.now.return_value = now
            result = clock.run(DATA)
        save.assert_called_once_with("output/clock.json", result)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["latest_month"], "2019-12")
        self.assertEqual(result["returns_through"], "2019-12")
        series = result["series"]
        self.assertEqual(result["current"], series[-1])
        self.assertEqual([s["m"] for s in series], list(dates[dates.year < 2020].astype(str)))
        for point in series:
            self.assertEqual(point["z"], clock.classify(point["x"], point["y"]))
            self.assertEqual(len(point["v"]), len(clock.SPECS))
            self.assertEqual(len(point["r"]), len(clock.SPECS))
        for horizon, table in result["outcomes"]["all"].items():
            eligible = series[:-(int(horizon) + 1)]
            self.assertEqual(table["all"]["n"], len(eligible))
            for zone in result["zones"]:
                self.assertEqual(table[zone]["n"], sum(p["z"] == zone for p in eligible))


if __name__ == "__main__":
    unittest.main()
