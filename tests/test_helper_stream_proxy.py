import base64
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import unquote

from core import routes


class HelperLogPathTests(unittest.TestCase):
    def setUp(self):
        self._orig_server_mode = routes._SERVER_MODE

    def tearDown(self):
        routes._SERVER_MODE = self._orig_server_mode

    def test_single_user_mode_uses_data_dir(self):
        routes._SERVER_MODE = False
        self.assertEqual(routes._helper_log_path("alice"), routes.DATA_DIR / "helper.log")
        self.assertEqual(routes._helper_log_path(None), routes.DATA_DIR / "helper.log")

    def test_server_mode_uses_user_dir(self):
        routes._SERVER_MODE = True
        self.assertEqual(routes._helper_log_path("alice"), routes._user_dir("alice") / "helper.log")

    def test_server_mode_without_username_falls_back_to_data_dir(self):
        routes._SERVER_MODE = True
        self.assertEqual(routes._helper_log_path(None), routes.DATA_DIR / "helper.log")


class HelperStreamProxySigningTests(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_key_file = routes.HELPER_PROXY_KEY_FILE
        self._orig_key = routes._helper_proxy_key
        routes.HELPER_PROXY_KEY_FILE = Path(self._tmpdir.name) / ".helper_proxy_key"
        routes._helper_proxy_key = None

    def tearDown(self):
        routes.HELPER_PROXY_KEY_FILE = self._orig_key_file
        routes._helper_proxy_key = self._orig_key
        self._tmpdir.cleanup()

    def test_helper_proxy_url_signature_round_trips(self):
        url = "https://cdn.example.com/master.m3u8?t=abc"
        exp = 9999999999
        proxy_url = routes._helper_proxy_url(url, exp)

        self.assertIn(f"exp={exp}", proxy_url)
        sig = proxy_url.split("sig=")[1]
        self.assertEqual(sig, routes._sign_helper_proxy(url, exp))

    def test_signature_changes_with_url_or_exp(self):
        exp = 9999999999
        base_sig = routes._sign_helper_proxy("https://cdn.example.com/a.m3u8", exp)

        self.assertNotEqual(base_sig, routes._sign_helper_proxy("https://cdn.example.com/b.m3u8", exp))
        self.assertNotEqual(base_sig, routes._sign_helper_proxy("https://cdn.example.com/a.m3u8", exp + 1))

    def test_helper_proxy_key_persists_across_calls(self):
        url = "https://cdn.example.com/master.m3u8"
        exp = 9999999999

        first = routes._sign_helper_proxy(url, exp)
        # Simulate a fresh process: drop the cached key, force a re-read from disk.
        routes._helper_proxy_key = None
        second = routes._sign_helper_proxy(url, exp)

        self.assertEqual(first, second)
        self.assertTrue(routes.HELPER_PROXY_KEY_FILE.exists())

    def test_helper_remux_url_encodes_and_signs(self):
        url = "https://cdn.example.com/path/master.m3u8?t=abc"
        exp = 9999999999
        remux_url = routes._helper_remux_url(url, exp)

        self.assertNotIn(".m3u8", remux_url)
        self.assertIn(f"exp={exp}", remux_url)

        token = unquote(remux_url.split("url=")[1].split("&")[0])
        decoded = base64.urlsafe_b64decode(token).decode("utf-8")
        self.assertEqual(decoded, url)

        sig = remux_url.split("sig=")[1]
        self.assertEqual(sig, routes._sign_helper_proxy(url, exp))


class ProbeRemuxStdoutTests(unittest.TestCase):
    @staticmethod
    def _fake_proc(stdout_bytes: bytes, returncode: int) -> MagicMock:
        proc = MagicMock()
        proc.stdout = BytesIO(stdout_bytes)
        proc.returncode = returncode
        proc.wait.side_effect = lambda: setattr(proc, "_waited", True)
        return proc

    def test_failed_ffmpeg_with_only_header_is_reported_as_failure(self):
        # empty_moov header written, then ffmpeg exits non-zero after a failed -i fetch.
        proc = self._fake_proc(b"\x00\x00\x00\x18ftypisom" + b"\x00" * 100, returncode=1)

        buf, failed = routes._probe_remux_stdout(proc, probe_bytes=65536)

        self.assertTrue(failed)
        self.assertEqual(len(buf), 112)
        proc.wait.assert_called_once()

    def test_successful_short_stream_under_probe_size_is_not_a_failure(self):
        proc = self._fake_proc(b"\x00" * 1000, returncode=0)

        buf, failed = routes._probe_remux_stdout(proc, probe_bytes=65536)

        self.assertFalse(failed)
        self.assertEqual(len(buf), 1000)

    def test_long_running_stream_reaching_probe_size_is_not_a_failure(self):
        proc = self._fake_proc(b"\x00" * 200, returncode=None)

        buf, failed = routes._probe_remux_stdout(proc, probe_bytes=100)

        self.assertFalse(failed)
        self.assertEqual(len(buf), 200)
        proc.wait.assert_not_called()


class RewriteM3U8Tests(unittest.TestCase):
    def test_rewrites_segments_and_key_uris(self):
        playlist = (
            "#EXTM3U\n"
            '#EXT-X-KEY:METHOD=AES-128,URI="key.bin"\n'
            "#EXTINF:10.0,\n"
            "segment0.ts\n"
            "segment1.ts\n"
        )

        rewritten = routes._rewrite_m3u8(
            playlist, "https://cdn.example.com/path/master.m3u8",
            lambda u, is_seg: "/wrapped?u=" + u + ("&_seg=1" if is_seg else ""),
        )
        lines = rewritten.splitlines()

        self.assertEqual(lines[0], "#EXTM3U")
        self.assertIn("/wrapped?u=https://cdn.example.com/path/key.bin&_seg=1", lines[1])
        self.assertEqual(lines[3], "/wrapped?u=https://cdn.example.com/path/segment0.ts&_seg=1")
        self.assertEqual(lines[4], "/wrapped?u=https://cdn.example.com/path/segment1.ts&_seg=1")

    def test_nested_playlist_is_not_marked_as_segment(self):
        master = (
            "#EXTM3U\n"
            '#EXT-X-STREAM-INF:BANDWIDTH=1000000\n'
            "variant.m3u8\n"
        )

        rewritten = routes._rewrite_m3u8(
            master, "https://cdn.example.com/path/master.m3u8",
            lambda u, is_seg: "/wrapped?u=" + u + ("&_seg=1" if is_seg else ""),
        )
        lines = rewritten.splitlines()

        self.assertEqual(lines[2], "/wrapped?u=https://cdn.example.com/path/variant.m3u8")


if __name__ == "__main__":
    unittest.main()
