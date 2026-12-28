import csv
import io
import os
import secrets
import unicodedata
from datetime import date
from typing import Optional

import bcrypt as _bcrypt
import resend
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, text
from sqlmodel import Field, Session, SQLModel, create_engine, select

from accounts import check_new_password, clean_email, normalize_email
from insights import build_insights
from scoring import compute_score
from streaks import build_streaks
from weekly_email import report_days


# ---------------------------------------------------------------------------
# EMAIL SETUP
# RESEND_API_KEY is set in Render's environment variables — never in code.
# ---------------------------------------------------------------------------
resend.api_key = os.environ.get("RESEND_API_KEY", "")

# ── CHANGE EMAIL SETTINGS HERE ───────────────────────────────────────────────
FROM_EMAIL    = "onboarding@resend.dev"   # swap for your verified domain later
FROM_NAME     = "Sleepker"
EMAIL_SUBJECT = "Your Sleepker week 💤"
APP_URL       = os.environ.get("APP_URL", "https://sleep-tracker-cmw0.onrender.com")
# ─────────────────────────────────────────────────────────────────────────────


# ---------------------------------------------------------------------------
# PASSWORD HASHING
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return _bcrypt.hashpw(password.encode(), _bcrypt.gensalt()).decode()

def check_password(password: str, hashed: str) -> bool:
    return _bcrypt.checkpw(password.encode(), hashed.encode())


# ---------------------------------------------------------------------------
# DATABASE MODELS
# ---------------------------------------------------------------------------

class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(unique=True, index=True)
    password_hash: str
    # What the app calls you ("Hi, Sam"). Separate from username, which is the
    # email address you log in with. None until you set one in Settings.
    display_name: Optional[str] = Field(default=None)
    # ── SETTINGS ─────────────────────────────────────────────────────────────
    email_notifications: bool = Field(default=True)
    # Set to False if the user turns off weekly emails in their settings.
    # ── PERSONAL GOALS ───────────────────────────────────────────────────────
    goal_sleep: float = Field(default=8.0)   # hours per night
    goal_hr:    int   = Field(default=60)    # resting HR, lower is better
    goal_score: int   = Field(default=75)    # readiness score out of 100


