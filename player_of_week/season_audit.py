#!/usr/bin/env python3
"""Audit Cricsheet coverage for every scheduled 2026 County Championship fixture.

This is deliberately an audit only: it does not calculate or publish season rankings.
"""
import argparse
import json
from pathlib import Path

from rating_engine import load_matches, load_rounds, match_round


def audit(root, data_dir):
    rounds = load_rounds(root / ".github/workflows/gameweek-threads.yml")
    archive = load_matches(data_dir)
    report = {
        "season": 2026,
        "competition": "County Championship",
        "archive_match_files": len(archive),
        "scheduled_gameweeks": len(rounds),
        "scheduled_fixtures": 0,
        "complete_fixtures": 0,
        "gameweeks": [],
        "limitations": [
            "A fixture is counted complete only when exactly one matching archive file is found, "
            "the match has a final outcome, both teams have innings data, and every innings has deliveries.",
            "This audit follows the repository's configured 2026 gameweek schedule. It cannot identify "
            "fixtures omitted from that schedule."
        ],
    }

    for number, round_data in sorted(rounds.items()):
        _, _, divisions = round_data
        expected = sum(len(fixtures) for _, fixtures in divisions)
        found, errors = match_round(number, round_data, archive)
        item = {
            "gameweek": number,
            "start_date": round_data[0],
            "end_date": round_data[1],
            "scheduled_fixtures": expected,
            "complete_fixtures": len(found),
            "status": "Complete" if not errors and len(found) == expected else "Incomplete",
            "complete_match_ids": [match["match_id"] for match in found],
            "issues": errors,
        }
        report["gameweeks"].append(item)
        report["scheduled_fixtures"] += expected
        report["complete_fixtures"] += len(found)

    report["missing_or_incomplete_fixtures"] = (
        report["scheduled_fixtures"] - report["complete_fixtures"]
    )
    report["overall_status"] = (
        "Complete" if report["missing_or_incomplete_fixtures"] == 0 else "Incomplete"
    )
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report = audit(args.root, args.data_dir)
    rendered = json.dumps(report, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
