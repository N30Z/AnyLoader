"""AnyLoader for Windows — desktop launcher.

Starts the Flask app on 127.0.0.1 in a background thread and shows the V3 UI in a native
window (pywebview / Edge WebView2). Closing the window hides it to the tray so downloads and
subscriptions keep running; "Beenden" in the tray menu quits for real.

Layout when installed (see windows/installer.iss)::

    <install>\\AnyLoader.exe      this launcher (PyInstaller onedir)
    <install>\\app\\               app.py, core/, sites/, extractors/, web/  (plain files)
    <install>\\ffmpeg.exe
    %APPDATA%\\AnyLoader\\data     all user data (survives updates/uninstall)

Run from a checkout for development:  python windows\\launcher.py
"""
from __future__ import annotations

import ctypes
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
INSTALL_DIR = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
APP_DIR = INSTALL_DIR / "app" if FROZEN else INSTALL_DIR.parent
DATA_DIR = Path(os.environ.get("ANYLOADER_DATA_DIR") or
                (Path(os.environ.get("APPDATA", Path.home())) / "AnyLoader" / "data"))
PREFERRED_PORT = 5000
HOST = "127.0.0.1"
TITLE = "AnyLoader"

# ── environment must be ready before the app modules are imported ─────────────
DATA_DIR.mkdir(parents=True, exist_ok=True)
os.environ["ANYLOADER_DATA_DIR"] = str(DATA_DIR)
if FROZEN:
    os.environ["ANYLOADER_INSTALLER"] = "1"
os.environ["PATH"] = str(INSTALL_DIR) + os.pathsep + os.environ.get("PATH", "")
sys.path.insert(0, str(APP_DIR))
os.chdir(APP_DIR)

if sys.stdout is None or sys.stderr is None or FROZEN:  # windowed exe has no console
    _log = open(DATA_DIR / "anyloader.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log

_quitting = threading.Event()
_window = None
_tray = None
_server = None
_port = PREFERRED_PORT


# ── helpers ───────────────────────────────────────────────────────────────────

def _msgbox(text: str, flags: int = 0x40) -> int:
    if os.name != "nt":
        print(text)
        return 1
    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags | 0x10000)


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex((HOST, port)) != 0


def _pick_port() -> int:
    for p in range(PREFERRED_PORT, PREFERRED_PORT + 20):
        if _port_free(p):
            return p
    raise RuntimeError("No free port in 5000-5019")


def _port_file() -> Path:
    return DATA_DIR / ".port"


def _single_instance() -> bool:
    """False if another launcher already runs (it is asked to show its window)."""
    if os.name != "nt":
        return True
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\AnyLoaderDesktopLauncher")
    if ctypes.windll.kernel32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return True
    try:
        port = int(_port_file().read_text().strip())
        urllib.request.urlopen(urllib.request.Request(
            f"http://{HOST}:{port}/__launcher/show", data=b"", method="POST"), timeout=3).read()
    except Exception:
        pass
    return False


def _active_downloads() -> int:
    try:
        with urllib.request.urlopen(f"http://{HOST}:{_port}/api/queue-status", timeout=2) as r:
            data = json.loads(r.read())
        return len((data.get("queue") or {}).get("active") or [])
    except Exception:
        return 0


# ── window / tray ─────────────────────────────────────────────────────────────

def show_window() -> None:
    if _window is not None:
        try:
            _window.show()
            _window.restore()
        except Exception:
            pass


def quit_app(force: bool = False) -> None:
    if _quitting.is_set():
        return
    if not force:
        n = _active_downloads()
        if n and _msgbox(f"{n} Download(s) laufen noch und werden abgebrochen.\n\nTrotzdem beenden?",
                         0x24) != 6:  # YESNO | QUESTION, 6 = Yes
            return
    _quitting.set()
    try:
        if _tray:
            _tray.stop()
    except Exception:
        pass
    try:
        if _window:
            _window.destroy()
    except Exception:
        pass
    threading.Timer(3.0, lambda: os._exit(0)).start()  # never hang on shutdown


