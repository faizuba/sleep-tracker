"""
Tests for weekly_email.py. Plain Python, no server or packages needed:
    python -m unittest tests.test_weekly_email
"""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from weekly_email import WEEK_DAYS, report_days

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


if __name__ == "__main__":
    unittest.main()
