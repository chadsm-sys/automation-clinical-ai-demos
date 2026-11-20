# 01 — Automated Multi-Source Monitoring & Digest Pipeline

**Fixed-price deliverable demo:** Ingests multiple JSON & RSS/Atom feeds, applies configurable scoring and exclusion rules, deduplicates against persistent state, and produces clean **Markdown** and **HTML** daily action briefs.

## Run Demo & Tests
```zsh
python3 monitor.py --config config.json --out-dir out --reset-state
python3 -m unittest discover -s tests -v
```
