"""
Tests for insights.py. They need nothing beyond Python itself.

Run from the project folder:
    python -m unittest discover tests
"""
import unittest

import insights
from insights import MIN_DAYS_PER_GROUP, build_insights


def log(score, sleep=7.0, alcohol=False, naps=False, cardio=0):
    return {
        "readiness_score": score,
        "sleep_hours": sleep,
        "alcohol_use": alcohol,
        "naps": naps,
        "cardio_minutes": cardio,
    }


def by_key(results):
    return {item["key"]: item for item in results}


class SleepInsightTests(unittest.TestCase):
    def test_compares_long_and_short_nights(self):
        logs = [log(80, sleep=8), log(70, sleep=9), log(75, sleep=8.5),
                log(60, sleep=6), log(50, sleep=5), log(55, sleep=7)]
        sleep = by_key(build_insights(logs))["sleep"]
        self.assertTrue(sleep["ready"])
        self.assertEqual(sleep["avg_in"], 75)
        self.assertEqual(sleep["avg_out"], 55)
        self.assertEqual(sleep["difference"], 20)
        self.assertEqual(sleep["text"], "You average 75 readiness after 8+ hours of sleep, vs 55 after shorter nights.")

    def test_uses_the_users_sleep_goal_as_the_line(self):
        logs = [log(80, sleep=7.5)] * 3 + [log(60, sleep=7)] * 3
        sleep = by_key(build_insights(logs, goal_sleep=7.5))["sleep"]
        self.assertEqual((sleep["days_in"], sleep["days_out"]), (3, 3))
        self.assertIn("after 7.5+ hours of sleep", sleep["text"])

    def test_exactly_the_goal_counts_as_enough(self):
        logs = [log(80, sleep=8)] * 3 + [log(60, sleep=7.99)] * 3
        sleep = by_key(build_insights(logs, goal_sleep=8))["sleep"]
        self.assertEqual(sleep["days_in"], 3)

    def test_missing_goal_falls_back_to_8_hours(self):
        sleep = by_key(build_insights([], goal_sleep=None))["sleep"]
        self.assertIn("8+ hours", sleep["text"])


class MinimumDataTests(unittest.TestCase):
    def test_not_ready_until_both_groups_have_enough_days(self):
        short = MIN_DAYS_PER_GROUP - 1
        logs = [log(80, alcohol=True)] * short + [log(70)] * 10
        alcohol = by_key(build_insights(logs))["alcohol"]
        self.assertFalse(alcohol["ready"])
        self.assertNotIn("avg_in", alcohol)
        self.assertIn(f"So far: {short} after drinking, 10 after alcohol-free days.", alcohol["text"])

    def test_ready_at_exactly_the_minimum(self):
        logs = [log(60, alcohol=True)] * MIN_DAYS_PER_GROUP + [log(70)] * MIN_DAYS_PER_GROUP
        self.assertTrue(by_key(build_insights(logs))["alcohol"]["ready"])

    def test_no_check_ins_gives_every_insight_as_not_ready(self):
        results = build_insights([])
        self.assertEqual([item["key"] for item in results], insights.SHOWN_INSIGHTS)
        self.assertTrue(all(not item["ready"] for item in results))


class DirectionAndRoundingTests(unittest.TestCase):
    def test_text_stays_true_when_the_habit_group_scores_higher(self):
        # The wording is neutral so it is accurate whichever group is higher.
        logs = [log(72, naps=True)] * 3 + [log(64)] * 3
        naps = by_key(build_insights(logs))["naps"]
        self.assertEqual(naps["difference"], 8)
        self.assertEqual(naps["text"], "You average 72 readiness after a nap, vs 64 after days without one.")

    def test_negative_difference(self):
        logs = [log(55, alcohol=True)] * 3 + [log(70)] * 3
        self.assertEqual(by_key(build_insights(logs))["alcohol"]["difference"], -15)

    def test_difference_matches_the_rounded_numbers_shown(self):
        # 70.4 -> 70 and 60.6 -> 61, so the gap shown must be 9 (not 9.8 -> 10).
        logs = [log(70.4, naps=True)] * 3 + [log(60.6)] * 3
        naps = by_key(build_insights(logs))["naps"]
        self.assertEqual((naps["avg_in"], naps["avg_out"], naps["difference"]), (70, 61, 9))


class CardioAndFieldTests(unittest.TestCase):
    def test_cardio_threshold(self):
        logs = [log(80, cardio=30)] * 3 + [log(70, cardio=29)] * 3
        cardio = by_key(build_insights(logs))["cardio"]
        self.assertEqual((cardio["days_in"], cardio["days_out"]), (3, 3))

    def test_missing_cardio_counts_as_zero(self):
        logs = [{**log(70), "cardio_minutes": None}] * 3
        cardio = by_key(build_insights(logs))["cardio"]
        self.assertEqual(cardio["days_out"], 3)

    def test_sqlite_style_0_and_1_work_for_habits(self):
        logs = [log(60, alcohol=1)] * 3 + [log(70, alcohol=0)] * 3
        alcohol = by_key(build_insights(logs))["alcohol"]
        self.assertEqual((alcohol["days_in"], alcohol["days_out"]), (3, 3))


class ChoosingInsightsTests(unittest.TestCase):
    def test_shown_controls_which_and_in_what_order(self):
        results = build_insights([], shown=["cardio", "sleep"])
        self.assertEqual([item["key"] for item in results], ["cardio", "sleep"])

    def test_unknown_insight_name_is_a_clear_error(self):
        with self.assertRaises(ValueError):
            build_insights([], shown=["meditation"])

    def test_default_list_only_names_real_insights(self):
        build_insights([])  # would raise ValueError if SHOWN_INSIGHTS had a typo


if __name__ == "__main__":
    unittest.main()
