#!/usr/bin/env python3
"""Build cumulative 2026 County Championship season statistics.

This produces separate batting and bowling leaderboards. A combined Player of
the Season table is deliberately not emitted until the all-rounder definition
has been agreed.
"""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

from rating_engine import (
    BAT_WEIGHTS, BOWL_WEIGHTS, collect_stats, load_matches, load_player_names,
    load_rounds, match_round, norm, player_id, rate_players,
)


def appearance_threshold(completed_matches):
    """Minimum county appearances required: 75%, rounded up."""
    return math.ceil(0.75 * completed_matches)


def is_eligible(appearances, completed_matches):
    return appearances >= appearance_threshold(completed_matches)


def build_season(root, data_dir, register_dir=None):
    rounds = load_rounds(root / ".github/workflows/gameweek-threads.yml")
    archive = load_matches(data_dir)
    names = (load_player_names(register_dir / "people.csv", register_dir / "names.csv")
             if register_dir else {})

    complete_matches = []
    issues = []
    scheduled = 0
    gameweeks = []
    for number, round_data in sorted(rounds.items()):
        expected = sum(len(fixtures) for _, fixtures in round_data[2])
        scheduled += expected
        fixtures, errors = match_round(number, round_data, archive)
        complete_matches.extend(fixtures)
        issues.extend({"gameweek": number, "issue": error} for error in errors)
        gameweeks.append({
            "gameweek": number, "scheduled": expected, "complete": len(fixtures),
            "status": "Complete" if not errors and len(fixtures) == expected else "Incomplete",
        })

    batting, bowling = collect_stats(complete_matches, names)
    appearances = Counter()
    county_matches = Counter()
    for match in complete_matches:
        info = match["obj"]["info"]
        for county in info.get("teams", []):
            county_matches[county] += 1
        for county, squad in info.get("players", {}).items():
            for player in squad:
                appearances[(player_id(info, player), county)] += 1

    def enrich(rows):
        for row in rows.values():
            row["appearances"] = appearances[(row["player_id"], row["team"])]
            row["county_completed_matches"] = county_matches[row["team"]]
            row["appearance_threshold"] = appearance_threshold(row["county_completed_matches"])
            row["eligible"] = is_eligible(row["appearances"], row["county_completed_matches"])

    enrich(batting)
    enrich(bowling)

    batters = rate_players(batting, BAT_WEIGHTS, {
        "runs": True, "average": True, "strike_rate": True, "team_run_share": True,
    })
    bowlers = rate_players(bowling, BOWL_WEIGHTS, {
        "wickets": True, "average": False, "economy": False, "team_wicket_share": True,
    })
    for rows in (batters, bowlers):
        rows.sort(key=lambda row: (row["eligible"], row["rating"]), reverse=True)
        rank = 0
        for row in rows:
            if row["eligible"]:
                rank += 1
                row["rank"] = rank
            else:
                row["rank"] = None

    # Search records are keyed by player identity and county. They combine
    # the player's batting and bowling entries without inventing a combined score.
    search_records = {}
    for discipline, rows in (("batting", batters), ("bowling", bowlers)):
        for row in rows:
            key = (row["player_id"], row["team"])
            record = search_records.setdefault(key, {
                "player_id": row["player_id"],
                "player": row["player"],
                "team": row["team"],
            })
            if discipline == "batting":
                record["batting"] = {
                    "rank": row["rank"], "eligible": row["eligible"],
                    "rating": row["rating"], "runs": row.get("runs"),
                    "average": row.get("average"), "strike_rate": row.get("strike_rate"),
                    "team_run_share": row.get("team_run_share"),
                    "appearances": row["appearances"],
                    "county_completed_matches": row["county_completed_matches"],
                    "appearance_threshold": row["appearance_threshold"],
                }
            else:
                record["bowling"] = {
                    "rank": row["rank"], "eligible": row["eligible"],
                    "rating": row["rating"], "wickets": row.get("wickets"),
                    "average": row.get("average"), "economy": row.get("economy"),
                    "team_wicket_share": row.get("team_wicket_share"),
                    "appearances": row["appearances"],
                    "county_completed_matches": row["county_completed_matches"],
                    "appearance_threshold": row["appearance_threshold"],
                }

    search_index = sorted(
        search_records.values(),
        key=lambda row: (norm(row["player"]), norm(row["team"]), row["player_id"])
    )

    return {
        "season": 2026,
        "competition": "County Championship",
        "matches": {
            "scheduled": scheduled,
            "complete": len(complete_matches),
            "incomplete": scheduled - len(complete_matches),
        },
        "status": "Provisional" if issues else "Complete",
        "gameweeks": gameweeks,
        "issues": issues,
        "eligibility_rule": "At least 75% of the county's completed matches, rounded up; any playing-XI appearance counts.",
        "batters": batters,
        "bowlers": bowlers,
        "player_search": search_index,
        "combined_player_of_the_season": {
            "status": "Not calculated",
            "reason": "The agreed all-rounder contribution threshold has not yet been specified.",
        },
    }


def write_csv(path, rows):
    columns = [
        "player", "player_id", "team", "appearances", "county_completed_matches",
        "appearance_threshold", "eligible", "runs", "average", "strike_rate",
        "team_run_share", "wickets", "economy", "team_wicket_share", "rating",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--register-dir", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    result = build_season(args.root, args.data_dir, args.register_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    serialisable = dict(result)
    serialisable["batters"] = [{k: v for k, v in row.items() if k != "matches"} for row in result["batters"]]
    serialisable["bowlers"] = [{k: v for k, v in row.items() if k != "matches"} for row in result["bowlers"]]
    (args.output_dir / "players.json").write_text(
        json.dumps(result["player_search"], indent=2) + "\\n", encoding="utf-8"
    )
    serialisable.pop("player_search", None)
    (args.output_dir / "season.json").write_text(json.dumps(serialisable, indent=2) + "\n", encoding="utf-8")
    write_csv(args.output_dir / "batting.csv", result["batters"])
    write_csv(args.output_dir / "bowling.csv", result["bowlers"])
    print(json.dumps({
        "status": result["status"], "matches": result["matches"],
        "gameweeks": result["gameweeks"], "issues": result["issues"],
        "batters": len(result["batters"]), "bowlers": len(result["bowlers"]),
    }, indent=2))


if __name__ == "__main__":
    main()
