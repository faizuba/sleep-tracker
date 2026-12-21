"""
Tests for streaks.py. Plain Python, no server or packages needed:
    python -m unittest tests.test_streaks
"""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streaks import MILESTONES, build_streaks, current_streak, longest_streak

TODAY = date(2026, 12, 20)


def run(length, ending=TODAY):
    """`length` days in a row, the last one on `ending`."""
    return [ending - timedelta(days=i) for i in range(length)]


class CurrentStreakTests(unittest.TestCase):
    def test_no_check_ins(self):
        self.assertEqual(current_streak(set(), TODAY), 0)

    def test_ending_today(self):
        self.assertEqual(current_streak(set(run(5)), TODAY), 5)

    def test_today_not_logged_yet_still_counts_from_yesterday(self):
        self.assertEqual(current_streak(set(run(5, TODAY - timedelta(days=1))), TODAY), 5)

    def test_a_missed_day_restarts_it(self):
        two_days_ago = TODAY - timedelta(days=2)
        self.assertEqual(current_streak(set(run(9, two_days_ago)), TODAY), 0)
        gap = set(run(3)) | set(run(10, TODAY - timedelta(days=4)))   # day -3 missing
        self.assertEqual(current_streak(gap, TODAY), 3)


class LongestStreakTests(unittest.TestCase):
    def test_empty_and_single_day(self):
        self.assertEqual(longest_streak(set()), 0)
        self.assertEqual(longest_streak({TODAY}), 1)

    def test_finds_the_longest_run_anywhere_in_history(self):
        old = set(run(12, date(2026, 6, 30)))
        recent = set(run(4))
        self.assertEqual(longest_streak(old | recent), 12)

    def test_runs_across_month_and_year_ends(self):
        self.assertEqual(longest_streak(set(run(10, date(2027, 1, 3)))), 10)


class BuildStreaksTests(unittest.TestCase):
    def test_new_user_has_no_badges_and_seven_days_to_go(self):
        result = build_streaks([], TODAY)
        self.assertEqual((result["current"], result["longest"]), (0, 0))
        self.assertFalse(any(b["earned"] for b in result["badges"]))
        self.assertEqual(result["next"], {"days": 7, "name": MILESTONES[0][1], "days_to_go": 7})

    def test_badges_are_earned_exactly_at_the_milestone(self):
        self.assertFalse(build_streaks(run(6), TODAY)["badges"][0]["earned"])
        result = build_streaks(run(7), TODAY)
        self.assertEqual([b["earned"] for b in result["badges"]], [True, False, False, False, False])
        self.assertEqual(result["next"]["days"], 14)
        self.assertEqual(result["next"]["days_to_go"], 7)

    def test_badges_stay_earned_after_the_streak_breaks(self):
        history = run(31, date(2026, 10, 31)) + run(2)
        result = build_streaks(history, TODAY)
        self.assertEqual(result["current"], 2)
        self.assertEqual(result["longest"], 31)
        self.assertEqual([b["earned"] for b in result["badges"]], [True, True, True, False, False])
        # the next badge needs 60 in a row, counted from the current streak of 2
        self.assertEqual(result["next"], {"days": 60, "name": MILESTONES[3][1], "days_to_go": 58})

    def test_all_badges_earned_means_no_next_badge(self):
        result = build_streaks(run(100), TODAY)
        self.assertTrue(all(b["earned"] for b in result["badges"]))
        self.assertIsNone(result["next"])

    def test_duplicate_days_count_once(self):
        result = build_streaks(run(3) + run(3), TODAY)
        self.assertEqual((result["current"], result["longest"]), (3, 3))

    def test_future_dated_check_ins_are_ignored(self):
        typo = run(10, date(2027, 12, 20))          # meant 2026, typed 2027
        result = build_streaks(typo + run(2), TODAY)
        self.assertEqual((result["current"], result["longest"]), (2, 2))
        self.assertFalse(result["badges"][0]["earned"])

    def test_every_badge_has_a_name_and_message(self):
        for badge in build_streaks([], TODAY)["badges"]:
            self.assertTrue(badge["name"].strip())
            self.assertTrue(badge["message"].strip())

    def test_milestones_are_in_increasing_order(self):
        days = [m[0] for m in MILESTONES]
        self.assertEqual(days, sorted(set(days)))


if __name__ == "__main__":
    unittest.main()
