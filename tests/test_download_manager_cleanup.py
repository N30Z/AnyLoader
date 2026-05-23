import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import download_manager


class _FakeProcess:
    def __init__(self, cmd=None, **kwargs):
        self.returncode = 1
        self.stderr = iter([
            "frame=  1 fps=0 q=-0.0 size=0kB time=00:00:01.00 bitrate=0.0kbits/s\n",
            "Error: Could not write header for output file\n",
        ])
        output_path = Path(cmd[-1])
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("partial", encoding="utf-8")

    def kill(self):
        pass

    def wait(self):
        return None


class DownloadManagerCleanupTests(unittest.TestCase):
    def test_ffmpeg_cleanup_handles_permission_error(self):
        dest = Path("/tmp/anyloader-test.mp4")

        with patch("core.download_manager.subprocess.Popen", return_value=_FakeProcess(["ffmpeg", "-y", "-i", "https://example.com/test.m3u8", str(dest)])), \
             patch("pathlib.Path.unlink", side_effect=PermissionError("[WinError 32] in use")):
            with self.assertLogs("core.download_manager", level="WARNING") as captured:
                download_manager._download_m3u8_ffmpeg("test-id", "https://example.com/test.m3u8", dest)

        self.assertTrue(any("Failed to remove partial file" in msg for msg in captured.output))

    def test_ffmpeg_failure_does_not_leave_final_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            dest = Path(temp_dir) / "S01E03.mp4"
            temp_path = download_manager._temp_path_for(dest)

            with patch("core.download_manager.subprocess.Popen", side_effect=_FakeProcess):
                download_manager._download_m3u8_ffmpeg("test-id", "https://example.com/test.m3u8", dest)

            self.assertFalse(dest.exists())
            self.assertFalse(temp_path.exists())

    def test_ffmpeg_command_forces_mp4_muxer_for_temp_output(self):
        captured = {}

        class _SuccessProcess:
            def __init__(self, cmd=None, **kwargs):
                self.returncode = 0
                self.stderr = iter([])
                captured["cmd"] = cmd

            def kill(self):
                pass

            def wait(self):
                return None

        with tempfile.TemporaryDirectory() as temp_dir:
            dest = Path(temp_dir) / "S01E04.mp4"

            with patch("core.download_manager.subprocess.Popen", side_effect=lambda cmd, **kwargs: _SuccessProcess(cmd=cmd, **kwargs)), \
                 patch("core.download_manager._commit_temp_file", return_value=True) as commit_mock:
                download_manager._download_m3u8_ffmpeg("test-id", "https://example.com/test.m3u8", dest)

        self.assertIn("-f", captured["cmd"])
        self.assertEqual(captured["cmd"][captured["cmd"].index("-f") + 1], "mp4")
        self.assertTrue(commit_mock.called)

    def test_make_dest_path_sanitizes_trailing_punctuation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with download_manager._lock:
                download_manager._queue["test-id"] = {
                    "anime_title": "My Series. ",
                    "season": 1,
                    "episode": 2,
                }

            dest = download_manager._make_dest_path("test-id", {"download_dir": temp_dir})

            self.assertEqual(dest.parent.name, "My Series")
            self.assertFalse(dest.parent.name.endswith("."))
            self.assertEqual(dest.name, "S01E02.mp4")


if __name__ == "__main__":
    unittest.main()
