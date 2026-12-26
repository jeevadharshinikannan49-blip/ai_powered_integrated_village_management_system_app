import os
import re
import unittest
from unittest.mock import patch

import pymysql
from backend.app import app
from backend.database import DatabaseUnavailable
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash


class FakeCursor:
    def __init__(self, user):
        self.user = user

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, *_args):
        return None

    def fetchone(self):
        return self.user


class FakeConnection:
    def __init__(self, user):
        self.user = user

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return FakeCursor(self.user)


class RegistrationCursor:
    def __init__(self, existing=None):
        self.existing = existing
        self.inserted = None
        self.insert_query = ""

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def execute(self, query, values):
        if query.lstrip().startswith("INSERT"):
            self.inserted = values
            self.insert_query = query

    def fetchone(self):
        return self.existing


class RegistrationConnection:
    def __init__(self, existing=None):
        self.db_cursor = RegistrationCursor(existing)
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def cursor(self):
        return self.db_cursor

    def commit(self):
        self.committed = True


class DuplicateRaceCursor(RegistrationCursor):
    def execute(self, query, values):
        if query.lstrip().startswith("INSERT"):
            raise pymysql.err.IntegrityError(1062, "duplicate username")
        super().execute(query, values)


class WebRouteTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True, SECRET_KEY="test-only-secret")
        self.client = app.test_client()

    def test_login_page_has_all_three_roles(self):
        response = self.client.get("/")

        self.assertEqual(200, response.status_code)
        self.assertIn(b"Admin", response.data)
        self.assertIn(b"Village Officer", response.data)
        self.assertIn(b"Resident", response.data)
        self.assertIn(b'rel="manifest"', response.data)
        self.assertIn(b'name="viewport"', response.data)

    def test_registration_creates_resident_with_hashed_password(self):
        connection = RegistrationConnection()
        with self.client.session_transaction() as browser_session:
            browser_session["csrf_token"] = "signup-test-csrf"
        with patch("backend.app.get_connection", return_value=connection):
            response = self.client.post(
                "/register",
                data={
                    "csrf_token": "signup-test-csrf",
                    "username": "new.resident",
                    "password": "secure-resident-password",
                    "password_confirmation": "secure-resident-password",
                },
            )

        self.assertEqual(302, response.status_code)
        self.assertEqual("/", response.location)
        self.assertTrue(connection.committed)
        username, password_hash = connection.db_cursor.inserted
        self.assertEqual("new.resident", username)
        self.assertIn("'resident'", connection.db_cursor.insert_query)
        self.assertTrue(check_password_hash(password_hash, "secure-resident-password"))
        self.assertNotEqual("secure-resident-password", password_hash)

    def test_registration_form_is_public_and_requires_csrf(self):
        response = self.client.get("/register")

        self.assertEqual(200, response.status_code)
        self.assertIn(b"Create an account", response.data)
        self.assertIn(b"password_confirmation", response.data)
        self.assertNotIn(b'name="role"', response.data)
        rejected = self.client.post(
            "/register",
            data={
                "username": "new.resident",
                "password": "secure-resident-password",
                "password_confirmation": "secure-resident-password",
            },
        )
        self.assertEqual(400, rejected.status_code)

    def test_registration_rejects_duplicate_username_and_invalid_input(self):
        connection = RegistrationConnection(existing={"id": 8})
        with self.client.session_transaction() as browser_session:
            browser_session["csrf_token"] = "signup-test-csrf"
        with patch("backend.app.get_connection", return_value=connection) as get_connection:
            duplicate = self.client.post(
                "/register",
                data={
                    "csrf_token": "signup-test-csrf",
                    "username": "existing-user",
                    "password": "secure-resident-password",
                    "password_confirmation": "secure-resident-password",
                },
            )
            invalid = self.client.post(
                "/register",
                data={
                    "csrf_token": "signup-test-csrf",
                    "username": "ab",
                    "password": "short",
                    "password_confirmation": "different",
                },
            )

        self.assertEqual(302, duplicate.status_code)
        self.assertIsNone(connection.db_cursor.inserted)
        self.assertEqual(1, get_connection.call_count)
        self.assertEqual(302, invalid.status_code)
        self.assertEqual(1, get_connection.call_count)

    def test_registration_handles_duplicate_created_after_precheck(self):
        connection = RegistrationConnection()
        connection.db_cursor = DuplicateRaceCursor()
        with self.client.session_transaction() as browser_session:
            browser_session["csrf_token"] = "signup-test-csrf"
        with patch("backend.app.get_connection", return_value=connection):
            response = self.client.post(
                "/register",
                data={
                    "csrf_token": "signup-test-csrf",
                    "username": "racing-user",
                    "password": "secure-resident-password",
                    "password_confirmation": "secure-resident-password",
                },
            )

        self.assertEqual(302, response.status_code)
        self.assertEqual("/register", response.location)
        form_response = self.client.get(response.location)
        self.assertIn(b"That username is already taken.", form_response.data)

    def test_app_uses_proxy_fix_middleware(self):
        self.assertIsInstance(app.wsgi_app, ProxyFix)

    def test_pwa_manifest_icons_and_static_only_service_worker_are_available(self):
        manifest_response = self.client.get("/static/manifest.json")
        worker_response = self.client.get("/service-worker.js")

        self.assertEqual(200, manifest_response.status_code)
        self.assertEqual(200, worker_response.status_code)
        self.assertEqual("/", manifest_response.get_json()["start_url"])
        self.assertEqual("/", worker_response.headers["Service-Worker-Allowed"])
        self.assertIn(b"/static/css/app.css", worker_response.data)
        self.assertNotIn(b"/api/", worker_response.data)
        manifest_response.close()
        worker_response.close()
        for icon in ("icon-192.png", "icon-512.png"):
            response = self.client.get(f"/static/icons/{icon}")
            self.assertEqual(200, response.status_code)
            self.assertEqual(b"\x89PNG\r\n\x1a\n", response.data[:8])
            response.close()

    def test_app_and_original_file_require_authentication(self):
        self.assertEqual(302, self.client.get("/app").status_code)
        self.assertEqual(302, self.client.get("/original-village-app.html").status_code)

    def test_authenticated_app_has_no_embedded_login_and_includes_portal_views(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["username"] = "test"
            browser_session["role"] = "admin"

        response = self.client.get("/app")

        self.assertEqual(200, response.status_code)
        self.assertNotIn(b"<iframe", response.data.lower())
        self.assertNotIn(b"Administrator Access", response.data)
        self.assertIn(b'id="menu-toggle"', response.data)
        self.assertIn(b'id="app-sidebar"', response.data)
        for label in (
            b"SYNC STATUS",
            b"Welfare schemes",
            b"Grievances",
            b"Reports & compliance",
            b"Village & resident search",
            b"Tamil voice assistant",
            b"AI Chat Board",
            b"Top priority issues",
            b"Summarize grievances",
            b"Connect road &amp; water problems",
            b"Tamil summary",
        ):
            self.assertIn(label, response.data)

    def test_ai_chat_requires_authentication_and_csrf(self):
        self.assertEqual(
            401,
            self.client.post("/api/ai-chat", json={"message": "Top priority issues"}).status_code,
        )
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["username"] = "test"
            browser_session["role"] = "admin"
            browser_session["csrf_token"] = "chat-test-csrf"
        with patch("backend.app.fetch_problems", return_value=[]), patch.dict(
            "os.environ", {"OPENAI_API_KEY": ""}
        ):
            rejected = self.client.post(
                "/api/ai-chat",
                json={"message": "Summarize grievances"},
            )
            accepted = self.client.post(
                "/api/ai-chat",
                json={"message": "Summarize grievances"},
                headers={"X-CSRF-Token": "chat-test-csrf"},
            )

        self.assertEqual(400, rejected.status_code)
        self.assertEqual(200, accepted.status_code)
        self.assertEqual("local", accepted.get_json()["mode"])
        self.assertIn("no registered problem reports", accepted.get_json()["answer"])

    def test_service_status_requires_authentication_and_reports_live_uptime(self):
        self.assertEqual(401, self.client.get("/api/status").status_code)
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["username"] = "test"
            browser_session["role"] = "admin"
        with patch("backend.app.get_connection", return_value=FakeConnection({})):
            response = self.client.get("/api/status")

        self.assertEqual(200, response.status_code)
        self.assertEqual("connected", response.get_json()["database"])
        self.assertEqual("not_configured", response.get_json()["external_sync"])
        self.assertIsNone(response.get_json()["last_sync"])
        self.assertGreaterEqual(response.get_json()["uptime_seconds"], 0)

    def test_login_accepts_only_the_account_role(self):
        user = {
            "id": 42,
            "username": "officer",
            "password_hash": generate_password_hash("correct-horse-battery"),
            "role": "village_officer",
        }
        with patch("backend.app.get_connection", return_value=FakeConnection(user)):
            login_page = self.client.get("/")
            csrf_token = re.search(
                rb'name="csrf_token" value="([^"]+)"', login_page.data
            ).group(1).decode()
            rejected = self.client.post(
                "/login",
                data={
                    "csrf_token": csrf_token,
                    "username": "officer",
                    "password": "correct-horse-battery",
                    "role": "resident",
                },
            )
            self.assertEqual(302, rejected.status_code)
            accepted = self.client.post(
                "/login",
                data={
                    "csrf_token": csrf_token,
                    "username": "officer",
                    "password": "correct-horse-battery",
                    "role": "village_officer",
                },
            )

        self.assertEqual(302, accepted.status_code)
        with self.client.session_transaction() as browser_session:
            self.assertEqual("village_officer", browser_session["role"])

    def test_original_html_is_served_only_to_an_authenticated_session(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["username"] = "test"
            browser_session["role"] = "admin"

        response = self.client.get("/original-village-app.html")

        self.assertEqual(200, response.status_code)
        self.assertIn(b"Integrated Village Information Management System", response.data)
        self.assertEqual(404, self.client.get("/static/original-village-app.html").status_code)

    def test_api_surfaces_missing_database_configuration(self):
        with self.client.session_transaction() as browser_session:
            browser_session["user_id"] = 1
            browser_session["username"] = "test"
            browser_session["role"] = "admin"
        with patch(
            "backend.app.get_connection",
            side_effect=DatabaseUnavailable("Missing MySQL configuration: MYSQL_HOST"),
        ):
            response = self.client.get("/api/problems")

        self.assertEqual(503, response.status_code)
        self.assertIn("MYSQL_HOST", response.get_json()["error"])

    def test_login_displays_database_setup_guidance_when_configuration_is_missing(self):
        with patch.dict(os.environ, {}, clear=True):
            login_page = self.client.get("/")
            self.assertEqual(200, login_page.status_code)
            csrf_token = re.search(
                rb'name="csrf_token" value="([^"]+)"', login_page.data
            ).group(1).decode()
            response = self.client.post(
                "/login",
                data={
                    "csrf_token": csrf_token,
                    "username": "resident",
                    "password": "valid-password",
                    "role": "resident",
                },
                follow_redirects=True,
            )

        self.assertEqual(200, response.status_code)
        self.assertIn(b"Missing MySQL configuration", response.data)
        self.assertIn(b"Set DATABASE_URL", response.data)


if __name__ == "__main__":
    unittest.main()
