"""
Tests for sessions.py (how long a sign-in lasts). Plain Python, no packages needed.

Run from the project folder:
    python -m unittest discover tests
"""
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sessions import SESSION_DAYS, session_expired, utc_now

CREATED = datetime(2026, 12, 1, 9, 30)


class SessionExpiryTests(unittest.TestCase):
    def test_a_sign_in_lasts_30_days(self):
        self.assertEqual(SESSION_DAYS, 30)

    def test_fresh_and_nearly_30_day_old_sessions_still_work(self):
        for age in (timedelta(0), timedelta(hours=1), timedelta(days=29),
                    timedelta(days=30) - timedelta(seconds=1)):
            with self.subTest(age=age):
                self.assertFalse(session_expired(CREATED, CREATED + age))

    def test_sessions_30_days_old_or_more_have_expired(self):
        for age in (timedelta(days=30), timedelta(days=31), timedelta(days=400)):
            with self.subTest(age=age):
                self.assertTrue(session_expired(CREATED, CREATED + age))

    def test_a_session_without_a_creation_time_has_not_expired(self):
        # Sessions from before this rule existed; main.py gives them a start time.
        self.assertFalse(session_expired(None, CREATED + timedelta(days=1000)))

    def test_a_creation_time_ahead_of_the_clock_has_not_expired(self):
        # If the server clock is ever moved back, a session looks like it starts in the future.
        self.assertFalse(session_expired(CREATED, CREATED - timedelta(hours=2)))

    def test_utc_now_has_no_time_zone_so_it_compares_with_what_sqlite_gives_back(self):
        now = utc_now()
        self.assertIsNone(now.tzinfo)
        self.assertFalse(session_expired(now, utc_now()))


if __name__ == "__main__":
    unittest.main()
