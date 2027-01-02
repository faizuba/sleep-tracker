"""
Making the CSV export safe to open in a spreadsheet.

It lives here, not in main.py, so tests/test_export.py runs without FastAPI
(the same reason accounts.py and checkins.py are separate).

Why it's needed: Excel, Google Sheets and LibreOffice treat a cell that starts
with = + - or @ as a formula and run it. A check-in note like
=HYPERLINK("http://example.com","click") would turn into a live link, and
worse formulas can pull in data or run commands. This is called "CSV
injection" (or formula injection). A tab or carriage return in front of the
formula does the same thing in some spreadsheet apps, so those count too.
The fix is to put an apostrophe in front: spreadsheets then show the text as
it was typed, and the apostrophe itself isn't displayed.
"""

# The first characters that make a spreadsheet read a cell as a formula.
# This is OWASP's list: https://owasp.org/www-community/attacks/CSV_Injection
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value):
    """Text that starts like a formula gets a leading apostrophe; anything else is returned as it is."""
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return "'" + value
    return value
