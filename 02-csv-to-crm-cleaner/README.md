# 02 — Dirty CSV to Clean CRM Pipeline & QA Auditor

**Fixed-price deliverable demo:** Converts messy vendor/CRM spreadsheets into deduplicated, validated, import-ready CSV & JSON outputs plus an executive **QA Audit Report** flagging exact anomalies.

## Run Demo & Tests
```zsh
python3 clean_crm.py --input fixtures/messy_leads.csv --out-dir out
python3 -m unittest discover -s tests -v
```
