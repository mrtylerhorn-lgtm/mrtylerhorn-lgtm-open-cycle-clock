import json
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from outcomes import CELLS, HORIZONS, compute


def market(stock, cash=None, start="2000-01"):
    return pd.DataFrame(
        {"mkt": stock, "rf": cash if cash is not None else 0.0},
        index=pd.period_range(start, periods=len(stock), freq="M"),
    )


def readings(labels, start="2000-01"):
    return pd.Series(labels, index=pd.period_range(start, periods=len(labels), freq="M"))


class TestOutcomes(unittest.TestCase):
    def test_buffer_compounding_cash_and_first_month_drawdown(self):
        # Jan and Feb should not affect the outcome of a Jan reading.
        money = market([.2, .7, -.10, .20, 0], [0, 0, .03, .03, .03])
        row = compute(money, readings(["01"]))["all"]["3"]["01"]
        self.assertEqual([row[k] for k in ("mean", "median", "p10", "p90")], [8] * 4)
        self.assertEqual((row["positive"], row["beatCash"], row["drawdown"]), (100, 0, 100))
        self.assertEqual((row["n"], row["spells"], row["nextN"]), (1, 1, 0))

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
        for sample, tables in data.items():
            valid = z.dropna() if sample == "all" else z.dropna().loc["2000-01":]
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
