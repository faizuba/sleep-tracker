"""
How long a sign-in lasts.

/api/login hands out a token that the page keeps in localStorage. Without a time
limit that token works for ever, so one that leaks (a shared laptop, a browser
extension, a pasted log) keeps someone else in the account indefinitely. Here a
token stops working SESSION_DAYS after it was created, and the person logs in again.

It lives here, not in main.py, so tests/test_sessions.py runs without FastAPI
(the same reason checkins.py and accounts.py are separate).
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

# ── CHANGE HOW LONG A SIGN-IN LASTS HERE ─────────────────────────────────────
SESSION_DAYS = 30
# ─────────────────────────────────────────────────────────────────────────────


def utc_now() -> datetime:
    """The current time in UTC, with the time zone attached.

    SQLModel refuses to save a datetime without a time zone ("naive"), because it
    can't tell which zone it's in.
    """
    return datetime.now(timezone.utc)


def as_utc(moment: datetime) -> datetime:
    """The same moment with a UTC time zone attached.

    SQLite has no time zones, so a stored time can come back without one. Every
    time this app saves is UTC, so a time with no zone is read as UTC. Python
    refuses to subtract a time without a zone from one with a zone, so both sides
    go through this first.
    """
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def session_expired(created_at: Optional[datetime], now: datetime) -> bool:
    """True once a session is SESSION_DAYS old.

    `created_at` is None for sessions made before sessions had a creation time.
    Those aren't expired here: main.py starts their clock the first time they're
    used, so nobody signed in when this shipped gets thrown out at once.
    """
    if created_at is None:
        return False
    return as_utc(now) - as_utc(created_at) >= timedelta(days=SESSION_DAYS)
