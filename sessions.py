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
    """The current time in UTC, without a time zone attached.

    SQLite has no time zones: it gives back whatever was stored, with the zone
    dropped. Storing plain UTC everywhere keeps every comparison like for like.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


def session_expired(created_at: Optional[datetime], now: datetime) -> bool:
    """True once a session is SESSION_DAYS old.

    `created_at` is None for sessions made before sessions had a creation time.
    Those aren't expired here: main.py starts their clock the first time they're
    used, so nobody signed in when this shipped gets thrown out at once.
    """
    if created_at is None:
        return False
    return now - created_at >= timedelta(days=SESSION_DAYS)
