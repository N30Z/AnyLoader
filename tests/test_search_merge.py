"""
Tests for cross-site duplicate merging in core.search_manager.merge_results.

The merge keys on TMDB identity; the real resolver hits the network, so these
tests inject a fake resolver.  The module also pulls in site scrapers
transitively, so module_loader is stubbed before import.
"""

import sys
import types
import unittest

# Stub module_loader so importing search_manager doesn't pull in site scrapers.
_ml = types.ModuleType("core.module_loader")
_ml.get_all_site_modules = lambda: []
_ml.get_site_module = lambda name: None
sys.modules.setdefault("core.module_loader", _ml)

from core.search_manager import merge_results, _normalise  # noqa: E402


# A stand-in for TMDB: maps a title+year to a stable (type, id).
def fake_resolver(title, year, media_type):
    t = title.lower()
    if "rush hour" in t:
        return {"media_type": "movie", "id": 2300, "poster_url": "poster_rh"}
    if "rush" in t:
        # The 1991 film is a different TMDB entry from the 2013 one; an unknown
        # year resolves to the popular (2013) entry — TMDB's default ordering.
        if year == "1991":
            return {"media_type": "movie", "id": 9999, "poster_url": None}
        return {"media_type": "movie", "id": 75619, "poster_url": "poster_rush"}
    return None


def no_match_resolver(title, year, media_type):
    return None


class TestNormalise(unittest.TestCase):
    def test_folds_diacritics_and_punctuation(self):
        self.assertEqual(_normalise("Rush – Alles für den Sieg"), "rush alles fur den sieg")
        self.assertEqual(_normalise("Pokémon (2019)"), "pokemon")
        self.assertEqual(_normalise("Straße"), "strasse")


class TestMergeByTmdbIdentity(unittest.TestCase):
    def test_merges_variants_that_share_a_tmdb_id(self):
        results = [
            {"title": "Rush", "url": "https://moflix-stream.xyz/titles/1/rush",
             "type": "movie", "site": "moflix-stream.xyz", "cover": "m.jpg", "year": "2013"},
            {"title": "Rush - Alles für den Sieg (2013)", "url": "https://kinoger.com/stream/5-rush.html",
             "type": "series", "site": "kinoger.com", "cover": None, "year": None},
            {"title": "Rush", "url": "https://filmpalast.to/rush",
             "type": "movie", "site": "filmpalast.to", "cover": None, "year": None},  # no year
            {"title": "Rush Hour", "url": "https://x/rh",
             "type": "movie", "site": "filmpalast.to", "cover": None, "year": None},
        ]
        merged = merge_results(results, resolver=fake_resolver)
        self.assertEqual(len(merged), 2)  # the three Rush variants + Rush Hour
        rush = next(m for m in merged if "Alles" in m["title"])
        self.assertEqual({s["site"] for s in rush["sources"]},
                         {"moflix-stream.xyz", "kinoger.com", "filmpalast.to"})
        self.assertIn("Alles", rush["title"])  # most descriptive title kept

    def test_aether_url_id_merges_without_a_lookup(self):
        results = [
            {"title": "Rush – Alles für den Sieg", "url": "https://aether.mom/movie/75619",
             "type": "movie", "site": "aether.mom", "cover": "tmdb.jpg", "year": "2013"},
            {"title": "Rush", "url": "https://moflix-stream.xyz/titles/1/rush",
             "type": "movie", "site": "moflix-stream.xyz", "cover": None, "year": "2013"},
        ]
        merged = merge_results(results, resolver=fake_resolver)
        self.assertEqual(len(merged), 1)
        self.assertEqual({s["site"] for s in merged[0]["sources"]},
                         {"aether.mom", "moflix-stream.xyz"})

    def test_same_title_different_year_stays_distinct(self):
        results = [
            {"title": "Rush", "url": "u1", "type": "movie", "site": "a", "cover": None, "year": "1991"},
            {"title": "Rush", "url": "u2", "type": "movie", "site": "b", "cover": None, "year": "2013"},
        ]
        merged = merge_results(results, resolver=fake_resolver)
        self.assertEqual(len(merged), 2)

    def test_falls_back_to_title_year_when_tmdb_has_no_match(self):
        results = [
            {"title": "Obscure Film", "url": "u1", "type": "movie", "site": "a", "cover": None, "year": "2020"},
            {"title": "Obscure Film", "url": "u2", "type": "movie", "site": "b", "cover": None, "year": "2020"},
            {"title": "Obscure Film", "url": "u3", "type": "movie", "site": "c", "cover": None, "year": "2021"},
        ]
        merged = merge_results(results, resolver=no_match_resolver)
        # Same title+year merges; the different-year one stays separate.
        self.assertEqual(len(merged), 2)

    def test_no_subtitle_inference_without_tmdb(self):
        # Bare title vs subtitled variant must NOT merge on title shape alone.
        results = [
            {"title": "Rush", "url": "u1", "type": "movie", "site": "a", "cover": None, "year": "2013"},
            {"title": "Rush - Something Else", "url": "u2", "type": "movie", "site": "b", "cover": None, "year": "2013"},
        ]
        merged = merge_results(results, resolver=no_match_resolver)
        self.assertEqual(len(merged), 2)

    def test_tmdb_poster_used_when_sources_lack_cover(self):
        results = [
            {"title": "Rush", "url": "u1", "type": "movie", "site": "kinoger.com", "cover": None, "year": "2013"},
        ]
        merged = merge_results(results, resolver=fake_resolver)
        self.assertEqual(merged[0]["cover"], "poster_rush")


if __name__ == "__main__":
    unittest.main()
