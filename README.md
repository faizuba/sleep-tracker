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

## Tests

The insights logic (`insights.py`) has unit tests that need nothing beyond Python. From the project folder:

```
python -m unittest discover tests
```

To pick which insights show on the dashboard, edit `SHOWN_INSIGHTS` near the top of `insights.py`.

## DevOps

- **Git** — version control
- **GitHub / GitHub Desktop** — code hosting
- **Render** — cloud deployment
- **Virtual Environments (venv)** — Python dependency management
