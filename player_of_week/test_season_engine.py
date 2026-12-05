import unittest

from season_engine import appearance_threshold, is_eligible, build_overall_leaderboard, add_leaderboard_movement


class SeasonEligibilityTests(unittest.TestCase):
    def test_threshold_is_75_percent_rounded_up(self):
        expected = {1: 1, 4: 3, 8: 6, 12: 9, 16: 12, 20: 15}
        for completed_matches, threshold in expected.items():
            with self.subTest(completed_matches=completed_matches):
                self.assertEqual(appearance_threshold(completed_matches), threshold)

    def test_player_is_eligible_at_threshold(self):
        self.assertTrue(is_eligible(9, 12))

    def test_player_is_ineligible_below_threshold(self):
        self.assertFalse(is_eligible(8, 12))

    def test_zero_completed_matches_requires_zero_appearances(self):
        self.assertTrue(is_eligible(0, 0))

    def test_qualifying_all_rounder_uses_mean_of_batting_and_bowling_scores(self):
        batter = {
            "player_id": "p1", "player": "Player One", "team": "Somerset",
            "eligible": True, "rating": 90.0, "runs": 500, "average": 50,
            "strike_rate": 60, "team_run_share": 0.2, "appearances": 12,
            "appearance_threshold": 9,
        }
        bowler = {
            "player_id": "p1", "player": "Player One", "team": "Somerset",
            "eligible": True, "rating": 80.0, "wickets": 20, "average": 20,
            "economy": 3, "team_wicket_share": 0.25, "appearances": 12,
            "appearance_threshold": 9,
        }
        result = build_overall_leaderboard([batter], [bowler])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["player_type"], "all-rounder")
        self.assertEqual(result[0]["rating"], 85.0)

    def test_player_below_all_rounder_threshold_ranks_as_stronger_specialist(self):
        batter = {
            "player_id": "p2", "player": "Player Two", "team": "Durham",
            "eligible": True, "rating": 91.0, "runs": 299, "appearances": 12,
            "appearance_threshold": 9,
        }
        bowler = {
            "player_id": "p2", "player": "Player Two", "team": "Durham",
            "eligible": True, "rating": 87.0, "wickets": 20, "appearances": 12,
            "appearance_threshold": 9,
        }
        result = build_overall_leaderboard([batter], [bowler])
        self.assertEqual(result[0]["player_type"], "batter")
        self.assertEqual(result[0]["rating"], 91.0)

    def test_ineligible_discipline_does_not_contribute_to_overall_score(self):
        batter = {
            "player_id": "p3", "player": "Player Three", "team": "Essex",
            "eligible": True, "rating": 88.0, "runs": 400, "appearances": 10,
            "appearance_threshold": 9,
        }
        bowler = {
            "player_id": "p3", "player": "Player Three", "team": "Essex",
            "eligible": False, "rating": 99.0, "wickets": 30, "appearances": 5,
            "appearance_threshold": 9,
        }
        result = build_overall_leaderboard([batter], [bowler])
        self.assertEqual(result[0]["player_type"], "batter")
        self.assertEqual(result[0]["rating"], 88.0)


    def test_ineligible_players_are_hidden_by_default_but_can_be_included(self):
        batter = {
            "player_id": "p4", "player": "Player Four", "team": "Kent",
            "eligible": False, "rating": 82.0, "runs": 250, "appearances": 8,
            "appearance_threshold": 9,
        }
        bowler = {
            "player_id": "p4", "player": "Player Four", "team": "Kent",
            "eligible": False, "rating": 79.0, "wickets": 10, "appearances": 8,
            "appearance_threshold": 9,
        }
        self.assertEqual(build_overall_leaderboard([batter], [bowler]), [])
        included = build_overall_leaderboard([batter], [bowler], include_ineligible=True)
        self.assertEqual(len(included), 1)
        self.assertFalse(included[0]["eligible"])
        self.assertEqual(included[0]["player_type"], "batter")
        self.assertEqual(included[0]["rank"], 1)

    def test_movement_compares_with_immediately_previous_gameweek(self):
        current = [
            {"player_id": "a", "team": "Somerset", "rank": 1},
            {"player_id": "b", "team": "Durham", "rank": 3},
            {"player_id": "c", "team": "Essex", "rank": 4},
            {"player_id": "d", "team": "Kent", "rank": 2},
        ]
        previous = {
            ("a", "Somerset"): 2,
            ("b", "Durham"): 3,
            ("c", "Essex"): 1,
        }
        next_previous = add_leaderboard_movement(current, previous)
        self.assertEqual([row["movement"] for row in current], ["up", "unchanged", "down", "new"])
        self.assertEqual([row["previous_rank"] for row in current], [2, 3, 1, None])
        self.assertEqual(next_previous[("a", "Somerset")], 1)


if __name__ == "__main__":
    unittest.main()
