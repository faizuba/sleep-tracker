"""
The weekly email: which days it covers.

Like scoring.py and streaks.py, this file has no web or database code, so it
can be tested on its own (see tests/test_weekly_email.py) without the server.
"""
from datetime import date, timedelta

WEEK_DAYS = 7


def report_days(today: date) -> tuple[date, date]:
    """The first and last day the weekly email covers: the 7 days before today.

    The email goes out on Sunday morning, so it covers last Sunday to
    yesterday (Saturday). Today isn't included: a check-in logged after the
    email is sent would otherwise be in neither this week's email nor next
    week's. And "today - 7 up to today" would be 8 days, so the email could say
    "You checked in 8 of the last 7 days".
    """
    return today - timedelta(days=WEEK_DAYS), today - timedelta(days=1)
