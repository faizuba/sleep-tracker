"""
Streaks and milestone badges.

A streak is how many days in a row you've checked in. Badges are earned at
7, 14, 30, 60 and 100 days in a row, and once earned they stay earned: missing
a day restarts your streak, not your trophy shelf. That's why badges use your
LONGEST streak, while "days to go" counts from your CURRENT one.

Like insights.py, this file has no web or database code on purpose. It takes
plain dates in and gives plain dictionaries back, so tests/test_streaks.py can
check it without starting the server.
"""
from datetime import date, timedelta

# ── WRITE YOUR BADGES HERE ───────────────────────────────────────────────────
# (days in a row, badge name, message shown once it's earned).
# These are placeholders: rename them and rewrite the messages in your own voice.
# Keep the days in increasing order.
MILESTONES = [
    (7,   "First Week",    "Seven mornings in a row. The habit is starting to stick."),
    (14,  "Two Weeks",     "Two full weeks. You've got real data to learn from now."),
    (30,  "Full Month",    "A month of mornings. Most people never get this far."),
    (60,  "Two Months",    "Sixty days. Checking in is just part of your morning now."),
    (100, "Hundred Club",  "One hundred days in a row. Legendary."),
]
# ─────────────────────────────────────────────────────────────────────────────


def current_streak(days: set, today: date) -> int:
    """Days in a row ending today, or ending yesterday if today isn't logged yet.

    Counting from yesterday means your streak doesn't show 0 every morning
    before you've had a chance to check in. (Same rule as the dashboard's
    Day Streak number.)
    """
    day = today if today in days else today - timedelta(days=1)
    count = 0
    while day in days:
        count += 1
        day -= timedelta(days=1)
    return count


def longest_streak(days: set) -> int:
    """The most days in a row ever logged."""
    longest = 0
    for day in days:
        if day - timedelta(days=1) in days:
            continue                      # not the first day of a run; that run is counted from its start
        length = 1
        while day + timedelta(days=length) in days:
            length += 1
        longest = max(longest, length)
    return longest


def build_streaks(dates: list, today: date) -> dict:
    """Everything the dashboard needs for the streak card.

    dates: the date of every check-in (duplicates are fine). Check-ins dated
    after `today` are ignored, so a typo in the year can't hand out badges.
    """
    days = {d for d in dates if d <= today}
    current = current_streak(days, today)
    longest = longest_streak(days)

    badges = [
        {"days": need, "name": name, "message": message, "earned": longest >= need}
        for need, name, message in MILESTONES
    ]
    upcoming = next((b for b in badges if not b["earned"]), None)
    next_badge = None
    if upcoming:
        next_badge = {
            "days": upcoming["days"],
            "name": upcoming["name"],
            "days_to_go": upcoming["days"] - current,
        }
    return {"current": current, "longest": longest, "badges": badges, "next": next_badge}
