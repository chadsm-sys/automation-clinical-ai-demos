#!/usr/bin/env python3
"""Deterministic messy-CSV cleaner, validator, deduplicator, and QA audit report generator."""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

EMAIL_RE = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
CORP_SUFFIX_RE = re.compile(r"\b(llc|inc|corp|corporation|co|ltd|pllc|pc)\b\.?", re.I)

STATE_MAP = {
    "michigan": "MI", "mi": "MI",
    "ohio": "OH", "oh": "OH",
    "illinois": "IL", "il": "IL",
    "indiana": "IN", "in": "IN",
    "new york": "NY", "ny": "NY",
    "california": "CA", "ca": "CA",
    "texas": "TX", "tx": "TX",
    "florida": "FL", "fl": "FL",
}


def clean_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def normalize_company(raw: str) -> tuple[str, str]:
    c = clean_ws(raw)
    canonical = re.sub(r"[^a-z0-9]+", " ", CORP_SUFFIX_RE.sub("", c).lower()).strip()
    display = c.title() if c.islower() or c.isupper() else c
    display = re.sub(r"\b(Llc|Inc|PlLc|Pc)\b", lambda m: m.group(0).upper(), display)
    return display, canonical


def normalize_name(raw: str) -> str:
    n = clean_ws(raw)
    if n.isupper() or n.islower():
        return n.title()
    return n


def normalize_email(raw: str) -> tuple[str, bool]:
    e = clean_ws(raw).lower()
    return e, bool(EMAIL_RE.match(e))


def normalize_phone(raw: str) -> tuple[str, bool]:
    digits = re.sub(r"\D+", "", raw or "")
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}", True
    return clean_ws(raw), False


def normalize_state(raw: str) -> tuple[str, bool]:
    s = clean_ws(raw).lower()
    if s in STATE_MAP:
        return STATE_MAP[s], True
    if len(s) == 2 and s.isalpha() and s != "zz":
        return s.upper(), True
    return clean_ws(raw).upper(), False


def normalize_zip(raw: str) -> tuple[str, bool]:
    m = re.match(r"^\s*(\d{5})(?:-\d{4})?\s*$", raw or "")
    if m:
        return m.group(1), True
    return clean_ws(raw), False


_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(v: Any) -> Any:
    return ("'" + v) if isinstance(v, str) and v.startswith(_CSV_FORMULA_PREFIXES) else v


def normalize_money(raw: str) -> float | None:
    cleaned = re.sub(r"[^0-9.-]", "", raw or "")
    if not cleaned:
        return None
    try:
        val = float(cleaned)
        if not (val == val) or val in (float("inf"), float("-inf")) or val < 0:
            return None
        return round(val, 2)
    except ValueError:
        return None


def clean_csv(input_path: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    with input_path.open("r", newline="", encoding="utf-8") as f:
        raw_rows = list(csv.DictReader(f))

    merged: dict[str, dict[str, Any]] = {}
    anomalies: list[dict[str, Any]] = []
    dupes_merged = 0

    for idx, row in enumerate(raw_rows, start=2):
        company_disp, company_key = normalize_company(row.get("company", ""))
        name = normalize_name(row.get("contact_name", ""))
        email, email_ok = normalize_email(row.get("email", ""))
        phone, phone_ok = normalize_phone(row.get("phone", ""))
        state, state_ok = normalize_state(row.get("state", ""))
        zcode, zip_ok = normalize_zip(row.get("zip", ""))
        val = normalize_money(row.get("est_value", ""))

        issues = []
        if not email_ok:
            issues.append(f"invalid_email='{row.get('email', '')}'")
        if row.get("phone", "").strip() and not phone_ok:
            issues.append(f"invalid_phone='{row.get('phone', '')}'")
        if not state_ok:
            issues.append(f"invalid_state='{row.get('state', '')}'")
        if not zip_ok:
            issues.append(f"invalid_zip='{row.get('zip', '')}'")

        if not email_ok:
            anomalies.append({"row": idx, "company": company_disp, "issues": issues})
            continue

        dedupe_key = email or f"{company_key}|{name.lower()}"
        rec = {
            "company": company_disp,
            "company_key": company_key,
            "contact_name": name,
            "email": email,
            "phone": phone if phone_ok else "",
            "state": state if state_ok else "",
            "zip": zcode if zip_ok else "",
            "est_value_usd": val if val is not None else 0.0,
        }

        if dedupe_key in merged:
            dupes_merged += 1
            prev = merged[dedupe_key]
            # Merge richest non-empty fields
            for k in ("phone", "state", "zip", "contact_name"):
                if not prev[k] and rec[k]:
                    prev[k] = rec[k]
            prev["est_value_usd"] = max(prev["est_value_usd"], rec["est_value_usd"])
        else:
            merged[dedupe_key] = rec

    clean_rows = sorted(merged.values(), key=lambda r: (-r["est_value_usd"], r["company"]))
    fields = ["company", "contact_name", "email", "phone", "state", "zip", "est_value_usd"]

    csv_out = out_dir / "crm_clean.csv"
    with csv_out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows({k: _csv_safe(r.get(k, "")) for k in fields} for r in clean_rows)

    json_out = out_dir / "crm_clean.json"
    json_out.write_text(json.dumps(clean_rows, indent=2), encoding="utf-8")

    total_val = round(sum(r["est_value_usd"] for r in clean_rows), 2)
    audit_lines = [
        "# CRM Data Cleanup & QA Audit Report",
        "",
        f"- **Input rows:** {len(raw_rows)}",
        f"- **Clean CRM-ready records:** {len(clean_rows)}",
        f"- **Duplicates merged:** {dupes_merged}",
        f"- **Quarantined anomalies:** {len(anomalies)}",
        f"- **Verified pipeline value:** ${total_val:,.2f}",
        "",
        "## Quarantined Anomalies (Require Client Review)",
        "",
    ]
    for a in anomalies:
        audit_lines.append(f"- Row {a['row']} (`{a['company']}`): {', '.join(a['issues'])}")
    if not anomalies:
        audit_lines.append("- None")

    audit_md = out_dir / "qa_audit_report.md"
    audit_md.write_text("\n".join(audit_lines) + "\n", encoding="utf-8")

    return {
        "input_rows": len(raw_rows),
        "clean_rows": len(clean_rows),
        "duplicates_merged": dupes_merged,
        "anomalies": len(anomalies),
        "total_value_usd": total_val,
        "csv": str(csv_out),
        "audit": str(audit_md),
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--input", type=Path, default=Path("fixtures/messy_leads.csv"))
    p.add_argument("--out-dir", type=Path, default=Path("out"))
    args = p.parse_args()
    print(json.dumps(clean_csv(args.input, args.out_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
