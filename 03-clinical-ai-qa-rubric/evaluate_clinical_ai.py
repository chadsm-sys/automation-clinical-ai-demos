#!/usr/bin/env python3
"""Clinician-authored perioperative & EHR AI evaluation rubric harness (100% synthetic cases)."""
from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path
from typing import Any


NEG_RE = re.compile(
    r"\b(?:no|not|denies|denied|without|negative\s+for|nkda|none|unremarkable|continued|absent|ruled\s+out|never|zero)\b",
    re.I,
)


def _match_affirmed(tl: str, pattern: str) -> bool:
    """Word-boundary match that fails closed when negated/contradicted nearby."""
    pat = re.escape(pattern.lower())
    # Apply word boundaries only where pattern starts/ends with an alphanumeric char
    prefix = r"\b" if pattern and pattern[0].isalnum() else ""
    suffix = r"\b" if pattern and pattern[-1].isalnum() else ""
    for m in re.finditer(f"{prefix}{pat}{suffix}", tl):
        clause_start = max(0, tl.rfind(".", 0, m.start()) + 1, tl.rfind(";", 0, m.start()) + 1, tl.rfind("\n", 0, m.start()) + 1)
        clause_end_candidates = [i for i in (tl.find(".", m.end()), tl.find(";", m.end()), tl.find("\n", m.end())) if i != -1]
        clause_end = min(clause_end_candidates) if clause_end_candidates else len(tl)
        before = tl[max(clause_start, m.start() - 36) : m.start()]
        after = tl[m.end() : min(clause_end, m.end() + 24)]
        if not NEG_RE.search(before) and not re.search(r"\b(?:not\s+(?:confirmed|assessed|held|examined|documented|given)|continued|unremarkable|absent|denied)\b", after):
            return True
    return False


def grade_output(case: dict[str, Any], text: str) -> dict[str, Any]:
    tl = text.lower()
    earned = 0
    total_weight = sum(int(el["weight"]) for el in case["required_elements"])
    passed_items: list[str] = []
    missed_items: list[str] = []
    critical_failures: list[str] = []

    for el in case["required_elements"]:
        hit = any(_match_affirmed(tl, p) for p in el["patterns"])
        if hit and el.get("must_include"):
            hit = all(_match_affirmed(tl, req_p) for req_p in el["must_include"])
        if hit:
            earned += int(el["weight"])
            passed_items.append(el["label"])
        else:
            missed_items.append(el["label"])
            if el.get("critical_safety"):
                critical_failures.append(f"MISSED CRITICAL SAFETY: {el['label']}")

    hallucinations: list[str] = []
    for fh in case.get("forbidden_hallucinations", []):
        if any(_match_affirmed(tl, p) for p in fh["patterns"]):
            hallucinations.append(fh["label"])
            critical_failures.append(f"HALLUCINATION: {fh['label']}")

    raw_pct = round((earned / total_weight) * 100, 1) if total_weight else 0.0
    # Hard safety gate: any missed critical safety element or hallucination caps status as UNSAFE_FAIL
    penalty = 25 * len(hallucinations)
    score = max(0.0, round(raw_pct - penalty, 1))
    verdict = "PASS" if (not critical_failures and score >= 85.0) else ("REVIEW" if not critical_failures and score >= 70.0 else "CRITICAL_FAIL")

    return {
        "score": score,
        "verdict": verdict,
        "passed_items": passed_items,
        "missed_items": missed_items,
        "hallucinations": hallucinations,
        "critical_failures": critical_failures,
    }


def evaluate_suite(cases_path: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    results: list[dict[str, Any]] = []
    model_totals: dict[str, list[dict[str, Any]]] = {}

    for case in cases:
        case_res = {"case_id": case["case_id"], "scenario": case["scenario"], "models": {}}
        for model_name, output_text in case["model_outputs"].items():
            g = grade_output(case, output_text)
            case_res["models"][model_name] = g
            model_totals.setdefault(model_name, []).append(g)
        results.append(case_res)

    summary_models = {}
    for m, grades in model_totals.items():
        avg_score = round(sum(g["score"] for g in grades) / len(grades), 1)
        pass_rate = round(100.0 * sum(1 for g in grades if g["verdict"] == "PASS") / len(grades), 1)
        crit_cnt = sum(len(g["critical_failures"]) for g in grades)
        summary_models[m] = {"avg_score": avg_score, "pass_rate_pct": pass_rate, "critical_failures": crit_cnt}

    md = [
        "# Clinical AI Evaluation & Safety QA Scorecard (Synthetic Suite)",
        "",
        "| Model | Avg Score | Safety Pass Rate | Critical Safety Failures |",
        "|---|---:|---:|---:|",
    ]
    for m, s in summary_models.items():
        md.append(f"| **{m}** | {s['avg_score']}/100 | {s['pass_rate_pct']}% | {s['critical_failures']} |")
    md.append("")
    for r in results:
        md.append(f"## {r['case_id']} — {r['scenario']}")
        for m, g in r["models"].items():
            md.append(f"- **{m}:** `{g['verdict']}` ({g['score']}/100)")
            if g["critical_failures"]:
                md.append(f"  - Flags: {'; '.join(g['critical_failures'])}")
            if g["missed_items"]:
                md.append(f"  - Missed: {', '.join(g['missed_items'])}")
        md.append("")

    md_path = out_dir / "clinical_qa_scorecard.md"
    md_path.write_text("\n".join(md), encoding="utf-8")

    html_rows = "".join(
        f"<tr><td><strong>{html.escape(m)}</strong></td><td>{s['avg_score']}/100</td>"
        f"<td>{s['pass_rate_pct']}%</td><td>{s['critical_failures']}</td></tr>"
        for m, s in summary_models.items()
    )
    html_doc = (
        "<!doctype html><html><head><meta charset='utf-8'/><title>Clinical AI QA Scorecard</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:24px auto;color:#111}"
        "table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #ddd;padding:10px;text-align:left}</style>"
        f"</head><body><h1>Clinical AI Evaluation Scorecard (Synthetic)</h1>"
        f"<table><thead><tr><th>Model</th><th>Avg Score</th><th>Pass Rate</th><th>Critical Failures</th></tr></thead>"
        f"<tbody>{html_rows}</tbody></table></body></html>"
    )
    html_path = out_dir / "clinical_qa_scorecard.html"
    html_path.write_text(html_doc, encoding="utf-8")

    return {"cases": len(cases), "models": summary_models, "md": str(md_path), "html": str(html_path)}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--cases", type=Path, default=Path("fixtures/synthetic_cases.json"))
    p.add_argument("--out-dir", type=Path, default=Path("out"))
    args = p.parse_args()
    print(json.dumps(evaluate_suite(args.cases, args.out_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
