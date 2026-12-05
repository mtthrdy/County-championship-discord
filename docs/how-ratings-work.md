# How the ratings work

This page explains how the County Championship player ratings, weekly awards and Player of the Season table are calculated.

## Batter of the Week and Bowler of the Week

Each gameweek, players are rated against the other players who took part in that gameweek's complete matches. The rating is a weighted score out of 100, built from percentile scores for each measure.

A percentile score shows how a player's performance compares with the other players in that gameweek. Higher is better for runs, batting average, strike rate, wickets and team contribution. Lower is better for bowling average and economy.

### Batter rating

| Measure | Weight |
|---|---:|
| Runs | 40% |
| Batting average | 25% |
| Strike rate | 15% |
| Share of their team's runs | 20% |

### Bowler rating

| Measure | Weight |
|---|---:|
| Wickets | 40% |
| Bowling average | 30% |
| Share of their team's wickets | 20% |
| Economy rate | 10% |

To qualify for a weekly award, a batter must score at least **50 runs** in the gameweek. A bowler must take at least **3 wickets**. The highest-rated eligible player wins the relevant award.

The weekly awards are separate from the season leaderboard. Their ratings compare performances within that gameweek only.

## Player of the Season

The season leaderboard uses the same measures and weights as the weekly ratings, but applies them to each player's cumulative season-to-date figures. Players are compared with other players across the season, rather than only with players from one gameweek.

### Season batting score

| Measure | Weight |
|---|---:|
| Runs | 40% |
| Batting average | 25% |
| Strike rate | 15% |
| Share of their team's runs | 20% |

### Season bowling score

| Measure | Weight |
|---|---:|
| Wickets | 40% |
| Bowling average | 30% |
| Share of their team's wickets | 20% |
| Economy rate | 10% |

### The 75% appearance rule

To qualify for a discipline's season ranking, a player must have appeared in at least **75% of their county's completed matches**, rounded up to the next whole match.

An appearance means being named in the playing XI. The player does not need to bat or bowl in that match; a fielding-only appearance counts.

The threshold is based on the number of completed matches for that player's county. For example:

| County matches completed | Appearances needed |
|---:|---:|
| 4 | 3 |
| 8 | 6 |
| 12 | 9 |
| 16 | 12 |
| 20 | 15 |

Eligibility is checked separately for the batting and bowling rankings. A player can qualify in one discipline without qualifying in the other.

### Player types and the combined leaderboard

The Player of the Season table is one combined ranking:

- **Batter:** qualifies for the batting ranking and is not classified as an all-rounder.
- **Bowler:** qualifies for the bowling ranking and is not classified as an all-rounder.
- **All-rounder:** qualifies for both discipline rankings and has scored at least **300 runs** and taken at least **15 wickets** during the season.

An eligible all-rounder's overall rating is the average of their batting and bowling season ratings.

A player who qualifies in both disciplines but does not reach both all-rounder contribution thresholds is ranked as a specialist, using whichever of their two discipline ratings is higher. A player who qualifies in only one discipline is ranked using that discipline's rating.

All eligible players appear in the same overall table and are ordered by their overall rating out of 100.

## Missing data and provisional rankings

A match is included only when its archive data passes the completeness checks. If a scheduled match is missing or incomplete, it is excluded from the calculation and the affected gameweek or season is marked **Provisional**.

Provisional ratings are based on the complete matches available at the time. They may change if missing match data becomes available. The 75% appearance threshold is calculated using each county's completed matches included in the season data.

## Missing statistical measures

If a player has no value for one of the measures used in a rating, that measure is left out and the remaining weights are scaled proportionally. This avoids treating a missing statistic as zero.

Percentile ties receive the same percentile score. If only one player has a valid value for a measure, that player receives a neutral percentile score of 50 for that measure.

## Data source

Match data is sourced from the Cricsheet County Championship archive. Player identity and display names are matched using the Cricsheet People Register, with verified manual name corrections where needed.
