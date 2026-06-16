"""Tests for GET /api/aniskip helper functions."""
import time
import unittest
from unittest.mock import MagicMock, patch

from core import routes


class AniSkipMalCacheTests(unittest.TestCase):
    def setUp(self):
        # Isolate the module-level caches between tests.
        self._orig_mal  = routes._aniskip_mal_cache.copy()
        self._orig_res  = routes._aniskip_result_cache.copy()
        routes._aniskip_mal_cache.clear()
        routes._aniskip_result_cache.clear()

    def tearDown(self):
        routes._aniskip_mal_cache.clear()
        routes._aniskip_mal_cache.update(self._orig_mal)
        routes._aniskip_result_cache.clear()
        routes._aniskip_result_cache.update(self._orig_res)

    def _mock_anilist(self, mal_id):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {"data": {"Media": {"idMal": mal_id}}}
        return resp

    def _mock_anilist_not_found(self):
        resp = MagicMock()
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {"data": {"Media": None}}
        return resp

    def test_lookup_returns_mal_id(self):
        with patch.object(routes._aniskip_session, "post", return_value=self._mock_anilist(154587)) as m:
            mal_id = routes._lookup_aniskip_mal_id("Frieren")
        self.assertEqual(mal_id, 154587)
        m.assert_called_once()

    def test_lookup_caches_result(self):
        with patch.object(routes._aniskip_session, "post", return_value=self._mock_anilist(154587)) as m:
            routes._lookup_aniskip_mal_id("Frieren")
            routes._lookup_aniskip_mal_id("Frieren")
        # Second call must come from cache — only one HTTP request.
        self.assertEqual(m.call_count, 1)

    def test_lookup_caches_not_found(self):
        with patch.object(routes._aniskip_session, "post", return_value=self._mock_anilist_not_found()) as m:
            result = routes._lookup_aniskip_mal_id("Not An Anime")
        self.assertIsNone(result)
        # Result still cached (None is a valid cached value).
        self.assertIn("Not An Anime", routes._aniskip_mal_cache)

    def test_lookup_ignores_expired_cache(self):
        # Seed an already-expired entry.
        routes._aniskip_mal_cache["Frieren"] = (999, time.time() - 1)
        with patch.object(routes._aniskip_session, "post", return_value=self._mock_anilist(154587)):
            mal_id = routes._lookup_aniskip_mal_id("Frieren")
        self.assertEqual(mal_id, 154587)

    def test_lookup_returns_none_on_network_error(self):
        with patch.object(routes._aniskip_session, "post", side_effect=ConnectionError("timeout")):
            result = routes._lookup_aniskip_mal_id("Frieren")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