class UserSession(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    token: str = Field(unique=True, index=True)


class DailyLog(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    # Indexed because nearly every request looks up check-ins by user.
    user_id: Optional[int] = Field(default=None, foreign_key="user.id", index=True)
    date: date
    resting_hr: int
    sleep_hours: float
    soreness: int
    energy: int
    mood: int
    cardio_minutes: int = Field(default=0)
    alcohol_use: bool = Field(default=False)
    naps:        bool = Field(default=False)
    notes: Optional[str] = Field(default=None)
    # ── ADD MORE HABITS HERE ─────────────────────────────────────────────────
    # Example: meditation: bool = Field(default=False)


# ---------------------------------------------------------------------------
# DATABASE SETUP
# ---------------------------------------------------------------------------
engine = create_engine("sqlite:///recovery.db")
SQLModel.metadata.create_all(engine)

# Migrations: add columns to databases created before these fields existed.
# Each one fails harmlessly if the column is already there.
MIGRATIONS = [
    "ALTER TABLE user ADD COLUMN email_notifications BOOLEAN DEFAULT 1",
    "ALTER TABLE dailylog ADD COLUMN notes TEXT",
    "ALTER TABLE user ADD COLUMN goal_sleep FLOAT DEFAULT 8.0",
    "ALTER TABLE user ADD COLUMN goal_hr INTEGER DEFAULT 60",
    "ALTER TABLE user ADD COLUMN goal_score INTEGER DEFAULT 75",
    "ALTER TABLE user ADD COLUMN display_name TEXT",
    # create_all() only builds indexes for new tables, so add this one to old databases.
    "CREATE INDEX IF NOT EXISTS ix_dailylog_user_id ON dailylog (user_id)",
]


def run_migrations(db_engine) -> None:
    with Session(db_engine) as session:
        for statement in MIGRATIONS:
            try:
                session.exec(text(statement))
                session.commit()
            except Exception:
                session.rollback()

run_migrations(engine)


# ---------------------------------------------------------------------------
# INPUT MODELS
# ---------------------------------------------------------------------------

class UserCreate(SQLModel):
    username: str
    password: str


class CheckInCreate(SQLModel):
    # The same limits as the check-in form. The form's min/max only stop the browser,
    # so a request from a script or the /docs page would otherwise be saved as-is
    # (soreness 0 or energy 10 gives a readiness score over 100). FastAPI answers 422.
    date: date
    resting_hr: int = Field(ge=30, le=120)         # bpm
    sleep_hours: float = Field(ge=0, le=24)
    soreness: int = Field(ge=1, le=5)              # 1 = none, 5 = wrecked
    energy: int = Field(ge=1, le=5)
    mood: int = Field(ge=1, le=5)
    cardio_minutes: int = Field(default=0, ge=0, le=300)
    alcohol_use: bool = False
    naps:        bool = False
    notes: Optional[str] = None
    # ── ADD MORE HABITS HERE ─────────────────────────────────────────────────


class SettingsUpdate(SQLModel):
    # Every field is optional so the page can update one setting at a time.
    email_notifications: Optional[bool] = None
    display_name: Optional[str] = None   # "" or null clears it; checked by clean_display_name()
    goal_sleep: Optional[float] = Field(default=None, ge=3, le=12)
    goal_hr:    Optional[int]   = Field(default=None, ge=30, le=120)
    goal_score: Optional[int]   = Field(default=None, ge=1, le=100)


class PasswordChange(SQLModel):
    current_password: str
    new_password: str


# ---------------------------------------------------------------------------
# AUTH HELPER
# ---------------------------------------------------------------------------

def get_current_user(authorization: str = Header(...)) -> User:
    token = authorization.replace("Bearer ", "").strip()
    with Session(engine) as session:
        user_session = session.exec(
            select(UserSession).where(UserSession.token == token)
        ).first()
        if not user_session:
            raise HTTPException(status_code=401, detail="Invalid or expired token.")
        user = session.get(User, user_session.user_id)
        if not user:
            raise HTTPException(status_code=401, detail="User not found.")
        return user


# ---------------------------------------------------------------------------
# EMAIL HELPERS
# ---------------------------------------------------------------------------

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

def email_footer(sign_off: str = DEFAULT_SIGN_OFF) -> str:
    return f"""
      <hr style="margin:40px 0 24px;border:none;border-top:1px solid #e2e8f0"/>
      <p style="color:#64748b;font-size:13px;line-height:1.7;margin:0">
        {sign_off}<br/>
        See you next Sunday.<br/><br/>
        <a href="{APP_URL}" style="color:#2563eb">{APP_URL.replace("https://", "")}</a>
        &nbsp;&middot;&nbsp;
        <a href="{APP_URL}/checkin" style="color:#64748b">Turn off these emails in Settings</a>
      </p>"""


def build_email_html(user: User, logs: list) -> str:
    wrapper_open  = '<div style="font-family:-apple-system,Segoe UI,sans-serif;max-width:560px;margin:0 auto;padding:32px;color:#1e293b">'
    wrapper_close = "</div>"
    button = lambda text: (
        f'<a href="{APP_URL}/checkin" style="display:inline-block;padding:12px 24px;background:#2563eb;'
        f'color:#fff;border-radius:8px;text-decoration:none;font-weight:600">{text}</a>'
    )

    if not logs:
        return f"""{wrapper_open}
      <p style="font-size:12px;letter-spacing:0.1em;text-transform:uppercase;color:#2563eb;font-weight:700;margin:0 0 8px">Weekly summary</p>
      <h2 style="margin:0 0 16px">Quiet week</h2>
      <p style="line-height:1.6">Hey there, you didn't log any check-ins this week. That's fine. One check-in tomorrow morning
         is enough to get your chart moving again, and it takes about a minute.</p>
      <p style="margin-top:24px">{button("Log tomorrow's check-in")}</p>
      {email_footer("No pressure. Your streak starts over the moment you log again.")}
    {wrapper_close}"""

    scores    = [compute_score(l) for l in logs]
    avg_score = round(sum(scores) / len(scores))
    best_log  = logs[scores.index(max(scores))]
    worst_log = logs[scores.index(min(scores))]
    avg_sleep = round(sum(l.sleep_hours for l in logs) / len(logs), 1)
    avg_hr    = round(sum(l.resting_hr  for l in logs) / len(logs))
    fmt_day   = lambda d: d.strftime("%a, %b %d").replace(" 0", " ")

    # ── WEEKLY EMAIL TEMPLATE ─────────────────────────────────────────────────
    # Edit the wording below. Variables: avg_score, avg_sleep, avg_hr,
    # best_log, worst_log, len(logs), user.goal_sleep / goal_hr / goal_score
    # ─────────────────────────────────────────────────────────────────────────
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

      <table style="width:100%;border-collapse:collapse;margin-bottom:28px">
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
        </tr>
      </table>

      {button("Open Sleepker &rarr;")}
      {email_footer()}
    {wrapper_close}"""


# ---------------------------------------------------------------------------
# APP + ROUTES
# ---------------------------------------------------------------------------
app = FastAPI(title="Sleepker API")

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def read_root():
    return FileResponse("static/index.html")

@app.get("/checkin")
def read_checkin():
    return FileResponse("static/checkin.html")


def users_with_email(session: Session, email: str) -> list:
    """Accounts whose username matches this email, ignoring capitals.

    Older accounts may be stored with capitals ("Sam@Example.com"), so the
    lowercase comparison happens in the query, not just on what was typed.
    """
    return session.exec(select(User).where(func.lower(User.username) == normalize_email(email))).all()


# ── REGISTER ─────────────────────────────────────────────────────────────────
# The rules are in accounts.py, shared with password change.
@app.post("/api/register")
def register(data: UserCreate):
    try:
        email = clean_email(data.username)
        check_new_password(data.password)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    with Session(engine) as session:
        if users_with_email(session, email):
            raise HTTPException(status_code=400, detail="Username already taken.")
        user = User(username=email, password_hash=hash_password(data.password))
        session.add(user)
        session.commit()
        return {"message": "Account created. You can now log in."}


# ── LOGIN ─────────────────────────────────────────────────────────────────────
# Capitals in the email don't matter. No other rules are checked here, so
# accounts made before accounts.py existed (short password, non-email
# username) can still log in. If two old accounts differ only in capitals,
# the password decides which one it is.
@app.post("/api/login")
def login(data: UserCreate):
    with Session(engine) as session:
        matches = users_with_email(session, data.username)
        user = next((u for u in matches if check_password(data.password, u.password_hash)), None)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid username or password.")
        token = secrets.token_hex(32)
        session.add(UserSession(user_id=user.id, token=token))
        session.commit()
        return {"token": token, "username": user.username}


# ── LOGOUT ────────────────────────────────────────────────────────────────────
@app.post("/api/logout")
def logout(authorization: str = Header(...)):
    token = authorization.replace("Bearer ", "").strip()
    with Session(engine) as session:
        user_session = session.exec(select(UserSession).where(UserSession.token == token)).first()
        if user_session:
            session.delete(user_session)
            session.commit()
    return {"message": "Logged out."}


# ── CHECK-IN ──────────────────────────────────────────────────────────────────
# One check-in per day. Saving again for a date you already logged replaces that
# day's entry (handy for fixing a typo) instead of adding a second one, which
# would count the same morning twice in insights, the history and the weekly email.
# "updated" in the reply tells the page which of the two happened.
@app.post("/api/checkin")
def create_checkin(data: CheckInCreate, authorization: str = Header(...)):
    user = get_current_user(authorization)
    with Session(engine) as session:
        log = session.exec(
            select(DailyLog)
            .where(DailyLog.user_id == user.id)
            .where(DailyLog.date == data.date)
        ).first()
        updated = log is not None
        if log is None:
            log = DailyLog(**data.model_dump(), user_id=user.id)
        else:
            for key, value in data.model_dump().items():
                setattr(log, key, value)
        session.add(log)
        session.commit()
        session.refresh(log)
        return {**log.model_dump(), "updated": updated}


# ── GET CHECK-INS ─────────────────────────────────────────────────────────────
@app.get("/api/checkins")
def get_checkins(authorization: str = Header(...)):
    user = get_current_user(authorization)
    with Session(engine) as session:
        logs = session.exec(select(DailyLog).where(DailyLog.user_id == user.id)).all()
        results = []
        for log in logs:
            results.append({**log.dict(), "readiness_score": compute_score(log)})
        return results


# ── DELETE A CHECK-IN ─────────────────────────────────────────────────────────
# For fixing a mistake. Someone else's check-in gets the same 404 as a missing
# one, so ids can't be used to find out what exists.
@app.delete("/api/checkins/{log_id}")
def delete_checkin(log_id: int, authorization: str = Header(...)):
    user = get_current_user(authorization)
    with Session(engine) as session:
        log = session.get(DailyLog, log_id)
        if not log or log.user_id != user.id:
            raise HTTPException(status_code=404, detail="Check-in not found.")
        session.delete(log)
        session.commit()
    return {"message": "Check-in deleted."}


# ── INSIGHTS ──────────────────────────────────────────────────────────────────
# Patterns from your own history. The logic lives in insights.py.
@app.get("/api/insights")
def get_insights(authorization: str = Header(...)):
    user = get_current_user(authorization)
    with Session(engine) as session:
        logs = session.exec(select(DailyLog).where(DailyLog.user_id == user.id)).all()
        rows = [{**log.model_dump(), "readiness_score": compute_score(log)} for log in logs]
    return build_insights(rows, goal_sleep=user.goal_sleep)


# ── STREAKS & BADGES ──────────────────────────────────────────────────────────
# The logic lives in streaks.py. `today` is the browser's local date, so a streak
# doesn't end at midnight UTC (6 pm in Chicago). Time zones only put it one day
# either side of the server's date; anything further off is ignored.
@app.get("/api/streaks")
def get_streaks(authorization: str = Header(...), today: Optional[date] = Query(None)):
    user = get_current_user(authorization)
    server_today = date.today()
    if today is None or abs((today - server_today).days) > 1:
        today = server_today
    with Session(engine) as session:
        dates = session.exec(select(DailyLog.date).where(DailyLog.user_id == user.id)).all()
    return build_streaks(list(dates), today)


# ── EXPORT CSV ────────────────────────────────────────────────────────────────
EXPORT_COLUMNS = [
    "date", "readiness_score", "sleep_hours", "resting_hr", "soreness", "energy",
    "mood", "cardio_minutes", "alcohol_use", "naps", "notes",
]

def csv_safe(value):
    # Stops spreadsheet apps from running text that starts like a formula.
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value

@app.get("/api/export")
def export_checkins(authorization: str = Header(...)):
    user = get_current_user(authorization)
    with Session(engine) as session:
        logs = session.exec(
            select(DailyLog).where(DailyLog.user_id == user.id).order_by(DailyLog.date)
        ).all()

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(EXPORT_COLUMNS)
    for log in logs:
        row = {**log.model_dump(), "readiness_score": compute_score(log)}
        writer.writerow([csv_safe(row[col]) if row[col] is not None else "" for col in EXPORT_COLUMNS])

    filename = f"sleepker-checkins-{date.today().isoformat()}.csv"
    return Response(
        content=buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── STATS ─────────────────────────────────────────────────────────────────────
@app.get("/api/stats")
def get_stats():
    with Session(engine) as session:
        count = len(session.exec(select(User)).all())
        return {"total_users": count}


# ── SETTINGS ──────────────────────────────────────────────────────────────────
DISPLAY_NAME_MAX = 40   # characters; long enough for most full names, short enough for the nav bar

def clean_display_name(value: Optional[str]) -> Optional[str]:
    """Tidy a display name, or explain what's wrong with it. Empty means "no name"."""
    if value is None:
        return None
    name = " ".join(value.split())   # trims the ends and turns tabs/newlines/double spaces into one space
    # Cc = control characters such as NUL or ESC. Zero-width joiners (used in emoji and in
    # Persian or Hindi names) are a different category, so they're allowed.
    if any(unicodedata.category(ch) == "Cc" for ch in name):
        raise HTTPException(status_code=400, detail="Display name can't contain hidden control characters.")
    if len(name) > DISPLAY_NAME_MAX:
        raise HTTPException(status_code=400, detail=f"Display name must be {DISPLAY_NAME_MAX} characters or fewer.")
    return name or None

def settings_dict(user: User) -> dict:
    return {
        "display_name": user.display_name,
        "email_notifications": user.email_notifications,
        "goal_sleep": user.goal_sleep,
        "goal_hr":    user.goal_hr,
        "goal_score": user.goal_score,
    }

@app.get("/api/settings")
def get_settings(authorization: str = Header(...)):
    user = get_current_user(authorization)
    return settings_dict(user)

@app.put("/api/settings")
def update_settings(data: SettingsUpdate, authorization: str = Header(...)):
    user = get_current_user(authorization)
    changes = data.model_dump(exclude_unset=True)
    with Session(engine) as session:
        db_user = session.get(User, user.id)
        # A display name can be cleared, so unlike the other settings, "empty" is a real value.
        if "display_name" in changes:
            db_user.display_name = clean_display_name(changes.pop("display_name"))
        for key, value in changes.items():
            if value is not None:
                setattr(db_user, key, value)
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
        return settings_dict(db_user)


# ── CHANGE PASSWORD ───────────────────────────────────────────────────────────
# Signs out every other session so an old login can't keep using the account.
@app.post("/api/password")
def change_password(data: PasswordChange, authorization: str = Header(...)):
    user = get_current_user(authorization)
    current_token = authorization.replace("Bearer ", "").strip()
    if not check_password(data.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    try:
        check_new_password(data.new_password)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))
    if data.new_password == data.current_password:
        raise HTTPException(status_code=400, detail="New password must be different from the current one.")

    with Session(engine) as session:
        db_user = session.get(User, user.id)
        db_user.password_hash = hash_password(data.new_password)
        session.add(db_user)
        other_sessions = session.exec(
            select(UserSession)
            .where(UserSession.user_id == user.id)
            .where(UserSession.token != current_token)
        ).all()
        for other in other_sessions:
            session.delete(other)
        session.commit()
    return {"message": "Password updated. Other devices have been signed out."}


# ── WEEKLY REPORT (called by cron job every Sunday 9AM) ───────────────────────
# Protected by CRON_SECRET env var so only your cron job can trigger it.
# To test manually: POST /api/weekly-report?secret=YOUR_CRON_SECRET
@app.post("/api/weekly-report")
def send_weekly_report(secret: str = Query(...)):
    cron_secret = os.environ.get("CRON_SECRET", "")
    if not cron_secret or secret != cron_secret:
        raise HTTPException(status_code=401, detail="Unauthorized.")

    first_day, last_day = report_days(date.today())   # the 7 days before today
    sent = 0

    with Session(engine) as session:
        users = session.exec(select(User).where(User.email_notifications == True)).all()

        for user in users:
            logs = session.exec(
                select(DailyLog)
                .where(DailyLog.user_id == user.id)
                .where(DailyLog.date >= first_day)
                .where(DailyLog.date <= last_day)
            ).all()

            try:
                resend.Emails.send({
                    "from":    f"{FROM_NAME} <{FROM_EMAIL}>",
                    "to":      [user.username],
                    "subject": EMAIL_SUBJECT,
                    "html":    build_email_html(user, list(logs)),
                })
                sent += 1
            except Exception as e:
                print(f"Failed to send to {user.username}: {e}")

    return {"sent": sent}
