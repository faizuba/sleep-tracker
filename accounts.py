"""
The rules for account details: what counts as a valid email and a valid password.

They live here, not in main.py, for two reasons:
  - sign-up and password change use the same password rule, so it's written once
  - this file doesn't need FastAPI, so tests/test_accounts.py runs anywhere

Each check raises ValueError with a message that's safe to show the user.
main.py turns that into a 400 response.
"""
import re

PASSWORD_MIN_CHARS = 8
PASSWORD_MAX_BYTES = 72   # bcrypt ignores everything after 72 bytes, so longer passwords would be silently cut
EMAIL_MAX_CHARS = 254     # the longest address email servers accept

# Deliberately loose: something, @, something, a dot, something, with no spaces.
# The only real test of an email address is sending to it; this just catches
# typos like a missing @ or a name typed into the wrong box.
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def normalize_email(value: str) -> str:
    """Trim spaces and lowercase, so ' Sam@Example.com' and 'sam@example.com' are one account.

    (Strictly, the part before the @ can be case-sensitive, but no mainstream
    email provider treats it that way, and two accounts that differ only in
    capitals are almost always a mistake.)
    """
    return value.strip().lower()


def clean_email(value: str) -> str:
    """Return the normalized email, or raise ValueError if it doesn't look like one."""
    email = normalize_email(value)
    if not email:
        raise ValueError("Enter your email address.")
    if len(email) > EMAIL_MAX_CHARS or not EMAIL_PATTERN.fullmatch(email):
        raise ValueError("That doesn't look like an email address. It's where your weekly summary goes.")
    return email


def check_new_password(password: str) -> None:
    """Raise ValueError if this password can't be used for a new account or a password change.

    Only for NEW passwords. Logging in never runs this, so accounts made before
    these rules existed keep working.
    """
    if len(password) < PASSWORD_MIN_CHARS:
        raise ValueError(f"Password must be at least {PASSWORD_MIN_CHARS} characters.")
    if len(password.encode()) > PASSWORD_MAX_BYTES:
        # Counted in bytes, not characters: "é" is 2 bytes, an emoji is 4.
        raise ValueError(f"Password must be {PASSWORD_MAX_BYTES} characters or fewer.")
