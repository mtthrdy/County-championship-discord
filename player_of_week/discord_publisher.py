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
    _, overall_row, overall_role = labels[0]
    if not overall_row:
        raise RuntimeError("No Overall Player of the Week is available.")

    overall = award_value(overall_row, overall_role).replace("\n", " · ")
    content = (
        f"# 🏏 PLAYERS OF THE WEEK · GAMEWEEK {gameweek}\n"
        f"## 👑 OVERALL PLAYER OF THE WEEK\n{overall}\n\n"
        "The four divisional award scorecards are shown below."
    )
    if status == "Provisional":
        content += "\n\n⚠️ **PROVISIONAL DATA** — these awards may change as match data is completed."
    else:
        content += "\n\n✅ **DATA COMPLETE** — all scheduled match data is complete for this gameweek."
    content += "\n*Go Well · County Championship player ratings · Cricsheet (ODC-BY 1.0)*"

    screenshot_dir = Path(os.environ.get("POTW_SCREENSHOT_DIR", "/tmp/potw-scorecards"))
    image_specs = [
        ("division-1-batter.png", labels[1]),
        ("division-1-bowler.png", labels[2]),
        ("division-2-batter.png", labels[3]),
        ("division-2-bowler.png", labels[4]),
    ]
    embeds, attachments = [], []
    for index, (filename, (label, row, role)) in enumerate(image_specs):
        path = screenshot_dir / filename
        if not row or not path.is_file():
            raise RuntimeError(f"Missing winner or Go Well scorecard screenshot: {filename}")
        attachment_name = f"potw-{gameweek}-{filename}"
        player = row.get("player", "Award winner")
        embeds.append({
            "title": f"{label} · {player}",
            "image": {"url": f"attachment://{attachment_name}"},
            "color": 0x315F4B,
        })
        attachments.append({"id": index, "filename": attachment_name,
                            "description": f"{label}: {player}"})
    if len(content) > 2000:
        raise ValueError(f"Discord message exceeds 2,000 characters ({len(content)}).")
    return {"content": content, "embeds": embeds, "attachments": attachments,
            "allowed_mentions": {"parse": []}}, status


def load_state():
    if not STATE.exists():
        return {}
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def deliver(payload, previous_message_id=None):
    if not WEBHOOK:
        raise SystemExit("DISCORD_POTW_WEBHOOK_URL is not configured.")
    base = WEBHOOK.split("?", 1)[0]
    if previous_message_id:
        url = base + "/messages/" + urllib.parse.quote(str(previous_message_id))
        method = "PATCH"
    else:
        url = base + "?wait=true"
        method = "POST"

    boundary = "----GoWellDiscordBoundary7MA4YWxkTrZu0gW"
    body = bytearray()
    def add_text(value):
        body.extend(value.encode("utf-8"))

    add_text(f"--{boundary}\r\n")
    add_text('Content-Disposition: form-data; name="payload_json"\r\n')
    add_text("Content-Type: application/json\r\n\r\n")
    add_text(json.dumps(payload) + "\r\n")

    screenshot_dir = Path(os.environ.get("POTW_SCREENSHOT_DIR", "/tmp/potw-scorecards"))
    for attachment in payload["attachments"]:
        source_name = attachment["filename"].split("-", 2)[-1]
        path = screenshot_dir / source_name
        data = path.read_bytes()
        add_text(f"--{boundary}\r\n")
        add_text(f'Content-Disposition: form-data; name="files[{attachment["id"]}]"; filename="{attachment["filename"]}"\r\n')
        add_text("Content-Type: image/png\r\n\r\n")
        body.extend(data)
        add_text("\r\n")
    add_text(f"--{boundary}--\r\n")

    request = urllib.request.Request(url, data=bytes(body), headers={
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "User-Agent": "GoWell-PlayerOfTheWeek/1.0"
    }, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = response.read().decode("utf-8")
            if response.status not in (200, 201, 204):
                raise RuntimeError(f"Discord returned HTTP {response.status}")
            if result:
                return json.loads(result).get("id") or previous_message_id
        return previous_message_id
    except urllib.error.HTTPError as error:
        if method == "PATCH" and error.code == 404:
            print("Stored Discord message no longer exists; creating a fresh Player of the Week post.")
            return deliver(payload, None)
        raise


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
    print(payload["content"])
    print("Attaching four Go Well scorecard screenshots.")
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
