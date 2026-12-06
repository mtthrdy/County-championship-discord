import unittest
import tempfile
from pathlib import Path
from rating_engine import BOWL_WEIGHTS, collect_innings_scorecards, collect_stats, load_player_names, match_round, percentiles


class RatingEngineTests(unittest.TestCase):
    def setUp(self):
        info = {
            "teams": ["Somerset", "Surrey"],
            "registry": {"people": {"A": "a-id", "B": "b-id", "X": "x-id", "C": "c-id", "Y": "y-id"}},
            "outcome": {"result": "draw"},
            "dates": ["2026-04-03"],
        }
        self.match = {
            "info": info,
            "innings": [
                {"team": "Somerset", "overs": [{"over": 0, "deliveries": [
                    {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 4, "extras": 0, "total": 4}},
                    {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 0, "extras": 0, "total": 0}, "wickets": [{"kind": "caught", "player_out": "A"}]},
                    {"batter": "B", "bowler": "X", "non_striker": "C", "runs": {"batter": 3, "extras": 0, "total": 3}},
                ]}]},
                {"team": "Surrey", "overs": [{"over": 0, "deliveries": [
                    {"batter": "X", "bowler": "A", "non_striker": "Y", "runs": {"batter": 2, "extras": 0, "total": 2}},
                    {"batter": "X", "bowler": "A", "non_striker": "Y", "runs": {"batter": 1, "extras": 0, "total": 1}},
                ]}]},
            ],
        }

    def test_bowling_weights_prioritise_wickets_average_and_team_share(self):
        self.assertEqual(BOWL_WEIGHTS, {
            "wickets": 40, "average": 30, "team_wicket_share": 20, "economy": 10
        })

    def test_equal_values_receive_neutral_percentile(self):
        self.assertEqual(percentiles({"a": {"x": 5}, "b": {"x": 5}}, "x"),
                         {"a": 50.0, "b": 50.0})

    def test_percentiles_sort_by_statistic_not_player_key(self):
        result = percentiles({"z-player": {"x": 10}, "a-player": {"x": 90}}, "x")
        self.assertEqual(result["z-player"], 0.0)
        self.assertEqual(result["a-player"], 100.0)

    def test_single_observation_receives_neutral_percentile(self):
        self.assertEqual(percentiles({"a": {"x": 5}}, "x"), {"a": 50.0})

    def test_lower_is_better_reverses_score(self):
        result = percentiles({"a": {"x": 2}, "b": {"x": 4}}, "x", False)
        self.assertEqual(result["a"], 100.0)
        self.assertEqual(result["b"], 0.0)

    def test_batting_and_bowling_figures(self):
        batting, bowling = collect_stats([{
            "obj": self.match, "match_id": "test-match", "division": "Division One"
        }])
        self.assertEqual(batting[("a-id", "Somerset")]["runs"], 4)
        self.assertEqual(batting[("a-id", "Somerset")]["outs"], 1)
        self.assertEqual(batting[("b-id", "Somerset")]["runs"], 3)
        self.assertEqual(batting[("b-id", "Somerset")]["outs"], 0)
        self.assertEqual(bowling[("x-id", "Surrey")]["wickets"], 1)
        self.assertEqual(bowling[("x-id", "Surrey")]["runs_conceded"], 7)
        self.assertEqual(bowling[("x-id", "Surrey")]["legal_balls"], 3)

    def test_innings_scorecards_capture_batting_and_bowling_figures(self):
        scorecards = collect_innings_scorecards([{
            "obj": self.match, "match_id": "test-match", "division": "Division One"
        }], {"a-id": "Alice Example", "x-id": "Xavier Bowler"})
        batting = scorecards[("batter", "a-id", "Somerset")][0]
        self.assertEqual(batting["opposition"], "Surrey")
        self.assertEqual(batting["batting"], {
            "runs": 4, "balls": 2, "fours": 1, "sixes": 0,
            "dismissal": "Caught, b Xavier Bowler"
        })
        bowling = scorecards[("bowler", "x-id", "Surrey")][0]
        self.assertEqual(bowling["opposition"], "Somerset")
        self.assertEqual(bowling["bowling"]["overs"], "0.3")
        self.assertEqual(bowling["bowling"]["wickets"], 1)
        self.assertEqual(bowling["bowling"]["runs"], 7)

    def test_extras_and_dismissal_credit_rules(self):
        info = {
            "teams": ["Somerset", "Surrey"],
            "registry": {"people": {"A": "a-id", "B": "b-id", "X": "x-id", "Y": "y-id"}},
            "outcome": {"result": "draw"},
            "dates": ["2026-04-03"],
        }
        match = {"info": info, "innings": [
            {"team": "Somerset", "overs": [{"over": 0, "deliveries": [
                {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 1, "total": 1}},
                {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 0, "total": 2}, "extras": {"wides": 2}},
                {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 4, "total": 5}, "extras": {"noballs": 1}},
                {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 0, "total": 2}, "extras": {"byes": 2}},
                {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 0, "total": 1}, "extras": {"legbyes": 1}},
                {"batter": "A", "bowler": "X", "non_striker": "B", "runs": {"batter": 0, "total": 0}, "wickets": [{"kind": "run out", "player_out": "A"}]},
                {"batter": "B", "bowler": "X", "non_striker": "A", "runs": {"batter": 0, "total": 0}, "wickets": [{"kind": "caught", "player_out": "B"}]},
            ]}]},
            {"team": "Surrey", "overs": [{"over": 0, "deliveries": [
                {"batter": "X", "bowler": "A", "non_striker": "Y", "runs": {"batter": 0, "total": 0}},
            ]}]},
        ]}
        batting, bowling = collect_stats([{"obj": match, "match_id": "extras-test"}])
        batter = batting[("a-id", "Somerset")]
        bowler = bowling[("x-id", "Surrey")]
        self.assertEqual(batter["runs"], 5)
        self.assertEqual(batter["balls_faced"], 5)  # wide excluded; no-ball, bye, leg-bye and run-out delivery included
        self.assertEqual(batter["outs"], 1)  # run-out is a batter dismissal
        self.assertEqual(bowler["runs_conceded"], 8)  # byes and leg-byes are not charged
        self.assertEqual(bowler["legal_balls"], 5)  # wide and no-ball are not legal
        self.assertEqual(bowler["wickets"], 1)  # caught credited; run-out not credited

    def test_full_names_are_loaded_from_cricsheet_register(self):
        with tempfile.TemporaryDirectory() as folder:
            people = Path(folder) / "people.csv"
            names = Path(folder) / "names.csv"
            people.write_text(
                "identifier,name,unique_name\na-id,DA Bedingham,DA Bedingham\n",
                encoding="utf-8",
            )
            names.write_text(
                "identifier,name\na-id,DG Bedingham\na-id,David Bedingham\n",
                encoding="utf-8",
            )
            self.assertEqual(load_player_names(people, names)["a-id"], "David Bedingham")

    def test_ambiguous_registered_first_names_are_not_guessed(self):
        with tempfile.TemporaryDirectory() as folder:
            people = Path(folder) / "people.csv"
            names = Path(folder) / "names.csv"
            people.write_text(
                "identifier,name,unique_name\\na-id,TGR Clark,TGR Clark\\n",
                encoding="utf-8",
            )
            names.write_text(
                "identifier,name\\na-id,Thomas Clark\\na-id,Tom Clark\\n",
                encoding="utf-8",
            )
            self.assertNotIn("a-id", load_player_names(people, names))

    def test_sam_cook_override_corrects_ambiguous_cricsheet_alias(self):
        with tempfile.TemporaryDirectory() as folder:
            people = Path(folder) / "people.csv"
            names = Path(folder) / "names.csv"
            people.write_text(
                "identifier,name,unique_name\\n679cd31e,S Cook,S Cook\\n",
                encoding="utf-8",
            )
            names.write_text(
                "identifier,name\\n679cd31e,Jimmy Cook\\n679cd31e,S Cook\\n",
                encoding="utf-8",
            )
            self.assertEqual(load_player_names(people, names)["679cd31e"], "Sam Cook")

    def test_full_names_are_used_in_rating_rows(self):
        batting, _ = collect_stats([{
            "obj": self.match, "match_id": "test-match", "division": "Division One"
        }], {"a-id": "Alice Example"})
        self.assertEqual(batting[("a-id", "Somerset")]["player"], "Alice Example")

    def test_missing_fixture_does_not_block_available_matches(self):
        round_data = ("2026-04-03", "2026-04-06",
                      [("Division One", [("Somerset", "Surrey"), ("Essex", "Kent")])])
        archive = [("available-match", self.match)]
        matches, errors = match_round(1, round_data, archive)
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0]["match_id"], "available-match")
        self.assertTrue(any("Essex v Kent" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
