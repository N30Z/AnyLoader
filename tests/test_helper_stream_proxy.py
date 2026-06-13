import tempfile
import unittest
from pathlib import Path

from core import routes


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
            lambda u: "/wrapped?u=" + u,
        )
        lines = rewritten.splitlines()

        self.assertEqual(lines[0], "#EXTM3U")
        self.assertIn("/wrapped?u=https://cdn.example.com/path/key.bin", lines[1])
        self.assertEqual(lines[3], "/wrapped?u=https://cdn.example.com/path/segment0.ts")
        self.assertEqual(lines[4], "/wrapped?u=https://cdn.example.com/path/segment1.ts")


if __name__ == "__main__":
    unittest.main()
