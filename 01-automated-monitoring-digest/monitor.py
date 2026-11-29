#!/usr/bin/env python3
"""Zero-dependency multi-source JSON/RSS monitor, rule scorer, deduplicator, and digest exporter."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import tempfile
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

MAX_FEED_BYTES = 5 * 1024 * 1024


def normalize_key(text: str) -> str:
    norm = unicodedata.normalize("NFKC", str(text)).casefold()
    return re.sub(r"\W+", "", norm, flags=re.UNICODE)


def _safe_url(u: str) -> str:
    raw = str(u or "").strip()
    if not raw:
        return ""
    p = urllib.parse.urlsplit(raw)
    if p.scheme.lower() not in ("http", "https") or not p.netloc:
        return ""
    return urllib.parse.quote(raw, safe=":/?#&=%.-_~+,;@")


def _md_text(s: str) -> str:
    collapsed = html.escape(" ".join(str(s or "").split()))
    return re.sub(r"([\\`*_\[\]()#|!])", r"\\\1", collapsed)


def _parse_budget(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if not math.isfinite(val) or val < 0:
            return None
        return int(round(val))
    m = re.search(r"([0-9][0-9,]*)", str(val))
    if not m:
        return None
    try:
        parsed = int(m.group(1).replace(",", ""))
        return parsed if parsed >= 0 else None
    except ValueError:
        return None


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_source(base_dir: Path, src: dict[str, Any], default_priority: int = 0) -> list[dict[str, Any]]:
    stype = src["type"]
    priority = int(src.get("priority", default_priority))
    if "url" in src:
        url = _safe_url(src["url"])
        if not url:
            raise ValueError(f"{src['name']}: refused non-http(s) source URL")
        req = urllib.request.Request(url, headers={"User-Agent": "PortfolioMonitor/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw_bytes = resp.read(MAX_FEED_BYTES + 1)
        if len(raw_bytes) > MAX_FEED_BYTES:
            raise ValueError(f"{src['name']}: feed exceeds {MAX_FEED_BYTES} bytes")
    else:
        raw_bytes = (base_dir / src["path"]).read_bytes()
        if len(raw_bytes) > MAX_FEED_BYTES:
            raise ValueError(f"{src['name']}: local feed exceeds {MAX_FEED_BYTES} bytes")

    items: list[dict[str, Any]] = []
    if stype == "json":
        for row in json.loads(raw_bytes.decode("utf-8")):
            title = str(row.get("title", "")).strip()
            items.append({
                "id": str(row.get("id") or hashlib.sha1(title.encode()).hexdigest()[:10]),
                "source": src["name"],
                "priority": priority,
                "title": title,
                "org": str(row.get("org", src["name"])).strip(),
                "budget_usd": _parse_budget(row.get("budget_usd")),
                "url": _safe_url(str(row.get("url", ""))),
                "published": str(row.get("published", "")).strip(),
                "summary": str(row.get("summary", "")).strip(),
            })
    elif stype == "rss":
        head = raw_bytes[:65536].lower()
        if b"<!entity" in head or b"<!doctype" in head:
            raise ValueError(f"{src['name']}: refused XML with DOCTYPE/ENTITY declaration")
        root = ET.fromstring(raw_bytes)
        for node in root.findall("./channel/item"):
            title = (node.findtext("title") or "").strip()
            link = _safe_url(node.findtext("link") or "")
            desc = (node.findtext("description") or "").strip()
            guid = (node.findtext("guid") or link or title).strip()
            m_b = re.search(r"\$([0-9,]+)", f"{title} {desc}")
            budget = _parse_budget(m_b.group(1)) if m_b else None
            items.append({
                "id": hashlib.sha1(f"{src['name']}:{guid}".encode()).hexdigest()[:10],
                "source": src["name"],
                "priority": priority,
                "title": title,
                "org": src["name"],
                "budget_usd": budget,
                "url": link,
                "published": (node.findtext("pubDate") or "").strip(),
                "summary": desc,
            })
    else:
        raise ValueError(f"{src['name']}: unsupported source type {stype!r}")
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
    budget = _parse_budget(item.get("budget_usd"))
    if (budget or 0) >= 1000:
        score += 10
        matched.append("budget>=1k")

    score = min(100, score)
    if score < int(cfg.get("min_score", 60)):
        return None
    out = dict(item)
    out["budget_usd"] = budget
    out["score"] = score
    out["matched_rules"] = matched
    return out


def run_pipeline(config_path: Path, out_dir: Path, reset_state: bool = False) -> dict[str, Any]:
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    base_dir = config_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / "seen.json"
    seen: dict[str, str] = {} if (reset_state or not state_path.exists()) else json.loads(state_path.read_text(encoding="utf-8"))

    sources = cfg.get("sources", [])
    raw: list[dict[str, Any]] = []
    for idx, src in enumerate(sources):
        # Earlier sources in config have higher default trust priority so untrusted
        # trailing feeds cannot overwrite or suppress higher-priority sources.
        default_prio = len(sources) - idx
        raw.extend(load_source(base_dir, src, default_priority=default_prio))

    # Cross-source deduplication by Unicode-normalized title (fallback to source:id
    # when title collapses to empty). Higher-priority source always wins; summary
    # length only breaks ties within equal priority.
    deduped: dict[str, dict[str, Any]] = {}
    for item in raw:
        title_key = normalize_key(item["title"])
        k = title_key or f"{item['source']}:{item['id']}"
        cur = deduped.get(k)
        if cur is None:
            deduped[k] = item
        else:
            new_prio = int(item.get("priority", 0))
            cur_prio = int(cur.get("priority", 0))
            if new_prio > cur_prio or (new_prio == cur_prio and len(item["summary"]) > len(cur["summary"])):
                deduped[k] = item

    today = dt.date.today().isoformat()
    scored: list[dict[str, Any]] = []
    for item in deduped.values():
        res = score_item(item, cfg)
        if res is None:
            continue
        seen_key = f"{res['source']}:{res['id']}"
        res["is_new"] = seen_key not in seen
        seen.setdefault(seen_key, today)
        scored.append(res)

    scored.sort(key=lambda r: (r["is_new"], r["score"], r.get("budget_usd") or 0), reverse=True)

    md_lines = [
        f"# {_md_text(cfg['name'])} — {today}",
        "",
        f"Ingested **{len(raw)}** raw items ({len(deduped)} unique) → **{len(scored)}** qualified matches (**{sum(1 for x in scored if x['is_new'])} new**).",
        "",
    ]
    for i, r in enumerate(scored, 1):
        b = f" · **${r['budget_usd']:,}**" if r.get("budget_usd") else ""
        tag = "[NEW] " if r["is_new"] else ""
        url = _safe_url(r.get("url", ""))
        title_md = _md_text(r["title"])
        link = f"[{title_md}](<{url}>)" if url else title_md
        md_lines.append(f"{i}. {tag}**{link}** — Score **{r['score']}**{b}")
        md_lines.append(f"   - Source: `{_md_text(r['source'])}` · Signals: `{_md_text(', '.join(r['matched_rules']))}`")
        md_lines.append(f"   - {_md_text(r['summary'])}")
        md_lines.append("")

    md_path = out_dir / "digest.md"
    _atomic_write_text(md_path, "\n".join(md_lines))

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
    _atomic_write_text(html_path, html_doc)

    # Commit seen.json atomically AFTER digests are written so a render failure never loses [NEW] flags.
    _atomic_write_text(state_path, json.dumps(seen, indent=2, sort_keys=True))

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
