from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from clean_crm import clean_csv

ROOT = Path(__file__).resolve().parent.parent


class CleanerTests(unittest.TestCase):
    def test_deduplication_normalization_and_anomaly_quarantine(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            res = clean_csv(ROOT / "fixtures" / "messy_leads.csv", out)
            self.assertEqual(res["input_rows"], 7)
            self.assertEqual(res["clean_rows"], 4)
            self.assertEqual(res["duplicates_merged"], 2)
            self.assertEqual(res["anomalies"], 1)
            self.assertAlmostEqual(res["total_value_usd"], 27950.50)

            with (out / "crm_clean.csv").open("r", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            # Check phone + ZIP + state normalization preserved across merged duplicate
            glap = next(r for r in rows if r["email"] == "schen@glap.io")
            self.assertEqual(glap["phone"], "(810) 555-0177")
            self.assertEqual(glap["state"], "MI")
            self.assertEqual(glap["zip"], "48507")


if __name__ == "__main__":
    unittest.main()
