#!/usr/bin/env python3
"""Build verified player achievement counts from Cricsheet ball-by-ball archives."""
import argparse, csv, json, re
from collections import defaultdict
from pathlib import Path

CREDITED = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").casefold())

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--archive", type=Path, required=True)
    p.add_argument("--players", type=Path, required=True)
    p.add_argument("--awards", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--season", type=int, default=2026)
    a = p.parse_args()
    players = json.loads(a.players.read_text(encoding="utf-8"))
    by_id = {}
    by_name_team = defaultdict(list)
    for row in players:
        key = (str(row.get("player_id")), row.get("team", ""))
        by_id[key] = row
        by_name_team[(norm(row.get("player")), norm(row.get("team")))].append(key)
    known_teams = {norm(row.get("team")) for row in players if row.get("team")}
    counts = {key: {k: 0 for k in ("potw","fifties","centuries","double_centuries","five_wicket_hauls","hat_tricks","ten_wicket_hauls")} for key in by_id}
    def ensure(pid, name, team):
        key = (str(pid), team)
        if key not in counts:
            matches = by_name_team.get((norm(name), norm(team)), [])
            if len(matches) == 1: key = matches[0]
            else: return None
        return key

    for path in sorted(a.archive.rglob("*.json")):
        try: obj = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        info = obj.get("info", {})
        dates = info.get("dates", [])
        if not dates or not str(dates[0]).startswith(str(a.season) + "-"): continue
        teams_in_match = {norm(team) for team in info.get("teams", [])}
        if len(teams_in_match) != 2 or not teams_in_match.issubset(known_teams): continue
        registry = info.get("registry", {}).get("people", {})
        match_wickets = defaultdict(int)
        match_bowler_teams = {}
        for innings in obj.get("innings", []):
            batting_team = innings.get("team", "")
            teams = info.get("teams", [])
            bowling_team = next((t for t in teams if t != batting_team), "")
            scores = defaultdict(int)
            innings_wickets = defaultdict(int)
            previous_bowler = None
            wicket_streak = 0
            last_wicket_bowler = None
            for over in innings.get("overs", []):
                for ball in over.get("deliveries", []):
                    batter, bowler = ball.get("batter", ""), ball.get("bowler", "")
                    runs = ball.get("runs", {})
                    scores[batter] += int(runs.get("batter", 0))
                    bowler_id = registry.get(bowler, norm(bowler))
                    match_bowler_teams[bowler] = bowling_team
                    wickets = ball.get("wickets", [])
                    credited = [w for w in wickets if norm(w.get("kind", "").replace("_", " ")) in CREDITED]
                    if credited:
                        innings_wickets[bowler] += len(credited)
                        match_wickets[bowler] += len(credited)
                        # Consecutive deliveries by the same bowler, across over boundaries.
                        if last_wicket_bowler == bowler and wicket_streak == 1:
                            wicket_streak = 2
                        elif last_wicket_bowler == bowler and wicket_streak == 2:
                            wicket_streak = 3
                        else:
                            wicket_streak = 1
                        last_wicket_bowler = bowler
                        if wicket_streak >= 3:
                            key = ensure(bowler_id, bowler, bowling_team)
                            if key: counts[key]["hat_tricks"] += 1
                            wicket_streak = 0
                            last_wicket_bowler = None
                    else:
                        wicket_streak = 0
                        last_wicket_bowler = None
            for batter, score in scores.items():
                key = ensure(registry.get(batter, norm(batter)), batter, batting_team)
                if not key: continue
                if 50 <= score < 100: counts[key]["fifties"] += 1
                elif 100 <= score < 200: counts[key]["centuries"] += 1
                elif score >= 200: counts[key]["double_centuries"] += 1
            for bowler, wickets in innings_wickets.items():
                if wickets >= 5:
                    key = ensure(registry.get(bowler, norm(bowler)), bowler, bowling_team)
                    if key: counts[key]["five_wicket_hauls"] += 1
        for bowler, wickets in match_wickets.items():
            if wickets >= 10:
                team = match_bowler_teams.get(bowler)
                key = ensure(registry.get(bowler, norm(bowler)), bowler, team or "")
                if key:
                    counts[key]["ten_wicket_hauls"] += 1

    with a.awards.open(newline="", encoding="utf-8") as f:
        for award in csv.DictReader(f):
            if award.get("status", "").casefold() != "awarded": continue
            name, team = award.get("player", ""), award.get("team", "")
            candidates = by_name_team.get((norm(name), norm(team)), [])
            if not candidates:
                surname = norm(name.split()[-1] if name.split() else "")
                candidates = [key for key, row in by_id.items()
                              if norm(row.get("team")) == norm(team)
                              and norm(row.get("player","")).endswith(surname) and surname]
            if len(candidates) == 1: counts[candidates[0]]["potw"] += 1

    result = [{"player_id": key[0], "team": key[1], **values}
              for key, values in sorted(counts.items())]
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Published achievement counts for {len(result)} players")

if __name__ == "__main__": main()
