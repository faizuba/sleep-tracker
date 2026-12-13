"""
Insights: simple patterns pulled from a user's own check-in history.

Each insight splits your check-ins into two groups (for example, nights with
8+ hours of sleep vs. shorter nights) and compares your average readiness
score in each group: "You average 74 readiness after 8+ hours of sleep,
vs 61 after shorter nights."

This file has no web or database code on purpose. It only takes plain
dictionaries in and gives plain dictionaries back, so it can be tested on
its own (see tests/test_insights.py) without starting the server.
"""

# A comparison is only shown once BOTH groups have at least this many days.
# With fewer, one unusual morning can swing the average a lot.
MIN_DAYS_PER_GROUP = 3

# "Cardio day" means at least this many minutes of cardio the day before.
CARDIO_THRESHOLD_MINUTES = 30

# ── CHOOSE YOUR INSIGHTS HERE ────────────────────────────────────────────────
# The order here is the order on the page. Remove a key to hide that insight.
# Available: "sleep", "alcohol", "naps", "cardio"
SHOWN_INSIGHTS = ["sleep", "alcohol", "naps", "cardio"]
# ─────────────────────────────────────────────────────────────────────────────


def _average(values: list) -> float:
    return sum(values) / len(values)


def _hours(value: float) -> str:
    # 8.0 -> "8", 7.5 -> "7.5"
    return f"{value:g}"


def compare_groups(key: str, title: str, logs: list, in_group, label_in: str, label_out: str) -> dict:
    """Split logs with the in_group(log) test and compare average readiness."""
    scores_in  = [log["readiness_score"] for log in logs if in_group(log)]
    scores_out = [log["readiness_score"] for log in logs if not in_group(log)]

    result = {
        "key": key,
        "title": title,
        "days_in": len(scores_in),
        "days_out": len(scores_out),
    }

    if len(scores_in) < MIN_DAYS_PER_GROUP or len(scores_out) < MIN_DAYS_PER_GROUP:
        return {
            **result,
            "ready": False,
            "text": (
                f"Needs {MIN_DAYS_PER_GROUP} check-ins on each side to compare. "
                f"So far: {len(scores_in)} {label_in}, {len(scores_out)} {label_out}."
            ),
        }

    # Round first, then subtract, so the numbers on screen always add up.
    avg_in  = round(_average(scores_in))
    avg_out = round(_average(scores_out))
    return {
        **result,
        "ready": True,
        "avg_in": avg_in,
        "avg_out": avg_out,
        "difference": avg_in - avg_out,
        "text": f"You average {avg_in} readiness {label_in}, vs {avg_out} {label_out}.",
    }


def build_insights(logs: list, goal_sleep: float = 8.0, shown: list = None) -> list:
    """
    logs: check-ins as dicts with at least readiness_score, sleep_hours,
          alcohol_use, naps and cardio_minutes.
    goal_sleep: the user's sleep goal, used as the "enough sleep" line.
    shown: which insights to return, in order (defaults to SHOWN_INSIGHTS).
    """
    goal_sleep = goal_sleep or 8.0
    goal_text = _hours(goal_sleep)

    builders = {
        "sleep": lambda: compare_groups(
            "sleep", "Sleep", logs,
            lambda log: log["sleep_hours"] >= goal_sleep,
            f"after {goal_text}+ hours of sleep", "after shorter nights",
        ),
        "alcohol": lambda: compare_groups(
            "alcohol", "Alcohol", logs,
            lambda log: bool(log.get("alcohol_use")),
            "after drinking", "after alcohol-free days",
        ),
        "naps": lambda: compare_groups(
            "naps", "Naps", logs,
            lambda log: bool(log.get("naps")),
            "after a nap", "after days without one",
        ),
        "cardio": lambda: compare_groups(
            "cardio", "Cardio", logs,
            lambda log: (log.get("cardio_minutes") or 0) >= CARDIO_THRESHOLD_MINUTES,
            f"after {CARDIO_THRESHOLD_MINUTES}+ minutes of cardio", "after less or none",
        ),
    }

    keys = SHOWN_INSIGHTS if shown is None else shown
    unknown = [key for key in keys if key not in builders]
    if unknown:
        raise ValueError(f"Unknown insight(s): {unknown}. Available: {list(builders)}")
    return [builders[key]() for key in keys]
