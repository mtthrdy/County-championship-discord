import unittest

from season_engine import appearance_threshold, is_eligible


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


if __name__ == "__main__":
    unittest.main()
