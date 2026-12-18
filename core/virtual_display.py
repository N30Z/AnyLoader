"""
virtual_display.py — provides a usable X DISPLAY for Camoufox on headless servers.

sites/sto_resolve.py and extractors/playmogo_resolve.py launch Camoufox with
headless=False so the Cloudflare Turnstile checkbox actually renders and can be
clicked. On a server with no X server this fails outright ("no DISPLAY
environment variable specified").

Camoufox's own headless="virtual" mode would start Xvfb automatically, but it
hardcodes the virtual screen to 1x1x24 (github.com/daijro/camoufox/issues/458),
which breaks the bounding-box-based mouse clicks both modules rely on. Instead,
we start our own Xvfb with a real screen size and point Camoufox at it via
DISPLAY, still using headless=False.

If DISPLAY is already set (a real X server, or an Xvfb started by the host
environment, e.g. `xvfb-run`), this is a no-op.
"""

from __future__ import annotations

import atexit
import logging
import os
import shutil
import subprocess
import threading
import time

logger = logging.getLogger(__name__)

_SCREEN_SIZE = "1280x720x24"
_STARTUP_TIMEOUT_S = 10

_lock = threading.Lock()
_xvfb_proc: subprocess.Popen | None = None


def _display_socket_exists(num: int) -> bool:
    return os.path.exists(f"/tmp/.X11-unix/X{num}")


def _pick_free_display_num() -> int:
    num = 99
    while _display_socket_exists(num) and num < 199:
        num += 1
    return num


def ensure_virtual_display() -> None:
    """Ensure os.environ["DISPLAY"] points at a usable X server.

    Shared across all Camoufox-using modules in this process — the first
    caller starts a single private Xvfb instance that lives for the process
    lifetime; later callers (and later Camoufox launches) reuse it.
    """
    global _xvfb_proc
    if os.name == "nt":  # Windows has a real desktop, no Xvfb needed
        return
    with _lock:
        if os.environ.get("DISPLAY"):
            return
        if _xvfb_proc is not None:
            return
        if not shutil.which("Xvfb"):
            logger.warning(
                "[virtual_display] No DISPLAY set and Xvfb not found on PATH — "
                "Camoufox will fail to launch with headless=False. Install Xvfb "
                "(e.g. `apt install xvfb`) on headless servers."
            )
            return

        display_num = _pick_free_display_num()
        display = f":{display_num}"
        logger.info("[virtual_display] Starting Xvfb on %s (%s) ...", display, _SCREEN_SIZE)
        _xvfb_proc = subprocess.Popen(
            ["Xvfb", display, "-screen", "0", _SCREEN_SIZE, "-nolisten", "tcp"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        atexit.register(_shutdown)

        deadline = time.time() + _STARTUP_TIMEOUT_S
        ready = _display_socket_exists(display_num)
        while not ready and time.time() < deadline:
            time.sleep(0.1)
            ready = _display_socket_exists(display_num)
        if not ready:
            logger.warning(
                "[virtual_display] Xvfb did not report ready within %ds — "
                "proceeding anyway", _STARTUP_TIMEOUT_S,
            )

        os.environ["DISPLAY"] = display
        logger.info("[virtual_display] DISPLAY=%s ready", display)


def _shutdown() -> None:
    global _xvfb_proc
    proc, _xvfb_proc = _xvfb_proc, None
    if proc is None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
