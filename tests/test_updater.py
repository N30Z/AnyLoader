import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from flask import Flask

from core import routes, updater


class VersionLogicTests(unittest.TestCase):
    def test_is_newer(self):
        self.assertTrue(updater.is_newer("1.18.1", "1.18.0"))
        self.assertTrue(updater.is_newer("1.20.0", "1.9.9"))   # numeric, not lexical
        self.assertFalse(updater.is_newer("1.18.0", "1.18.0"))
        self.assertFalse(updater.is_newer("1.17.9", "1.18.0"))
        self.assertFalse(updater.is_newer(None, "1.18.0"))
        self.assertFalse(updater.is_newer("garbage", "1.18.0"))

    def test_fetch_latest_parses_version_constant(self):
        resp = mock.Mock(text='x = 1\nVERSION = "2.3.4"\n', raise_for_status=lambda: None)
        with mock.patch.object(updater.requests, "get", return_value=resp):
            self.assertEqual(updater.fetch_latest_version(), "2.3.4")
        resp.text = "nothing here"
        with mock.patch.object(updater.requests, "get", return_value=resp):
            with self.assertRaises(ValueError):
                updater.fetch_latest_version()


class UpdaterStateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "update_status.json"
        self._env = dict(os.environ)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self._env)
        self.tmp.cleanup()

    def test_check_now_persists_and_keeps_last_on_error(self):
        with mock.patch.object(updater, "fetch_latest_version", return_value="9.9.9"):
            r = updater.check_now(self.state, "1.0.0")
        self.assertEqual(r["latest"], "9.9.9")
        with mock.patch.object(updater, "fetch_latest_version", side_effect=RuntimeError("offline")):
            r = updater.check_now(self.state, "1.0.0")
        self.assertEqual(r["latest"], "9.9.9")           # last known answer survives
        self.assertIn("offline", r["error"])
        st = updater.get_status(self.state, "1.0.0")
        self.assertTrue(st["available"])

    def test_cannot_update_without_helper_dir(self):
        os.environ.pop("ANYLOADER_UPDATE_DIR", None)
        self.assertFalse(updater.can_update())
        ok, _ = updater.request_update()
        self.assertFalse(ok)

    def test_request_update_writes_trigger_once(self):
        (self.root / "upd" / "request").mkdir(parents=True)
        os.environ["ANYLOADER_UPDATE_DIR"] = str(self.root / "upd")
        self.assertTrue(updater.can_update())
        ok, _ = updater.request_update()
        self.assertTrue(ok)
        self.assertTrue((self.root / "upd" / "request" / "trigger").exists())
        # a running update blocks a second request
        (self.root / "upd" / "status.json").write_text(json.dumps(
            {"state": "running", "message": "", "updated_at": time.time()}))
        ok, msg = updater.request_update()
        self.assertFalse(ok); self.assertIn("already", msg)

    def test_stale_running_state_is_reported_failed(self):
        (self.root / "upd").mkdir()
        os.environ["ANYLOADER_UPDATE_DIR"] = str(self.root / "upd")
        (self.root / "upd" / "status.json").write_text(json.dumps(
            {"state": "running", "message": "", "updated_at": time.time() - 3 * 3600}))
        self.assertEqual(updater.update_progress()["state"], "failed")


class UpdateApiTests(unittest.TestCase):
    def _client(self, server_mode):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        orig = (routes.DATA_DIR, routes.PREFS_FILE, routes._SERVER_MODE)
        self.addCleanup(lambda: (setattr(routes, "DATA_DIR", orig[0]),
                                 setattr(routes, "PREFS_FILE", orig[1]),
                                 setattr(routes, "_SERVER_MODE", orig[2])))
        routes.DATA_DIR = Path(self.tmp.name)
        routes.PREFS_FILE = routes.DATA_DIR / "preferences.json"
        app = Flask(__name__, template_folder=str(Path(routes.__file__).parent.parent / "web" / "templates"))
        app.config["SERVER_MODE"] = server_mode
        app.secret_key = "t"
        routes.register_routes(app)
        return app.test_client()

    def test_status_local_mode(self):
        c = self._client(False)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ANYLOADER_UPDATE_DIR", None)
            j = c.get("/api/update/status").get_json()
        self.assertTrue(j["success"])
        self.assertEqual(j["current"], routes.VERSION)
        self.assertFalse(j["can_update"])
        self.assertTrue(j["enabled"])

    def test_check_requires_json_and_start_refused_without_helper(self):
        c = self._client(False)
        self.assertEqual(c.post("/api/update/check", data="x", content_type="text/plain").status_code, 415)
        os.environ.pop("ANYLOADER_UPDATE_DIR", None)
        r = c.post("/api/update/start", json={})
        self.assertEqual(r.status_code, 409)

    def test_server_mode_has_no_update_api(self):
        c = self._client(True)
        self.assertEqual(c.get("/api/update/status").status_code, 404)
        self.assertEqual(c.post("/api/update/start", json={}).status_code, 404)


class PrefsRobustnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.orig = (routes.DATA_DIR, routes.PREFS_FILE)
        routes.DATA_DIR = Path(self.tmp.name)
        routes.PREFS_FILE = routes.DATA_DIR / "preferences.json"

    def tearDown(self):
        routes.DATA_DIR, routes.PREFS_FILE = self.orig
        self.tmp.cleanup()

    def test_atomic_save_keeps_backup_and_no_tmp(self):
        routes._save_prefs({"download_dir": "/a"})
        routes._save_prefs({"download_dir": "/b"})
        self.assertEqual(routes._load_prefs()["download_dir"], "/b")
        self.assertEqual(json.loads((routes.DATA_DIR / "preferences.json.bak").read_text())["download_dir"], "/a")
        self.assertFalse((routes.DATA_DIR / "preferences.json.tmp").exists())

    def test_corrupt_file_falls_back_to_backup_not_defaults(self):
        routes._save_prefs({"download_dir": "/keep"})
        routes._save_prefs({"download_dir": "/keep"})  # creates .bak
        routes.PREFS_FILE.write_text("{ truncated", encoding="utf-8")
        self.assertEqual(routes._load_prefs()["download_dir"], "/keep")
        self.assertTrue((routes.DATA_DIR / "preferences.json.corrupt").exists())

    def test_corrupt_without_backup_uses_defaults(self):
        routes.PREFS_FILE.write_text("not json", encoding="utf-8")
        self.assertEqual(routes._load_prefs()["download_dir"], routes.DEFAULT_PREFS["download_dir"])


if __name__ == "__main__":
    unittest.main()


class WindowsReleaseTests(unittest.TestCase):
    def _resp(self, payload):
        return mock.Mock(json=lambda: payload, text="", raise_for_status=lambda: None)

    def _release(self, **over):
        base = {"tag_name": "v1.20.0", "assets": [{
            "name": "AnyLoader-Setup-1.20.0.exe",
            "browser_download_url": updater.ASSET_URL_PREFIX + "v1.20.0/AnyLoader-Setup-1.20.0.exe",
            "digest": "sha256:" + "ab" * 32}]}
        base.update(over)
        return base

    def test_parses_release(self):
        with mock.patch.object(updater.requests, "get", return_value=self._resp(self._release())):
            rel = updater.fetch_latest_release()
        self.assertEqual(rel["version"], "1.20.0")
        self.assertEqual(rel["sha256"], "ab" * 32)

    def test_rejects_missing_asset_and_foreign_url(self):
        with mock.patch.object(updater.requests, "get",
                               return_value=self._resp(self._release(assets=[]))):
            with self.assertRaises(ValueError):
                updater.fetch_latest_release()
        bad = self._release()
        bad["assets"][0]["browser_download_url"] = "https://evil.example/AnyLoader-Setup-1.exe"
        with mock.patch.object(updater.requests, "get", return_value=self._resp(bad)):
            with self.assertRaises(ValueError):
                updater.fetch_latest_release()

    def test_installed_build_can_update_and_uses_release_api(self):
        with mock.patch.dict(os.environ, {"ANYLOADER_INSTALLER": "1"}), \
             mock.patch.object(updater._paths, "IS_WINDOWS", True), \
             mock.patch.object(updater, "fetch_latest_release", return_value={"version": "2.0.0"}):
            self.assertTrue(updater.can_update())
            self.assertEqual(updater.fetch_latest_version(), "2.0.0")
