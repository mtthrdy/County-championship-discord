import csv
import json
import tempfile
import unittest
from pathlib import Path

from player_of_week.ground_bowling_analysis import build


class GroundBowlingAnalysisTests(unittest.TestCase):
    def test_ground_and_reviewed_bowling_type_totals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "archive"
            archive.mkdir()
            styles = root / "bowling_styles.csv"
            styles.write_text(
                "player_id,player_name,type,style,source,checked_on\n"
                "bowler-1,Test Bowler,spin,right-arm off-break,ECB profile,2026-12-07\n",
                encoding="utf-8",
            )
            match = {
                "info": {
                    "dates": ["2025-05-01"],
                    "venue": "Test Ground",
                    "teams": ["County A", "County B"],
                    "registry": {"people": {"Test Bowler": "bowler-1"}},
                },
                "innings": [{
                    "team": "County A",
                    "overs": [{
                        "over": 0,
                        "deliveries": [
                            {"batter": "Batter", "bowler": "Test Bowler",
                             "runs": {"batter": 4, "extras": 0, "total": 4}},
                            {"batter": "Batter", "bowler": "Test Bowler",
                             "runs": {"batter": 0, "extras": 0, "total": 0},
                             "wickets": [{"kind": "caught", "player_out": "Batter"}]},
                            {"batter": "Batter", "bowler": "Test Bowler",
                             "runs": {"batter": 1, "extras": 1, "total": 2},
                             "extras": {"wides": 1}},
                        ],
                    }],
                }],
            }
            (archive / "match-1.json").write_text(json.dumps(match), encoding="utf-8")

            result = build(2025, archive, styles)
            ground = result["ground_summary"]["grounds"][0]
            innings = result["ground_innings"]["innings"][0]
            spin = next(row for row in result["bowling_types"]["overall"] if row["type"] == "spin")
            self.assertEqual(ground["venue"], "Test Ground")
            self.assertEqual(ground["matches"], 1)
            self.assertEqual(innings["runs"], 6)
            self.assertEqual(innings["wickets"], 1)
            self.assertEqual(innings["legal_balls"], 2)
            self.assertEqual(spin["balls"], 2)
            self.assertEqual(spin["runs_conceded"], 5)
            self.assertEqual(spin["wickets"], 1)
            self.assertEqual(result["metadata"]["classification_coverage_pct"], 100)
            self.assertEqual(result["unclassified_bowlers"], [])

    def test_unknown_bowlers_are_not_guessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / "archive"
            archive.mkdir()
            styles = root / "bowling_styles.csv"
            styles.write_text(
                "player_id,player_name,type,style,source,checked_on\n",
                encoding="utf-8",
            )
            match = {
                "info": {
                    "dates": ["2026-06-01"], "venue": "Unknown Ground",
                    "teams": ["County A", "County B"],
                    "registry": {"people": {"Unclassified Bowler": "bowler-2"}},
                },
                "innings": [{
                    "team": "County A",
                    "overs": [{"over": 0, "deliveries": [{
                        "batter": "Batter", "bowler": "Unclassified Bowler",
                        "runs": {"batter": 0, "extras": 0, "total": 0},
                    }]}],
                }],
            }
            (archive / "match-2.json").write_text(json.dumps(match), encoding="utf-8")

            result = build(2026, archive, styles)
            unknown = next(row for row in result["bowling_types"]["overall"] if row["type"] == "unknown")
            self.assertEqual(unknown["balls"], 1)
            self.assertEqual(result["metadata"]["classification_coverage_pct"], 0)
            self.assertEqual(result["unclassified_bowlers"][0]["player_id"], "bowler-2")


if __name__ == "__main__":
    unittest.main()
