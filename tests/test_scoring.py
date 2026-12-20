"""
Tests for scoring.py (the readiness score). They need nothing beyond Python.

Run from the project folder:
    python -m unittest discover tests
"""
import unittest
from types import SimpleNamespace

from scoring import compute_score


def morning(sleep=7.5, soreness=2, energy=4, mood=3, cardio=30):
    # Stands in for a DailyLog row: compute_score only reads these attributes.
    return SimpleNamespace(sleep_hours=sleep, soreness=soreness, energy=energy,
                           mood=mood, cardio_minutes=cardio)


class ReadinessScoreTests(unittest.TestCase):
    def test_best_possible_morning_is_100(self):
        # Also catches a weight changed in scoring.py without adjusting the others.
        self.assertEqual(compute_score(morning(sleep=9, soreness=1, energy=5, mood=5, cardio=90)), 100)

    def test_worst_possible_morning(self):
        # Sleep and cardio give 0, but the 1-5 ratings never reach 0:
        # soreness 5 -> 20% of 25, energy 1 -> 20% of 20, mood 1 -> 20% of 15.
        self.assertEqual(compute_score(morning(sleep=0, soreness=5, energy=1, mood=1, cardio=0)), 12)

    def test_typical_morning(self):
        # 25 (sleep) + 20 (soreness) + 16 (energy) + 9 (mood) + 3.33 (cardio) = 73.33
        self.assertEqual(compute_score(morning()), 73)

    def test_result_is_a_whole_number(self):
        self.assertIsInstance(compute_score(morning(sleep=6.3, cardio=17)), int)

    def test_less_soreness_scores_higher(self):
        self.assertGreater(compute_score(morning(soreness=1)), compute_score(morning(soreness=5)))

    def test_more_sleep_scores_higher(self):
        self.assertGreater(compute_score(morning(sleep=8)), compute_score(morning(sleep=6)))

    def test_sleep_counts_up_to_9_hours(self):
        # The score is out of 100, so a long lie-in can't push it past that.
        best = dict(soreness=1, energy=5, mood=5, cardio=90)
        self.assertEqual(compute_score(morning(sleep=12, **best)), 100)
        self.assertEqual(compute_score(morning(sleep=10)), compute_score(morning(sleep=9)))

    def test_cardio_counts_up_to_90_minutes(self):
        self.assertEqual(compute_score(morning(cardio=200)), compute_score(morning(cardio=90)))
        self.assertGreater(compute_score(morning(cardio=90)), compute_score(morning(cardio=60)))


if __name__ == "__main__":
    unittest.main()
