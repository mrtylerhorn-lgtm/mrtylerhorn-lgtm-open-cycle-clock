import json
import math
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from outcomes import CELLS, HORIZONS, compute, compute_monthly
from tools.check_outputs import validate_outcomes


def market(stock, cash=None, start="2000-01"):
    return pd.DataFrame(
        {"mkt": stock, "rf": cash if cash is not None else 0.0},
        index=pd.period_range(start, periods=len(stock), freq="M"),
    )


def readings(labels, start="2000-01"):
    return pd.Series(labels, index=pd.period_range(start, periods=len(labels), freq="M"))


class TestOutcomes(unittest.TestCase):
    def test_monthly_geometric_rate_and_release_lag(self):
        # January and February readings use only March and April returns.
        # Equal gains and losses average zero but compound to a loss.
        m = market([.6, .3, .1, -.1, .5])
        row = compute_monthly(m, readings(["21", "21"]))["all"]["21"]
        self.assertEqual(row, {"n": 2, "annualized": -5.85, "mean": 0.,
                               "positive": 50., "spells": 1})

    def test_monthly_calendar_gaps_sample_cut_and_runs(self):
        start = "1999-12"
        # The December reading pairs to February 2000, outside the modern
        # reading sample. Missing April data must not pull May forward.
        z = readings(["11", "11", "11", "11", "10", "11", "11"], start)
        m = market([0, 0, .08, .02, .6, 0, -.01, .01], start=start).drop(pd.Period("2000-04"))
        data = compute_monthly(m, z)
        self.assertEqual(data["all"]["11"]["n"], 4)
        modern = data["2000"]
        self.assertEqual(modern["11"]["n"], 3)
        self.assertEqual(modern["11"]["spells"], 2)
        self.assertEqual(modern["11"]["positive"], 66.67)
        self.assertEqual(modern["11"]["mean"], 1.)
        self.assertEqual(modern["row1"]["spells"], 1)
        self.assertEqual(modern["row1"]["n"], 4)
        self.assertEqual(modern["10"]["annualized"], round(100 * (.99 ** 12 - 1), 2))
        self.assertEqual(modern["12"], dict(n=0, spells=0, mean=None, annualized=None, positive=None))

    def test_monthly_total_loss_and_missing_bill(self):
        m = market([0, 0, -1., .1, .2], [0, 0, 0, np.nan, 0])
        result = compute_monthly(m, readings(["00"] * 3))
        self.assertEqual(result["all"]["00"], dict(n=2, spells=1, annualized=-100.,
                                                  mean=-40., positive=50.))
        json.dumps(result, allow_nan=False)

    def test_monthly_publication_checks(self):
        z = readings(["00", "01", "10", "22"] * 4)
        m = market([.01, -.02, .03, .04] * 5)
        clock = dict(returns_through=str(m.index[-1]), outcomes=compute(m, z),
                     monthly=compute_monthly(m, z),
                     series=[{"m": str(t), "z": key} for t, key in z.items()])
        validate_outcomes(clock)
        for field, value in [("n", 5), ("spells", 3), ("annualized", 0.),
                             ("positive", 50.), ("mean", 2.)]:
            with self.subTest(field=field):
                bad = json.loads(json.dumps(clock))
                bad["monthly"]["all"]["00"][field] = value
                with self.assertRaises(ValueError):
                    validate_outcomes(bad)

    def test_buffer_compounding_cash_and_first_month_drawdown(self):
        # Jan and Feb should not affect the outcome of a Jan reading.
        money = market([.2, .7, -.10, .20, 0], [0, 0, .03, .03, .03])
        row = compute(money, readings(["01"]))["all"]["3"]["01"]
        self.assertEqual([row[k] for k in ("mean", "median", "p10", "p90")], [8] * 4)
        self.assertEqual((row["positive"], row["beatCash"], row["drawdown"]), (100, 0, 100))
        self.assertEqual((row["n"], row["spells"], row["nextN"]), (1, 1, 0))

    def test_overlapping_windows_and_equal_run_average(self):
        # Jan, Feb and Mar each get 10% via May. The separate May reading
        # gets -10% via August. Apr belongs to a different zone.
        z = readings(["21", "21", "21", "11", "21"])
        m = market([0., 0., 0., 0., .1, 0., 0., -.1, 0.])
        row = compute(m, z)["all"]["3"]["21"]
        self.assertEqual((row["n"], row["spells"], row["disjoint"]), (4, 2, 2))
        self.assertEqual((row["mean"], row["runMean"]), (5., 0.))
        # Four intervening monthly returns, spanning two different runs,
        # cannot supply two six-month windows sharing no months.
        m = market([.01]*12)
        self.assertEqual(compute(m,z)["all"]["6"]["21"]["disjoint"], 1)
        empty = compute(m,z)["all"]["12"]["21"]
        self.assertEqual((empty["disjoint"], empty["runMean"]), (0, None))

    def test_disjoint_count_and_run_average_at_sample_boundary(self):
        start = "1999-11"
        z = readings(["10"]*8, start)
        m = market([0.,0.,.9,.2]+[.01]*11,start=start)
        table = compute(m,z)
        row = table["2000"]["3"]["10"]
        self.assertEqual((row["n"], row["spells"], row["disjoint"]), (6,1,2))
        self.assertEqual((row["mean"],row["runMean"]), (3.03,3.03))
        clock = dict(returns_through=str(m.index[-1]), outcomes=table,
                     monthly=compute_monthly(m,z),
                     series=[{"m":str(t), "z":key} for t,key in z.items()])
        validate_outcomes(clock)
        for key in ("disjoint","runMean"):
            prior = row[key]
            row[key] += 1
            with self.assertRaises(ValueError):
                validate_outcomes(clock)
            row[key] = prior

    def test_drawdown_from_intermediate_peak_and_ties(self):
        z = readings(["02"])
        row = compute(market([0, 0, .5, -.06, -.05]), z)["all"]["3"]["02"]
        self.assertEqual((row["drawdown"], row["positive"]), (100, 100))
        flat = compute(market([0] * 5), z)["all"]["3"]["02"]
        self.assertEqual((flat["positive"], flat["beatCash"], flat["drawdown"]), (0, 0, 0))

    def test_exact_calendar_windows_and_transitions(self):
        # Jan's stock outcome lacks April. May is the last valid starting
        # reading (Jul-Sep). February lacks a three-month successor.
        m = market([.01] * 9).drop(pd.Period("2000-04"))
        z = readings(["00", "01", None, "11", None, "12", "20", None, "22"])
        table = compute(m, z)["all"]["3"]
        self.assertEqual(table["00"]["n"], 0)
        self.assertEqual(table["00"]["next"]["11"], 1)
        self.assertEqual(table["01"]["nextN"], 0)
        self.assertEqual(table["all"]["n"], 1)
        self.assertEqual(table["11"]["next"]["20"], 1)
        self.assertEqual(table["12"]["next"]["22"], 1)
        self.assertEqual(table["all"]["nextN"], 3)
        self.assertIsNone(table["12"]["drawdown"])

    def test_common_denominator_and_no_invented_observations(self):
        m = market([.02] * 7, [0, 0, np.nan, 0, 0, 0, 0])
        z = readings(["11"] * 4)
        data = compute(m, z)
        self.assertEqual(data["all"]["3"]["11"]["n"], 2)
        self.assertEqual(data["all"]["6"]["11"]["n"], 0)
        self.assertEqual(data["all"]["6"]["11"]["spells"], 0)
        self.assertIsNone(data["all"]["6"]["11"]["mean"])
        self.assertEqual(data["all"]["3"]["11"]["nextN"], 1)
        self.assertEqual(data["all"]["3"]["11"]["median"], 6.12)
        json.dumps(data, allow_nan=False)

    def test_spells_and_sample_cut_on_reading_date(self):
        start = "1999-11"
        z = readings(["10", "10", "11", "10", None, "10", "20", "10"], start)
        result = compute(market([0] * 24, start=start), z)
        all_rows, modern = (result[k]["12"] for k in ("all", "2000"))
        self.assertEqual(all_rows["row1"]["spells"], 3)
        self.assertEqual(all_rows["10"]["spells"], 4)
        self.assertEqual(modern["10"]["spells"], 3)
        self.assertEqual((all_rows["10"]["n"], modern["10"]["n"]), (5, 3))
        self.assertEqual(all_rows["all"]["spells"], 2)

    def test_empty_data_and_invalid_inputs(self):
        m = market([0] * 5)
        z = readings([np.nan])
        empty = compute(m, z)
        self.assertIsNone(empty["all"]["3"]["all"]["median"])
        json.dumps(empty, allow_nan=False)
        with self.assertRaises(ValueError):
            compute(m, readings(["03"]))
        with self.assertRaises(ValueError):
            compute(pd.concat([m, m]), z)
        with self.assertRaises(ValueError):
            compute(market([-1.1]), z)

    def test_local_data_when_available(self):
        folder = Path(__file__).parent
        csv, model = folder / "data/french_monthly.csv", folder / "output/clock.json"
        if not (csv.exists() and model.exists()):
            self.skipTest("Run fetch_data.py and clock.py for the local integration check")
        frame = pd.read_csv(csv, dtype={"ym": str})
        frame.index = pd.PeriodIndex(pd.to_datetime(frame.pop("ym"), format="%Y%m"), freq="M")
        series = json.loads(model.read_text())["series"]
        z = pd.Series([r["z"] for r in series],
                      index=pd.PeriodIndex([r["m"] for r in series], freq="M"))
        m = frame[["mkt", "rf"]] / 100
        data = compute(m, z)
        monthly = compute_monthly(m, z)
        for sample, tables in data.items():
            valid = z.dropna() if sample == "all" else z.dropna().loc["2000-01":]
            # Reconstruct each monthly rate with a scalar product of gross
            # returns, independent of the log-mean production calculation.
            for key, stats in monthly[sample].items():
                prefix = "" if key == "all" else key.removeprefix("row")
                values = [float(m.at[p + 2, "mkt"]) for p, cell in valid.items()
                          if cell.startswith(prefix) and p + 2 in m.index]
                n = len(values)
                self.assertEqual(n, stats["n"])
                if n:
                    rate = math.prod(1 + r for r in values) ** (12 / n) - 1
                    self.assertAlmostEqual(100 * rate, stats["annualized"], delta=.00501)
                    self.assertAlmostEqual(100 * sum(values) / n, stats["mean"], delta=.00501)
                    share = 100 * sum(v > 0 for v in values) / n
                    self.assertAlmostEqual(share, stats["positive"], delta=.00501)
            for h in HORIZONS:
                table = tables[str(h)]
                for metric in ("n", "nextN"):
                    self.assertEqual(sum(table[k][metric] for k in CELLS), table["all"][metric])
                    self.assertEqual(sum(table[f"row{i}"][metric] for i in range(3)), table["all"][metric])
                # Independent scalar calculation on each eligible calendar slice.
                returns = []
                for p in valid.index:
                    window = m.loc[p + 2:p + 1 + h]
                    if len(window) == h and not window.isna().any().any():
                        returns.append((1 + window.mkt).prod() - 1)
                self.assertEqual(len(returns), table["all"]["n"])
                self.assertAlmostEqual(100 * np.mean(returns), table["all"]["mean"], delta=.00501)
                self.assertAlmostEqual(100 * np.median(returns), table["all"]["median"], delta=.00501)
        json.dumps(data, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
