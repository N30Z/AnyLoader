"""
Unit tests for sites/s_to.py domain-failover logic (is_sto_redirect,
_current_base, _get retry-across-mirrors). No real network calls.
"""
import time
import unittest
from unittest.mock import MagicMock, patch

import sites.s_to as s_to


class TestIsStoRedirect(unittest.TestCase):

    def test_true_for_primary_domain(self):
        self.assertTrue(s_to.is_sto_redirect("https://s.to/r?t=abc"))

    def test_true_for_mirror_domains(self):
        self.assertTrue(s_to.is_sto_redirect("https://serienstream.to/r?t=abc"))
        self.assertTrue(s_to.is_sto_redirect("https://serienstream.cx/r?t=abc"))
        self.assertTrue(s_to.is_sto_redirect("http://186.2.175.5/r?t=abc"))

    def test_false_for_unrelated_host(self):
        self.assertFalse(s_to.is_sto_redirect("https://voe.sx/r?t=abc"))

    def test_false_for_non_redirect_path(self):
        self.assertFalse(s_to.is_sto_redirect("https://s.to/serie/foo?t=abc"))

    def test_false_without_t_param(self):
        self.assertFalse(s_to.is_sto_redirect("https://s.to/r?foo=bar"))

    def test_false_for_empty_url(self):
        self.assertFalse(s_to.is_sto_redirect(""))


class TestCurrentBaseFailover(unittest.TestCase):

    def setUp(self):
        # Reset the module-level cache so tests don't leak state between runs.
        s_to._active_base["url"] = s_to.BASE_URL
        s_to._active_base["ts"] = 0.0

    def test_probe_prefers_primary_when_reachable(self):
        with patch.object(s_to._session, "get", return_value=MagicMock()) as mock_get:
            base = s_to._probe_candidates()
        self.assertEqual(base, s_to.BASE_URL)
        mock_get.assert_called_once()

    def test_probe_falls_back_to_mirror_on_connection_error(self):
        def side_effect(url, timeout=8):
            if url == s_to.BASE_URL:
                raise ConnectionError("blocked")
            return MagicMock()

        with patch.object(s_to._session, "get", side_effect=side_effect):
            base = s_to._probe_candidates()
        self.assertEqual(base, "https://serienstream.to")

    def test_probe_falls_back_to_primary_when_all_candidates_fail(self):
        with patch.object(s_to._session, "get", side_effect=ConnectionError("down")):
            base = s_to._probe_candidates()
        self.assertEqual(base, s_to.BASE_URL)

    def test_current_base_caches_result(self):
        with patch.object(s_to, "_probe_candidates", return_value="https://serienstream.to") as mock_probe:
            first = s_to._current_base()
            second = s_to._current_base()
        self.assertEqual(first, "https://serienstream.to")
        self.assertEqual(second, "https://serienstream.to")
        mock_probe.assert_called_once()

    def test_current_base_reprobes_after_ttl(self):
        s_to._active_base["url"] = "https://serienstream.to"
        s_to._active_base["ts"] = time.time() - s_to._BASE_TTL - 1
        with patch.object(s_to, "_probe_candidates", return_value=s_to.BASE_URL) as mock_probe:
            base = s_to._current_base()
        self.assertEqual(base, s_to.BASE_URL)
        mock_probe.assert_called_once()


class TestResilientGet(unittest.TestCase):

    def setUp(self):
        s_to._active_base["url"] = s_to.BASE_URL
        s_to._active_base["ts"] = 0.0

    def test_resolves_relative_path_against_current_base(self):
        with patch.object(s_to, "_current_base", return_value="https://serienstream.to"), \
             patch.object(s_to._session, "get", return_value=MagicMock()) as mock_get:
            s_to._get("/suche?term=x")
        called_url = mock_get.call_args[0][0]
        self.assertEqual(called_url, "https://serienstream.to/suche?term=x")

    def test_retries_other_mirror_on_connection_error(self):
        primary_url = f"{s_to.BASE_URL}/serie/foo"

        def side_effect(url, timeout=15, **kwargs):
            if url == primary_url:
                raise ConnectionError("blocked")
            resp = MagicMock()
            resp.url = url
            return resp

        with patch.object(s_to._session, "get", side_effect=side_effect):
            resp = s_to._get(primary_url)
        self.assertEqual(resp.url, "https://serienstream.to/serie/foo")
        self.assertEqual(s_to._active_base["url"], "https://serienstream.to")

    def test_raises_when_all_mirrors_fail(self):
        with patch.object(s_to._session, "get", side_effect=ConnectionError("down")):
            with self.assertRaises(ConnectionError):
                s_to._get(f"{s_to.BASE_URL}/serie/foo")


if __name__ == "__main__":
    unittest.main(verbosity=2)
