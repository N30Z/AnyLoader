"""
AnyLoader — Flask application entry point.

Handles app creation, request/response logging, and server startup.
All route handlers live in core/routes.py.
"""

import json
import logging
import os
import time
from pathlib import Path

from flask import Flask, g, request

# register custom levels before any module-level loggers are created
import core.log_levels as _ll  # noqa: F401 — side-effect import
from core.download_manager import cleanup_orphaned_temp_files
from core.log_levels import TMDB, COVER, SEARCH, EXTRACT
from core.routes import register_routes, start_subscription_checker

# ── logging setup ─────────────────────────────────────────────────────────────

class _ColourFormatter(logging.Formatter):
    _RESET = "\033[0m"
    _GREY = "\033[90m"
    _LEVEL_COLOURS = {
        logging.DEBUG:    "\033[90m",    # dark grey
        TMDB:             "\033[36m",    # cyan
        COVER:            "\033[35m",    # magenta
        SEARCH:           "\033[34m",    # blue
        EXTRACT:          "\033[93m",    # bright yellow
        logging.INFO:     "\033[32m",    # green
        logging.WARNING:  "\033[33m",    # yellow
        logging.ERROR:    "\033[31m",    # red
        logging.CRITICAL: "\033[1;31m",  # bold red
    }

    def format(self, record: logging.LogRecord) -> str:
        colour = self._LEVEL_COLOURS.get(record.levelno, "")
        record = logging.makeLogRecord(record.__dict__)
        record.levelname = f"{colour}{record.levelname:<8}{self._RESET}"
        record.name = f"{self._GREY}{record.name}{self._RESET}"
        return super().format(record)


def _setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_ColourFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    ))
    root = logging.getLogger()
    # LOG_LEVEL env var accepts any level name: DEBUG, TMDB, COVER, SEARCH, EXTRACT, INFO, …
    level_name = os.environ.get("LOG_LEVEL", "DEBUG").upper()
    level = logging.getLevelName(level_name)
    if not isinstance(level, int):
        level = logging.DEBUG
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    logging.getLogger("charset_normalizer").setLevel(logging.WARNING)


def _cleanup_stale_temp_files() -> None:
    prefs_path = Path("data/preferences.json")
    download_dir = Path.home() / "Downloads" / "AnyLoader"
    try:
        if prefs_path.exists():
            prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
            download_dir = Path(prefs.get("download_dir", download_dir))
    except Exception:
        pass
    cleanup_orphaned_temp_files(download_dir)


_setup_logging()
logger = logging.getLogger(__name__)

# ── app setup ─────────────────────────────────────────────────────────────────

app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
_cleanup_stale_temp_files()
register_routes(app)

_SILENT_PATHS = {"/api/queue-status"}


@app.before_request
def _before_request():
    g._start_time = time.monotonic()
    if request.path in _SILENT_PATHS:
        return
    if request.method in ("POST", "PUT", "PATCH"):
        body = request.get_data(as_text=True)
        preview = body[:200].replace("\n", " ") if body else ""
        logger.debug("→ %s %s  body=%s", request.method, request.path, preview or "(empty)")
    else:
        logger.debug("→ %s %s", request.method, request.path)


@app.after_request
def _after_request(response):
    # Allow the service worker (served from /static/js/) to control the full app scope.
    if request.path == "/static/js/sw.js":
        response.headers["Service-Worker-Allowed"] = "/"
    if request.path in _SILENT_PATHS:
        return response
    elapsed_ms = (time.monotonic() - g._start_time) * 1000
    status = response.status_code
    colour = "\033[32m" if status < 400 else "\033[31m"
    logger.debug(
        "← %s%d\033[0m %s  %.1fms",
        colour, status, request.path, elapsed_ms,
    )
    return response


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    start_subscription_checker()
    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)
