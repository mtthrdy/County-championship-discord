import unittest

from season_engine import appearance_threshold, is_eligible, build_overall_leaderboard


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


if __name__ == "__main__":
    unittest.main()
