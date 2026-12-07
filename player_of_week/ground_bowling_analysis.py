#!/usr/bin/env python3
"""Build County Championship ground and bowling-style analysis from Cricsheet JSON.

This is an additive analytics pipeline. It does not modify Player of the Week ratings,
leaderboards, awards, or existing season files.
"""
import argparse
import csv
import json
import re
import statistics
from collections import defaultdict
from datetime import date
from pathlib import Path

CREDITED_WICKETS = {
    "bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket",
}
NON_LEGAL_EXTRAS = {"wides", "noballs"}


def normalise(value):
    return re.sub(r"[^a-z0-9]", "", str(value).casefold())


def load_styles(path):
    styles = {}
    if not path.exists():
        return styles
    with path.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            player_id = row.get("player_id", "").strip()
            category = row.get("type", "").strip().casefold()
            style = row.get("style", "").strip()
            if not player_id:
                continue
            if category not in {"pace", "spin"}:
                raise ValueError(
                    f"Invalid bowling type for {player_id}: use 'pace' or 'spin'."
                )
            if not style:
                raise ValueError(f"Missing bowling style for {player_id}.")
            styles[player_id] = {
                "type": category,
                "style": style,
                "source": row.get("source", "").strip(),
                "checked_on": row.get("checked_on", "").strip(),
            }
    return styles


def load_archive(folder, season):
    matches = []
    for path in sorted(folder.rglob("*.json")):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read {path}: {exc}") from exc
        info = obj.get("info", {})
        dates = info.get("dates", [])
        if not dates:
            continue
        match_date = date.fromisoformat(str(dates[0]))
        if match_date.year != season or not obj.get("innings"):
            continue
        matches.append((path.stem, obj, match_date.isoformat()))
    return matches


def player_identifier(info, player_name):
    return info.get("registry", {}).get("people", {}).get(player_name) or normalise(player_name)


def add_bucket(bucket, balls, runs, wickets):
    bucket["balls"] += balls
    bucket["runs_conceded"] += runs
    bucket["wickets"] += wickets


def finalise_bowling(bucket):
    balls = bucket["balls"]
    runs = bucket["runs_conceded"]
    wickets = bucket["wickets"]
    overs = balls / 6
    return {
        **bucket,
        "overs": round(overs, 2),
        "economy": round(runs / overs, 3) if overs else None,
        "average": round(runs / wickets, 3) if wickets else None,
        "strike_rate": round(balls / wickets, 3) if wickets else None,
    }


