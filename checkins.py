"""
The rule for which dates a check-in can be saved for.

It lives here, not in main.py, so tests/test_checkins.py runs without FastAPI
(the same reason accounts.py is separate). main.py turns the ValueError into a
400 response, and the check-in page shows its message.
"""
from datetime import date, timedelta

# The page sends the browser's own local date, which can be a day either side of
# the server's: the server runs on UTC, so at 7 pm in Chicago it's already tomorrow
# there, and in Tokyo it's tomorrow in the browser before it is on the server.
# /api/streaks allows the same one day.
CLOCK_SLACK_DAYS = 1


def check_checkin_date(day: date, server_today: date) -> None:
    """Raise ValueError if a check-in can't be saved for `day`.

    A check-in records a morning that has happened. A date in the future is almost
    always a typo in the year (2062 for 2026). Saved anyway, it sat at the top of the
    history forever and counted in the insights and the CSV export.
    """
    latest = server_today + timedelta(days=CLOCK_SLACK_DAYS)
    if day > latest:
        raise ValueError(f"{day.isoformat()} hasn't happened yet. Check in for today or an earlier day.")
