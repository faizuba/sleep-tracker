"""
The weekly email: which days it covers, and the email itself.

To change the wording, edit DEFAULT_SIGN_OFF and the template in
build_email_html() below. main.py's /api/weekly-report sends it.

Like scoring.py and streaks.py, this file has no web or database code, so it
can be tested on its own (see tests/test_weekly_email.py) without the server.
"""
from datetime import date, timedelta

from scoring import compute_score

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


def goal_row(label: str, value: str, met: bool, gap_text: str) -> str:
    status_color = "#16a34a" if met else "#b45309"
    status_text  = "Goal met" if met else gap_text
    return f"""
        <tr>
          <td style="padding:12px 0;border-bottom:1px solid #e2e8f0;color:#64748b;font-size:14px">{label}</td>
          <td style="padding:12px 0;border-bottom:1px solid #e2e8f0;font-weight:600;text-align:right">{value}</td>
          <td style="padding:12px 0 12px 16px;border-bottom:1px solid #e2e8f0;font-size:13px;color:{status_color};text-align:right;white-space:nowrap">{status_text}</td>
        </tr>"""


# ── SIGN-OFF — edit the text below ───────────────────────────────────────────
DEFAULT_SIGN_OFF = "That's your week. Small habits add up, so keep logging and keep an eye on what moves your score."

def email_footer(app_url: str, sign_off: str = DEFAULT_SIGN_OFF) -> str:
    return f"""
      <hr style="margin:40px 0 24px;border:none;border-top:1px solid #e2e8f0"/>
      <p style="color:#64748b;font-size:13px;line-height:1.7;margin:0">
        {sign_off}<br/>
        See you next Sunday.<br/><br/>
        <a href="{app_url}" style="color:#2563eb">{app_url.replace("https://", "")}</a>
        &nbsp;&middot;&nbsp;
        <a href="{app_url}/checkin" style="color:#64748b">Turn off these emails in Settings</a>
      </p>"""


