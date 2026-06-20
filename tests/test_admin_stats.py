import json
import tempfile
import unittest
from pathlib import Path

from flask import Flask
from werkzeug.security import generate_password_hash

from core import routes


class AdminStatsTestCase(unittest.TestCase):
    """End-to-end check of the admin Users stats feature: login activity
    tracking, device cookies, watch-time accumulation, download counts, top
    series, and the Helper check-in route — all against a real Flask test
    client and a temp data dir."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        tmp = Path(self._tmpdir.name)

        self._orig = {
            "DATA_DIR": routes.DATA_DIR,
            "USERS_FILE": routes.USERS_FILE,
            "USERS_DIR": routes.USERS_DIR,
            "SERVER_MODE": routes._SERVER_MODE,
            "last_activity_touch": dict(routes._last_activity_touch),
        }
        routes.DATA_DIR = tmp
        routes.USERS_FILE = tmp / "users.json"
        routes.USERS_DIR = tmp / "users"
        routes._last_activity_touch.clear()

        routes._save_users([{
            "username": "alice",
            "password_hash": generate_password_hash("hunter22"),
            "is_admin": True,
            "created_at": "2024-01-01T00:00:00",
        }])
        (routes.USERS_DIR / "alice").mkdir(parents=True, exist_ok=True)

        app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
        app.secret_key = "test-secret"
        app.config["SERVER_MODE"] = True
        routes.register_routes(app)
        self.client = app.test_client()

        login_resp = self.client.post("/api/auth/login", json={"username": "alice", "password": "hunter22"})
        self.assertEqual(login_resp.status_code, 200)
        self.assertTrue(login_resp.get_json()["success"])
        # First authenticated request after login mints the al_device cookie.
        # (/api/auth/status is intentionally unauthenticated-callable, so it
        # doesn't run the login_required activity-tracking wrapper.)
        self._first_authed_resp = self.client.get("/api/user/downloads")

    def tearDown(self):
        routes.DATA_DIR = self._orig["DATA_DIR"]
        routes.USERS_FILE = self._orig["USERS_FILE"]
        routes.USERS_DIR = self._orig["USERS_DIR"]
        routes._SERVER_MODE = self._orig["SERVER_MODE"]
        routes._last_activity_touch.clear()
        routes._last_activity_touch.update(self._orig["last_activity_touch"])
        self._tmpdir.cleanup()

    def test_login_records_first_login_and_sets_device_cookie(self):
        stats = routes._load_user_stats("alice")
        self.assertIn("first_login_at", stats)
        self.assertEqual(stats["login_count"], 1)
        set_cookie_headers = self._first_authed_resp.headers.get_all("Set-Cookie")
        self.assertTrue(any(routes.DEVICE_COOKIE in h for h in set_cookie_headers))

    def test_authenticated_request_touches_last_seen_and_device(self):
        resp = self.client.get("/api/user/downloads")
        self.assertEqual(resp.status_code, 200)
        stats = routes._load_user_stats("alice")
        self.assertIn("last_seen_at", stats)
        self.assertEqual(len(stats.get("devices", {})), 1)
        device = next(iter(stats["devices"].values()))
        self.assertIn("ip", device)

    def test_watch_progress_accumulates_minutes_streamed(self):
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 0, "duration": 1200})
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 5, "duration": 1200})
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 10, "duration": 1200})
        stats = routes._load_user_stats("alice")
        self.assertEqual(stats.get("total_seconds_streamed"), 10)

    def test_watch_progress_caps_seek_jumps(self):
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 0, "duration": 1200})
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 900, "duration": 1200})
        stats = routes._load_user_stats("alice")
        self.assertEqual(stats.get("total_seconds_streamed"), 15)

    def test_admin_users_list_includes_summary(self):
        resp = self.client.get("/api/admin/users")
        data = resp.get_json()
        self.assertTrue(data["success"])
        alice = next(u for u in data["users"] if u["username"] == "alice")
        for key in ("first_login_at", "last_seen_at", "minutes_streamed", "downloads_count", "device_count", "helper_installed"):
            self.assertIn(key, alice)

    def test_top_series_from_downloads(self):
        routes._record_user_download("alice", {
            "key": "ep1", "series_title": "Frieren", "series_url": "https://x/frieren", "downloaded_at": "now",
        })
        routes._record_user_download("alice", {
            "key": "ep2", "series_title": "Frieren", "series_url": "https://x/frieren", "downloaded_at": "now",
        })
        routes._record_user_download("alice", {
            "key": "ep1", "series_title": "One Piece", "series_url": "https://x/op", "downloaded_at": "now",
        })
        resp = self.client.get("/api/admin/users/alice/stats")
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["downloads_count"], 3)
        self.assertEqual(data["top_series"][0]["title"], "Frieren")
        self.assertEqual(data["top_series"][0]["count"], 2)

    def test_self_stats_exposes_only_user_visible_fields(self):
        routes._record_user_download("alice", {
            "key": "ep1", "series_title": "Frieren", "series_url": "https://x/frieren", "downloaded_at": "now",
        })
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 0, "duration": 1200})
        self.client.post("/api/watch-progress", json={"file": "ep1", "current_time": 5, "duration": 1200})
        resp = self.client.get("/api/user/stats")
        data = resp.get_json()
        self.assertTrue(data["success"])
        self.assertEqual(data["downloads_count"], 1)
        self.assertEqual(data["minutes_streamed"], 0)
        self.assertEqual(data["top_series"][0]["title"], "Frieren")
        for key in ("first_login_at", "last_seen_at", "devices", "login_count"):
            self.assertNotIn(key, data)

    def test_non_admin_can_see_own_stats(self):
        routes._save_users(routes._load_users() + [{
            "username": "bob",
            "password_hash": generate_password_hash("password1"),
            "is_admin": False,
            "created_at": "2024-01-01T00:00:00",
        }])
        (routes.USERS_DIR / "bob").mkdir(parents=True, exist_ok=True)
        app = self.client.application
        bob_client = app.test_client()
        login_resp = bob_client.post("/api/auth/login", json={"username": "bob", "password": "password1"})
        self.assertTrue(login_resp.get_json()["success"])
        resp = bob_client.get("/api/user/stats")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.get_json()["success"])

    def test_helper_checkin_marks_device(self):
        resp = self.client.post("/api/helper/checkin", json={"helper_version": "1.0.0", "helper_platform": "linux"})
        self.assertTrue(resp.get_json()["success"])
        stats = routes._load_user_stats("alice")
        device = next(iter(stats["devices"].values()))
        self.assertTrue(device["helper_installed"])
        self.assertEqual(device["helper_version"], "1.0.0")

        list_resp = self.client.get("/api/admin/users")
        alice = next(u for u in list_resp.get_json()["users"] if u["username"] == "alice")
        self.assertTrue(alice["helper_installed"])

    def test_non_admin_cannot_list_users(self):
        routes._save_users(routes._load_users() + [{
            "username": "bob",
            "password_hash": generate_password_hash("password1"),
            "is_admin": False,
            "created_at": "2024-01-01T00:00:00",
        }])
        (routes.USERS_DIR / "bob").mkdir(parents=True, exist_ok=True)
        # Fresh client (separate cookie jar) logged in as bob, same app instance
        app = self.client.application
        bob_client = app.test_client()
        login_resp = bob_client.post("/api/auth/login", json={"username": "bob", "password": "password1"})
        self.assertTrue(login_resp.get_json()["success"])
        resp = bob_client.get("/api/admin/users")
        self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
