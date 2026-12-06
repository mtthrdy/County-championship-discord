#!/usr/bin/env python3
"""Build independent 2026 Go Well datasets for the men's T20 Blast and One-Day Cup.

Match-level source: Cricsheet competition-specific JSON archives.  The published
fixture totals are checked against the ECB's 2026 competition formats: 115 T20
Blast matches and 77 One-Day Cup matches.  If coverage differs, outputs remain
provisional rather than silently presenting archive coverage as complete.
"""
import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import rating_engine
import season_engine

CONFIG = {
    "t20-blast": {
        "name": "T20 Blast",
        "expected_matches": 115,
        "knockouts": {
            "2026-07-15": "Quarter-finals",
            "2026-07-18": "Finals Day",
        },
    },
    "one-day-cup": {
        "name": "One-Day Cup",
        "expected_matches": 77,
        "knockouts": {
            "2026-08-14": "Quarter-finals",
            "2026-08-16": "Semi-finals",
            "2026-09-20": "Final",
        },
    },
}


def match_date(obj):
    dates = obj.get("info", {}).get("dates", [])
    if not dates:
        return None
    try:
        return date.fromisoformat(str(dates[0])[:10])
    except ValueError:
        return None


def valid_match(obj):
    info = obj.get("info", {})
    teams = set(info.get("teams", []))
    innings = obj.get("innings", [])
    innings_teams = {item.get("team") for item in innings if item.get("team")}
    if len(teams) != 2 or not info.get("outcome"):
        return False, "missing teams or final outcome"
    if len(innings) < 2 or innings_teams != teams:
        return False, "innings do not cover both teams"
    if any(not any(over.get("deliveries") for over in innings_item.get("overs", []))
           for innings_item in innings[:2]):
        return False, "one or more innings have no delivery data"
    return True, ""


def stage_for(comp, day):
    return CONFIG[comp]["knockouts"].get(day.isoformat(), "Group Stage")


def load_competition_matches(data_dir, comp):
    matches, issues = [], []
    for path in sorted(data_dir.rglob("*.json")):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(f"{path.name}: unreadable JSON ({exc})")
            continue
        if "info" not in obj or "innings" not in obj:
            continue
        day = match_date(obj)
        if not day or day.year != 2026:
            continue
        ok, reason = valid_match(obj)
        if not ok:
            issues.append(f"{path.stem} ({day}): {reason}")
            continue
        matches.append({
            "match_id": path.stem,
            "obj": obj,
            "division": stage_for(comp, day),
            "date": day,
        })
    return matches, issues


def make_rounds(matches):
    """Group group-stage fixtures into Monday-Sunday matchweeks; keep knockouts distinct."""
    buckets = defaultdict(list)
    for fixture in matches:
        day = fixture["date"]
        stage = fixture["division"]
        if stage != "Group Stage":
            key = (stage, day.isoformat())
        else:
            monday = day - timedelta(days=day.weekday())
            key = ("Group Stage", monday.isoformat())
        buckets[key].append(fixture)

    rounds = {}
    group_week = 0
    ordered = sorted(buckets.items(), key=lambda item: min(f["date"] for f in item[1]))
    for number, ((stage, period), fixtures) in enumerate(ordered, start=1):
        start = min(f["date"] for f in fixtures)
        end = max(f["date"] for f in fixtures)
        if stage == "Group Stage":
            group_week += 1
            label = f"Group Stage · Matchweek {group_week}"
        else:
            label = stage
        for fixture in fixtures:
            fixture["stage_label"] = label
        # The fourth item is the exact, already-validated fixture list.  The
        # patched match_round function below uses it directly, avoiding fuzzy
        # team/date rematching and preserving double-headers.
        divisions = [(label, [(f["obj"]["info"]["teams"][0],
                               f["obj"]["info"]["teams"][1]) for f in fixtures])]
        rounds[number] = (start.isoformat(), end.isoformat(), divisions, fixtures, label)
    return rounds


