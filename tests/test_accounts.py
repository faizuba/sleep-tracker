"""
Tests for accounts.py (email and password rules). Plain Python, no packages needed.

Run from the project folder:
    python -m unittest discover tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from accounts import PASSWORD_MAX_BYTES, PASSWORD_MIN_CHARS, check_new_password, clean_email


class EmailTests(unittest.TestCase):
    def test_trims_and_lowercases(self):
        self.assertEqual(clean_email("  Sam@Example.COM "), "sam@example.com")

    def test_accepts_ordinary_addresses(self):
        for email in ("sam@example.com", "first.last+sleep@mail.co.uk", "a@b.io"):
            with self.subTest(email=email):
                self.assertEqual(clean_email(email), email)

    def test_rejects_things_that_are_not_emails(self):
        for value in ("", "   ", "sam", "sam@", "@example.com", "sam@example",
                      "sam @example.com", "sam@@example.com", "sam@example.com\nbcc@evil.com"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    clean_email(value)

    def test_rejects_overlong_addresses(self):
        with self.assertRaises(ValueError):
            clean_email("a" * 250 + "@example.com")

    def test_message_says_what_is_wrong(self):
        with self.assertRaises(ValueError) as caught:
            clean_email("sam")
        self.assertIn("email address", str(caught.exception))


class PasswordTests(unittest.TestCase):
    def test_minimum_length(self):
        with self.assertRaises(ValueError):
            check_new_password("")
        with self.assertRaises(ValueError):
            check_new_password("x" * (PASSWORD_MIN_CHARS - 1))
        check_new_password("x" * PASSWORD_MIN_CHARS)   # exactly the minimum is fine

    def test_maximum_is_counted_in_bytes(self):
        check_new_password("x" * PASSWORD_MAX_BYTES)
        with self.assertRaises(ValueError):
            check_new_password("x" * (PASSWORD_MAX_BYTES + 1))
        # 40 characters, but "é" is 2 bytes each, so 80 bytes: too long for bcrypt.
        with self.assertRaises(ValueError):
            check_new_password("é" * 40)

    def test_message_names_the_limit(self):
        with self.assertRaises(ValueError) as caught:
            check_new_password("short")
        self.assertIn(str(PASSWORD_MIN_CHARS), str(caught.exception))


if __name__ == "__main__":
    unittest.main()
