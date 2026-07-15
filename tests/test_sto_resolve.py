"""
Unit tests for sites/sto_resolve.py fast-path and cookie-sync logic.
No real network calls, no browser required.
"""
import sys
import types
import unittest
from unittest.mock import MagicMock, patch


# ---------------------------------------------------------------------------
# Minimal stubs so sto_resolve can be imported without camoufox installed
# ---------------------------------------------------------------------------
camoufox_stub = types.ModuleType("camoufox")
camoufox_stub.sync_api = types.ModuleType("camoufox.sync_api")
camoufox_stub.sync_api.Camoufox = MagicMock()
sys.modules.setdefault("camoufox", camoufox_stub)
sys.modules.setdefault("camoufox.sync_api", camoufox_stub.sync_api)

import sites.sto_resolve as sto_resolve  # noqa: E402  (after stubs)
from sites.sto_resolve import (  # noqa: E402
    _try_http_resolve,
    _sync_browser_cookies,
    _session_cookies,
    resolve_link,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PLAY_URL = (
    "https://s.to/r?t=eyJpdiI6IkZBS0VUT0tFTiJ9"
)
HOSTER_URL = "https://voe.sx/e/l3upr1xmo8lu"


class _FakeCookieJar(dict):
    """Minimal stand-in for curl_cffi's cookie jar: supports .set() and dict access."""
    def set(self, name, value):
        self[name] = value


def _mock_session(cookies=None):
    session = MagicMock()
    session.cookies = _FakeCookieJar(cookies or {})
    return session


def _mock_response(url, status=200, content_type="text/html", text=""):
    resp = MagicMock()
    resp.url = url
    resp.status_code = status
    resp.headers = {"content-type": content_type}
    resp.text = text
    return resp


# ---------------------------------------------------------------------------
# _try_http_resolve
# ---------------------------------------------------------------------------

class TestTryHttpResolve(unittest.TestCase):

    def test_returns_none_without_session(self):
        result = _try_http_resolve(PLAY_URL, None)
        self.assertIsNone(result)

    def test_returns_hoster_url_on_clean_redirect(self):
        session = _mock_session()
        session.get.return_value = _mock_response(
            HOSTER_URL, content_type="text/html", text="<html>VOE player</html>"
        )
        result = _try_http_resolve(PLAY_URL, session)
        self.assertEqual(result, HOSTER_URL)

    def test_rejects_landing_back_on_sto(self):
        session = _mock_session()
        session.get.return_value = _mock_response(
            "https://s.to/r?t=FAKE", content_type="text/html", text="something"
        )
        result = _try_http_resolve(PLAY_URL, session)
        self.assertIsNone(result)

    def test_rejects_landing_back_on_mirror_domain(self):
        # The block check must be relative to play_url's own host, not a
        # hardcoded "s.to" — otherwise a mirror-domain play_url would never
        # be recognized as "still on the source site".
        mirror_play_url = "https://serienstream.to/r?t=eyJpdiI6IkZBS0VUT0tFTiJ9"
        session = _mock_session()
        session.get.return_value = _mock_response(
            "https://serienstream.to/r?t=FAKE", content_type="text/html", text="something"
        )
        result = _try_http_resolve(mirror_play_url, session)
        self.assertIsNone(result)

    def test_accepts_hoster_redirect_from_mirror_domain(self):
        mirror_play_url = "https://serienstream.to/r?t=eyJpdiI6IkZBS0VUT0tFTiJ9"
        session = _mock_session()
        session.get.return_value = _mock_response(
            HOSTER_URL, content_type="text/html", text="<html>VOE player</html>"
        )
        result = _try_http_resolve(mirror_play_url, session)
        self.assertEqual(result, HOSTER_URL)

    def test_rejects_ddosguard_challenge_page(self):
        session = _mock_session()
        # Server redirected us off s.to but the body is a DDoS-Guard challenge
        session.get.return_value = _mock_response(
            "https://check.ddos-guard.net/check",
            content_type="text/html",
            text="<html>checking your browser before accessing</html>",
        )
        result = _try_http_resolve(PLAY_URL, session)
        self.assertIsNone(result)

    def test_rejects_cloudflare_turnstile_page(self):
        session = _mock_session()
        session.get.return_value = _mock_response(
            "https://s.to/r?t=FAKE",
            content_type="text/html",
            text="<html>cf-turnstile widget</html>",
        )
        result = _try_http_resolve(PLAY_URL, session)
        self.assertIsNone(result)

    def test_accepts_non_html_response(self):
        session = _mock_session()
        session.get.return_value = _mock_response(
            HOSTER_URL, content_type="application/octet-stream", text=""
        )
        result = _try_http_resolve(PLAY_URL, session)
        self.assertEqual(result, HOSTER_URL)

    def test_returns_none_on_network_error(self):
        session = _mock_session()
        session.get.side_effect = Exception("connection refused")
        result = _try_http_resolve(PLAY_URL, session)
        self.assertIsNone(result)

    def test_relative_url_is_expanded(self):
        session = _mock_session()
        session.get.return_value = _mock_response(HOSTER_URL)
        _try_http_resolve("/r?t=FAKE", session)
        called_url = session.get.call_args[0][0]
        self.assertTrue(called_url.startswith("https://s.to"))


# ---------------------------------------------------------------------------
# _sync_browser_cookies
# ---------------------------------------------------------------------------

class TestSyncBrowserCookies(unittest.TestCase):

    def _make_ctx(self, cookies):
        ctx = MagicMock()
        ctx.cookies.return_value = cookies
        return ctx

    def test_syncs_ddg_cookies(self):
        session = _mock_session()
        ctx = self._make_ctx([
            {"name": "__ddg2_", "value": "abc123"},
            {"name": "__ddg8_", "value": "xyz"},
            {"name": "unrelated", "value": "skip"},
        ])
        _sync_browser_cookies(ctx, session)
        self.assertEqual(session.cookies["__ddg2_"], "abc123")
        self.assertEqual(session.cookies["__ddg8_"], "xyz")
        self.assertNotIn("unrelated", session.cookies)

    def test_syncs_laravel_session(self):
        session = _mock_session()
        ctx = self._make_ctx([{"name": "laravel_session", "value": "sess999"}])
        _sync_browser_cookies(ctx, session)
        self.assertEqual(session.cookies["laravel_session"], "sess999")

    def test_does_nothing_without_session(self):
        ctx = self._make_ctx([{"name": "__ddg2_", "value": "x"}])
        # Should not raise even with session=None
        _sync_browser_cookies(ctx, None)

    def test_tolerates_ctx_error(self):
        session = _mock_session()
        session.cookies = {}
        ctx = MagicMock()
        ctx.cookies.side_effect = Exception("context closed")
        _sync_browser_cookies(ctx, session)  # must not raise


# ---------------------------------------------------------------------------
# _session_cookies (existing helper — regression guard)
# ---------------------------------------------------------------------------

class TestSessionCookies(unittest.TestCase):

    def test_returns_empty_for_none(self):
        self.assertEqual(_session_cookies(None), [])

    def test_formats_cookies_correctly(self):
        session = MagicMock()
        session.cookies.items.return_value = [("__ddg2_", "tok"), ("foo", "bar")]
        result = _session_cookies(session)
        names = {c["name"] for c in result}
        self.assertIn("__ddg2_", names)
        for c in result:
            self.assertEqual(c["domain"], "s.to")
            self.assertEqual(c["path"], "/")

    def test_domain_param_overrides_default(self):
        session = MagicMock()
        session.cookies.items.return_value = [("__ddg2_", "tok")]
        result = _session_cookies(session, domain="serienstream.to")
        self.assertEqual(result[0]["domain"], "serienstream.to")


# ---------------------------------------------------------------------------
# resolve_link — fast-path short-circuits Camoufox
# ---------------------------------------------------------------------------

class TestResolveLinkFastPath(unittest.TestCase):

    @patch("sites.sto_resolve._try_http_resolve", return_value=HOSTER_URL)
    def test_fast_path_skips_camoufox(self, mock_fast):
        session = _mock_session()
        result = resolve_link(PLAY_URL, session=session)
        self.assertEqual(result, HOSTER_URL)
        mock_fast.assert_called_once_with(PLAY_URL, session)
        # _ensure_browser should NOT have been called
        self.assertIsNone(sto_resolve._browser)

    def test_raises_on_missing_t_param(self):
        with self.assertRaises(ValueError):
            resolve_link("https://s.to/r?foo=bar")

    @patch("sites.sto_resolve._try_http_resolve", return_value=None)
    def test_queues_browser_resolve_with_mirror_play_origin(self, mock_fast):
        # When the fast path is blocked, resolve_link must derive play_origin
        # from play_url's own host — not assume the primary s.to domain —
        # so cookie injection/homepage-visit target the right mirror.
        mirror_play_url = "https://serienstream.to/r?t=eyJpdiI6IkZBS0VUT0tFTiJ9"
        with patch.object(sto_resolve, "_browser_executor") as mock_executor:
            mock_future = MagicMock()
            mock_future.result.return_value = HOSTER_URL
            mock_executor.submit.return_value = mock_future
            result = resolve_link(mirror_play_url, session=_mock_session())
        self.assertEqual(result, HOSTER_URL)
        args, _ = mock_executor.submit.call_args
        # args: (_browser_resolve, play_url, session, load_url, play_origin)
        self.assertEqual(args[0], sto_resolve._browser_resolve)
        self.assertEqual(args[1], mirror_play_url)
        self.assertEqual(args[4], "https://serienstream.to")


if __name__ == "__main__":
    unittest.main(verbosity=2)
