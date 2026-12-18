"""
AnyLoader — Flask application entry point.

Handles app creation, request/response logging, and server startup.
All route handlers live in core/routes.py.
"""

import json
import logging
import os
import secrets
import sys
import time
from datetime import timedelta
from pathlib import Path

from flask import Flask, g, request

# register custom levels before any module-level loggers are created
import core.log_levels as _ll  # noqa: F401 — side-effect import
from core.paths import DATA_DIR, hide_subprocess_windows
from core.download_manager import cleanup_orphaned_temp_files
from core.log_levels import TMDB, COVER, SEARCH, EXTRACT, HELPER
from core.routes import register_routes, start_subscription_checker, start_update_checker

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
        HELPER:           "\033[96m",    # bright cyan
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


def _read_log_level_from_file() -> str:
    """Read level from data/log_levels.json; returns empty string if unreadable."""
    try:
        p = DATA_DIR / "log_levels.json"
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            return str(data.get("level", "")).upper()
    except Exception:
        pass
    return ""


def _setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_ColourFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    ))
    root = logging.getLogger()
    # LOG_LEVEL env var takes priority; falls back to data/log_levels.json, then DEBUG
    level_name = os.environ.get("LOG_LEVEL", "").upper() or _read_log_level_from_file() or "DEBUG"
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
    prefs_path = DATA_DIR / "preferences.json"
    download_dir = Path.home() / "Downloads" / "AnyLoader"
    try:
        if prefs_path.exists():
            prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
            download_dir = Path(prefs.get("download_dir", download_dir))
    except Exception:
        pass
    cleanup_orphaned_temp_files(download_dir)
    # Remove any HLS remux temp files left behind by a crashed server-mode
    # direct-download request.
    for f in (DATA_DIR / "tmp").glob("*.mp4"):
        try:
            f.unlink()
        except OSError:
            pass
    # Remove staged direct-download files left behind in per-user temp dirs
    # by a crashed server-mode request (normally cleaned up on fetch or TTL).
    for f in (DATA_DIR / "users").glob("*/tmp/*"):
        try:
            f.unlink()
        except OSError:
            pass


hide_subprocess_windows()
_setup_logging()
logger = logging.getLogger(__name__)

# ── server mode detection (from CLI args or env var) ──────────────────────────

_SERVER_MODE = (
    "--serv" in sys.argv
    or os.environ.get("ANYLOADER_SERVER_MODE", "").lower() in ("1", "true", "yes")
)

# ── app setup ─────────────────────────────────────────────────────────────────

app = Flask(__name__, template_folder="web/templates", static_folder="web/static")
app.config["SERVER_MODE"] = _SERVER_MODE

if _SERVER_MODE:
    _secret_key_file = DATA_DIR / ".secret_key"
    try:
        if _secret_key_file.exists():
            app.secret_key = _secret_key_file.read_bytes()
        else:
            _sk = secrets.token_bytes(32)
            _secret_key_file.parent.mkdir(parents=True, exist_ok=True)
            _secret_key_file.write_bytes(_sk)
            app.secret_key = _sk
    except Exception:
        app.secret_key = secrets.token_bytes(32)
    app.permanent_session_lifetime = timedelta(days=7)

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


# ── CLI: account management ───────────────────────────────────────────────────

def _cli_set_password(username: str, password: str | None, admin: bool | None) -> None:
    """Create a user or change an existing user's password (and admin flag).

    Used to bootstrap the first admin in server mode (no account is auto-seeded)
    or to reset a forgotten password without editing data/users.json by hand.
    """
    import re
    from datetime import datetime
    from getpass import getpass

    from werkzeug.security import generate_password_hash

    from core.routes import _load_users, _save_users, _user_dir

    username = (username or "admin").strip()
    if not re.match(r"^[a-zA-Z0-9_\-\.]+$", username):
        sys.exit("Error: username may only contain letters, numbers, and _ - .")

    if not password:
        password = getpass(f"New password for '{username}': ")
        if password != getpass("Confirm password: "):
            sys.exit("Error: passwords do not match.")
    if len(password) < 6:
        sys.exit("Error: password must be at least 6 characters.")

    users = _load_users()
    existing = next((u for u in users if u["username"] == username), None)
    if existing:
        existing["password_hash"] = generate_password_hash(password)
        if admin is not None:
            existing["is_admin"] = admin
        is_admin, action = existing.get("is_admin", False), "Updated password for"
    else:
        is_admin = True if admin is None else admin  # new accounts default to admin
        users.append({
            "username": username,
            "password_hash": generate_password_hash(password),
            "is_admin": is_admin,
            "created_at": datetime.now().isoformat(),
        })
        action = "Created"
    _save_users(users)
    _user_dir(username).mkdir(parents=True, exist_ok=True)
    print(f"{action} user '{username}' (admin={is_admin}). Start the server with --serv to log in.")


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AnyLoader web server")
    sub = parser.add_subparsers(dest="command")
    pw = sub.add_parser(
        "set-password",
        help="Create or reset a user's password (bootstrap/reset the admin account)",
    )
    pw.add_argument("username", nargs="?", default="admin",
                    help="Account name (default: admin)")
    pw.add_argument("-p", "--password", default=None,
                    help="New password (omit to be prompted securely, without echo)")
    admin_grp = pw.add_mutually_exclusive_group()
    admin_grp.add_argument("--admin", dest="admin", action="store_true", default=None,
                           help="Grant admin rights (the default for new accounts)")
    admin_grp.add_argument("--no-admin", dest="admin", action="store_false", default=None,
                           help="Revoke admin rights")

    parser.add_argument("--host",  default="0.0.0.0")
    parser.add_argument("--port",  type=int, default=5000)
    parser.add_argument("--cert",  default=os.environ.get("SSL_CERT"), metavar="cert.pem",
                        help="TLS certificate file (enables HTTPS, required for PWA on Android)")
    parser.add_argument("--key",   default=os.environ.get("SSL_KEY"),  metavar="key.pem",
                        help="TLS private key file")
    parser.add_argument("--debug", action="store_true", default=False)
    parser.add_argument("--serv", action="store_true", default=False,
                        help="Enable Server Mode (multi-user login, per-user data, direct downloads)")
    args = parser.parse_args()

    if args.command == "set-password":
        _cli_set_password(args.username, args.password, args.admin)
        sys.exit(0)

    ssl_context = None
    scheme = "http"
    if args.cert and args.key:
        ssl_context = (args.cert, args.key)
        scheme = "https"
    elif args.cert or args.key:
        parser.error("--cert and --key must both be provided to enable HTTPS")

    start_subscription_checker()
    start_update_checker()
    from core.download_manager import start_hls_stage_cleanup
    start_hls_stage_cleanup()
    if _SERVER_MODE:
        from core.download_manager import start_direct_download_cleanup
        start_direct_download_cleanup()

    logger.info("Starting AnyLoader on %s://%s:%d", scheme, args.host, args.port)
    if ssl_context is None:
        logger.warning(
            "Running over plain HTTP — PWA install (Add to Home Screen as app) "
            "requires HTTPS. Generate a local cert with mkcert and pass --cert / --key."
        )

    app.run(
        host=args.host,
        port=args.port,
        debug=args.debug,
        threaded=True,
        ssl_context=ssl_context,
    )
