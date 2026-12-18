"""Central location of the app/data directories.

* ``APP_ROOT``  – directory holding core/, sites/, extractors/, web/ (read-only code).
* ``DATA_DIR``  – writable state (preferences, queue, logs …). Defaults to ``APP_ROOT/data``;
  the Windows installer sets ``ANYLOADER_DATA_DIR`` to ``%APPDATA%\\AnyLoader\\data`` so
  updates/reinstalls never touch user data.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
IS_WINDOWS = os.name == "nt"


def _data_dir() -> Path:
    env = os.environ.get("ANYLOADER_DATA_DIR", "").strip()
    return Path(env) if env else APP_ROOT / "data"


DATA_DIR = _data_dir()


def hide_subprocess_windows() -> None:
    """Windows GUI builds: stop ffmpeg/yt-dlp/etc. from flashing console windows.

    Patches ``subprocess.Popen`` so every child gets CREATE_NO_WINDOW unless the caller
    set its own creationflags. No-op on other platforms and when already applied.
    """
    if not IS_WINDOWS or getattr(subprocess.Popen, "_al_hidden", False):
        return
    orig = subprocess.Popen

    class _HiddenPopen(orig):  # type: ignore[misc, valid-type]
        _al_hidden = True

        def __init__(self, *a, **kw):
            kw["creationflags"] = kw.get("creationflags", 0) | subprocess.CREATE_NO_WINDOW
            super().__init__(*a, **kw)

    subprocess.Popen = _HiddenPopen  # type: ignore[misc]


def is_installed_windows_build() -> bool:
    """True when running from the Windows installer (launcher sets ANYLOADER_INSTALLER=1)."""
    return IS_WINDOWS and os.environ.get("ANYLOADER_INSTALLER") == "1"
