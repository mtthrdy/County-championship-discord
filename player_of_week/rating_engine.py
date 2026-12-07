#!/usr/bin/env python3
"""County Championship weekly player ratings from the Cricsheet JSON archive."""
import argparse
import ast
import csv
import json
import math
import re
from datetime import date
from pathlib import Path

BAT_WEIGHTS = {"runs": 40, "average": 25, "strike_rate": 15, "team_run_share": 20}
BOWL_WEIGHTS = {"wickets": 40, "average": 30, "team_wicket_share": 20, "economy": 10}
BOWLER_WICKETS = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
NON_DISMISSALS = {"retired hurt", "retired not out"}


def norm(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def load_rounds(path):
    source = path.read_text(encoding="utf-8")
    found = re.search(r"ROUNDS\s*=\s*(\{.*?\n\s{10}\})\s*\n\s{10}# Venue information", source, re.S)
    if not found:
        raise ValueError("Could not read the gameweek fixture schedule; no ratings calculated.")
    rounds = ast.literal_eval(found.group(1))
    if not isinstance(rounds, dict) or not rounds:
        raise ValueError("The gameweek fixture schedule is empty or invalid.")
    return {int(k): v for k, v in rounds.items()}


def load_matches(folder):
    result = []
    for path in sorted(folder.rglob("*.json")):
        try:
            obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unreadable Cricsheet file {path.name}: {exc}") from exc
        if "info" in obj and "innings" in obj:
            result.append((path.stem, obj))
    return result


def match_round(number, round_data, archive):
    start_s, end_s, divisions = round_data
    start, end = date.fromisoformat(start_s), date.fromisoformat(end_s)
    expected = [(division, home, away) for division, fixtures in divisions
                for home, away in fixtures]
    found, errors, used = [], [], set()

    for division, home, away in expected:
        pair = {norm(home), norm(away)}
        candidates = []
        for match_id, obj in archive:
            info = obj.get("info", {})
            teams, dates = {norm(t) for t in info.get("teams", [])}, info.get("dates", [])
            if len(teams) != 2 or teams != pair or not dates:
                continue
            try:
                match_date = date.fromisoformat(str(dates[0]))
            except ValueError:
                continue
            if start <= match_date <= end:
                candidates.append((match_id, obj))

        if len(candidates) != 1:
            errors.append(f"{home} v {away}: expected one archive match in {start}–{end}; found {len(candidates)}")
            continue

        match_id, obj = candidates[0]
        if match_id in used:
            errors.append(f"{home} v {away}: duplicate match-file match ({match_id})")
            continue
        used.add(match_id)
        info = obj.get("info", {})
        innings = obj.get("innings", [])
        innings_teams = {norm(i.get("team", "")) for i in innings if i.get("team")}
        fixture_errors = []
        if not info.get("outcome"):
            fixture_errors.append(f"{home} v {away}: no final match outcome in archive ({match_id})")
        if len(innings) < 2 or innings_teams != pair:
            fixture_errors.append(f"{home} v {away}: innings data does not cover both teams ({match_id})")
        if any(not any(o.get("deliveries") for o in i.get("overs", [])) for i in innings):
            fixture_errors.append(f"{home} v {away}: an innings has no delivery data ({match_id})")
        if fixture_errors:
            errors.extend(fixture_errors)
            continue
        found.append({"match_id": match_id, "obj": obj, "division": division})

    if len(found) != len(expected) and not errors:
        errors.append(f"Gameweek {number}: fixture count mismatch.")
    return found, errors


def player_id(info, name):
    return info.get("registry", {}).get("people", {}).get(name) or norm(name)

MANUAL_PLAYER_NAMES = {
    "d26e0405": "Martin Andersson",
    "c5cc48bc": "Matt Critchley",
    "1db6e336": "Ben McKinney",
    "a63dfe8a": "James Sales",
    "23dee937": "George Balderson",
    "a510bdd3": "Ed Barnard",
    "4c0f3806": "Ben Raine",
    "9e707e02": "Kiran Carlson",
    "5c86c3c2": "James Taylor",
    "86e0f3f0": "Wayne Madsen",
    "39d608d4": "Fergus O'Neill",
    "c672e80e": "Jordan Clark",
    "9c643d7b": "James Coles",
    "d34a2268": "Max Holden",
    "4167f30b": "Ian Holland",
    "fe4ebca0": "Jack Haynes",
    "d74ce089": "Daaryoush Ahmed",
    "ba9258a7": "Tom Abell",
    "39e2c0fd": "Ben Allison",
    "876dbe2d": "Dan Mousley",
    "10b79140": "Tawanda Muyeye",
    "aa710a58": "Emilio Gay",
    "521595e7": "James Rew",
    "b9877635": "Tom Bailey",
    "219cc59e": "Dillon Pennington",
    "894b2d25": "Matthew Potts",
    "efe3fcc5": "Ricardo Vasconcelos",
    "2ed569a0": "Rahul Chahar",
    "7f7f658b": "Sean Hunt",
    "c96a215f": "Jake Lehmann",
    "52912da9": "Eddie Jack",
    "27fc5808": "Henry Crocombe",
    "78c12883": "Sonny Baker",
    "a77472dc": "Grant Stewart",
    "8f938a32": "Daniel Bell-Drummond",
    "52d884b9": "Ben Compton",
    "e871a7a1": "Ben Sanderson",
    "b03303ca": "Liam Guthrie",
    "07c8a2f4": "Luke Procter",
    "19708692": "Matt Parkinson",
    "3dcd1e8d": "Matt Milnes",
    "e9987a94": "Craig Overton",
    "8f2dfebf": "Matthew Fisher",
    "15b39832": "Ryan Hadley",
    "6e6fb538": "Leus du Plooy",
    "679cd31e": "Sam Cook",
    "ed8faea2": "Tom Clark",
}


def load_player_names(people_path, names_path):
    """Map Cricsheet person IDs to readable first-name/surname display names."""
    with people_path.open(newline="", encoding="utf-8") as f:
        people = list(csv.DictReader(f))
    variants = {}
    with names_path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            variants.setdefault(row["identifier"], set()).add(row["name"].strip())

    result = {}
    for person in people:
        identifier = person.get("identifier", "").strip()
        primary = person.get("name", "").strip()
        if not identifier or not primary:
            continue
        surname = primary.split()[-1]
        candidates = set(variants.get(identifier, set()))
        candidates.update(filter(None, (primary, person.get("unique_name", "").strip())))
        full_names = set()
        for candidate in candidates:
            parts = candidate.split()
            if len(parts) < 2 or norm(parts[-1]) != norm(surname):
                continue
            first = parts[0].strip(".")
            # Exclude initials such as "D", "DG" and "D.G."; accept real first names.
            if len(first) < 2 or not first[0].isalpha() or not first[1:].islower():
                continue
            full_names.add((first, parts[-1]))
        first_names = {first.casefold() for first, _ in full_names}
        if len(first_names) == 1 and full_names:
            first, last = sorted(full_names, key=lambda pair: (len(pair[0]), pair[0].casefold()))[0]
            result[identifier] = f"{first} {last}"
    result.update(MANUAL_PLAYER_NAMES)
    return result


def display_player_name(info, name, player_names):
    identifier = player_id(info, name)
    return player_names.get(identifier, name)


def collect_stats(matches, player_names=None):
    player_names = player_names or {}
    batting, bowling = {}, {}

    def row_for(store, key, name, team):
        if key not in store:
            store[key] = {"player_id": key[0], "player": name, "team": team, "matches": set()}
        return store[key]

    for match in matches:
        obj, match_id = match["obj"], match["match_id"]
        info = obj["info"]
        teams = info["teams"]

        for innings_no, innings in enumerate(obj["innings"], 1):
            batting_team = innings["team"]
            bowling_team = next(t for t in teams if t != batting_team)
            total_runs, credited_wickets = 0, 0
            batters, bowlers, deliveries = set(), set(), []

            for over in innings.get("overs", []):
                for ball in over.get("deliveries", []):
                    batter, bowler = ball.get("batter"), ball.get("bowler")
                    if not batter or not bowler:
                        raise ValueError(f"{match_id}: innings {innings_no} has a delivery without batter/bowler.")
                    runs, extras = ball.get("runs", {}), ball.get("extras", {})
                    batter_runs = int(runs.get("batter", 0))
                    total = int(runs.get("total", batter_runs))
                    total_runs += total

                    bid, wid = player_id(info, batter), player_id(info, bowler)
                    batters.add((bid, display_player_name(info, batter, player_names)))
                    non_striker = ball.get("non_striker")
                    if non_striker:
                        batters.add((player_id(info, non_striker), display_player_name(info, non_striker, player_names)))
                    bowlers.add((wid, display_player_name(info, bowler, player_names)))

                    wides = int(extras.get("wides", 0))
                    no_balls = int(extras.get("noballs", extras.get("no_balls", 0)))
                    byes = int(extras.get("byes", 0))
                    legbyes = int(extras.get("legbyes", extras.get("leg_byes", 0)))
                    penalty = int(extras.get("penalty", 0))
                    legal = wides == 0 and no_balls == 0
                    conceded = total - byes - legbyes - penalty
                    wickets = ball.get("wickets", [])
                    credited_wickets += sum(
                        str(w.get("kind", "")).casefold() in BOWLER_WICKETS for w in wickets
                    )
                    deliveries.append((bid, batter, wid, bowler, batter_runs,
                                       0 if wides else 1, int(legal), conceded, wickets))

            if not deliveries:
                raise ValueError(f"{match_id}: innings {innings_no} contains no deliveries.")

            for pid, name in batters:
                row = row_for(batting, (pid, batting_team), name, batting_team)
                row["matches"].add(match_id)
                row["team_runs_denominator"] = row.get("team_runs_denominator", 0) + total_runs
                row.setdefault("outs", 0)
                row.setdefault("runs", 0)
                row.setdefault("balls_faced", 0)

            for pid, name in bowlers:
                row = row_for(bowling, (pid, bowling_team), name, bowling_team)
                row["matches"].add(match_id)
                row["team_wickets_denominator"] = row.get("team_wickets_denominator", 0) + credited_wickets
                row.setdefault("wickets", 0)
                row.setdefault("runs_conceded", 0)
                row.setdefault("legal_balls", 0)

            for bid, batter, wid, bowler, batter_runs, faced, legal, conceded, wickets in deliveries:
                batting[(bid, batting_team)]["runs"] += batter_runs
                batting[(bid, batting_team)]["balls_faced"] += faced

                for wicket in wickets:
                    dismissed = wicket.get("player_out")
                    kind = str(wicket.get("kind", "")).casefold()
                    if dismissed and kind not in NON_DISMISSALS:
                        dismissed_key = (player_id(info, dismissed), batting_team)
                        if dismissed_key in batting:
                            batting[dismissed_key]["outs"] += 1
                    if kind in BOWLER_WICKETS:
                        bowling[(wid, bowling_team)]["wickets"] += 1

                bowling[(wid, bowling_team)]["runs_conceded"] += conceded
                bowling[(wid, bowling_team)]["legal_balls"] += legal

    for r in batting.values():
        r["average"] = r["runs"] / r["outs"] if r["outs"] else None
        r["strike_rate"] = r["runs"] * 100 / r["balls_faced"] if r["balls_faced"] else None
        r["team_run_share"] = r["runs"] / r["team_runs_denominator"] if r["team_runs_denominator"] else None
    for r in bowling.values():
        r["average"] = r["runs_conceded"] / r["wickets"] if r["wickets"] else None
        r["economy"] = r["runs_conceded"] * 6 / r["legal_balls"] if r["legal_balls"] else None
        r["team_wicket_share"] = (
            r["wickets"] / r["team_wickets_denominator"]
            if r["team_wickets_denominator"] else None
        )
    return batting, bowling



def collect_innings_scorecards(fixtures, player_names=None):
    """Return innings-by-innings batting and bowling figures keyed by player and team."""
    player_names = player_names or {}
    result = {}

    for match in fixtures:
        obj, match_id = match["obj"], match["match_id"]
        info = obj.get("info", {})
        teams = info.get("teams", [])
        dates = info.get("dates", [])
        match_date = str(dates[0]) if dates else ""
        venue = info.get("venue", "")
        division = match.get("division", "")

        for innings_no, innings in enumerate(obj.get("innings", []), 1):
            batting_team = innings.get("team", "")
            bowling_team = next((team for team in teams if team != batting_team), "")
            batting_rows, bowling_rows = {}, {}

            for over_data in innings.get("overs", []):
                over_number = int(over_data.get("over", 0)) + 1
                over_bowlers = {}
                for ball in over_data.get("deliveries", []):
                    batter, bowler = ball.get("batter"), ball.get("bowler")
                    if not batter or not bowler:
                        continue
                    batter_id, bowler_id = player_id(info, batter), player_id(info, bowler)
                    batter_name = display_player_name(info, batter, player_names)
                    bowler_name = display_player_name(info, bowler, player_names)
                    runs = ball.get("runs", {})
                    extras = ball.get("extras", {})
                    batter_runs = int(runs.get("batter", 0))
                    total_runs = int(runs.get("total", batter_runs))
                    wides = int(extras.get("wides", 0))
                    no_balls = int(extras.get("noballs", extras.get("no_balls", 0)))
                    byes = int(extras.get("byes", 0))
                    legbyes = int(extras.get("legbyes", extras.get("leg_byes", 0)))
                    penalty = int(extras.get("penalty", 0))
                    legal = wides == 0 and no_balls == 0
                    conceded = total_runs - byes - legbyes - penalty

                    bat_key = (batter_id, batting_team)
                    bat = batting_rows.setdefault(bat_key, {
                        "player_id": batter_id, "player": batter_name, "team": batting_team,
                        "runs": 0, "balls": 0, "fours": 0, "sixes": 0,
                        "dismissal": "Not out"
                    })
                    bat["runs"] += batter_runs
                    if wides == 0:
                        bat["balls"] += 1
                    if batter_runs == 4:
                        bat["fours"] += 1
                    elif batter_runs == 6:
                        bat["sixes"] += 1

                    bowl_key = (bowler_id, bowling_team)
                    bowl = bowling_rows.setdefault(bowl_key, {
                        "player_id": bowler_id, "player": bowler_name, "team": bowling_team,
                        "legal_balls": 0, "maidens": 0, "runs": 0, "wickets": 0,
                        "wides": 0, "no_balls": 0
                    })
                    bowl["legal_balls"] += int(legal)
                    bowl["runs"] += conceded
                    bowl["wides"] += wides
                    bowl["no_balls"] += no_balls
                    over_bowl = over_bowlers.setdefault(bowler_id, {
                        "player": bowler_name, "legal_balls": 0, "runs": 0
                    })
                    over_bowl["legal_balls"] += int(legal)
                    over_bowl["runs"] += conceded

                    for wicket in ball.get("wickets", []):
                        dismissed = wicket.get("player_out")
                        kind = str(wicket.get("kind", "")).casefold()
                        if dismissed and kind not in NON_DISMISSALS:
                            dismissed_id = player_id(info, dismissed)
                            dismissed_name = display_player_name(info, dismissed, player_names)
                            dismissed_key = (dismissed_id, batting_team)
                            dismissed_row = batting_rows.setdefault(dismissed_key, {
                                "player_id": dismissed_id, "player": dismissed_name, "team": batting_team,
                                "runs": 0, "balls": 0, "fours": 0, "sixes": 0,
                                "dismissal": "Not out"
                            })
                            fielders = [
                                display_player_name(info, f.get("name", ""), player_names)
                                for f in wicket.get("fielders", []) if f.get("name")
                            ]
                            dismissal_text = kind.replace(" and ", " & ").title()
                            if fielders:
                                dismissal_text += " (" + ", ".join(fielders) + ")"
                            if kind in BOWLER_WICKETS:
                                dismissal_text += f", b {bowler_name}"
                                bowl["wickets"] += 1
                            dismissed_row["dismissal"] = dismissal_text

                for bowler_id, over_stats in over_bowlers.items():
                    if over_stats["legal_balls"] == 6 and over_stats["runs"] == 0:
                        bowling_rows[(bowler_id, bowling_team)]["maidens"] += 1

            match_label = {
                "match_id": match_id, "date": match_date, "venue": venue,
                "division": division, "innings": innings_no
            }
            for (pid, team), row in batting_rows.items():
                key = ("batter", pid, team)
                result.setdefault(key, []).append({
                    **match_label, "team": team, "opposition": bowling_team,
                    "batting": {k: row[k] for k in ("runs", "balls", "fours", "sixes", "dismissal")}
                })
            for (pid, team), row in bowling_rows.items():
                key = ("bowler", pid, team)
                result.setdefault(key, []).append({
                    **match_label, "team": team, "opposition": batting_team,
                    "bowling": {
                        "overs": f"{row['legal_balls'] // 6}.{row['legal_balls'] % 6}",
                        "legal_balls": row["legal_balls"], "maidens": row["maidens"],
                        "runs": row["runs"], "wickets": row["wickets"],
                        "economy": (row["runs"] * 6 / row["legal_balls"]) if row["legal_balls"] else None,
                        "wides": row["wides"], "no_balls": row["no_balls"]
                    }
                })

    for innings in result.values():
        innings.sort(key=lambda item: (item.get("date", ""), item.get("match_id", ""), item.get("innings", 0)))
    return result


def percentiles(rows, field, higher_is_better=True):
    values = sorted(((key, row[field]) for key, row in rows.items() if row.get(field) is not None), key=lambda item: item[1])
    n, result, i = len(values), {}, 0
    while i < n:
        j = i
        while j + 1 < n and values[j + 1][1] == values[i][1]:
            j += 1
        if n == 1 or (i == 0 and j == n - 1):
            score = 50.0
        else:
            rank = ((i + 1) + (j + 1)) / 2
            score = 100 * (rank - 1) / (n - 1)
        if not higher_is_better:
            score = 100 - score
        for k in range(i, j + 1):
            result[values[k][0]] = score
        i = j + 1
    return result


def rate_players(rows, weights, directions):
    scores = {field: percentiles(rows, field, directions[field]) for field in weights}
    result = []
    for key, row in rows.items():
        parts = [(weight, scores[field][key]) for field, weight in weights.items()
                 if key in scores[field]]
        if not parts:
            continue
        total_weight = sum(weight for weight, _ in parts)
        item = dict(row)
        item["rating"] = round(sum(w * s for w, s in parts) / total_weight, 2)
        item["matches"] = len(row["matches"])
        result.append(item)
    return result


def build_week(number, round_data, archive, season, player_names=None):
    fixtures, errors = match_round(number, round_data, archive)
    if not fixtures:
        return None, errors or [f"Gameweek {number}: no complete matches available."]

    data_status = "Provisional" if errors else "Complete"
    batting, bowling = collect_stats(fixtures, player_names)
    batters = rate_players(batting, BAT_WEIGHTS, {
        "runs": True, "average": True, "strike_rate": True, "team_run_share": True
    })
    bowlers = rate_players(bowling, BOWL_WEIGHTS, {
        "wickets": True, "average": False, "economy": False, "team_wicket_share": True
    })
    for row in batters:
        row.update(season=season, gameweek=number, role="batter", data_status=data_status)
    for row in bowlers:
        row.update(season=season, gameweek=number, role="bowler", data_status=data_status)

    eligible_bat = [r for r in batters if r["runs"] >= 50]
    eligible_bowl = [r for r in bowlers if r["wickets"] >= 3]
    eligible_bat.sort(key=lambda r: (r["rating"], r["runs"], r.get("average") or -1,
                                     r.get("strike_rate") or -1), reverse=True)
    eligible_bowl.sort(key=lambda r: (r["rating"], r["wickets"],
                                      -(r["average"] if r.get("average") is not None else math.inf),
                                      -(r["economy"] if r.get("economy") is not None else math.inf)),
                       reverse=True)

    awards = []
    for award, eligible, role in (
        ("Batter of the Week", eligible_bat, "batter"),
        ("Bowler of the Week", eligible_bowl, "bowler"),
    ):
        if eligible:
            winner = eligible[0]
            awards.append({
                "season": season, "gameweek": number, "award": award,
                "player": winner["player"], "team": winner["team"], "rating": winner["rating"],
                "runs": winner.get("runs"), "wickets": winner.get("wickets"),
                "average": winner.get("average"), "strike_rate": winner.get("strike_rate"),
                "economy": winner.get("economy"), "status": "Awarded", "data_status": data_status,
            })
        else:
            awards.append({
                "season": season, "gameweek": number, "award": award,
                "player": "", "team": "", "rating": None, "runs": None, "wickets": None,
                "average": None, "strike_rate": None, "economy": None,
                "status": "No qualifying performance", "data_status": data_status,
            })
    innings_scorecards = collect_innings_scorecards(fixtures, player_names)
    award_details = {"players": {}}
    # Store scorecards for every eligible player, including divisional winners.
    for role, rows in (("batter", [r for r in batters if r["runs"] >= 50]),
                       ("bowler", [r for r in bowlers if r["wickets"] >= 3])):
        for row in rows:
            innings = innings_scorecards.get((role, row["player_id"], row["team"]), [])
            if innings:
                key = f"{role}|{row['player_id']}|{row['team']}"
                award_details["players"][key] = {
                    "player": row["player"], "team": row["team"], "innings": innings
                }
    for award, role in (("Batter of the Week", "batter"), ("Bowler of the Week", "bowler")):
        winner = next((row for row in (batters if role == "batter" else bowlers)
                       if row["player"] == next((a["player"] for a in awards if a["award"] == award), None)
                       and row["team"] == next((a["team"] for a in awards if a["award"] == award), None)), None)
        if winner:
            award_details[role] = award_details["players"].get(
                f"{role}|{winner['player_id']}|{winner['team']}",
                {"player": winner["player"], "team": winner["team"], "innings": []}
            )
    return {"fixtures": fixtures, "batters": batters, "bowlers": bowlers, "awards": awards,
            "award_details": award_details, "data_status": data_status,
            "incomplete_fixtures": errors}, []


def upsert_csv(path, rows, key_fields, columns):
    existing = []
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    new_keys = {tuple(str(r.get(k, "")) for k in key_fields) for r in rows}
    kept = [r for r in existing if tuple(str(r.get(k, "")) for k in key_fields) not in new_keys]
    merged = kept + rows
    merged.sort(key=lambda r: (int(r.get("season", 0)), int(r.get("gameweek", 0)),
                               str(r.get("role", r.get("award", ""))), str(r.get("player", ""))))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in merged:
            writer.writerow({k: ("" if v is None or isinstance(v, set) else v) for k, v in row.items()})


def fmt(value):
    return "—" if value is None else f"{value:.2f}"


def write_report(path, result, season, number):
    lines = [f"# County Championship Player Ratings — {season}, Gameweek {number}", ""]
    if result["data_status"] == "Provisional":
        lines += ["> **PROVISIONAL — INCOMPLETE MATCH DATA.** These rankings use only the complete matches available. They are not a definitive comparison across the full gameweek and may change if missing data becomes available.", "",
                  "### Missing or incomplete fixtures", ""]
        lines.extend(f"- {error}" for error in result["incomplete_fixtures"])
        lines += ["", f"Matches included: {len(result['fixtures'])}", "", "## Awards"]
    else:
        lines += [f"Data status: {result['data_status']}", "",
                  f"Matches included: {len(result['fixtures'])}", "", "## Awards"]
    for award in result["awards"]:
        if award["status"] != "Awarded":
            lines.append(f"- **{award['award']}:** No qualifying performance.")
        elif award["award"] == "Batter of the Week":
            lines.append(f"- **Batter of the Week:** {award['player']} ({award['team']}) — "
                         f"{award['rating']:.2f}/100; {award['runs']} runs, average "
                         f"{fmt(award['average'])}, strike rate {fmt(award['strike_rate'])}.")
        else:
            lines.append(f"- **Bowler of the Week:** {award['player']} ({award['team']}) — "
                         f"{award['rating']:.2f}/100; {award['wickets']} wickets, average "
                         f"{fmt(award['average'])}, economy {fmt(award['economy'])}.")
    lines += ["", "## Top batters", "",
              "| Rank | Player | County | Runs | Average | Strike rate | Rating |",
              "|---:|---|---|---:|---:|---:|---:|"]
    for i, r in enumerate(sorted(result["batters"], key=lambda x: x["rating"], reverse=True)[:10], 1):
        lines.append(f"| {i} | {r['player']} | {r['team']} | {r['runs']} | "
                     f"{fmt(r['average'])} | {fmt(r['strike_rate'])} | {r['rating']:.2f} |")
    lines += ["", "## Top bowlers", "",
              "| Rank | Player | County | Wickets | Average | Economy | Rating |",
              "|---:|---|---|---:|---:|---:|---:|"]
    for i, r in enumerate(sorted(result["bowlers"], key=lambda x: x["rating"], reverse=True)[:10], 1):
        lines.append(f"| {i} | {r['player']} | {r['team']} | {r['wickets']} | "
                     f"{fmt(r['average'])} | {fmt(r['economy'])} | {r['rating']:.2f} |")
    lines += ["", "---",
              ("PROVISIONAL: Ratings are relative only to players in the complete matches available; missing or incomplete fixtures are excluded. Awards may change if the missing data becomes available."
               if result["data_status"] == "Provisional" else
               "Ratings are relative to players in all scheduled matches in this gameweek."),
              "Data: Cricsheet County Championship JSON archive, ODC-BY 1.0."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--register-dir", type=Path, help="Directory containing Cricsheet people.csv and names.csv")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--gameweek", type=int)
    parser.add_argument("--today", default=date.today().isoformat())
    args = parser.parse_args()

    rounds = load_rounds(args.root / ".github/workflows/gameweek-threads.yml")
    archive = load_matches(args.data_dir)
    player_names = (load_player_names(args.register_dir / "people.csv", args.register_dir / "names.csv")
                    if args.register_dir else {})
    print(f"Loaded {len(player_names)} full player names from the Cricsheet People Register.")
    today = date.fromisoformat(args.today)
    base = args.root / "data/player-of-the-week"
    ratings, awards = [], []
    details_path = args.root / "site/data/gameweek-details.json"
    if details_path.exists():
        try:
            gameweek_details = json.loads(details_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            gameweek_details = {}
    else:
        gameweek_details = {}

    for number, round_data in sorted(rounds.items()):
        start_s, end_s, _ = round_data
        if args.gameweek is not None and number != args.gameweek:
            continue
        if args.gameweek is None and date.fromisoformat(end_s) >= today:
            continue

        season = int(start_s[:4])
        result, errors = build_week(number, round_data, archive, season, player_names)
        if errors:
            print(f"INCOMPLETE — Gameweek {number}: " + "; ".join(errors))
            continue

        ratings.extend(result["batters"] + result["bowlers"])
        awards.extend(result["awards"])
        season_key, week_key = str(season), str(number)
        gameweek_details.setdefault(season_key, {})[week_key] = result["award_details"]
        if errors:
            print(f"PROVISIONAL — Gameweek {number}: " + "; ".join(errors))
        write_report(base / "reports" / f"{season}-gameweek-{number:02d}.md", result, season, number)
        print(f"Processed {season} Gameweek {number}: {len(result['fixtures'])} matches.")

    if ratings:
        columns = ["season", "gameweek", "role", "player", "player_id", "team", "matches",
                   "runs", "balls_faced", "outs", "average", "strike_rate", "team_run_share",
                   "runs_conceded", "legal_balls", "wickets", "economy", "team_wicket_share", "rating", "data_status"]
        upsert_csv(base / "ratings.csv", ratings, ("season", "gameweek", "role", "player_id"), columns)
    if awards:
        columns = ["season", "gameweek", "award", "player", "team", "rating", "runs", "wickets",
                   "average", "strike_rate", "economy", "status", "data_status"]
        upsert_csv(base / "awards.csv", awards, ("season", "gameweek", "award"), columns)
    if gameweek_details:
        details_path.parent.mkdir(parents=True, exist_ok=True)
        details_path.write_text(json.dumps(gameweek_details, ensure_ascii=False, separators=(",", ":")) + "\n",
                                encoding="utf-8")


if __name__ == "__main__":
    main()
