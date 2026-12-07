# County Championship ground and bowling analysis

This is an additive analytics dataset. It does not change Player of the Week ratings, awards, season rankings, or the existing 2025/2026 season files.

## Source and outputs

The analysis engine reads the Cricsheet County Championship JSON archive and builds separate files for each season:

- `ground-summary.json`: aggregated scoring and wicket information by venue.
- `ground-innings.json`: one row per match innings, including score, wickets, overs and run rate.
- `bowling-types.json`: bowling returns overall, by venue and by individual bowler.
- `unclassified-bowlers.csv`: bowlers who still need a reviewed style classification.
- `metadata.json`: source coverage and classification coverage.

Outputs are published under `site/data/analysis/county-championship/{season}/`.

## Bowling-style classifications

Cricsheet supplies bowler identities and ball-by-ball events, but the match archive does not provide a dependable bowling-style field. The pipeline therefore does not infer spin or pace from a player's name, team, or delivery outcomes.

Add reviewed entries to `data/bowling_styles.csv` using the Cricsheet registry identifier found in the generated `unclassified-bowlers.csv`:

- `type`: exactly `pace` or `spin`
- `style`: a descriptive label, e.g. `right-arm fast-medium` or `left-arm orthodox`
- `source`: URL or named reference used to verify the classification
- `checked_on`: ISO date (YYYY-MM-DD)

Unknown classifications remain in the unknown bucket and are excluded from spin-versus-pace comparisons. The metadata reports the percentage of legal balls with a reviewed classification.

## Definitions

- Innings runs include batter runs and all extras.
- Bowler runs conceded include batter runs, wides and no-balls; byes and leg-byes are excluded.
- Bowler wickets include bowled, caught, caught and bowled, lbw, stumped and hit wicket.
- Bowling economy is runs conceded per six legal balls.
- Bowling average is runs conceded per credited wicket.
- Bowling strike rate is legal balls per credited wicket.
- An innings' run rate uses legal balls faced, expressed as overs.

Always show classification coverage alongside any spin-versus-pace result. A comparison should not be presented as representative if a material share of deliveries remains unclassified.
