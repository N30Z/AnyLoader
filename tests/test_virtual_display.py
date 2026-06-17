"""
Unit tests for core/virtual_display.py.
No real Xvfb process is started — subprocess.Popen and PATH lookups are mocked.
"""
import os
import unittest
from unittest.mock import MagicMock, patch

import core.virtual_display as virtual_display


class TestEnsureVirtualDisplay(unittest.TestCase):

    def setUp(self):
        virtual_display._xvfb_proc = None
        self._orig_display = os.environ.pop("DISPLAY", None)

    def tearDown(self):
        virtual_display._xvfb_proc = None
        if self._orig_display is not None:
            os.environ["DISPLAY"] = self._orig_display
        else:
            os.environ.pop("DISPLAY", None)

    @patch("core.virtual_display.shutil.which", return_value=None)
    def test_noop_without_xvfb_on_path(self, _mock_which):
        virtual_display.ensure_virtual_display()
        self.assertIsNone(virtual_display._xvfb_proc)
        self.assertNotIn("DISPLAY", os.environ)

    def test_noop_when_display_already_set(self):
        os.environ["DISPLAY"] = ":7"
        with patch("core.virtual_display.subprocess.Popen") as mock_popen:
            virtual_display.ensure_virtual_display()
            mock_popen.assert_not_called()
        self.assertEqual(os.environ["DISPLAY"], ":7")

    @patch("core.virtual_display.shutil.which", return_value="/usr/bin/Xvfb")
    @patch("core.virtual_display._display_socket_exists", side_effect=[False, True])
    @patch("core.virtual_display.subprocess.Popen")
    def test_starts_xvfb_and_sets_display(self, mock_popen, _mock_socket, _mock_which):
        # side_effect: first call picks a free display num (none in use),
        # second call is the post-launch readiness check (already up).
        mock_popen.return_value = MagicMock()
        virtual_display.ensure_virtual_display()
        mock_popen.assert_called_once()
        cmd = mock_popen.call_args[0][0]
        self.assertEqual(cmd[0], "Xvfb")
        self.assertIn("DISPLAY", os.environ)
        self.assertTrue(os.environ["DISPLAY"].startswith(":"))

    @patch("core.virtual_display.shutil.which", return_value="/usr/bin/Xvfb")
    @patch("core.virtual_display._display_socket_exists", side_effect=[False, True])
    @patch("core.virtual_display.subprocess.Popen")
    def test_second_call_does_not_start_another_xvfb(self, mock_popen, _mock_socket, _mock_which):
        mock_popen.return_value = MagicMock()
        virtual_display.ensure_virtual_display()
        os.environ.pop("DISPLAY", None)  # simulate it staying unset for this check
        virtual_display.ensure_virtual_display()
        mock_popen.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
