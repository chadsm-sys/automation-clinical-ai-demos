# Fixed-Price Automation & Clinical-AI Portfolio Demos

Three self-contained, zero-dependency Python 3 reference systems built for **fast, fixed-price, asynchronous engagements**. Every demo runs locally out of the box on 100% synthetic sample data (zero API keys, zero real PHI).

| # | Project | Fixed-Price Offer Fit | What It Proves |
|---|---|---|---|
| 1 | [01-automated-monitoring-digest](./01-automated-monitoring-digest/) | Automated Research, Monitoring & Digest Pipelines ($750–$1,800) | Multi-source JSON/RSS ingestion, configurable rule scoring, persistent deduplication, Markdown & HTML daily digests |
| 2 | [02-csv-to-crm-cleaner](./02-csv-to-crm-cleaner/) | Messy Spreadsheet Cleanup, Deduplication & Enrichment ($500–$1,500) | Deterministic contact/company normalization, email/phone/ZIP validation, fuzzy duplicate merging, executive QA audit report |
| 3 | [03-clinical-ai-qa-rubric](./03-clinical-ai-qa-rubric/) | Healthcare AI Eval Rubrics & Clinical Workflow QA ($1,000–$3,000) | Clinician-authored 123-case / 15-domain synthetic perioperative evaluation suite, negation-aware critical safety gates, dual keyword + semantic judge multi-model QA scorecards |

## Quick Verification (Runs All 3 Demos + Full Test Suite)
```zsh
./run_all.sh
```
