#!/usr/bin/env python3
"""Build cumulative 2026 County Championship season statistics and gameweek movement history."""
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



def build_overall_leaderboard(batters, bowlers, include_ineligible=False):
    """Combine eligible specialists and qualifying all-rounders."""
    records = {}
    for discipline, rows in (("batting", batters), ("bowling", bowlers)):
        for row in rows:
            key = (row["player_id"], row["team"])
            record = records.setdefault(key, {
                "player_id": row["player_id"], "player": row["player"], "team": row["team"],
                "division": row.get("division")
            })
            record[discipline] = row

    leaderboard = []
    for record in records.values():
        batting = record.get("batting")
        bowling = record.get("bowling")
        bat_eligible = bool(batting and batting["eligible"])
        bowl_eligible = bool(bowling and bowling["eligible"])
        is_all_rounder = bool(
            bat_eligible and bowl_eligible
            and (batting.get("runs") or 0) >= 300
            and (bowling.get("wickets") or 0) >= 15
        )
        if is_all_rounder:
            player_type = "all-rounder"
            score = (batting["rating"] + bowling["rating"]) / 2
        else:
            candidates = []
            if batting and (bat_eligible or include_ineligible):
                candidates.append(("batter", batting["rating"]))
            if bowling and (bowl_eligible or include_ineligible):
                candidates.append(("bowler", bowling["rating"]))
            if not candidates:
                continue
            player_type, score = max(candidates, key=lambda item: item[1])

        entry = {
            "player_id": record["player_id"], "player": record["player"],
            "team": record["team"], "player_type": player_type,
            "eligible": bat_eligible or bowl_eligible,
            "rating": round(score, 2),
        }
        if batting:
            entry["batting"] = {
                "eligible": bat_eligible, "rating": batting["rating"],
                "runs": batting.get("runs"), "average": batting.get("average"),
                "strike_rate": batting.get("strike_rate"),
                "team_run_share": batting.get("team_run_share"),
                "appearances": batting["appearances"],
                "appearance_threshold": batting["appearance_threshold"],
            }
        if bowling:
            entry["bowling"] = {
                "eligible": bowl_eligible, "rating": bowling["rating"],
                "wickets": bowling.get("wickets"), "average": bowling.get("average"),
                "economy": bowling.get("economy"),
                "team_wicket_share": bowling.get("team_wicket_share"),
                "appearances": bowling["appearances"],
                "appearance_threshold": bowling["appearance_threshold"],
            }
        leaderboard.append(entry)

    leaderboard.sort(key=lambda row: (-row["rating"], norm(row["player"]), norm(row["team"])))
    for position, row in enumerate(leaderboard, start=1):
        row["rank"] = position
    return leaderboard


def add_leaderboard_movement(rows, previous_ranks):
    """Attach movement against the immediately preceding gameweek."""
    current_ranks = {}
    for row in rows:
        key = (row["player_id"], row["team"])
        previous = previous_ranks.get(key)
        row["previous_rank"] = previous
        row["movement"] = ("new" if previous is None else "up" if row["rank"] < previous else "down" if row["rank"] > previous else "unchanged")
        current_ranks[key] = row["rank"]
    return current_ranks