def _start_tray() -> None:
    global _tray
    try:
        import pystray
        from PIL import Image
        icon_path = APP_DIR / "web" / "templates" / "favicon.ico"
        img = (Image.open(icon_path) if icon_path.exists()
               else Image.new("RGBA", (64, 64), (90, 160, 90, 255)))
        menu = pystray.Menu(
            pystray.MenuItem("AnyLoader öffnen", lambda: show_window(), default=True),
            pystray.MenuItem("Beenden", lambda: quit_app()),
        )
        _tray = pystray.Icon("AnyLoader", img, TITLE, menu)
        _tray.run_detached()
    except Exception as e:
        print(f"[launcher] tray unavailable: {e}")
        _tray = None


def _on_closing():
    """Hide to tray instead of closing (returning False cancels the close)."""
    if _quitting.is_set() or _tray is None:
        return True
    _window.hide()
    return False


# ── server ────────────────────────────────────────────────────────────────────

def _start_server():
    global _server
    import app as anyloader_app  # noqa: E402  (app.py from APP_DIR)
    from core import updater
    from werkzeug.serving import make_server

    flask_app = anyloader_app.app

    @flask_app.route("/__launcher/show", methods=["POST"])
    def _show():  # a second launcher asks us to come to the front
        from flask import request
        if request.remote_addr not in ("127.0.0.1", "::1"):
            return "", 403
        show_window()
        return "", 204

    updater.set_exit_hook(lambda: quit_app(force=True))
    updater.reset_progress()
    anyloader_app.start_subscription_checker()
    anyloader_app.start_update_checker()
    from core.download_manager import start_hls_stage_cleanup
    start_hls_stage_cleanup()

    _server = make_server(HOST, _port, flask_app, threaded=True)
    _port_file().write_text(str(_port))
    threading.Thread(target=_server.serve_forever, name="flask", daemon=True).start()


def _wait_ready(timeout: float = 30) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://{HOST}:{_port}/api/info", timeout=2).read()
            return True
        except Exception:
            time.sleep(0.3)
    return False


def _ensure_camoufox() -> None:
    """Fetch the Camoufox browser (s.to / playmogo) in the background on first run."""
    try:
        try:
            from camoufox.pkgman import CamoufoxFetcher
        except ImportError:
            return
        marker = DATA_DIR / ".camoufox_ok"
        if marker.exists():
            return
        print("[launcher] fetching Camoufox browser …")
        CamoufoxFetcher().install()
        marker.write_text("1")
    except Exception as e:
        print(f"[launcher] Camoufox fetch failed (retries next start): {e}")


def _ensure_webview2() -> bool:
    if os.name != "nt":
        return True
    try:
        import winreg
        for root, sub in (
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
        ):
            try:
                winreg.CloseKey(winreg.OpenKey(root, sub))
                return True
            except OSError:
                continue
    except Exception:
        return True
    return False


def main() -> int:
    global _window, _port
    if not _single_instance():
        return 0
    _port = _pick_port()
    try:
        _start_server()
    except Exception as e:
        _msgbox(f"AnyLoader konnte nicht gestartet werden:\n{e}\n\nDetails: {DATA_DIR / 'anyloader.log'}", 0x10)
        return 1
    if not _wait_ready():
        _msgbox("AnyLoader antwortet nicht. Siehe anyloader.log im Datenordner.", 0x10)
        return 1
    threading.Thread(target=_ensure_camoufox, daemon=True).start()

    url = f"http://{HOST}:{_port}/"
    try:
        import webview
    except ImportError:
        import webbrowser
        webbrowser.open(url)
        threading.Event().wait()
        return 0
    if not _ensure_webview2():
        _msgbox("Die Microsoft Edge WebView2-Runtime fehlt. Bitte AnyLoader neu installieren "
                "oder die Runtime von microsoft.com/edge/webview2 installieren.", 0x10)
        return 1

    webview.settings["ALLOW_DOWNLOADS"] = True
    _window = webview.create_window(TITLE, url, width=1360, height=860, min_size=(420, 600))
    _window.events.closing += _on_closing
    _start_tray()
    try:
        webview.start(private_mode=False, storage_path=str(DATA_DIR / "webview"))
    except Exception as e:  # no usable webview backend: fall back to the default browser
        print(f"[launcher] webview unavailable ({e}); opening browser")
        import webbrowser
        webbrowser.open(url)
        _quitting.wait()
        return 0
    # window destroyed (quit or no tray)
    quit_app(force=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
