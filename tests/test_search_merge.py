"""
Tests for cross-site duplicate merging in core.search_manager._merge_by_title.

The module pulls in site scrapers transitively, so we stub the optional
scraping dependency (module_loader) before import.  The merge logic itself is
pure Python and needs no network.
"""

import sys
import types
import unittest

# Stub module_loader so importing search_manager doesn't pull in site scrapers.
_ml = types.ModuleType("core.module_loader")
_ml.get_all_site_modules = lambda: []
_ml.get_site_module = lambda name: None
sys.modules.setdefault("core.module_loader", _ml)

from core.search_manager import _merge_by_title, _normalise, _main_key  # noqa: E402


class TestNormalise(unittest.TestCase):
    def test_folds_diacritics_and_punctuation(self):
        self.assertEqual(_normalise("Rush – Alles für den Sieg"), "rush alles fur den sieg")
        self.assertEqual(_normalise("Pokémon (2019)"), "pokemon")
        self.assertEqual(_normalise("Straße"), "strasse")

    def test_main_key_takes_part_before_separator(self):
        self.assertEqual(_main_key("Rush - Alles für den Sieg (2013)"), "rush")
        self.assertEqual(_main_key("Rush"), "rush")
        self.assertEqual(_main_key("Rush Hour"), "rush hour")


class TestMergeByTitle(unittest.TestCase):
    def test_merges_subtitled_variants_across_sites(self):
        results = [
            {"title": "Rush", "url": "https://moflix-stream.xyz/titles/1/rush",
             "type": "movie", "site": "moflix-stream.xyz", "cover": "http://m/r.jpg", "year": "2013"},
            {"title": "Rush - Alles für den Sieg (2013)", "url": "https://kinoger.com/stream/5-rush.html",
             "type": "series", "site": "kinoger.com", "cover": None, "year": None},
            {"title": "Rush – Alles für den Sieg", "url": "https://aether.mom/movie/75619",
             "type": "movie", "site": "aether.mom", "cover": "http://tmdb/r.jpg", "year": "2013"},
        ]
        merged = _merge_by_title(results)
        self.assertEqual(len(merged), 1)
        entry = merged[0]
        self.assertEqual({s["site"] for s in entry["sources"]},
                         {"moflix-stream.xyz", "kinoger.com", "aether.mom"})
        # TMDB-backed source wins type/year/cover; longest title is kept.
        self.assertEqual(entry["type"], "movie")
        self.assertEqual(entry["year"], "2013")
        self.assertEqual(entry["cover"], "http://tmdb/r.jpg")
        self.assertIn("Alles", entry["title"])

    def test_does_not_merge_distinct_titles(self):
        results = [
            {"title": "Rush", "url": "u1", "type": "movie", "site": "a", "cover": None, "year": "2013"},
            {"title": "Rush Hour", "url": "u2", "type": "movie", "site": "b", "cover": None, "year": "1998"},
        ]
        merged = _merge_by_title(results)
        self.assertEqual(len(merged), 2)

    def test_year_mismatch_blocks_subtitle_merge(self):
        results = [
            {"title": "Rush", "url": "u1", "type": "movie", "site": "a", "cover": None, "year": "1991"},
            {"title": "Rush - Different Film", "url": "u2", "type": "movie", "site": "b", "cover": None, "year": "2013"},
        ]
        merged = _merge_by_title(results)
        self.assertEqual(len(merged), 2)

    def test_same_site_not_duplicated_in_sources(self):
        results = [
            {"title": "Foo", "url": "u1", "type": "movie", "site": "a", "cover": None, "year": None},
            {"title": "Foo", "url": "u2", "type": "movie", "site": "a", "cover": None, "year": None},
        ]
        merged = _merge_by_title(results)
        self.assertEqual(len(merged), 1)
        self.assertEqual(len(merged[0]["sources"]), 1)


if __name__ == "__main__":
    unittest.main()