def build_email_html(user, logs: list, app_url: str) -> str:
    """The weekly email for one person. `user` needs goal_sleep, goal_hr and goal_score,
    and each log the check-in fields (a DailyLog row, or a stand-in object in a test)."""
    wrapper_open  = '<div style="font-family:-apple-system,Segoe UI,sans-serif;max-width:560px;margin:0 auto;padding:32px;color:#1e293b">'
    wrapper_close = "</div>"
    button = lambda text: (
        f'<a href="{app_url}/checkin" style="display:inline-block;padding:12px 24px;background:#2563eb;'
        f'color:#fff;border-radius:8px;text-decoration:none;font-weight:600">{text}</a>'
    )

    if not logs:
        return f"""{wrapper_open}
      <p style="font-size:12px;letter-spacing:0.1em;text-transform:uppercase;color:#2563eb;font-weight:700;margin:0 0 8px">Weekly summary</p>
      <h2 style="margin:0 0 16px">Quiet week</h2>
      <p style="line-height:1.6">Hey there, you didn't log any check-ins this week. That's fine. One check-in tomorrow morning
         is enough to get your chart moving again, and it takes about a minute.</p>
      <p style="margin-top:24px">{button("Log tomorrow's check-in")}</p>
      {email_footer(app_url, "No pressure. Your streak starts over the moment you log again.")}
    {wrapper_close}"""

    scores    = [compute_score(l) for l in logs]
    avg_score = round(sum(scores) / len(scores))
    best_log  = logs[scores.index(max(scores))]
    worst_log = logs[scores.index(min(scores))]
    avg_sleep = round(sum(l.sleep_hours for l in logs) / len(logs), 1)
    avg_hr    = round(sum(l.resting_hr  for l in logs) / len(logs))
    fmt_day   = lambda d: d.strftime("%a, %b %d").replace(" 0", " ")

    # ── WEEKLY EMAIL TEMPLATE ─────────────────────────────────────────────────
    # Edit the wording here and in days_table above. Variables: avg_score, avg_sleep,
    # avg_hr, best_log, worst_log, len(logs), user.goal_sleep / goal_hr / goal_score
    # ─────────────────────────────────────────────────────────────────────────
    # Best and toughest day. With one check-in, or a week where every day scored the
    # same, both would point at the same morning, so show one box instead.
    if max(scores) == min(scores):
        if len(logs) == 1:
            label, line1, line2 = "Your one check-in", fmt_day(logs[0].date), f"Score {scores[0]}, {logs[0].sleep_hours} h sleep"
        else:
            label, line1, line2 = "Steady week", f"Every check-in scored {scores[0]}", "No best or toughest day this time"
        days_table = f"""
        <tr>
          <td style="padding:14px;background:#f4f9fd;border-radius:8px">
            <div style="font-size:12px;color:#1e40af;text-transform:uppercase;letter-spacing:0.06em">{label}</div>
            <div style="font-weight:700;margin-top:2px">{line1}</div>
            <div style="font-size:13px;color:#64748b">{line2}</div>
          </td>
        </tr>"""
    else:
        days_table = f"""
        <tr>
          <td style="padding:14px;background:#f0fdf4;border-radius:8px 0 0 8px;width:50%">
            <div style="font-size:12px;color:#166534;text-transform:uppercase;letter-spacing:0.06em">Best day</div>
            <div style="font-weight:700;margin-top:2px">{fmt_day(best_log.date)}</div>
            <div style="font-size:13px;color:#64748b">Score {round(max(scores))}, {best_log.sleep_hours} h sleep</div>
          </td>
          <td style="padding:14px;background:#fef2f2;border-radius:0 8px 8px 0;width:50%">
            <div style="font-size:12px;color:#991b1b;text-transform:uppercase;letter-spacing:0.06em">Toughest day</div>
            <div style="font-weight:700;margin-top:2px">{fmt_day(worst_log.date)}</div>
            <div style="font-size:13px;color:#64748b">Score {round(min(scores))}, {worst_log.sleep_hours} h sleep</div>
          </td>
        </tr>"""

    goals_table = (
        goal_row("Average sleep", f"{avg_sleep} h", avg_sleep >= user.goal_sleep,
                 f"{round(user.goal_sleep - avg_sleep, 1)} h under your {user.goal_sleep} h goal")
        + goal_row("Average resting HR", f"{avg_hr} bpm", avg_hr <= user.goal_hr,
                   f"{avg_hr - user.goal_hr} bpm above your {user.goal_hr} bpm goal")
        + goal_row("Average readiness", f"{avg_score}", avg_score >= user.goal_score,
                   f"{user.goal_score - avg_score} under your goal of {user.goal_score}")
    )

    return f"""{wrapper_open}
      <p style="font-size:12px;letter-spacing:0.1em;text-transform:uppercase;color:#2563eb;font-weight:700;margin:0 0 8px">Weekly summary</p>
      <h2 style="margin:0 0 8px">Here's how your week went</h2>
      <p style="color:#64748b;margin:0">You checked in {len(logs)} of the last 7 days.</p>

      <div style="background:#f4f9fd;border:1px solid #d6e8f5;border-radius:12px;padding:24px;margin:24px 0;text-align:center">
        <div style="font-size:48px;font-weight:800;color:#2563eb;line-height:1">{avg_score}</div>
        <div style="color:#64748b;font-size:14px;margin-top:6px">Average readiness score (out of 100)</div>
      </div>

      <p style="font-weight:600;margin:0 0 4px">Your goals</p>
      <table style="width:100%;border-collapse:collapse;margin-bottom:24px">{goals_table}
      </table>

      <table style="width:100%;border-collapse:collapse;margin-bottom:28px">{days_table}
      </table>

      {button("Open Sleepker &rarr;")}
      {email_footer(app_url)}
    {wrapper_close}"""
