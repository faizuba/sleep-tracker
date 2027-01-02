# Sleepker

An app used to track my sleep. Log your morning vitals and see how your sleep, habits, and cardio affect how you feel — no wearable required.

**Live app:** https://sleep-tracker-cmw0.onrender.com

---
Leveraged Knowledge in

## Tech Stack

- **Python** — backend logic
- **FastAPI** — web framework / API
- **SQLModel** — database ORM
- **SQLite** — database
- **bcrypt** — password hashing
- **uvicorn** — web server
- **HTML / CSS / JavaScript** — frontend
- **Chart.js** — 10-day readiness chart

## Run it locally

From the project folder:

```
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Then open http://127.0.0.1:8000. After the first time, `bash run.sh` does the last three steps for you (see `START_HERE.md`). Check-ins are saved in `recovery.db`, which is created on first start. Everything works without any settings except the weekly email, which needs `RESEND_API_KEY` and `CRON_SECRET` set as environment variables.

## Readiness score

Each check-in gets a score out of 100, worked out in `scoring.py`:

| Part | Weight | Counted as |
|---|---|---|
| Sleep | 30% | hours slept, up to 9 |
| Soreness | 25% | 1 (none) to 5 (very sore); less is better |
| Energy | 20% | 1 to 5 |
| Mood | 15% | 1 to 5 |
| Cardio | 10% | minutes the day before, up to 90 |

## API

Routes marked "yes" need the header `Authorization: Bearer <token>`, using the token from `/api/login`. With the server running, http://127.0.0.1:8000/docs lets you try each one in the browser.

| Method | Path | Sign-in | What it does |
|---|---|---|---|
| GET | `/` | | Landing page |
| GET | `/checkin` | | Dashboard page |
| POST | `/api/register` | | Create an account (`username`, `password`). The username must be an email (stored lowercase) and the password 8+ characters; the rules are in `accounts.py` |
| POST | `/api/login` | | Returns a `token`. Capitals in the email don't matter. A token works for 30 days, then you log in again (`SESSION_DAYS` in `sessions.py`) |
| POST | `/api/logout` | yes | Ends this session |
| POST | `/api/checkin` | yes | Save a morning check-in. One per day: saving a date you already logged updates it (`"updated": true`). Dates after tomorrow are refused with a 400; the rule is in `checkins.py` |
| GET | `/api/checkins` | yes | Your check-ins, each with its `readiness_score` |
| DELETE | `/api/checkins/{id}` | yes | Delete one of your check-ins |
| GET | `/api/insights` | yes | Habit comparisons from `insights.py` |
| GET | `/api/export` | yes | All your check-ins as a CSV file. A note that starts like a spreadsheet formula (`=`, `+`, `-`, `@`, a tab or a carriage return) gets an apostrophe in front, so it opens as plain text; the rule is in `export.py` |
| GET | `/api/streaks?today=YYYY-MM-DD` | yes | Current and longest streak, milestone badges, days to the next one (from `streaks.py`) |
| GET, PUT | `/api/settings` | yes | Display name, weekly email on/off and your goals |
| POST | `/api/password` | yes | Change password; signs out your other devices |
| GET | `/api/stats` | | Number of accounts |
| POST | `/api/weekly-report?secret=...` | `CRON_SECRET` | Sends the weekly emails (run by a cron job). Each covers the 7 days before the day it's sent; the wording is in `weekly_email.py` |

## Tests

From the project folder:

```
pip install -r requirements-dev.txt
python -m unittest discover tests
```

- `tests/test_accounts.py`, `tests/test_checkins.py`, `tests/test_insights.py`, `tests/test_scoring.py`, `tests/test_sessions.py`, `tests/test_streaks.py`, `tests/test_theme.py` and `tests/test_weekly_email.py` need nothing beyond Python.
- `tests/test_api.py` calls every route through FastAPI's TestClient, each test on its own temporary database. It's skipped if the packages from `requirements-dev.txt` aren't installed.

GitHub Actions runs all of them on every pull request (`.github/workflows/tests.yml`), and the result shows as a check on the PR.

To pick which insights show on the dashboard, edit `SHOWN_INSIGHTS` near the top of `insights.py`.
To rename the streak badges or rewrite their messages, edit `MILESTONES` near the top of `streaks.py`.
Badges are earned at 7, 14, 30, 60 and 100 days in a row and stay earned if you later miss a day.

## Colors and dark mode

Every color lives in `static/theme.css`: one block for light mode, one for dark. In the pages, use `var(--name)` instead of writing a color directly, or it won't change in dark mode. The tests check that both blocks match and that dark text has enough contrast to read.

## DevOps

- **Git** — version control
- **GitHub / GitHub Desktop** — code hosting
- **Render** — cloud deployment
- **Virtual Environments (venv)** — Python dependency management
