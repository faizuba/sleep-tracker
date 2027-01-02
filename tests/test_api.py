"""
Tests for the API in main.py. They call the real routes through FastAPI's
TestClient (no server needed), and each test gets its own empty database in
a temporary folder, so the check-ins in your recovery.db are never touched.
(Importing main.py still creates an empty recovery.db if there isn't one.)

They need the app's packages:
    pip install -r requirements-dev.txt
Without them these tests are skipped and the rest still run. CI sets
REQUIRE_API_TESTS=1 so that a missing package fails the run instead.

Run from the project folder:
    python -m unittest discover tests
"""
import csv
import io
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

try:
    from fastapi.testclient import TestClient
    from sqlmodel import SQLModel, create_engine

    import main
    SKIP_REASON = None
except (ImportError, RuntimeError) as error:
    # RuntimeError: Starlette's TestClient raises it when httpx/httpx2 is missing.
    if os.environ.get("REQUIRE_API_TESTS"):
        raise
    SKIP_REASON = f"app packages not installed ({error}). Run: pip install -r requirements-dev.txt"


PASSWORD = "correct horse"


@unittest.skipIf(SKIP_REASON, SKIP_REASON)
class ApiTestCase(unittest.TestCase):
    """Shared setup: a fresh database per test, plus small helpers."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        engine = create_engine(
            f"sqlite:///{folder.name}/test.db", connect_args={"check_same_thread": False}
        )
        self.addCleanup(engine.dispose)
        SQLModel.metadata.create_all(engine)
        # Every route reads main.engine when it runs, so swapping it here
        # points the whole app at the temporary database.
        patcher = mock.patch.object(main, "engine", engine)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)

    def register(self, username="sam@example.com", password=PASSWORD):
        return self.client.post("/api/register", json={"username": username, "password": password})

    def login(self, username="sam@example.com", password=PASSWORD):
        return self.client.post("/api/login", json={"username": username, "password": password})

    def sign_up(self, username="sam@example.com"):
        """Registers and logs in, returning headers that act as that user."""
        self.assertEqual(self.register(username).status_code, 200)
        response = self.login(username)
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['token']}"}

    def check_in(self, headers, **fields):
        body = {
            "date": date.today().isoformat(), "resting_hr": 58, "sleep_hours": 7.5,
            "soreness": 2, "energy": 4, "mood": 3, "cardio_minutes": 30,
            "alcohol_use": False, "naps": False, **fields,
        }
        response = self.client.post("/api/checkin", json=body, headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()


class DatabaseTests(ApiTestCase):
    def test_check_ins_are_indexed_by_user(self):
        from sqlalchemy import inspect
        indexes = {index["name"]: index["column_names"] for index in inspect(main.engine).get_indexes("dailylog")}
        # Same name as the CREATE INDEX IF NOT EXISTS in main.MIGRATIONS, so on a
        # new database that migration finds it and doesn't build a second copy.
        self.assertEqual(indexes.get("ix_dailylog_user_id"), ["user_id"])

    def test_old_database_gets_the_display_name_column(self):
        # A recovery.db made before display names existed: its user table has no such column.
        from sqlalchemy import inspect, text
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        old = create_engine(f"sqlite:///{folder.name}/old.db")
        self.addCleanup(old.dispose)
        with old.begin() as connection:
            connection.execute(text(
                "CREATE TABLE user (id INTEGER PRIMARY KEY, username VARCHAR, password_hash VARCHAR)"))
            connection.execute(text("INSERT INTO user (username, password_hash) VALUES ('sam@example.com', 'x')"))
        main.run_migrations(old)
        main.run_migrations(old)   # running again (every server start) must not fail
        columns = {column["name"] for column in inspect(old).get_columns("user")}
        self.assertIn("display_name", columns)
        with old.connect() as connection:
            self.assertIsNone(connection.execute(text("SELECT display_name FROM user")).scalar_one())

    def test_old_database_gets_the_session_created_at_column(self):
        # A recovery.db made before sign-ins expired: its usersession table has no created_at.
        from sqlalchemy import inspect, text
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        old = create_engine(f"sqlite:///{folder.name}/old.db")
        self.addCleanup(old.dispose)
        with old.begin() as connection:
            connection.execute(text("CREATE TABLE usersession (id INTEGER PRIMARY KEY, user_id INTEGER, token VARCHAR)"))
            connection.execute(text("INSERT INTO usersession (user_id, token) VALUES (1, 'abc')"))
        main.run_migrations(old)
        main.run_migrations(old)
        columns = {column["name"] for column in inspect(old).get_columns("usersession")}
        self.assertIn("created_at", columns)
        with old.connect() as connection:
            self.assertIsNone(connection.execute(text("SELECT created_at FROM usersession")).scalar_one())


class PageTests(ApiTestCase):
    def test_pages_and_static_files_are_served(self):
        for path in ("/", "/checkin", "/static/theme.css"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)


class AccountTests(ApiTestCase):
    def test_register_then_log_in(self):
        self.assertEqual(self.register().status_code, 200)
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["username"], "sam@example.com")
        self.assertEqual(len(response.json()["token"]), 64)

    def test_username_can_only_be_taken_once(self):
        self.register()
        self.assertEqual(self.register().status_code, 400)

    def test_wrong_password_is_rejected(self):
        self.register()
        self.assertEqual(self.login(password="wrong").status_code, 401)

    def test_password_over_72_bytes_is_rejected(self):
        # bcrypt only reads 72 bytes. "é" is 2 bytes, so this is 40 characters but 80 bytes.
        self.assertEqual(self.register(password="é" * 40).status_code, 400)

    def test_sign_up_needs_a_real_password(self):
        # Same 8-character rule as changing your password (accounts.py).
        for password in ("", "short"):
            with self.subTest(password=password):
                response = self.register(password=password)
                self.assertEqual(response.status_code, 400)
                self.assertIn("at least 8 characters", response.json()["detail"])
        self.assertEqual(self.login(password="short").status_code, 401)   # nothing was created

    def test_sign_up_needs_an_email_address(self):
        # The username is where the weekly email goes.
        for username in ("", "   ", "sam", "sam@example"):
            with self.subTest(username=username):
                response = self.register(username=username)
                self.assertEqual(response.status_code, 400)
                self.assertIn("email address", response.json()["detail"])

    def test_capitals_in_the_email_do_not_matter(self):
        self.assertEqual(self.register(username="  Sam@Example.COM ").status_code, 200)
        response = self.login(username="sam@example.com")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["username"], "sam@example.com")   # stored lowercase
        self.assertEqual(self.login(username="SAM@EXAMPLE.COM").status_code, 200)
        self.assertEqual(self.register(username="sam@EXAMPLE.com").status_code, 400)  # same account

    def add_old_account(self, username, password):
        """An account saved before these rules existed, written straight to the database."""
        with main.Session(main.engine) as session:
            session.add(main.User(username=username, password_hash=main.hash_password(password)))
            session.commit()

    def test_accounts_made_before_the_rules_can_still_log_in(self):
        self.add_old_account("Old@Example.com", "pw")      # capitals and a 2-character password
        self.add_old_account("faizaan", "also short")      # not an email
        response = self.login(username="old@example.com", password="pw")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["username"], "Old@Example.com")
        self.assertEqual(self.login(username="faizaan", password="also short").status_code, 200)
        self.assertEqual(self.register(username="old@example.com").status_code, 400)  # still taken

    def test_old_accounts_that_differ_only_in_capitals_are_told_apart_by_password(self):
        self.add_old_account("Twin@Example.com", "first password")
        self.add_old_account("twin@example.com", "second password")
        first = self.login(username="twin@example.com", password="first password")
        second = self.login(username="TWIN@example.com", password="second password")
        self.assertEqual(first.json()["username"], "Twin@Example.com")
        self.assertEqual(second.json()["username"], "twin@example.com")
        self.assertEqual(self.login(username="twin@example.com", password="neither").status_code, 401)

    def test_unknown_token_is_rejected(self):
        response = self.client.get("/api/checkins", headers={"Authorization": "Bearer not-a-token"})
        self.assertEqual(response.status_code, 401)

    def test_logout_ends_the_session(self):
        headers = self.sign_up()
        self.client.post("/api/logout", headers=headers)
        self.assertEqual(self.client.get("/api/checkins", headers=headers).status_code, 401)

    def test_a_sign_in_works_for_29_days_and_ends_at_30(self):
        from sessions import utc_now
        headers = self.sign_up()
        start = utc_now()
        with mock.patch.object(main, "utc_now", return_value=start + timedelta(days=29)):
            self.assertEqual(self.client.get("/api/checkins", headers=headers).status_code, 200)
        with mock.patch.object(main, "utc_now", return_value=start + timedelta(days=30, minutes=1)):
            response = self.client.get("/api/checkins", headers=headers)
        self.assertEqual(response.status_code, 401)
        self.assertIn("expired", response.json()["detail"])
        # The expired token is gone from the database, so it stays refused, and logging in again works.
        from sqlmodel import Session, select
        with Session(main.engine) as session:
            self.assertEqual(session.exec(select(main.UserSession)).all(), [])
        self.assertEqual(self.client.get("/api/checkins", headers=headers).status_code, 401)
        self.assertEqual(self.login().status_code, 200)

    def test_each_sign_in_has_its_own_30_days(self):
        from sessions import utc_now
        from sqlmodel import Session, select
        first = self.sign_up()
        second_token = self.login().json()["token"]
        second = {"Authorization": f"Bearer {second_token}"}
        start = utc_now()
        # As if the second device signed in 20 days after the first.
        with Session(main.engine) as session:
            row = session.exec(select(main.UserSession).where(main.UserSession.token == second_token)).one()
            row.created_at = start + timedelta(days=20)
            session.add(row)
            session.commit()
        with mock.patch.object(main, "utc_now", return_value=start + timedelta(days=31)):
            self.assertEqual(self.client.get("/api/checkins", headers=first).status_code, 401)
            self.assertEqual(self.client.get("/api/checkins", headers=second).status_code, 200)

    def test_sign_ins_from_before_expiry_existed_start_their_30_days_when_next_used(self):
        from sqlalchemy import text
        from sqlmodel import Session, select
        headers = self.sign_up()
        with main.engine.begin() as connection:
            connection.execute(text("UPDATE usersession SET created_at = NULL"))
        self.assertEqual(self.client.get("/api/checkins", headers=headers).status_code, 200)
        with Session(main.engine) as session:
            stamped = session.exec(select(main.UserSession)).one().created_at
        self.assertIsInstance(stamped, datetime)
        self.assertEqual(self.client.get("/api/checkins", headers=headers).status_code, 200)

    def test_stats_counts_accounts(self):
        self.sign_up("a@example.com")
        self.sign_up("b@example.com")
        self.assertEqual(self.client.get("/api/stats").json(), {"total_users": 2})


class CheckInTests(ApiTestCase):
    def test_check_in_comes_back_with_its_readiness_score(self):
        headers = self.sign_up()
        self.check_in(headers, notes="Slept well")
        [log] = self.client.get("/api/checkins", headers=headers).json()
        self.assertEqual(log["readiness_score"], 73)  # worked out in tests/test_scoring.py
        self.assertEqual(log["notes"], "Slept well")

    def test_saving_the_same_day_again_updates_that_day(self):
        headers = self.sign_up()
        first = self.check_in(headers, sleep_hours=6)
        second = self.check_in(headers, sleep_hours=8, notes="Fixed a typo")
        self.assertFalse(first["updated"])
        self.assertTrue(second["updated"])
        self.assertEqual(second["id"], first["id"])          # same row, not a new one

        [log] = self.client.get("/api/checkins", headers=headers).json()
        self.assertEqual((log["sleep_hours"], log["notes"]), (8, "Fixed a typo"))
        export = self.client.get("/api/export", headers=headers).text
        self.assertEqual(len(export.strip().splitlines()), 2)  # header + one day

    def test_different_days_are_separate_check_ins(self):
        headers = self.sign_up()
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.check_in(headers, date=yesterday)
        today = self.check_in(headers)
        self.assertFalse(today["updated"])
        self.assertEqual(len(self.client.get("/api/checkins", headers=headers).json()), 2)

    def test_two_people_can_check_in_on_the_same_day(self):
        alice = self.sign_up("alice@example.com")
        bob = self.sign_up("bob@example.com")
        self.check_in(alice, sleep_hours=6)
        bobs = self.check_in(bob, sleep_hours=9)
        self.assertFalse(bobs["updated"])                    # Alice's day doesn't count as Bob's
        [alices] = self.client.get("/api/checkins", headers=alice).json()
        self.assertEqual(alices["sleep_hours"], 6)

    def test_people_only_see_their_own_check_ins(self):
        alice = self.sign_up("alice@example.com")
        bob = self.sign_up("bob@example.com")
        self.check_in(alice)

        self.assertEqual(self.client.get("/api/checkins", headers=bob).json(), [])
        sleep = self.client.get("/api/insights", headers=bob).json()[0]
        self.assertEqual(sleep["days_in"] + sleep["days_out"], 0)
        export = self.client.get("/api/export", headers=bob).text
        self.assertEqual(len(export.strip().splitlines()), 1)  # just the header row


class CheckInLimitTests(ApiTestCase):
    """The server keeps the form's limits, because a request doesn't have to come from the form."""

    def post(self, headers, **fields):
        body = {
            "date": date.today().isoformat(), "resting_hr": 58, "sleep_hours": 7.5,
            "soreness": 2, "energy": 4, "mood": 3, "cardio_minutes": 30,
            "alcohol_use": False, "naps": False, **fields,
        }
        return self.client.post("/api/checkin", json=body, headers=headers)

    def test_numbers_outside_the_form_limits_are_rejected_and_not_saved(self):
        headers = self.sign_up()
        bad_values = [
            ("resting_hr", 29), ("resting_hr", 121), ("resting_hr", 0),
            ("sleep_hours", -0.5), ("sleep_hours", 24.5),
            ("cardio_minutes", -1), ("cardio_minutes", 301),
            ("soreness", 0), ("soreness", 6),   # soreness 0 used to push readiness past 100
            ("energy", 0), ("energy", 10),
            ("mood", 0), ("mood", 6),
        ]
        for field, value in bad_values:
            with self.subTest(field=field, value=value):
                self.assertEqual(self.post(headers, **{field: value}).status_code, 422)
        self.assertEqual(self.client.get("/api/checkins", headers=headers).json(), [])

    def test_the_limits_themselves_are_allowed_and_scores_stay_0_to_100(self):
        headers = self.sign_up()
        yesterday = (date.today() - timedelta(days=1)).isoformat()   # one check-in per day
        lowest = self.check_in(headers, date=yesterday, resting_hr=30, sleep_hours=0, cardio_minutes=0,
                               soreness=5, energy=1, mood=1)
        highest = self.check_in(headers, resting_hr=120, sleep_hours=24, cardio_minutes=300,
                                soreness=1, energy=5, mood=5)
        scores = {log["id"]: log["readiness_score"]
                  for log in self.client.get("/api/checkins", headers=headers).json()}
        self.assertEqual(scores[lowest["id"]], 12)     # only the soreness, energy and mood floors count
        self.assertEqual(scores[highest["id"]], 100)

    def test_days_that_havent_happened_yet_are_rejected_and_not_saved(self):
        headers = self.sign_up()
        for days_ahead in (2, 30, 365 * 36):              # the last one is a 2062-for-2026 typo
            with self.subTest(days_ahead=days_ahead):
                day = (date.today() + timedelta(days=days_ahead)).isoformat()
                response = self.post(headers, date=day)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["detail"],
                                 f"{day} hasn't happened yet. Check in for today or an earlier day.")
        self.assertEqual(self.client.get("/api/checkins", headers=headers).json(), [])

    def test_tomorrow_is_allowed_for_browsers_ahead_of_the_server(self):
        headers = self.sign_up()
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(self.post(headers, date=tomorrow).status_code, 200)

    def test_a_future_date_needs_sign_in_first(self):
        far = (date.today() + timedelta(days=30)).isoformat()
        response = self.client.post("/api/checkin", json={
            "date": far, "resting_hr": 58, "sleep_hours": 7.5, "soreness": 2, "energy": 4, "mood": 3,
        }, headers={"Authorization": "Bearer nope"})
        self.assertEqual(response.status_code, 401)


class DeleteCheckInTests(ApiTestCase):
    def test_delete_removes_only_that_check_in(self):
        headers = self.sign_up()
        keep = self.check_in(headers, date=(date.today() - timedelta(days=1)).isoformat())
        mistake = self.check_in(headers)

        response = self.client.delete(f"/api/checkins/{mistake['id']}", headers=headers)
        self.assertEqual(response.status_code, 200)
        remaining = self.client.get("/api/checkins", headers=headers).json()
        self.assertEqual([log["id"] for log in remaining], [keep["id"]])

    def test_cannot_delete_someone_elses_check_in(self):
        alice = self.sign_up("alice@example.com")
        bob = self.sign_up("bob@example.com")
        log = self.check_in(alice)

        response = self.client.delete(f"/api/checkins/{log['id']}", headers=bob)
        self.assertEqual(response.status_code, 404)  # same answer as a missing one
        self.assertEqual(len(self.client.get("/api/checkins", headers=alice).json()), 1)

    def test_missing_check_in_is_404(self):
        headers = self.sign_up()
        self.assertEqual(self.client.delete("/api/checkins/999", headers=headers).status_code, 404)

    def test_needs_to_be_signed_in(self):
        response = self.client.delete("/api/checkins/1", headers={"Authorization": "Bearer nope"})
        self.assertEqual(response.status_code, 401)


class ExportTests(ApiTestCase):
    def test_csv_is_sorted_by_date_and_safe_to_open_in_a_spreadsheet(self):
        headers = self.sign_up()
        newer = (date.today() - timedelta(days=1)).isoformat()
        older = (date.today() - timedelta(days=3)).isoformat()
        self.check_in(headers, date=newer, notes="=1+1")
        self.check_in(headers, date=older)

        response = self.client.get("/api/export", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment;", response.headers["content-disposition"])
        rows = list(csv.reader(io.StringIO(response.text)))
        self.assertEqual(rows[0], main.EXPORT_COLUMNS)
        notes = main.EXPORT_COLUMNS.index("notes")
        self.assertEqual([row[0] for row in rows[1:]], [older, newer])
        self.assertEqual(rows[1][notes], "")         # no note -> empty cell, not "None"
        self.assertEqual(rows[2][notes], "'=1+1")    # a formula is turned into plain text


class StreakTests(ApiTestCase):
    def check_in_days(self, headers, days_ago):
        for n in days_ago:
            self.check_in(headers, date=(date.today() - timedelta(days=n)).isoformat())

    def test_needs_to_be_signed_in(self):
        response = self.client.get("/api/streaks", headers={"Authorization": "Bearer nope"})
        self.assertEqual(response.status_code, 401)

    def test_new_account_has_no_streak_and_seven_days_to_go(self):
        body = self.client.get("/api/streaks", headers=self.sign_up()).json()
        self.assertEqual((body["current"], body["longest"]), (0, 0))
        self.assertEqual(len(body["badges"]), 5)
        self.assertEqual(body["next"]["days_to_go"], 7)

    def test_a_week_in_a_row_earns_the_first_badge_for_that_user_only(self):
        sam = self.sign_up()
        alex = self.sign_up("alex@example.com")
        self.check_in_days(sam, range(7))
        self.check_in_days(alex, range(2))

        body = self.client.get("/api/streaks", headers=sam).json()
        self.assertEqual(body["current"], 7)
        self.assertEqual([b["earned"] for b in body["badges"]], [True, False, False, False, False])
        self.assertEqual(self.client.get("/api/streaks", headers=alex).json()["current"], 2)

    def test_uses_the_browsers_date(self):
        headers = self.sign_up()
        self.check_in_days(headers, [1, 2, 3])            # yesterday and the two days before
        today = date.today()
        here = self.client.get(f"/api/streaks?today={today.isoformat()}", headers=headers).json()
        self.assertEqual(here["current"], 3)               # today not logged yet: still counts
        # Already tomorrow in the browser's time zone: today (server) was missed, so the streak ended.
        ahead = (today + timedelta(days=1)).isoformat()
        self.assertEqual(self.client.get(f"/api/streaks?today={ahead}", headers=headers).json()["current"], 0)

    def test_a_date_far_from_the_servers_is_ignored(self):
        headers = self.sign_up()
        self.check_in_days(headers, [0, 1])
        body = self.client.get("/api/streaks?today=2099-01-01", headers=headers).json()
        self.assertEqual(body["current"], 2)

    def test_a_malformed_date_is_rejected(self):
        response = self.client.get("/api/streaks?today=yesterday", headers=self.sign_up())
        self.assertEqual(response.status_code, 422)


class SettingsTests(ApiTestCase):
    def test_defaults(self):
        headers = self.sign_up()
        self.assertEqual(self.client.get("/api/settings", headers=headers).json(), {
            "display_name": None, "email_notifications": True,
            "goal_sleep": 8.0, "goal_hr": 60, "goal_score": 75,
        })

    def test_changing_one_setting_leaves_the_others(self):
        headers = self.sign_up()
        settings = self.client.put("/api/settings", json={"goal_hr": 55}, headers=headers).json()
        self.assertEqual((settings["goal_hr"], settings["goal_sleep"], settings["goal_score"]), (55, 8.0, 75))

    def test_out_of_range_goal_is_rejected(self):
        headers = self.sign_up()
        response = self.client.put("/api/settings", json={"goal_sleep": 20}, headers=headers)
        self.assertEqual(response.status_code, 422)

    def test_display_name_is_saved_tidied_and_kept(self):
        headers = self.sign_up()
        settings = self.client.put("/api/settings", json={"display_name": "  Sam \t Lee "}, headers=headers).json()
        self.assertEqual(settings["display_name"], "Sam Lee")
        self.assertEqual(settings["goal_hr"], 60)                      # other settings untouched
        # Changing a different setting later doesn't wipe the name.
        self.client.put("/api/settings", json={"goal_hr": 55}, headers=headers)
        self.assertEqual(self.client.get("/api/settings", headers=headers).json()["display_name"], "Sam Lee")

    def test_display_name_can_be_cleared(self):
        headers = self.sign_up()
        for empty in ("", "   ", None):
            with self.subTest(empty=empty):
                self.client.put("/api/settings", json={"display_name": "Sam"}, headers=headers)
                settings = self.client.put("/api/settings", json={"display_name": empty}, headers=headers).json()
                self.assertIsNone(settings["display_name"])

    def test_bad_display_names_are_rejected_and_change_nothing(self):
        headers = self.sign_up()
        self.client.put("/api/settings", json={"display_name": "Sam"}, headers=headers)
        for bad in ("x" * (main.DISPLAY_NAME_MAX + 1), "Sam\u0000", "Sam\u001b[31m"):
            with self.subTest(bad=bad):
                response = self.client.put("/api/settings", json={"display_name": bad, "goal_hr": 50},
                                           headers=headers)
                self.assertEqual(response.status_code, 400)
                after = self.client.get("/api/settings", headers=headers).json()
                self.assertEqual((after["display_name"], after["goal_hr"]), ("Sam", 60))

    def test_names_with_emoji_and_other_scripts_are_fine(self):
        headers = self.sign_up()
        for name in ("Zoë", "José María", "\U0001F469\u200d\U0001F4BB Sam", "\u0645\u06cc\u200c\u0631\u0627"):
            with self.subTest(name=name):
                settings = self.client.put("/api/settings", json={"display_name": name}, headers=headers).json()
                self.assertEqual(settings["display_name"], name)

    def test_each_person_has_their_own_display_name(self):
        sam = self.sign_up("sam@example.com")
        alex = self.sign_up("alex@example.com")
        self.client.put("/api/settings", json={"display_name": "Sam"}, headers=sam)
        self.assertIsNone(self.client.get("/api/settings", headers=alex).json()["display_name"])

    def test_insights_use_the_sleep_goal(self):
        headers = self.sign_up()
        self.client.put("/api/settings", json={"goal_sleep": 7}, headers=headers)
        for day, hours in enumerate([7, 7.5, 8, 6, 6.5, 5]):
            self.check_in(headers, date=(date.today() - timedelta(days=day)).isoformat(), sleep_hours=hours)
        sleep = self.client.get("/api/insights", headers=headers).json()[0]
        self.assertTrue(sleep["ready"])
        self.assertEqual((sleep["days_in"], sleep["days_out"]), (3, 3))
        self.assertIn("after 7+ hours of sleep", sleep["text"])


class PasswordChangeTests(ApiTestCase):
    def change(self, headers, current=PASSWORD, new="a new password"):
        return self.client.post("/api/password", headers=headers,
                                json={"current_password": current, "new_password": new})

    def test_change_signs_out_other_devices_but_not_this_one(self):
        this_device = self.sign_up()
        other_device = {"Authorization": f"Bearer {self.login().json()['token']}"}

        self.assertEqual(self.change(this_device).status_code, 200)
        self.assertEqual(self.client.get("/api/checkins", headers=this_device).status_code, 200)
        self.assertEqual(self.client.get("/api/checkins", headers=other_device).status_code, 401)
        self.assertEqual(self.login(password="a new password").status_code, 200)
        self.assertEqual(self.login(password=PASSWORD).status_code, 401)

    def test_rules_for_the_new_password(self):
        headers = self.sign_up()
        self.assertEqual(self.change(headers, current="wrong").status_code, 400)
        self.assertEqual(self.change(headers, new="short").status_code, 400)
        self.assertEqual(self.change(headers, new=PASSWORD).status_code, 400)


class WeeklyReportTests(ApiTestCase):
    def test_needs_the_cron_secret(self):
        with mock.patch.dict(os.environ, {"CRON_SECRET": "s3cret"}):
            response = self.client.post("/api/weekly-report", params={"secret": "guess"})
        self.assertEqual(response.status_code, 401)

    def test_refuses_everything_when_no_secret_is_configured(self):
        with mock.patch.dict(os.environ, {"CRON_SECRET": ""}):
            response = self.client.post("/api/weekly-report", params={"secret": ""})
        self.assertEqual(response.status_code, 401)

    def test_emails_only_people_who_kept_emails_on(self):
        active = self.sign_up("active@example.com")
        self.sign_up("quiet@example.com")  # no check-ins, so gets the "Quiet week" email
        opted_out = self.sign_up("off@example.com")
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.check_in(active, date=yesterday)
        self.check_in(opted_out, date=yesterday)
        self.client.put("/api/settings", json={"email_notifications": False}, headers=opted_out)

        with mock.patch.dict(os.environ, {"CRON_SECRET": "s3cret"}), \
                mock.patch.object(main.resend.Emails, "send") as send:
            response = self.client.post("/api/weekly-report", params={"secret": "s3cret"})

        self.assertEqual(response.json(), {"sent": 2})
        emails = {call.args[0]["to"][0]: call.args[0]["html"] for call in send.call_args_list}
        self.assertEqual(set(emails), {"active@example.com", "quiet@example.com"})
        self.assertIn("Here's how your week went", emails["active@example.com"])
        self.assertIn("Quiet week", emails["quiet@example.com"])

    def send_to(self, headers):
        """Run the weekly report and return the one email it sent."""
        with mock.patch.dict(os.environ, {"CRON_SECRET": "s3cret"}), \
                mock.patch.object(main.resend.Emails, "send") as send:
            self.client.post("/api/weekly-report", params={"secret": "s3cret"})
        self.assertEqual(send.call_count, 1)
        return send.call_args.args[0]["html"]

    def test_counts_the_7_days_before_today(self):
        headers = self.sign_up()
        for days_ago in (8, 7, 4, 1, 0):  # 7, 4 and 1 days ago are in the week
            self.check_in(headers, date=(date.today() - timedelta(days=days_ago)).isoformat())
        html = self.send_to(headers)
        self.assertIn("You checked in 3 of the last 7 days.", html)

    def test_a_full_week_is_7_of_7_not_8(self):
        headers = self.sign_up()
        for days_ago in range(0, 9):  # nine mornings in a row, today included
            self.check_in(headers, date=(date.today() - timedelta(days=days_ago)).isoformat())
        self.assertIn("You checked in 7 of the last 7 days.", self.send_to(headers))

    def test_only_a_check_in_today_is_a_quiet_week(self):
        headers = self.sign_up()
        self.check_in(headers)  # today: it goes in next week's email
        self.assertIn("Quiet week", self.send_to(headers))


if __name__ == "__main__":
    unittest.main()
