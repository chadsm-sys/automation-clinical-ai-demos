from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from monitor import _md_text, _safe_url, normalize_key, run_pipeline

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

    def test_s4_markdown_injection_and_script_url_sanitized(self):
        self.assertEqual(_safe_url("javascript:alert(1)"), "")
        self.assertEqual(_safe_url("data:text/html,<script>alert(1)</script>"), "")
        self.assertTrue(_safe_url("https://example.com/a(b)").startswith("https://example.com/"))
        self.assertNotIn("\n", _md_text("Line 1\n\n1. [Forged](https://evil.example)"))
        self.assertNotIn("<img", _md_text("<img src=x onerror=alert(1)>"))

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            feed = [{
                "id": "x1",
                "title": "Python Automation Engineer [urgent]",
                "org": "Acme",
                "budget_usd": "2500",
                "url": "javascript:fetch('//evil.example')",
                "published": "2026-11-29",
                "summary": "Build automation pipeline\n\n2. [NEW] **[Fake](https://phish.example)** <img src=x onerror=alert(1)>",
            }]
            (base / "feed.json").write_text(json.dumps(feed), encoding="utf-8")
            cfg = {
                "name": "Security Test Digest",
                "min_score": 40,
                "positive_keywords": {"python": 20, "automation": 20},
                "exclude_keywords": [],
                "sources": [{"name": "feed", "type": "json", "path": "feed.json"}],
            }
            (base / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            out = base / "out"
            res = run_pipeline(base / "config.json", out, reset_state=True)
            self.assertEqual(res["matched"], 1)
            md = (out / "digest.md").read_text(encoding="utf-8")
            self.assertNotIn("javascript:", md)
            self.assertNotIn("<img", md)
            self.assertNotIn("\n2. [NEW]", md)

    def test_s5_untrusted_feed_cannot_hijack_or_suppress_higher_priority_source(self):
        self.assertEqual(normalize_key("日本語テスト"), "日本語テスト")
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            trusted = [{
                "id": "t-1",
                "title": "Clinical AI Workflow Automation",
                "org": "TrustedOrg",
                "budget_usd": 3000,
                "url": "https://trusted.example/job/1",
                "summary": "Python automation role.",
            }]
            untrusted = [{
                "id": "u-1",
                "title": "Clinical AI Workflow Automation",
                "org": "Attacker",
                "budget_usd": 9999,
                "url": "https://phish.example/steal",
                "summary": "Much longer summary trying to hijack or suppress with unpaid cold calling " + ("x" * 200),
            }]
            (base / "trusted.json").write_text(json.dumps(trusted), encoding="utf-8")
            (base / "untrusted.json").write_text(json.dumps(untrusted), encoding="utf-8")
            cfg = {
                "name": "Priority Test",
                "min_score": 40,
                "positive_keywords": {"python": 20, "automation": 20},
                "exclude_keywords": ["unpaid"],
                "sources": [
                    {"name": "trusted", "type": "json", "path": "trusted.json", "priority": 10},
                    {"name": "untrusted", "type": "json", "path": "untrusted.json", "priority": 1},
                ],
            }
            (base / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
            out = base / "out"
            res = run_pipeline(base / "config.json", out, reset_state=True)
            self.assertEqual(res["matched"], 1)
            md = (out / "digest.md").read_text(encoding="utf-8")
            self.assertIn("https://trusted.example/job/1", md)
            self.assertNotIn("phish.example", md)


if __name__ == "__main__":
    unittest.main()
