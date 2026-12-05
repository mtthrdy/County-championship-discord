# County Championship Player Ratings

This module calculates weekly player ratings, Batter of the Week and Bowler of the Week for the County Championship. It is separate from the existing news and gameweek-thread automations.

## Data and completeness rule

- Source: the Cricsheet County Championship JSON archive: https://cricsheet.org/downloads/cch_json.zip
- The fixture list is read from the existing `ROUNDS` schedule in `.github/workflows/gameweek-threads.yml`, so ratings use the same gameweeks as the subreddit fixture threads.
- Both divisions are included.
- **Fail closed:** a gameweek is not rated and no award is recorded unless every scheduled fixture matches exactly one archive match by teams and scheduled date window, has a final outcome, and contains delivery data for innings involving both teams. A missing, duplicate or incomplete match blocks the entire gameweek. The daily workflow retries later when Cricsheet updates its archive.
- Cricsheet data is released under ODC-BY 1.0. Reports include attribution.

## Ratings

Every player with a recorded batting or bowling contribution receives a separate batting and/or bowling rating out of 100. Ratings are relative to other players in that same gameweek; they are not season-long or absolute grades.

Each component is converted to a percentile within the relevant gameweek. The weighted percentiles are combined and rounded to two decimal places. A lower bowling average/economy is better. If a component cannot be calculated (for example, a batter is not dismissed, so their batting average is undefined), that component is omitted for that player and the remaining weights are proportionally rescaled. If a component has only one available value, it receives a neutral 50 rather than an artificial 100.

### Batting rating

| Component | Weight | Calculation |
|---|---:|---|
| Runs | 40% | Total runs scored in the gameweek |
| Batting average | 25% | Runs divided by dismissals |
| Strike rate | 15% | Runs per 100 balls faced; wides do not count as balls faced |
| Team-run share | 20% | Player's runs divided by the team's total runs in the innings in which the player batted |

### Bowling rating

| Component | Weight | Calculation |
|---|---:|---|
| Wickets | 45% | Wickets credited to the bowler |
| Bowling average | 20% | Bowler's runs conceded divided by credited wickets; lower is better |
| Economy | 15% | Runs conceded per six legal balls; lower is better |
| Team-wicket share | 20% | Bowler's credited wickets divided by all bowler-credited wickets in the opposition innings in which they bowled |

Bowler-credit dismissals are bowled, caught, caught and bowled, lbw, stumped and hit wicket. Run outs and other non-bowler-credit dismissals are excluded from the bowling wicket total and team-wicket-share denominator.

## Awards and tie-breaks

- Batter of the Week: highest batting rating among players who scored at least 50 runs in the gameweek.
- Bowler of the Week: highest bowling rating among players who took at least three wickets in the gameweek.
- If nobody meets a threshold, the report records that no award was made.
- Ties are broken by runs/wickets first, then batting average/strike rate or bowling average/economy.
- No subjective match-result score, fourth-innings bonus or opposition-strength multiplier is used.

## Records

- `data/player-of-the-week/ratings.csv`: every calculated player rating, by gameweek and role.
- `data/player-of-the-week/awards.csv`: one row for each award each completed gameweek, including weeks where nobody qualified.
- `data/player-of-the-week/reports/`: readable Markdown report for each gameweek, including the top ten batters and bowlers.

The workflow runs daily after scheduled rounds have ended. It updates existing records rather than duplicating them. It does not post to Reddit or Discord; the Markdown report can be reviewed and posted separately.

## Limitations

Players who only field and neither bat nor bowl do not receive a rating because the award criteria are batting and bowling based. Cricsheet's archive is not a complete historical record of every County Championship match; the fixture-by-fixture completeness gate is intended to prevent partial gameweeks from producing misleading awards. If a fixture is delayed outside its scheduled date window, the round will remain ungraded until the fixture schedule is corrected.
