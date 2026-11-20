#!/usr/bin/env python3
"""Zero-dependency multi-source JSON/RSS monitor, rule scorer, deduplicator, and digest exporter."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def load_source(base_dir: Path, src: dict[str, Any]) -> list[dict[str, Any]]:
    stype = src["type"]
    if "url" in src:
        req = urllib.request.Request(src["url"], headers={"User-Agent": "PortfolioMonitor/1.0"})
        raw_bytes = urllib.request.urlopen(req, timeout=10).read()
    else:
        raw_bytes = (base_dir / src["path"]).read_bytes()

    items: list[dict[str, Any]] = []
    if stype == "json":
        for row in json.loads(raw_bytes.decode("utf-8")):
            items.append({
                "id": str(row.get("id") or hashlib.sha1(row["title"].encode()).hexdigest()[:10]),
                "source": src["name"],
                "title": str(row.get("title", "")).strip(),
                "org": str(row.get("org", src["name"])).strip(),
                "budget_usd": row.get("budget_usd"),
                "url": str(row.get("url", "")).strip(),
                "published": str(row.get("published", "")).strip(),
                "summary": str(row.get("summary", "")).strip(),
            })
    elif stype == "rss":
        root = ET.fromstring(raw_bytes)
        for node in root.findall("./channel/item"):
            title = (node.findtext("title") or "").strip()
            link = (node.findtext("link") or "").strip()
            desc = (node.findtext("description") or "").strip()
            guid = (node.findtext("guid") or link or title).strip()
            m_b = re.search(r"\$([0-9,]+)", f"{title} {desc}")
            budget = int(m_b.group(1).replace(",", "")) if m_b else None
            items.append({
                "id": hashlib.sha1(f"{src['name']}:{guid}".encode()).hexdigest()[:10],
                "source": src["name"],
                "title": title,
                "org": src["name"],
                "budget_usd": budget,
                "url": link,
                "published": (node.findtext("pubDate") or "").strip(),
                "summary": desc,
            })
    return items


def score_item(item: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any] | None:
    blob = f"{item['title']} {item['summary']}".lower()
    for bad in cfg.get("exclude_keywords", []):
        if bad.lower() in blob:
            return None

    score = 30
    matched: list[str] = []
    for kw, pts in cfg.get("positive_keywords", {}).items():
        if re.search(rf"\b{re.escape(kw.lower())}\b", blob):
            score += int(pts)
            matched.append(kw)
    if (item.get("budget_usd") or 0) >= 1000:
        score += 10
        matched.append("budget>=1k")

    score = min(100, score)
    if score < int(cfg.get("min_score", 60)):
        return None
    out = dict(item)
    out["score"] = score
    out["matched_rules"] = matched
    return out


def run_pipeline(config_path: Path, out_dir: Path, reset_state: bool = False) -> dict[str, Any]:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    base_dir = config_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "seen.json"
    seen: dict[str, str] = {} if (reset_state or not state_path.exists()) else json.loads(state_path.read_text(encoding="utf-8"))

    raw: list[dict[str, Any]] = []
    for src in cfg.get("sources", []):
        raw.extend(load_source(base_dir, src))

    # Cross-source deduplication by normalized title
    deduped: dict[str, dict[str, Any]] = {}
    for item in raw:
        k = normalize_key(item["title"])
        if k not in deduped or len(item["summary"]) > len(deduped[k]["summary"]):
            deduped[k] = item

    today = dt.date.today().isoformat()
    scored: list[dict[str, Any]] = []
    for item in deduped.values():
        res = score_item(item, cfg)
        if res is None:
            continue
        title_key = normalize_key(res["title"])
        res["is_new"] = title_key not in seen
        seen.setdefault(title_key, today)
        scored.append(res)

    scored.sort(key=lambda r: (r["is_new"], r["score"], r.get("budget_usd") or 0), reverse=True)
    state_path.write_text(json.dumps(seen, indent=2, sort_keys=True), encoding="utf-8")

    md_lines = [
        f"# {cfg['name']} — {today}",
        "",
        f"Ingested **{len(raw)}** raw items ({len(deduped)} unique) → **{len(scored)}** qualified matches (**{sum(1 for x in scored if x['is_new'])} new**).",
        "",
    ]
    for i, r in enumerate(scored, 1):
        b = f" · **${r['budget_usd']:,}**" if r.get("budget_usd") else ""
        tag = "[NEW] " if r["is_new"] else ""
        md_lines.append(f"{i}. {tag}**[{r['title']}]({r['url']})** — Score **{r['score']}**{b}")
        md_lines.append(f"   - Source: `{r['source']}` · Signals: `{', '.join(r['matched_rules'])}`")
        md_lines.append(f"   - {r['summary']}")
        md_lines.append("")

    md_path = out_dir / "digest.md"
    md_path.write_text("\n".join(md_lines), encoding="utf-8")

    rows_html = "".join(
        f"<tr><td><strong>{html.escape(r['title'])}</strong><br/><small>{html.escape(r['summary'])}</small></td>"
        f"<td>{r['score']}</td><td>{('$' + format(r['budget_usd'], ',')) if r.get('budget_usd') else '—'}</td>"
        f"<td>{html.escape(', '.join(r['matched_rules']))}</td></tr>"
        for r in scored
    )
    html_doc = (
        f"<!doctype html><html><head><meta charset='utf-8'/><title>{html.escape(cfg['name'])}</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:860px;margin:24px auto;color:#111}"
        "table{width:100%;border-collapse:collapse}th,td{border-bottom:1px solid #ddd;padding:10px;text-align:left}</style>"
        f"</head><body><h1>{html.escape(cfg['name'])} ({today})</h1>"
        f"<p>{len(raw)} raw &rarr; {len(deduped)} unique &rarr; <strong>{len(scored)} matches</strong></p>"
        f"<table><thead><tr><th>Opportunity</th><th>Score</th><th>Budget</th><th>Signals</th></tr></thead><tbody>{rows_html}</tbody></table></body></html>"
    )
    html_path = out_dir / "digest.html"
    html_path.write_text(html_doc, encoding="utf-8")

    return {"raw": len(raw), "unique": len(deduped), "matched": len(scored), "new": sum(1 for x in scored if x["is_new"]), "md": str(md_path), "html": str(html_path)}


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default=Path("config.json"))
    p.add_argument("--out-dir", type=Path, default=Path("out"))
    p.add_argument("--reset-state", action="store_true")
    args = p.parse_args()
    summary = run_pipeline(args.config, args.out_dir, reset_state=args.reset_state)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
