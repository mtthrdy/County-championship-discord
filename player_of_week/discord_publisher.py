#!/usr/bin/env python3
"""Publish the five Go Well County Championship Player of the Week awards to Discord."""
import csv
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AWARDS = ROOT / "data/player-of-the-week/awards.csv"
RATINGS = ROOT / "data/player-of-the-week/ratings.csv"
PLAYERS = ROOT / "site/data/2026/players.json"
STATE = ROOT / "data/player-of-the-week/discord-post-state.json"
WEBHOOK = os.environ.get("DISCORD_POTW_WEBHOOK_URL", "").strip()
DRY_RUN = os.environ.get("DRY_RUN", "").strip().lower() == "true"


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def number(row, key):
    try:
        return float(row.get(key, ""))
    except (TypeError, ValueError):
        return None


def fmt(row, key, places=2):
    value = number(row, key)
    return "—" if value is None else f"{value:.{places}f}"


def build_awards(gameweek):
    awards = [r for r in read_csv(AWARDS)
              if r["season"] == "2026" and int(r["gameweek"]) == gameweek]
    overall_candidates = [r for r in awards
                          if r["award"] in ("Batter of the Week", "Bowler of the Week")
                          and r["status"] == "Awarded" and r["player"]]
    overall = max(overall_candidates, key=lambda r: number(r, "rating") or -1, default=None)

    players = json.loads(PLAYERS.read_text(encoding="utf-8"))
    divisions = {(p.get("player_id"), p.get("team")): p.get("division") for p in players}
    ratings = [r for r in read_csv(RATINGS)
               if r["season"] == "2026" and int(r["gameweek"]) == gameweek]
    for row in ratings:
        row["division"] = divisions.get((row.get("player_id"), row.get("team")))

    def winner(role, division):
        eligible = []
        for row in ratings:
            if row.get("role") != role or row.get("division") != division:
                continue
            threshold_met = (number(row, "runs") or 0) >= 50 if role == "batter" else (number(row, "wickets") or 0) >= 3
            if threshold_met:
                eligible.append(row)
        if role == "batter":
            eligible.sort(key=lambda r: (number(r, "rating") or -1, number(r, "runs") or 0,
                                         number(r, "average") or -1, number(r, "strike_rate") or -1), reverse=True)
        else:
            eligible.sort(key=lambda r: (number(r, "rating") or -1, number(r, "wickets") or 0,
                                         -(number(r, "average") if number(r, "average") is not None else 1e9),
                                         -(number(r, "economy") if number(r, "economy") is not None else 1e9)), reverse=True)
        return eligible[0] if eligible else None

    return [
        ("👑 Overall Player of the Week", overall, "overall"),
        ("🏏 Division 1 Batter of the Week", winner("batter", "Division One"), "batter"),
        ("🎯 Division 1 Bowler of the Week", winner("bowler", "Division One"), "bowler"),
        ("🏏 Division 2 Batter of the Week", winner("batter", "Division Two"), "batter"),
        ("🎯 Division 2 Bowler of the Week", winner("bowler", "Division Two"), "bowler"),
    ]


def award_value(row, role):
    if not row:
        return "No qualifying performance this gameweek."
    rating = fmt(row, "rating")
    if role == "batter":
        stats = f'{row.get("runs", "—")} runs · Average {fmt(row, "average")} · SR {fmt(row, "strike_rate")}'
    elif role == "bowler":
        stats = f'{row.get("wickets", "—")} wickets · Average {fmt(row, "average")} · Economy {fmt(row, "economy")}'
    else:
        stats = (f'{row.get("runs", "—")} runs · Average {fmt(row, "average")} · SR {fmt(row, "strike_rate")}'
                 if row.get("runs") else
                 f'{row.get("wickets", "—")} wickets · Average {fmt(row, "average")} · Economy {fmt(row, "economy")}')
    return f'**{row.get("player", "Unknown player")}** · {row.get("team", "County not recorded")}\n**{rating}/100**\n{stats}'


def make_payload(gameweek):
    records = [r for r in read_csv(AWARDS)
               if r["season"] == "2026" and int(r["gameweek"]) == gameweek]
    statuses = {r.get("data_status", "Unknown") for r in records}
    status = "Provisional" if "Provisional" in statuses else "Complete"
    labels = build_awards(gameweek)

    overall_label, overall_row, overall_role = labels[0]
    sections = [
        "# 🏏 PLAYERS OF THE WEEK",
        f"**COUNTY CHAMPIONSHIP · GAMEWEEK {gameweek}**",
        "---",
        "## 👑 OVERALL PLAYER OF THE WEEK",
        award_value(overall_row, overall_role),
        "---",
    ]
    for label, row, role in labels[1:]:
        sections.extend([
            f"### {label.upper()}",
            award_value(row, role),
            "---",
        ])

    if status == "Provisional":
        footer = ("⚠️ **PROVISIONAL DATA** — some scheduled matches are missing or "
                  "incomplete. These awards may change when the data is updated.")
    else:
        footer = "✅ **DATA COMPLETE** — all scheduled match data is complete for this gameweek."

    sections.extend([footer, "*Go Well · County Championship player ratings · Data: Cricsheet (ODC-BY 1.0)*"])
    content = "\\n".join(sections)
    if len(content) > 2000:
        raise ValueError(f"Discord message exceeds 2,000 characters ({len(content)}).")
    return {"content": content, "allowed_mentions": {"parse": []}}, status


def load_state():
    if not STATE.exists():
        return {}
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def deliver(payload, previous_message_id=None):
    base = WEBHOOK.split("?", 1)[0]
    if previous_message_id:
        url = base + "/messages/" + urllib.parse.quote(str(previous_message_id))
        method = "PATCH"
        payload["allowed_mentions"] = {"parse": []}
    else:
        url = base + "?wait=true"
        method = "POST"
    request = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "GoWell-PlayerOfTheWeek/1.0"},
        method=method)
    with urllib.request.urlopen(request, timeout=25) as response:
        body = response.read().decode("utf-8")
        if response.status not in (200, 201, 204):
            raise RuntimeError(f"Discord returned HTTP {response.status}")
        if body:
            return json.loads(body).get("id") or previous_message_id
    return previous_message_id


def main():
    if not AWARDS.exists() or not RATINGS.exists() or not PLAYERS.exists():
        raise SystemExit("Missing Go Well award, weekly ratings, or player-division data.")
    all_awards = read_csv(AWARDS)
    weeks = sorted({int(r["gameweek"]) for r in all_awards if r["season"] == "2026"})
    if not weeks:
        raise SystemExit("No 2026 County Championship awards are available.")
    gameweek = weeks[-1]
    payload, status = make_payload(gameweek)
    state = load_state()
    key = f"2026-{gameweek}"
    previous = state.get(key, {})
    print(f"Prepared five Go Well awards for 2026 Gameweek {gameweek} ({status}).")
    for field in payload["embeds"][0]["fields"]:
        print(field["name"] + ": " + field["value"].replace("\n", " | "))
    if DRY_RUN:
        print("DRY RUN — nothing sent to Discord.")
        return
    if not WEBHOOK:
        raise SystemExit("DISCORD_POTW_WEBHOOK_URL is not configured.")
    message_id = deliver(payload, previous.get("message_id"))
    state[key] = {"message_id": message_id, "data_status": status}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    print("Discord Player of the Week post delivered or updated successfully.")


if __name__ == "__main__":
    main()
