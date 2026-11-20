# 03 — Clinical AI Evaluation Rubric & Safety QA Harness (Synthetic Vignettes — Zero PHI)

**Fixed-price deliverable demo:** Clinician-authored perioperative / EHR AI output evaluation framework that grades LLM-generated clinical summaries against weighted clinical criteria, enforces **hard critical-safety gates** (e.g., missed drug allergy, missed NPO/aspiration risk, hallucinated labs), and compares models side-by-side in **Markdown & HTML scorecards**.

> **100% Synthetic Vignettes:** Contains zero real patient data or PHI.

## Run Demo & Tests
```zsh
python3 evaluate_clinical_ai.py --cases fixtures/synthetic_cases.json --out-dir out
python3 -m unittest discover -s tests -v
```