def build_season(root, data_dir, register_dir=None):
    rounds = load_rounds(root / ".github/workflows/gameweek-threads.yml")
    archive = load_matches(data_dir)
    division_by_team = {}
    for _, _, divisions in rounds.values():
        for division, fixtures in divisions:
            for home, away in fixtures:
                division_by_team[home] = division
                division_by_team[away] = division
    names = (load_player_names(register_dir / "people.csv", register_dir / "names.csv")
             if register_dir else {})

    complete_matches = []
    issues = []
    scheduled = 0
    gameweeks = []
    matches_by_gameweek = {}
    issues_by_gameweek = {}
    for number, round_data in sorted(rounds.items()):
        expected = sum(len(fixtures) for _, fixtures in round_data[2])
        scheduled += expected
        fixtures, errors = match_round(number, round_data, archive)
        complete_matches.extend(fixtures)
        matches_by_gameweek[number] = fixtures
        issues_by_gameweek[number] = list(errors)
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
            row["division"] = division_by_team.get(row["team"])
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

    overall = build_overall_leaderboard(batters, bowlers)
    overall_all = build_overall_leaderboard(batters, bowlers, include_ineligible=True)

    # Recalculate the combined leaderboard after each gameweek using cumulative
    # season-to-date figures. Each snapshot compares with the immediately prior
    # gameweek, not the last time an individual happened to appear.
    gameweek_snapshots = []
    cumulative_matches = []
    previous_ranks = {}
    previous_ranks_all = {}
    cumulative_has_issues = False
    final_movement = {}
    final_movement_all = {}
    for gameweek in sorted(rounds):
        cumulative_matches.extend(matches_by_gameweek.get(gameweek, []))
        cumulative_has_issues = cumulative_has_issues or bool(issues_by_gameweek.get(gameweek))
        snapshot_batting, snapshot_bowling = collect_stats(cumulative_matches, names)
        snapshot_appearances = Counter()
        snapshot_county_matches = Counter()
        for match in cumulative_matches:
            info = match["obj"]["info"]
            for county in info.get("teams", []):
                snapshot_county_matches[county] += 1
            for county, squad in info.get("players", {}).items():
                for player in squad:
                    snapshot_appearances[(player_id(info, player), county)] += 1

        for rows in (snapshot_batting, snapshot_bowling):
            for row in rows.values():
                row["appearances"] = snapshot_appearances[(row["player_id"], row["team"])]
                completed = snapshot_county_matches[row["team"]]
                row["county_completed_matches"] = completed
                row["appearance_threshold"] = appearance_threshold(completed)
                row["eligible"] = is_eligible(row["appearances"], completed)

        snapshot_batters = rate_players(snapshot_batting, BAT_WEIGHTS, {
            "runs": True, "average": True, "strike_rate": True, "team_run_share": True,
        })
        snapshot_bowlers = rate_players(snapshot_bowling, BOWL_WEIGHTS, {
            "wickets": True, "average": False, "economy": False, "team_wicket_share": True,
        })
        snapshot_overall = build_overall_leaderboard(snapshot_batters, snapshot_bowlers)
        snapshot_overall_all = build_overall_leaderboard(snapshot_batters, snapshot_bowlers, include_ineligible=True)
        current_ranks = add_leaderboard_movement(snapshot_overall, previous_ranks)
        current_ranks_all = add_leaderboard_movement(snapshot_overall_all, previous_ranks_all)
        snapshot_rows = []
        for row in snapshot_overall:
            snapshot_rows.append({
                "player_id": row["player_id"], "player": row["player"],
                "team": row["team"], "division": row.get("division"), "rank": row["rank"],
                "previous_rank": row["previous_rank"], "movement": row["movement"],
                "rating": row["rating"], "player_type": row["player_type"],
            })
        snapshot_rows_all = [{
            "player_id": row["player_id"], "player": row["player"],
            "team": row["team"], "division": row.get("division"), "rank": row["rank"],
            "previous_rank": row["previous_rank"], "movement": row["movement"],
            "rating": row["rating"], "player_type": row["player_type"],
            "eligible": row["eligible"],
        } for row in snapshot_overall_all]
        gameweek_snapshots.append({
            "gameweek": gameweek,
            "status": "Provisional" if cumulative_has_issues else "Complete",
            "matches_complete_to_date": len(cumulative_matches),
            "overall": snapshot_rows,
            "overall_all": snapshot_rows_all,
        })
        previous_ranks = current_ranks
        previous_ranks_all = current_ranks_all
        if gameweek == max(rounds):
            final_movement = {(row["player_id"], row["team"]): row for row in snapshot_rows}
            final_movement_all = {(row["player_id"], row["team"]): row for row in snapshot_rows_all}

    for row in overall:
        movement = final_movement.get((row["player_id"], row["team"]))
        row["previous_rank"] = movement.get("previous_rank") if movement else None
        row["movement"] = movement.get("movement", "new") if movement else "new"
    for row in overall_all:
        movement = final_movement_all.get((row["player_id"], row["team"]))
        row["previous_rank"] = movement.get("previous_rank") if movement else None
        row["movement"] = movement.get("movement", "new") if movement else "new"

    # Search records are keyed by player identity and county.
    search_records = {}
    for discipline, rows in (("batting", batters), ("bowling", bowlers)):
        for row in rows:
            key = (row["player_id"], row["team"])
            record = search_records.setdefault(key, {
                "player_id": row["player_id"],
                "player": row["player"],
                "team": row["team"], "division": row.get("division"),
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
        "all_rounder_threshold": {"runs": 300, "wickets": 15},
        "overall": overall,
        "overall_all": overall_all,
        "gameweek_snapshots": gameweek_snapshots,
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
        json.dumps(result["player_search"], indent=2) + "\n", encoding="utf-8"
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
