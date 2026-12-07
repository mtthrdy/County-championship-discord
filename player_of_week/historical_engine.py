#!/usr/bin/env python3
"""Build isolated 2025 Go Well datasets for all three men's county competitions.

Uses the established rating_engine and season_engine calculations unchanged.
Historical periods are generated from the dated Cricsheet archive rather than
reusing the 2026 fixture calendar.
"""
import argparse
import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import rating_engine
import season_engine

CONFIG = {
    "county-championship": {
        "name": "County Championship",
        "official_scheduled": 126,
        "expected_ball_matches": 126,
        "period_label": "Gameweek",
        "divisions": {
            "Essex": "Division One", "Hampshire": "Division One",
            "Nottinghamshire": "Division One", "Somerset": "Division One",
            "Surrey": "Division One", "Sussex": "Division One",
            "Warwickshire": "Division One", "Durham": "Division One",
            "Worcestershire": "Division One", "Yorkshire": "Division One",
            "Derbyshire": "Division Two", "Glamorgan": "Division Two",
            "Gloucestershire": "Division Two", "Kent": "Division Two",
            "Lancashire": "Division Two", "Leicestershire": "Division Two",
            "Middlesex": "Division Two", "Northamptonshire": "Division Two",
        },
    },
    "t20-blast": {
        "name": "T20 Blast",
        "official_scheduled": 133,
        "expected_ball_matches": 132,
        "period_label": "Match period",
        "divisions": {},
    },
    "one-day-cup": {
        "name": "One-Day Cup",
        "official_scheduled": 77,
        "expected_ball_matches": 75,
        "period_label": "Match period",
        "divisions": {},
    },
}


def get_date(obj):
    dates = obj.get("info", {}).get("dates", [])
    if not dates:
        return None
    try:
        return date.fromisoformat(str(dates[0])[:10])
    except ValueError:
        return None


def load_valid_matches(data_dir, competition):
    matches, issues = [], []
    for path in sorted(data_dir.rglob("*.json")):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(f"{path.name}: unreadable JSON ({exc})")
            continue
        info = obj.get("info", {})
        day = get_date(obj)
        if not day or day.year != 2025 or "innings" not in obj:
            continue
        teams = set(info.get("teams", []))
        innings = obj.get("innings", [])
        innings_teams = {item.get("team") for item in innings if item.get("team")}
        has_deliveries = all(
            any(over.get("deliveries") for over in innings_item.get("overs", []))
            for innings_item in innings
        )
        if len(teams) != 2 or not info.get("outcome"):
            issues.append(f"{path.stem} ({day}): missing teams or final outcome")
            continue
        # Some completed matches have only one recorded innings (for example,
        # a result reached before the second innings began). Keep the recorded
        # delivery data when an official outcome exists; do not invent an innings.
        if not innings or not has_deliveries:
            issues.append(f"{path.stem} ({day}): missing delivery data")
            continue
        division_map = CONFIG[competition]["divisions"]
        if competition == "county-championship":
            unknown = sorted(team for team in teams if team not in division_map)
            if unknown:
                issues.append(f"{path.stem} ({day}): unknown county team(s): {', '.join(unknown)}")
                continue
            division = division_map[next(iter(teams))]
            if any(division_map[team] != division for team in teams):
                issues.append(f"{path.stem} ({day}): teams assigned to different divisions")
                continue
        else:
            division = "Competition"
        matches.append({
            "match_id": path.stem,
            "obj": obj,
            "division": division,
            "date": day,
        })
    return matches, issues


def make_rounds(matches, period_label):
    buckets = defaultdict(list)
    for fixture in matches:
        monday = fixture["date"] - timedelta(days=fixture["date"].weekday())
        buckets[monday].append(fixture)

    rounds = {}
    fixtures_by_round = {}
    labels = {}
    for number, (monday, fixtures) in enumerate(sorted(buckets.items()), start=1):
        label = f"{period_label} {number}"
        divisions = defaultdict(list)
        for fixture in fixtures:
            fixture["stage_label"] = label
            teams = fixture["obj"]["info"]["teams"]
            divisions[fixture["division"]].append((teams[0], teams[1]))
        divisions_list = [(name, pairs) for name, pairs in sorted(divisions.items())]
        start = min(item["date"] for item in fixtures)
        end = max(item["date"] for item in fixtures)
        rounds[number] = (start.isoformat(), end.isoformat(), divisions_list)
        fixtures_by_round[number] = fixtures
        labels[number] = label
    return rounds, fixtures_by_round, labels


