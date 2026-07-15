import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import module_loader


_FAKE_SITE = '''
NAME = "fakesite.test"
BASE_URL = "https://fakesite.test"

def search(query):
    return []

def get_links(url):
    return []
'''

_BROKEN_SITE = '''
raise RuntimeError("boom")
'''

_INCOMPLETE_SITE = '''
NAME = "incomplete.test"
BASE_URL = "https://incomplete.test"
# missing search()/get_links() — must be skipped
'''

_FAKE_EXTRACTOR = '''
DOMAINS = ["fakehoster.test", "www.fakehoster2.test"]

def extract(url):
    return "https://direct.example.com/video.mp4"
'''

_FAKE_SITE_WITH_MIRRORS = '''
NAME = "mirroredsite.test"
BASE_URL = "https://mirroredsite.test"
MIRROR_DOMAINS = ["mirroredsite-alt.test", "192.0.2.1"]

def search(query):
    return []

def get_links(url):
    return []
'''


class ModuleLoaderTests(unittest.TestCase):
    def setUp(self):
        module_loader.reload_modules()

    def tearDown(self):
        module_loader.reload_modules()

    def _write(self, directory: Path, filename: str, content: str):
        (directory / filename).write_text(content, encoding="utf-8")

    def test_loads_valid_site_module_keyed_by_name(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(sites_dir), "fakesite.py", _FAKE_SITE)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                modules = module_loader.get_all_site_modules()
                self.assertEqual(len(modules), 1)
                self.assertEqual(modules[0].NAME, "fakesite.test")
                self.assertIsNotNone(module_loader.get_site_module("fakesite.test"))
                self.assertIsNone(module_loader.get_site_module("nonexistent"))

    def test_skips_broken_module_without_raising(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(sites_dir), "broken.py", _BROKEN_SITE)
            self._write(Path(sites_dir), "fakesite.py", _FAKE_SITE)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                modules = module_loader.get_all_site_modules()
                self.assertEqual(len(modules), 1)
                self.assertEqual(modules[0].NAME, "fakesite.test")

    def test_skips_module_missing_required_attrs(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(sites_dir), "incomplete.py", _INCOMPLETE_SITE)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                self.assertEqual(module_loader.get_all_site_modules(), [])

    def test_skips_files_starting_with_underscore(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(sites_dir), "_template.py", _FAKE_SITE)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                self.assertEqual(module_loader.get_all_site_modules(), [])

    def test_get_site_module_for_url_matches_by_netloc(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(sites_dir), "fakesite.py", _FAKE_SITE)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                module = module_loader.get_site_module_for_url("https://fakesite.test/show/123")
                self.assertIsNotNone(module)
                self.assertEqual(module.NAME, "fakesite.test")
                self.assertIsNone(module_loader.get_site_module_for_url("https://unrelated.test/x"))

    def test_get_site_module_for_url_matches_mirror_domains(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(sites_dir), "mirroredsite.py", _FAKE_SITE_WITH_MIRRORS)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                # primary BASE_URL still matches
                primary = module_loader.get_site_module_for_url("https://mirroredsite.test/x")
                self.assertIsNotNone(primary)
                self.assertEqual(primary.NAME, "mirroredsite.test")
                # a domain-name mirror matches
                mirror = module_loader.get_site_module_for_url("https://mirroredsite-alt.test/x")
                self.assertIsNotNone(mirror)
                self.assertEqual(mirror.NAME, "mirroredsite.test")
                # a bare-IP mirror matches
                ip_mirror = module_loader.get_site_module_for_url("http://192.0.2.1/x")
                self.assertIsNotNone(ip_mirror)
                self.assertEqual(ip_mirror.NAME, "mirroredsite.test")
                # an unrelated domain still doesn't match
                self.assertIsNone(module_loader.get_site_module_for_url("https://unrelated.test/x"))

    def test_extractor_lookup_strips_www_and_keys_each_domain(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(extractors_dir), "fakehoster.py", _FAKE_EXTRACTOR)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                self.assertIsNotNone(module_loader.get_extractor_for_url("https://fakehoster.test/e/abc"))
                # "www." in DOMAINS should also be normalized so the bare domain matches
                self.assertIsNotNone(module_loader.get_extractor_for_url("https://fakehoster2.test/e/abc"))
                self.assertIsNotNone(module_loader.get_extractor_for_url("https://www.fakehoster2.test/e/abc"))
                self.assertIsNone(module_loader.get_extractor_for_url("https://other.test/e/abc"))

    def test_has_extractor_for_name_substring_match(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            self._write(Path(extractors_dir), "fakehoster.py", _FAKE_EXTRACTOR)
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                self.assertTrue(module_loader.has_extractor_for_name("fakehoster"))
                self.assertFalse(module_loader.has_extractor_for_name("totallyunknown"))
                self.assertFalse(module_loader.has_extractor_for_name(""))
                self.assertFalse(module_loader.has_extractor_for_name("   "))

    def test_reload_modules_clears_cache(self):
        with tempfile.TemporaryDirectory() as sites_dir, tempfile.TemporaryDirectory() as extractors_dir:
            with patch.object(module_loader, "_SITES_DIR", Path(sites_dir)), \
                 patch.object(module_loader, "_EXTRACTORS_DIR", Path(extractors_dir)):
                module_loader.reload_modules()
                self.assertEqual(module_loader.get_all_site_modules(), [])

                self._write(Path(sites_dir), "fakesite.py", _FAKE_SITE)
                # without reload, the (empty) cache should still be served
                self.assertEqual(module_loader.get_all_site_modules(), [])

                module_loader.reload_modules()
                self.assertEqual(len(module_loader.get_all_site_modules()), 1)


class LogUnknownProviderTests(unittest.TestCase):
    def test_logs_new_domain_with_count_and_links(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            unknown_file = Path(temp_dir) / "data" / "unknown_providers.json"
            with patch.object(module_loader, "_UNKNOWN_FILE", unknown_file):
                module_loader.log_unknown_provider("https://www.newhoster.test/e/abc")
                data = json.loads(unknown_file.read_text(encoding="utf-8"))
                self.assertEqual(data["newhoster.test"]["count"], 1)
                self.assertEqual(data["newhoster.test"]["links"], ["https://www.newhoster.test/e/abc"])

    def test_increments_count_and_dedupes_links(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            unknown_file = Path(temp_dir) / "data" / "unknown_providers.json"
            with patch.object(module_loader, "_UNKNOWN_FILE", unknown_file):
                module_loader.log_unknown_provider("https://newhoster.test/e/abc")
                module_loader.log_unknown_provider("https://newhoster.test/e/abc")
                module_loader.log_unknown_provider("https://newhoster.test/e/def")
                data = json.loads(unknown_file.read_text(encoding="utf-8"))
                self.assertEqual(data["newhoster.test"]["count"], 3)
                self.assertEqual(
                    sorted(data["newhoster.test"]["links"]),
                    ["https://newhoster.test/e/abc", "https://newhoster.test/e/def"],
                )

    def test_migrates_legacy_int_only_entry(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            unknown_file = Path(temp_dir) / "unknown_providers.json"
            unknown_file.write_text(json.dumps({"legacy.test": 5}), encoding="utf-8")
            with patch.object(module_loader, "_UNKNOWN_FILE", unknown_file):
                module_loader.log_unknown_provider("https://legacy.test/x")
                data = json.loads(unknown_file.read_text(encoding="utf-8"))
                self.assertEqual(data["legacy.test"]["count"], 6)
                self.assertEqual(data["legacy.test"]["links"], ["https://legacy.test/x"])

    def test_ignores_url_with_no_domain(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            unknown_file = Path(temp_dir) / "unknown_providers.json"
            with patch.object(module_loader, "_UNKNOWN_FILE", unknown_file):
                module_loader.log_unknown_provider("not-a-url")
                self.assertFalse(unknown_file.exists())


if __name__ == "__main__":
    unittest.main()
