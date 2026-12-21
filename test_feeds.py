"""Offline regression tests. Run python -m unittest test_feeds."""
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest.mock import patch

import fetch_data as feeds


TODAY = date(2026, 12, 21)


def fixture(sid, through="2026-11-01"):
    day = date.fromisoformat(feeds.START[sid])
    rows = []
    while str(day) <= through:
        rows.append((str(day), "." if (sid, str(day)) in feeds.GAPS else "4.3"))
        day = feeds.period_after(sid, day)
    return rows


def french_zip(end="202611", result="1.02"):
    buf = io.BytesIO()
    lines = [f"This file was created using the {end} CRSP database.", ",Mkt-RF,SMB,HML,RF"]
    for day, _ in fixture("FRENCH"):
        lines.append(f"{day[:7].replace('-', '')},{result},-1.2,1.2,0.31")
    lines += ["", "Annual Factors", "2026,-10,20,30,40"]
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("F-F_Research_Data_Factors.csv", "\n".join(lines))
    return buf.getvalue()


class FeedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.cache = self.path / "fred/INDPRO.csv"
        self.prior = {"latest": "2026-10-01", "fetched": "2026-11-07"}
        self.rows = fixture("INDPRO")
        text = feeds.as_csv("INDPRO", feeds.validated(self.rows[:-1], "INDPRO", TODAY))
        feeds.atomic_write(self.cache, text)
        self.prior["sha256"] = hashlib.sha256(self.cache.read_bytes()).hexdigest()

    def test_fred_formats(self):
        doc = b"""<th>Series ID</th><td>ICSA</td>
        <th>Date Range</th><td>2026-12-05 to 2026-12-12</td>
        <table id="data-table-observations"><th>2026-12-05</th><td>195000</td></table>
        <div id="extra-rows">2026-12-12| 181000#</div>"""
        self.assertEqual(feeds.table_rows(doc, "ICSA")[-1], ("2026-12-12", "181000"))
        with self.assertRaises(ValueError):
            feeds.table_rows(doc, "PAYEMS")
        with self.assertRaises(ValueError):
            feeds.table_rows(doc.split(b"<div")[0], "ICSA")
        with self.assertRaises(ValueError):
            list(feeds.csv_rows(b"observation_date,UNRATE\n", "PAYEMS"))
        with self.assertRaises(ValueError):
            feeds.api_rows(json.dumps({"count": 10, "offset": 0, "observations": []}), "PAYEMS")

    def test_frequency_missingness_and_limits(self):
        rows = fixture("UNRATE")
        self.assertEqual(feeds.validated(rows, "UNRATE", TODAY)["2025-10-01"], ("",))
        weekly = fixture("ICSA", "2026-12-12")
        self.assertEqual(max(feeds.validated(weekly, "ICSA", TODAY)), "2026-12-12")
        for bad in (rows[1:], rows + rows[-1:], rows[:-2] + rows[-1:],
                    rows + [("2026-12-01", "4.2")], rows + [("2027-01-01", "4.2")]):
            with self.assertRaises(ValueError):
                feeds.validated(bad, "UNRATE", TODAY)
        for value in ("", ".", "NaN", "inf", "102", "-10"):
            with self.assertRaises(ValueError):
                feeds.validated(rows[:-1] + [(rows[-1][0], value)], "UNRATE", TODAY)
        with self.assertRaises(ValueError):
            feeds.validated(weekly[:-2] + weekly[-1:], "ICSA", TODAY)

    def test_partial_or_bad_release_retains_previous(self):
        for rows in (self.rows[:-2], self.rows[:10] + self.rows[11:],
                     self.rows[:-2] + [(self.rows[-2][0], "999")]):
            raw = b"observation_date,INDPRO\n" + "\n".join(",".join(r) for r in rows).encode()
            with patch.object(feeds, "get", return_value=raw):
                out = feeds.collect("INDPRO", self.path, TODAY, self.prior, None)
            self.assertEqual(out["status"], "cached")
            self.assertEqual(out["fetched"], self.prior["fetched"])
            self.assertEqual(out["sha256"], self.prior["sha256"])

    def test_cache_tampering_and_safe_logs(self):
        self.cache.write_bytes(self.cache.read_bytes().replace(b",4.3", b",4.4"))
        with patch.object(feeds, "get", side_effect=OSError("SecretKey")):
            out = feeds.collect("INDPRO", self.path, TODAY, self.prior, "SecretKey")
        self.assertEqual(out["status"], "missing")
        self.assertNotIn("SecretKey", json.dumps(out))

    def test_new_data_and_revision_counted_separately(self):
        self.rows[20] = (self.rows[20][0], "4.4")
        raw = b"observation_date,INDPRO\n" + "\n".join(",".join(r) for r in self.rows).encode()
        with patch.object(feeds, "get", side_effect=[OSError(), raw]):
            out = feeds.collect("INDPRO", self.path, TODAY, self.prior, None)
        self.assertEqual((out["status"], out["added"], out["revised"]), ("ok", 1, 1))
        self.assertEqual(out["source"], "FRED CSV")
        with patch.object(feeds, "get", side_effect=OSError()):
            saved = feeds.collect("INDPRO", self.path, date(2027, 4, 1), out, None)
        self.assertTrue(saved["stale"])
        self.assertEqual(saved["latest"], "2026-11-01")

    def test_french_monthly_only_no_cache_required(self):
        with patch.object(feeds, "get", return_value=french_zip()):
            meta = feeds.collect("FRENCH", self.path, TODAY, {}, None)
        self.assertEqual((meta["status"], meta["latest"]), ("ok", "2026-11-01"))
        cache = self.path / "french_monthly.csv"
        self.assertEqual(cache.read_text().splitlines()[-1], "202611,1.33,0.31")
        cache.unlink()
        for raw in (b"error", french_zip(end="202612"), french_zip(result="-99.99")):
            with patch.object(feeds, "get", return_value=raw):
                info = feeds.collect("FRENCH", self.path, TODAY, meta, None)
            self.assertEqual(info["status"], "missing")
            self.assertFalse(cache.exists())


if __name__ == "__main__":
    unittest.main()
