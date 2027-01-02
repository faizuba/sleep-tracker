"""
Tests for weekly_email.py. Plain Python, no server or packages needed:
    python -m unittest tests.test_weekly_email
"""
import os
import sys
import unittest
from datetime import date, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scoring import compute_score
from weekly_email import DEFAULT_SIGN_OFF, WEEK_DAYS, build_email_html, report_days

SUNDAY = date(2026, 12, 27)


class ReportDaysTests(unittest.TestCase):
    def test_sunday_covers_last_sunday_to_saturday(self):
        self.assertEqual(report_days(SUNDAY), (date(2026, 12, 20), date(2026, 12, 26)))

    def test_exactly_seven_days_and_today_left_out(self):
        first, last = report_days(SUNDAY)
        self.assertEqual((last - first).days + 1, WEEK_DAYS)
        self.assertLess(last, SUNDAY)

    def test_back_to_back_weeks_cover_every_day_once(self):
        # Two Sundays in a row: no gap and no overlap, so no check-in is lost or counted twice.
        _, last_of_this_week = report_days(SUNDAY)
        first_of_next_week, _ = report_days(SUNDAY + timedelta(days=7))
        self.assertEqual(first_of_next_week, last_of_this_week + timedelta(days=1))

    def test_across_new_year(self):
        self.assertEqual(report_days(date(2027, 1, 3)), (date(2026, 12, 27), date(2027, 1, 2)))



APP_URL = "https://sleepker.example"


def person(goal_sleep=8.0, goal_hr=60, goal_score=75):
    return SimpleNamespace(goal_sleep=goal_sleep, goal_hr=goal_hr, goal_score=goal_score)


def check_in(day, sleep=7.5, hr=58, soreness=2, energy=4, mood=3, cardio=30):
    return SimpleNamespace(date=day, sleep_hours=sleep, resting_hr=hr, soreness=soreness,
                           energy=energy, mood=mood, cardio_minutes=cardio)


class EmailTests(unittest.TestCase):
    def test_quiet_week(self):
        html = build_email_html(person(), [], APP_URL)
        self.assertIn("Quiet week", html)
        self.assertIn("Your streak starts over the moment you log again.", html)
        self.assertNotIn("Your goals", html)

    def test_counts_and_averages(self):
        logs = [check_in(date(2026, 12, 21), sleep=8, hr=56), check_in(date(2026, 12, 22), sleep=7, hr=61)]
        html = build_email_html(person(), logs, APP_URL)
        self.assertIn("You checked in 2 of the last 7 days.", html)
        self.assertIn("7.5 h", html)        # average sleep
        self.assertIn("58 bpm", html)       # average resting HR, (56 + 61) / 2 rounded
        self.assertIn(DEFAULT_SIGN_OFF, html)

    def test_goals_met_and_missed(self):
        logs = [check_in(date(2026, 12, 21), sleep=7, hr=64)]
        html = build_email_html(person(goal_sleep=8, goal_hr=60, goal_score=50), logs, APP_URL)
        self.assertIn("1.0 h under your 8 h goal", html)
        self.assertIn("4 bpm above your 60 bpm goal", html)
        self.assertEqual(html.count("Goal met"), 1)     # readiness is over 50

    def test_best_and_toughest_day(self):
        good = check_in(date(2026, 12, 22), sleep=9, soreness=1, energy=5, mood=5, cardio=60)
        rough = check_in(date(2026, 12, 24), sleep=5, soreness=5, energy=1, mood=2, cardio=0)
        html = build_email_html(person(), [rough, good], APP_URL)
        best, toughest = html.index("Best day"), html.index("Toughest day")
        self.assertLess(best, html.index("Tue, Dec 22"), "best day shows the 22nd")
        self.assertLess(html.index("Tue, Dec 22"), toughest)
        self.assertLess(toughest, html.index("Thu, Dec 24"), "toughest day shows the 24th")
        self.assertIn("9 h sleep", html)
        self.assertIn("5 h sleep", html)

    def test_one_check_in_is_not_both_best_and_toughest(self):
        html = build_email_html(person(), [check_in(date(2026, 12, 23), sleep=7.5)], APP_URL)
        self.assertNotIn("Best day", html)
        self.assertNotIn("Toughest day", html)
        self.assertIn("Your one check-in", html)
        self.assertEqual(html.count("Wed, Dec 23"), 1)
        self.assertIn("7.5 h sleep", html)

    def test_a_week_of_equal_scores_has_no_best_or_toughest_day(self):
        # scores.index(max) and scores.index(min) both pick the first day here, so the
        # old email named Monday as the best day and the toughest day.
        logs = [check_in(date(2026, 12, 21) + timedelta(days=n)) for n in range(3)]
        html = build_email_html(person(), logs, APP_URL)
        self.assertNotIn("Best day", html)
        self.assertNotIn("Toughest day", html)
        self.assertIn("Steady week", html)
        self.assertIn(f"Every check-in scored {compute_score(logs[0])}", html)

    def test_days_under_10_have_no_leading_zero(self):
        html = build_email_html(person(), [check_in(date(2026, 12, 5))], APP_URL)
        self.assertIn("Sat, Dec 5", html)
        self.assertNotIn("Dec 05", html)

    def test_links_use_the_app_url(self):
        for logs in ([], [check_in(date(2026, 12, 21))]):
            html = build_email_html(person(), logs, APP_URL)
            self.assertIn(f'href="{APP_URL}/checkin"', html)
            self.assertIn(">sleepker.example</a>", html)


if __name__ == "__main__":
    unittest.main()
