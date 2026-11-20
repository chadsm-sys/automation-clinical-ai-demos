#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

echo "=== 01: Automated Monitoring & Digest Pipeline ==="
(cd "$ROOT/01-automated-monitoring-digest" && python3 -m unittest discover -s tests -v && python3 monitor.py --config config.json --out-dir out --reset-state)

echo "=== 02: Dirty CSV to Clean CRM Pipeline ==="
(cd "$ROOT/02-csv-to-crm-cleaner" && python3 -m unittest discover -s tests -v && python3 clean_crm.py --input fixtures/messy_leads.csv --out-dir out)

echo "=== 03: Clinical AI Evaluation Rubric Harness ==="
(cd "$ROOT/03-clinical-ai-qa-rubric" && python3 -m unittest discover -s tests -v && python3 evaluate_clinical_ai.py --cases fixtures/synthetic_cases.json --out-dir out)

echo "ALL_PORTFOLIO_DEMOS_PASS"
