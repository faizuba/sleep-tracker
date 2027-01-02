"""
Tests for export.py (keeping the CSV export safe to open in a spreadsheet). Plain Python, no packages needed.

Run from the project folder:
    python -m unittest discover tests
"""
import csv
import io
import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from export import FORMULA_STARTS, csv_safe


class CsvSafeTests(unittest.TestCase):
    def test_text_that_starts_like_a_formula_gets_an_apostrophe(self):
        for text in ("=1+1", "+1", "-1", "@SUM(A1:A2)", '=HYPERLINK("http://example.com","click")'):
            with self.subTest(text=text):
                self.assertEqual(csv_safe(text), "'" + text)

    def test_a_tab_or_carriage_return_in_front_of_a_formula_counts_too(self):
        # Some spreadsheet apps skip leading whitespace and then run the formula anyway.
        for text in ("\t=1+1", "\r=1+1", "\t", "\r\n=cmd"):
            with self.subTest(text=repr(text)):
                self.assertEqual(csv_safe(text), "'" + text)

    def test_ordinary_notes_are_unchanged(self):
        for text in ("Slept badly", "", " =1+1 with a space in front stays text", "Ran 5k - felt good", "a@b.com"):
            with self.subTest(text=text):
                self.assertEqual(csv_safe(text), text)

    def test_numbers_dates_and_booleans_are_unchanged(self):
        for value in (7.5, -3, 0, True, False, date(2026, 12, 31), None):
            with self.subTest(value=value):
                self.assertIs(csv_safe(value), value)

    def test_owasp_list(self):
        self.assertEqual(set(FORMULA_STARTS), {"=", "+", "-", "@", "\t", "\r"})

    def test_a_written_cell_reads_back_as_the_safe_text(self):
        # csv.writer quotes the cell when needed; reading it back gives exactly what csv_safe returned.
        buffer = io.StringIO()
        csv.writer(buffer).writerow([csv_safe("\t=1+1"), csv_safe('=HYPERLINK("x","y")')])
        self.assertEqual(next(csv.reader(io.StringIO(buffer.getvalue()))), ["'\t=1+1", '\'=HYPERLINK("x","y")'])


if __name__ == "__main__":
    unittest.main()
