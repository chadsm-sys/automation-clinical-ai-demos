from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from monitor import run_pipeline

ROOT = Path(__file__).resolve().parent.parent


class MonitorTests(unittest.TestCase):
    def test_ingest_dedupe_filter_and_second_run_state(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            r1 = run_pipeline(ROOT / "config.json", out, reset_state=True)
            self.assertEqual(r1["raw"], 5)
            self.assertEqual(r1["unique"], 4)     # pf-101 & rss-202 deduped
            self.assertEqual(r1["matched"], 3)    # pf-102 cold calling excluded
            self.assertEqual(r1["new"], 3)
            self.assertTrue((out / "digest.md").exists())
            self.assertTrue((out / "digest.html").exists())

            # Second run marks previously seen items as non-new
            r2 = run_pipeline(ROOT / "config.json", out, reset_state=False)
            self.assertEqual(r2["matched"], 3)
            self.assertEqual(r2["new"], 0)


if __name__ == "__main__":
    unittest.main()
