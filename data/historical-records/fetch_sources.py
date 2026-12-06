#!/usr/bin/env python3
"""Fetch and snapshot registered Wikipedia county first-class record tables.

This deliberately preserves tables by their surrounding section heading. It does
not guess that every table is a career leaderboard; a later reviewed mapping
step converts selected tables into the public historical-record dataset.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

API = "https://en.wikipedia.org/w/api.php"
USER_AGENT = "GoWellHistoricalRecordsBot/1.0 (https://github.com/mtthrdy/County-championship-discord; historical-records research)"


def fetch_page(title: str) -> dict:
    params = (
        "action=parse&prop=text%7Crevid%7Cdisplaytitle&page="
        + quote(title)
        + "&format=json&formatversion=2"
    )
    request = Request(f"{API}?{params}", headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if "error" in payload:
        raise RuntimeError(f"Wikipedia API error for {title}: {payload['error']}")
    return payload["parse"]


def clean(text: str) -> str:
    return re.sub(r"\\s+", " ", text).strip()


def extract_tables(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(".mw-parser-output") or soup
    tables = []
    current_section = "Lead"
    for child in content.find_all(["h2", "h3", "h4", "table"], recursive=False):
        if child.name in {"h2", "h3", "h4"}:
            current_section = clean(child.get_text(" ", strip=True))
            continue
        classes = child.get("class", [])
        if "infobox" in classes or "navbox" in classes or "metadata" in classes:
            continue
        rows = []
        for tr in child.select("tr"):
            cells = tr.find_all(["th", "td"], recursive=False)
            values = [clean(cell.get_text(" ", strip=True)) for cell in cells]
            if values:
                rows.append(values)
        if rows:
            tables.append({
                "section": current_section,
                "table_class": classes,
                "rows": rows,
            })
    return tables


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--only", nargs="*", help="County names to fetch")
    args = parser.parse_args()
    root = Path(args.root)
    registry_path = root / "data/historical-records/source_registry.json"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    selected = {name.casefold() for name in args.only or []}
    fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    output = root / "data/historical-records/snapshots"
    output.mkdir(parents=True, exist_ok=True)
    results = []
    failures = []

    for county in registry["counties"]:
        if selected and county["county"].casefold() not in selected:
            continue
        if not county.get("page_title") or not county.get("url"):
            continue
        try:
            page = fetch_page(county["page_title"])
            tables = extract_tables(page.get("text", ""))
            snapshot = {
                "county": county["county"],
                "competition_scope": "first-class",
                "source_page_title": page.get("title", county["page_title"]),
                "source_url": county["url"],
                "page_revision_id": page.get("revid"),
                "display_title": page.get("displaytitle"),
                "retrieved_at": fetched_at,
                "verification_status": "unverified",
                "table_count": len(tables),
                "tables": tables,
            }
            target = output / (re.sub(r"[^a-z0-9]+", "-", county["county"].lower()).strip("-") + ".json")
            target.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
            results.append({"county": county["county"], "tables": len(tables), "revision": page.get("revid")})
            time.sleep(1.0)
        except Exception as exc:  # report each county; do not silently skip failures
            failures.append({"county": county["county"], "error": str(exc)})

    manifest = {
        "dataset": "county_first_class_historical_record_source_snapshots",
        "competition_scope": "first-class",
        "retrieved_at": fetched_at,
        "verification_status": "unverified",
        "results": results,
        "failures": failures,
    }
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
