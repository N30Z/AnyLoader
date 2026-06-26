import unittest

from core import routes


class ProgressIsFinishedTestCase(unittest.TestCase):
    def test_none_is_not_finished(self):
        self.assertFalse(routes._progress_is_finished(None))

    def test_empty_dict_is_not_finished(self):
        self.assertFalse(routes._progress_is_finished({}))

    def test_within_credits_window_is_finished(self):
        entry = {"current_time": 1380, "duration": 1400, "percentage": 98.5}
        self.assertTrue(routes._progress_is_finished(entry))

    def test_exactly_sixty_seconds_remaining_is_finished(self):
        entry = {"current_time": 1340, "duration": 1400, "percentage": 95.7}
        self.assertTrue(routes._progress_is_finished(entry))

    def test_more_than_sixty_seconds_remaining_is_not_finished(self):
        entry = {"current_time": 1339, "duration": 1400, "percentage": 95.6}
        self.assertFalse(routes._progress_is_finished(entry))

    def test_zero_percentage_is_not_finished(self):
        # current_time == duration but percentage wasn't computed (duration
        # missing client-side at the time of the save) shouldn't count.
        entry = {"current_time": 1400, "duration": 1400, "percentage": 0}
        self.assertFalse(routes._progress_is_finished(entry))

    def test_zero_duration_is_not_finished(self):
        entry = {"current_time": 5, "duration": 0, "percentage": 0}
        self.assertFalse(routes._progress_is_finished(entry))


class IsWatchedTestCase(unittest.TestCase):
    def setUp(self):
        self.progress = {
            "local/path/S01E01.mp4": {"current_time": 1390, "duration": 1400, "percentage": 99.3},
            "https://hoster.example/ep1": {"current_time": 30, "duration": 1400, "percentage": 2.1},
        }

    def test_matches_on_local_path(self):
        self.assertTrue(routes._is_watched(self.progress, "local/path/S01E01.mp4", None))

    def test_matches_on_any_candidate_key(self):
        self.assertTrue(routes._is_watched(self.progress, None, "https://other/mirror", "local/path/S01E01.mp4"))

    def test_no_match_is_not_watched(self):
        self.assertFalse(routes._is_watched(self.progress, "https://hoster.example/ep1", None))

    def test_unknown_keys_are_not_watched(self):
        self.assertFalse(routes._is_watched(self.progress, "nonexistent", None))

    def test_ignores_none_and_falsy_candidate_keys(self):
        self.assertFalse(routes._is_watched(self.progress, None, "", None))


if __name__ == "__main__":
    unittest.main()
