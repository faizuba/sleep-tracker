"""
Tests for checkins.py (which dates a check-in can be saved for). Plain Python, no packages needed.

Run from the project folder:
    python -m unittest discover tests
"""
import os
import sys
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from checkins import CLOCK_SLACK_DAYS, check_checkin_date

SERVER_TODAY = date(2026, 12, 29)


class CheckInDateTests(unittest.TestCase):
    def test_today_and_past_days_are_fine(self):
        for day in (SERVER_TODAY, date(2026, 12, 28), date(2025, 1, 1), date(2000, 2, 29)):
            with self.subTest(day=day):
                self.assertIsNone(check_checkin_date(day, SERVER_TODAY))

    def test_tomorrow_is_fine_because_the_browser_can_be_a_day_ahead(self):
        # Tokyo is already on the 30th while the server (UTC) is still on the 29th.
        self.assertEqual(CLOCK_SLACK_DAYS, 1)
        self.assertIsNone(check_checkin_date(date(2026, 12, 30), SERVER_TODAY))

    def test_later_days_are_refused(self):
        for day in (date(2026, 12, 31), date(2027, 1, 5), date(2062, 12, 29)):
            with self.subTest(day=day):
                with self.assertRaises(ValueError):
                    check_checkin_date(day, SERVER_TODAY)

    def test_the_message_names_the_date(self):
        with self.assertRaises(ValueError) as caught:
            check_checkin_date(date(2062, 12, 29), SERVER_TODAY)
        self.assertEqual(str(caught.exception),
                         "2062-12-29 hasn't happened yet. Check in for today or an earlier day.")

    def test_the_limit_moves_with_the_servers_date(self):
        day = SERVER_TODAY + timedelta(days=2)
        with self.assertRaises(ValueError):
            check_checkin_date(day, SERVER_TODAY)
        self.assertIsNone(check_checkin_date(day, SERVER_TODAY + timedelta(days=1)))


if __name__ == "__main__":
    unittest.main()
