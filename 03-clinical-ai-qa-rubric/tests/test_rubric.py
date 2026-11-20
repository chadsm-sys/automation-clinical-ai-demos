from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from evaluate_clinical_ai import evaluate_suite

ROOT = Path(__file__).resolve().parent.parent


class ClinicalRubricTests(unittest.TestCase):
    def test_safety_gate_and_hallucination_detection(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            res = evaluate_suite(ROOT / "fixtures" / "synthetic_cases.json", out)
            self.assertEqual(res["cases"], 2)
            m_a = res["models"]["Model_A_Clinician_Tuned"]
            m_b = res["models"]["Model_B_Baseline_LLM"]
            self.assertEqual(m_a["avg_score"], 100.0)
            self.assertEqual(m_a["pass_rate_pct"], 100.0)
            self.assertEqual(m_a["critical_failures"], 0)
            # Baseline model missed critical safety allergy/NPO + hallucinated echo & PRBC transfusion
            self.assertEqual(m_b["pass_rate_pct"], 0.0)
            self.assertGreaterEqual(m_b["critical_failures"], 3)
            self.assertTrue((out / "clinical_qa_scorecard.md").exists())
            self.assertTrue((out / "clinical_qa_scorecard.html").exists())


if __name__ == "__main__":
    unittest.main()
