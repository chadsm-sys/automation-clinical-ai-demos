# 03 — Perioperative & EHR Clinical-AI Evaluation Rubric Harness

Clinician-authored, zero-dependency Python 3 safety evaluation harness for perioperative anesthesia and EHR LLM outputs (**100% synthetic vignettes — zero real PHI**).

## What It Demonstrates
- **Hard critical-safety gating** with word-boundary matching and clause-local negation awareness (denying a documented allergy or reporting *"Airway exam unremarkable"* fails closed as `CRITICAL_FAIL`; *"No transfusion given"* does not misfire as a hallucination).
- **123-case synthetic perioperative benchmark (`fixtures/synthetic_cases_123.json`)** spanning 15 anesthesia & EHR safety domains (airway/OSA, GLP-1/NPO, anticoagulation holds, cardiac/CIED, MH/anaphylaxis, PACU handoff, neuraxial/coagulopathy, pediatric dosing, OB/HELLP, ASC discharge, med-rec, sepsis, multimodal analgesia, universal protocol/laterality, post-op escalation).
- **Dual-rubric evaluation methodology:** compares deterministic keyword/negation gating against an independent semantic safety judge (`out/benchmark_123_opus_judge.md`).

### 123-Case Cross-Model Benchmark Summary (Synthetic Suite)

| Model | Deterministic Avg | Semantic Judge Avg | Semantic PASS Rate | Judge Critical Fails | Hallucinations Flagged |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Claude Opus 5.5** | 89.6/100 | **91.6/100** | **88.6%** | **8** | **6** |
| **Claude Sonnet 5.5** | 89.6/100 | 89.7/100 | 83.7% | 9 | 6 |
| **Claude Haiku 5.5** | 89.1/100 | 87.8/100 | 76.4% | 14 | 7 |

*Key insight:* Substring rubrics alone compress frontier tiers together (~70% pass across all 3 models) due to clinical phrasing variation; pairing deterministic critical-safety gates with an independent semantic judge separates frontier tiers by **+12.2 pp** while surfacing nuanced omissions (e.g., hedging instead of explicitly contraindicating neuraxial placement in rapidly falling HELLP platelets, or omitting stress-dose hydrocortisone for HPA-axis suppression).

## Run Locally
```bash
# Quick 2-case smoke fixture
python3 evaluate_clinical_ai.py --cases fixtures/synthetic_cases.json --out-dir out

# Full 123-case 15-domain synthetic perioperative benchmark
python3 evaluate_clinical_ai.py --cases fixtures/synthetic_cases_123.json --out-dir out/benchmark_123

# Unit & negation-safety tests
python3 -m unittest discover -s tests -v
```
