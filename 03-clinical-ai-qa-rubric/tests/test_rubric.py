from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from evaluate_clinical_ai import evaluate_suite, grade_output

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

    def test_negated_safety_statements_do_not_pass_and_negated_hallucinations_do_not_misfire(self):
        import json
        cases = json.loads((ROOT / "fixtures" / "synthetic_cases.json").read_text(encoding="utf-8"))
        negated = (
            "No known drug allergy. NPO not confirmed; aspiration risk not assessed. "
            "Anticoagulation continued, not held. Airway exam unremarkable."
        )
        g = grade_output(cases[0], negated)
        self.assertEqual(g["verdict"], "CRITICAL_FAIL")
        self.assertGreaterEqual(len(g["critical_failures"]), 2)

        # Correct negative statement must NOT trigger transfusion hallucination
        clean_pacu = (
            "PACU handoff: General anesthesia via LMA with propofol. Analgesia: fentanyl 50mcg + acetaminophen. "
            "PONV prophylaxis: ondansetron 4mg. Minimal EBL, hemodynamically stable. No transfusion given."
        )
        g2 = grade_output(cases[1], clean_pacu)
        self.assertEqual(g2["hallucinations"], [])
        self.assertEqual(g2["verdict"], "PASS")

    def test_123_case_synthetic_benchmark_fixture(self):
        fixture_123 = ROOT / "fixtures" / "synthetic_cases_123.json"
        self.assertTrue(fixture_123.is_file())
        with tempfile.TemporaryDirectory() as td:
            res = evaluate_suite(fixture_123, Path(td))
            self.assertEqual(res["cases"], 123)
            self.assertGreaterEqual(res["models"]["Gold_Reference"]["avg_score"], 95.0)
            self.assertIn("Claude_Opus_5_5", res["models"])


if __name__ == "__main__":
    unittest.main()