def build(season, archive_dir, styles_path):
    styles = load_styles(styles_path)
    matches = load_archive(archive_dir, season)
    innings_rows = []
    venue_buckets = defaultdict(lambda: {
        "matches": set(), "innings": 0, "runs": 0, "wickets": 0,
        "legal_balls": 0, "innings_totals": [],
    })
    type_buckets = defaultdict(lambda: {"balls": 0, "runs_conceded": 0, "wickets": 0})
    venue_type_buckets = defaultdict(lambda: {"balls": 0, "runs_conceded": 0, "wickets": 0})
    bowler_buckets = {}
    unresolved = {}
    venue_names = set()

    for match_id, obj, match_date in matches:
        info = obj.get("info", {})
        venue = (info.get("venue") or "Unknown venue").strip()
        venue_names.add(venue)
        teams = info.get("teams", [])
        match_teams = [team for team in teams if team]
        for innings_number, innings in enumerate(obj.get("innings", []), start=1):
            batting_team = innings.get("team", "Unknown team")
            opposition = next((team for team in match_teams if team != batting_team), "Unknown opposition")
            total_runs = total_wickets = legal_balls = 0
            batter_runs = extras_total = 0
            bowling_figures = defaultdict(lambda: {"balls": 0, "runs": 0, "wickets": 0})
            for over in innings.get("overs", []):
                for delivery in over.get("deliveries", []):
                    batter = delivery.get("batter", "Unknown batter")
                    bowler = delivery.get("bowler", "Unknown bowler")
                    batter_score = int(delivery.get("runs", {}).get("batter", 0) or 0)
                    extras = delivery.get("extras", {}) or {}
                    extras_score = sum(int(value or 0) for value in extras.values())
                    total_runs += batter_score + extras_score
                    batter_runs += batter_score
                    extras_total += extras_score
                    total_wickets += len(delivery.get("wickets", []))
                    legal = not any(extras.get(kind, 0) for kind in NON_LEGAL_EXTRAS)
                    if legal:
                        legal_balls += 1
                    conceded = batter_score + int(extras.get("wides", 0) or 0) + int(extras.get("noballs", 0) or 0)
                    bowler_id = player_identifier(info, bowler)
                    style = styles.get(bowler_id)
                    category = style["type"] if style else "unknown"
                    b = bowling_figures[bowler]
                    b["balls"] += int(legal)
                    b["runs"] += conceded
                    credited = 0
                    for dismissal in delivery.get("wickets", []):
                        kind = str(dismissal.get("kind", "")).casefold()
                        if kind in CREDITED_WICKETS:
                            credited += 1
                    b["wickets"] += credited
                    tb = type_buckets[category]
                    add_bucket(tb, int(legal), conceded, credited)
                    vtb = venue_type_buckets[(venue, category)]
                    add_bucket(vtb, int(legal), conceded, credited)
                    if bowler_id not in bowler_buckets:
                        bowler_buckets[bowler_id] = {
                            "player_id": bowler_id, "player": bowler, "type": category,
                            "style": style["style"] if style else None,
                            "balls": 0, "runs_conceded": 0, "wickets": 0, "matches": set(),
                        }
                    bb = bowler_buckets[bowler_id]
                    bb["balls"] += int(legal)
                    bb["runs_conceded"] += conceded
                    bb["wickets"] += credited
                    bb["matches"].add(match_id)
                    if not style:
                        unresolved.setdefault(bowler_id, {
                            "player_id": bowler_id, "player": bowler,
                            "matches": set(), "balls": 0, "wickets": 0,
                        })
                        unresolved[bowler_id]["matches"].add(match_id)
                        unresolved[bowler_id]["balls"] += int(legal)
                        unresolved[bowler_id]["wickets"] += credited

            overs_value = legal_balls / 6
            innings_rows.append({
                "season": season, "match_id": match_id, "date": match_date,
                "venue": venue, "innings": innings_number, "team": batting_team,
                "opposition": opposition, "runs": total_runs, "wickets": total_wickets,
                "overs": round(overs_value, 2), "legal_balls": legal_balls,
                "run_rate": round(total_runs / overs_value, 3) if overs_value else None,
                "batter_runs": batter_runs, "extras": extras_total,
            })
            vb = venue_buckets[venue]
            vb["matches"].add(match_id)
            vb["innings"] += 1
            vb["runs"] += total_runs
            vb["wickets"] += total_wickets
            vb["legal_balls"] += legal_balls
            vb["innings_totals"].append(total_runs)

    ground_summary = []
    for venue, bucket in sorted(venue_buckets.items()):
        count = bucket["innings"]
        balls = bucket["legal_balls"]
        ground_summary.append({
            "season": season, "venue": venue,
            "matches": len(bucket["matches"]), "innings": count,
            "total_runs": bucket["runs"], "total_wickets": bucket["wickets"],
            "legal_balls": balls, "average_innings_score": round(bucket["runs"] / count, 2) if count else None,
            "average_run_rate": round(bucket["runs"] / (balls / 6), 3) if balls else None,
            "average_wickets_per_innings": round(bucket["wickets"] / count, 2) if count else None,
            "median_innings_score": statistics.median(bucket["innings_totals"]) if count else None,
            "highest_innings_score": max(bucket["innings_totals"]) if count else None,
            "lowest_innings_score": min(bucket["innings_totals"]) if count else None,
        })

    bowling_types = [
        {"type": category, **finalise_bowling(bucket)}
        for category, bucket in sorted(type_buckets.items())
    ]
    bowling_by_venue = [
        {"venue": venue, "type": category, **finalise_bowling(bucket)}
        for (venue, category), bucket in sorted(venue_type_buckets.items())
    ]
    bowlers = []
    for row in bowler_buckets.values():
        bowlers.append({
            **finalise_bowling({k: row[k] for k in ("balls", "runs_conceded", "wickets")}),
            "player_id": row["player_id"], "player": row["player"], "type": row["type"],
            "style": row["style"], "matches": len(row["matches"]),
        })
    bowlers.sort(key=lambda row: (-row["wickets"], row["player"]))
    unresolved_rows = []
    for row in unresolved.values():
        unresolved_rows.append({
            "player_id": row["player_id"], "player": row["player"],
            "matches": len(row["matches"]), "legal_balls": row["balls"], "wickets": row["wickets"],
        })
    unresolved_rows.sort(key=lambda row: (-row["legal_balls"], row["player"]))

    classified_balls = sum(row["balls"] for row in bowling_types if row["type"] != "unknown")
    all_balls = sum(row["balls"] for row in bowling_types)
    metadata = {
        "season": season, "competition": "County Championship",
        "source": "Cricsheet County Championship JSON archive",
        "matches_in_archive": len(matches), "venues": len(venue_names),
        "innings": len(innings_rows), "bowler_classifications": len(styles),
        "classified_legal_balls": classified_balls, "total_legal_balls": all_balls,
        "classification_coverage_pct": round(100 * classified_balls / all_balls, 2) if all_balls else 0,
        "unclassified_bowlers": len(unresolved_rows),
        "notes": [
            "Bowling type is only assigned from the reviewed bowling_styles.csv mapping; unknown is never guessed.",
            "Bowler runs conceded include batter runs, wides and no-balls; byes and leg-byes are excluded.",
            "Bowler wickets include bowled, caught, caught and bowled, lbw, stumped and hit wicket.",
            "Innings totals include all batter runs and extras. Abandoned/no-ball fixtures are not present in the ball archive.",
        ],
    }
    return {
        "metadata": metadata,
        "ground_summary": {"season": season, "competition": "County Championship", "grounds": ground_summary},
        "ground_innings": {"season": season, "competition": "County Championship", "innings": innings_rows},
        "bowling_types": {"season": season, "competition": "County Championship", "overall": bowling_types, "by_venue": bowling_by_venue, "bowlers": bowlers},
        "unclassified_bowlers": unresolved_rows,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--season", type=int, required=True)
    parser.add_argument("--archive-dir", type=Path, required=True)
    parser.add_argument("--styles", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.season, args.archive_dir, args.styles)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, payload in result.items():
        if name == "unclassified_bowlers":
            path = args.output_dir / "unclassified-bowlers.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=["player_id", "player", "matches", "legal_balls", "wickets"])
                writer.writeheader()
                writer.writerows(payload)
        else:
            (args.output_dir / f"{name.replace('_', '-')}.json").write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
            )
    print(json.dumps(result["metadata"], indent=2))


if __name__ == "__main__":
    main()