def write_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(competition, data_dir, register_dir, output_dir):
    config = CONFIG[competition]
    matches, source_issues = load_valid_matches(data_dir, competition)
    if len(matches) != config["expected_ball_matches"]:
        source_issues.append(
            f"Expected {config['expected_ball_matches']} playable 2025 matches; "
            f"found {len(matches)} valid Cricsheet match files."
        )
    rounds, fixtures_by_round, labels = make_rounds(matches, config["period_label"])
    names = rating_engine.load_player_names(
        register_dir / "people.csv", register_dir / "names.csv"
    )

    # Patch only the schedule/data loaders for this isolated historical build.
    # The underlying rating and statistical functions remain the production ones.
    def direct_match_round(number, _round_data, _archive):
        return fixtures_by_round[number], []

    original = {
        "rating_match_round": rating_engine.match_round,
        "season_match_round": season_engine.match_round,
        "season_load_rounds": season_engine.load_rounds,
        "season_load_matches": season_engine.load_matches,
    }
    try:
        rating_engine.match_round = direct_match_round
        season_engine.match_round = direct_match_round
        season_engine.load_rounds = lambda _path: rounds
        season_engine.load_matches = lambda _path: [
            (item["match_id"], item["obj"]) for item in matches
        ]
        season = season_engine.build_season(
            Path(__file__).resolve().parents[1], data_dir, register_dir
        )
        awards, weekly_ratings, details = [], [], {"2025": {}}
        for number, round_data in sorted(rounds.items()):
            result, errors = rating_engine.build_week(
                number, round_data, matches, 2025, names
            )
            if not result:
                source_issues.extend(errors)
                continue
            stage_label = labels[number]
            data_status = "Provisional" if source_issues or errors else "Complete"
            for row in result["awards"]:
                row["stage_label"] = stage_label
                row["data_status"] = data_status
                awards.append(row)
            for row in result["batters"] + result["bowlers"]:
                row["stage_label"] = stage_label
                row["data_status"] = data_status
                weekly_ratings.append(row)
            detail = result["award_details"]
            detail["stage_label"] = stage_label
            details["2025"][str(number)] = detail
    finally:
        rating_engine.match_round = original["rating_match_round"]
        season_engine.match_round = original["season_match_round"]
        season_engine.load_rounds = original["season_load_rounds"]
        season_engine.load_matches = original["season_load_matches"]

    actual = len(matches)
    expected = config["expected_ball_matches"]
    all_accounted = actual == expected and not source_issues
    season["season"] = 2025
    season["competition"] = config["name"]
    season["matches"] = {
        "scheduled": expected,
        "complete": actual,
        "incomplete": max(0, expected - actual),
        "official_scheduled": config["official_scheduled"],
        "abandoned_without_ball": config["official_scheduled"] - expected,
    }
    season["coverage"] = {
        "source": "Cricsheet",
        "archive_matches_2025": actual,
        "expected_ball_matches": expected,
        "official_scheduled_matches": config["official_scheduled"],
        "abandoned_without_ball": config["official_scheduled"] - expected,
        "verified": all_accounted,
        "note": "Scheduled fixtures abandoned without a ball are excluded from the expected Cricsheet delivery-file count.",
    }
    season["issues"] = list(source_issues)
    season["status"] = "Complete" if all_accounted else "Provisional"
    season["gameweeks"] = [
        {
            "gameweek": number,
            "scheduled": len(fixtures_by_round[number]),
            "complete": len(fixtures_by_round[number]),
            "status": "Complete",
            "label": labels[number],
        }
        for number, round_data in sorted(rounds.items())
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    serialisable = dict(season)
    serialisable["batters"] = [
        {key: value for key, value in row.items() if key != "matches"}
        for row in season["batters"]
    ]
    serialisable["bowlers"] = [
        {key: value for key, value in row.items() if key != "matches"}
        for row in season["bowlers"]
    ]
    serialisable.pop("player_search", None)
    (output_dir / "season.json").write_text(
        json.dumps(serialisable, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "players.json").write_text(
        json.dumps(season["player_search"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (output_dir / "gameweek-details.json").write_text(
        json.dumps(details, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    write_csv(output_dir / "awards.csv", awards, [
        "season", "gameweek", "stage_label", "award", "player", "team", "rating",
        "runs", "wickets", "average", "strike_rate", "economy", "status", "data_status"
    ])
    rating_columns = [
        "season", "gameweek", "stage_label", "role", "player", "player_id", "team",
        "matches", "runs", "balls_faced", "outs", "average", "strike_rate",
        "team_run_share", "runs_conceded", "legal_balls", "wickets", "economy",
        "team_wicket_share", "rating", "data_status"
    ]
    write_csv(output_dir / "ratings.csv", weekly_ratings, rating_columns)
    write_csv(output_dir / "batting.csv", season["batters"], [
        "player", "player_id", "team", "appearances", "county_completed_matches",
        "appearance_threshold", "eligible", "runs", "average", "strike_rate",
        "team_run_share", "rating"
    ])
    write_csv(output_dir / "bowling.csv", season["bowlers"], [
        "player", "player_id", "team", "appearances", "county_completed_matches",
        "appearance_threshold", "eligible", "wickets", "average", "economy",
        "team_wicket_share", "rating"
    ])

    summary = {
        "competition": competition,
        "season": 2025,
        "status": season["status"],
        "official_scheduled": config["official_scheduled"],
        "expected_ball_matches": expected,
        "valid_archive_matches": actual,
        "source_issues": source_issues,
        "periods": len(rounds),
        "players": len(season["player_search"]),
        "awards": len(awards),
        "output": str(output_dir),
    }
    print(json.dumps(summary, indent=2))
    if actual == 0:
        raise SystemExit(f"{competition}: no valid 2025 matches found; refusing to publish.")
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