def write_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(comp, data_dir, register_dir, output_dir):
    config = CONFIG[comp]
    archive, issues = load_competition_matches(data_dir, comp)
    rounds = make_rounds(archive)
    names = rating_engine.load_player_names(register_dir / "people.csv",
                                              register_dir / "names.csv")

    # Reuse the established, tested Go Well rating and season calculations.
    # Only the fixture source changes; the three competitions never share data.
    direct_match_round = lambda number, round_data, _archive: (round_data[3], [])
    rating_engine.match_round = direct_match_round
    season_engine.match_round = direct_match_round
    season_engine.load_rounds = lambda _path: rounds

    season = season_engine.build_season(Path(__file__).resolve().parents[1],
                                        data_dir, register_dir)
    season["competition"] = config["name"]
    season["season"] = 2026
    expected = config["expected_matches"]
    complete = len(archive)
    coverage_issues = list(issues)
    if complete != expected:
        coverage_issues.append(
            f"Cricsheet archive contains {complete} valid 2026 matches; "
            f"the ECB 2026 format schedules {expected}."
        )
    season["matches"] = {
        "scheduled": expected,
        "complete": complete,
        "incomplete": max(0, expected - complete),
    }
    season["coverage"] = {
        "source": "Cricsheet",
        "archive_matches_2026": complete,
        "expected_matches": expected,
        "verified_against_fixture_total": complete == expected and not issues,
        "note": "A matching total is a coverage check, not a match-by-match ECB fixture reconciliation.",
    }
    season["issues"] = [
        {"gameweek": None, "issue": item} for item in coverage_issues
    ] + season.get("issues", [])
    provisional = bool(coverage_issues) or complete != expected or season.get("status") == "Provisional"
    season["status"] = "Provisional" if provisional else "Complete"

    awards, weekly_ratings, details = [], [], {"2026": {}}
    for number, round_data in sorted(rounds.items()):
        result, errors = rating_engine.build_week(number, round_data, archive, 2026, names)
        if not result:
            continue
        stage_label = round_data[4]
        status = "Provisional" if provisional or errors else "Complete"
        for row in result["awards"]:
            row["stage_label"] = stage_label
            row["data_status"] = status
            awards.append(row)
        for row in result["batters"] + result["bowlers"]:
            row["stage_label"] = stage_label
            row["data_status"] = status
            weekly_ratings.append(row)
        detail = result["award_details"]
        detail["stage_label"] = stage_label
        details["2026"][str(number)] = detail

    output_dir.mkdir(parents=True, exist_ok=True)
    serialisable = dict(season)
    serialisable["batters"] = [{k: v for k, v in row.items() if k != "matches"}
                               for row in season["batters"]]
    serialisable["bowlers"] = [{k: v for k, v in row.items() if k != "matches"}
                               for row in season["bowlers"]]
    (output_dir / "players.json").write_text(
        json.dumps(season["player_search"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    serialisable.pop("player_search", None)
    (output_dir / "season.json").write_text(
        json.dumps(serialisable, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    write_csv(output_dir / "awards.csv", awards, [
        "season", "gameweek", "stage_label", "award", "player", "team", "rating",
        "runs", "wickets", "average", "strike_rate", "economy", "status", "data_status"
    ])
    write_csv(output_dir / "ratings.csv", weekly_ratings, [
        "season", "gameweek", "stage_label", "role", "player", "player_id", "team",
        "matches", "runs", "balls_faced", "outs", "average", "strike_rate",
        "team_run_share", "runs_conceded", "legal_balls", "wickets", "economy",
        "team_wicket_share", "rating", "data_status"
    ])
    (output_dir / "gameweek-details.json").write_text(
        json.dumps(details, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8")
    summary = {
        "competition": comp,
        "status": season["status"],
        "expected_matches": expected,
        "valid_archive_matches": complete,
        "excluded_or_unreadable": len(issues),
        "match_periods": len(rounds),
        "players": len(season["player_search"]),
        "weekly_awards": len(awards),
        "issues": coverage_issues[:30],
    }
    print(json.dumps(summary, indent=2))
    if complete == 0:
        raise SystemExit("No valid 2026 competition matches found; refusing to publish empty data.")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--competition", required=True, choices=sorted(CONFIG))
    parser.add_argument("--data-dir", type=Path, required=True)
    parser.add_argument("--register-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    build(args.competition, args.data_dir, args.register_dir, args.output_dir)


if __name__ == "__main__":
    main()
