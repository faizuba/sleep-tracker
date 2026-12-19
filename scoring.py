"""
Readiness score: one number out of 100 for how recovered a morning looks.

Like insights.py, this file has no web or database code on purpose, so it
can be tested on its own (see tests/test_scoring.py) without the server.
compute_score() takes anything with the check-in fields as attributes: a
DailyLog row from the database, or a simple stand-in object in a test.
"""

# ── HOW THE SCORE IS BUILT ───────────────────────────────────────────────────
# Each part is turned into 0-100, then weighted. The weights add up to 1.
#   sleep    30%  hours slept, counted up to 9
#   soreness 25%  1 (none) to 5 (very sore), so less soreness scores higher
#   energy   20%  1 to 5
#   mood     15%  1 to 5
#   cardio   10%  minutes the day before, counted up to 90
# ─────────────────────────────────────────────────────────────────────────────


def compute_score(log) -> float:
    return round(
        (min(log.sleep_hours, 9) / 9 * 100) * 0.30 +
        ((6 - log.soreness) / 5 * 100) * 0.25 +
        (log.energy / 5 * 100) * 0.20 +
        (log.mood / 5 * 100) * 0.15 +
        (min(log.cardio_minutes, 90) / 90 * 100) * 0.10
    )
