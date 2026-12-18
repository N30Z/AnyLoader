"""Update checker + update trigger for the local (single-user) mode.

* A daemon thread compares the running ``VERSION`` with the one on the repo's main branch
  (``core/routes.py`` raw file) every few hours and caches the result in
  ``data/update_status.json``.
* Starting an update never happens inside this process (the service runs unprivileged):
  :func:`request_update` drops a trigger file into ``$ANYLOADER_UPDATE_DIR/request/``.
  A root systemd path unit installed by ``install.sh`` watches it and runs
  ``anyloader-manage update-run``, which writes progress to
  ``$ANYLOADER_UPDATE_DIR/status.json``. Without that directory (manual ``python app.py``
  runs, installs predating this feature) ``can_update`` is False and the UI only informs.
* Windows installer build (``ANYLOADER_INSTALLER=1``): the latest *GitHub release* is queried
  instead (a version is only offered once its ``AnyLoader-Setup-*.exe`` asset exists).
  :func:`request_update` downloads that setup, verifies its SHA-256 and runs it silently;
  the Inno Setup package closes this process, replaces the files and restarts the app.
  Progress is written to the same ``status.json`` the UI already polls.
"""
from __future__ import annotations

import json
import logging
import os
import hashlib
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import requests

from core import paths as _paths

REPO = "N30Z/AnyLoader"
REMOTE_URL = f"https://raw.githubusercontent.com/{REPO}/main/core/routes.py"
REPO_URL = f"https://github.com/{REPO}"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_URL_PREFIX = f"https://github.com/{REPO}/releases/download/"
SETUP_ASSET_RE = re.compile(r"^AnyLoader-Setup-[\w.\-]+\.exe$")
CHECK_INTERVAL_S = 6 * 3600
RUNNING_STALE_S = 45 * 60  # a "running" update older than this is considered dead

_lock = threading.Lock()
_VERSION_RE = re.compile(r'^VERSION\s*=\s*"(\d+(?:\.\d+)*)"', re.MULTILINE)


def parse_version(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(p) for p in str(v).strip().split("."))
    except ValueError:
        return (0,)


def is_newer(latest: str | None, current: str) -> bool:
    return bool(latest) and parse_version(latest) > parse_version(current)


def _tag_to_version(tag: str) -> str:
    m = re.match(r"^v?(\d+(?:\.\d+)*)$", (tag or "").strip())
    if not m:
        raise ValueError(f"Unexpected release tag: {tag!r}")
    return m.group(1)


def fetch_latest_release(timeout: float = 10.0) -> dict:
    """Latest GitHub release that ships a Windows setup: {version, url, name, sha256}."""
    r = requests.get(RELEASE_API, timeout=timeout, headers={
        "User-Agent": "anyloader-update-check", "Accept": "application/vnd.github+json"})
    r.raise_for_status()
    data = r.json()
    version = _tag_to_version(data.get("tag_name", ""))
    assets = data.get("assets") or []
    setup = next((a for a in assets if SETUP_ASSET_RE.match(a.get("name", ""))), None)
    if not setup:
        raise ValueError("Latest release has no Windows setup asset (yet)")
    url = setup.get("browser_download_url", "")
    if not url.startswith(ASSET_URL_PREFIX):
        raise ValueError("Setup asset URL is not an official release URL")
    sha = ""
    digest = str(setup.get("digest") or "")
    if digest.startswith("sha256:"):
        sha = digest[7:].lower()
    else:
        sums = next((a for a in assets if a.get("name") == setup["name"] + ".sha256"), None)
        if sums and str(sums.get("browser_download_url", "")).startswith(ASSET_URL_PREFIX):
            txt = requests.get(sums["browser_download_url"], timeout=timeout).text
            m = re.search(r"\b([0-9a-fA-F]{64})\b", txt)
            sha = m.group(1).lower() if m else ""
    if not sha:
        raise ValueError("No SHA-256 published for the setup asset")
    return {"version": version, "url": url, "name": setup["name"], "sha256": sha}


def fetch_latest_version(timeout: float = 10.0) -> str:
    if _paths.is_installed_windows_build():
        return fetch_latest_release(timeout)["version"]
    r = requests.get(REMOTE_URL, timeout=timeout, headers={"User-Agent": "anyloader-update-check"})
    r.raise_for_status()
    m = _VERSION_RE.search(r.text)
    if not m:
        raise ValueError("VERSION constant not found in remote routes.py")
    return m.group(1)


def update_dir() -> Path | None:
    d = os.environ.get("ANYLOADER_UPDATE_DIR", "").strip()
    if d:
        return Path(d)
    if _paths.is_installed_windows_build():
        return _paths.DATA_DIR / "update"
    return None


def can_update() -> bool:
    if _paths.is_installed_windows_build():
        return True
    d = update_dir()
    return bool(d and (d / "request").is_dir() and os.access(d / "request", os.W_OK))


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_json_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def check_now(state_file: Path, current: str) -> dict:
    """Query the remote version and persist the result. Never raises."""
    result = {"checked_at": time.time(), "latest": None, "error": None}
    try:
        result["latest"] = fetch_latest_version()
    except Exception as e:  # network down, rate limit, parse error…
        result["error"] = str(e)[:200]
        logging.warning("Update check failed: %s", e)
        old = _read_json(state_file)
        result["latest"] = old.get("latest")  # keep last known answer
    with _lock:
        try:
            _write_json_atomic(state_file, result)
        except OSError as e:
            logging.warning("Could not persist update status: %s", e)
    return result


def update_progress() -> dict:
    """State of a running/finished update as reported by the root helper."""
    d = update_dir()
    st = _read_json(d / "status.json") if d else {}
    if st.get("state") in ("queued", "running") and time.time() - st.get("updated_at", 0) > RUNNING_STALE_S:
        st = {"state": "failed", "message": "Update timed out", "updated_at": st.get("updated_at", 0)}
    return {"state": st.get("state", "idle"), "message": st.get("message", ""),
            "updated_at": st.get("updated_at")}


def get_status(state_file: Path, current: str) -> dict:
    cached = _read_json(state_file)
    latest = cached.get("latest")
    return {
        "current": current,
        "latest": latest,
        "available": is_newer(latest, current),
        "checked_at": cached.get("checked_at"),
        "error": cached.get("error"),
        "can_update": can_update(),
        "repo_url": REPO_URL,
        "progress": update_progress(),
    }


# ── Windows: download + run the setup ─────────────────────────────────────────

_exit_hook = None  # set by the launcher: shuts the window/server down cleanly


def set_exit_hook(fn) -> None:
    global _exit_hook
    _exit_hook = fn


def reset_progress() -> None:
    """Called on app start: a leftover queued/running status belongs to a finished update."""
    d = update_dir()
    if d:
        try:
            (d / "status.json").unlink()
        except OSError:
            pass


def _set_status(state: str, message: str = "") -> None:
    d = update_dir()
    if d:
        try:
            _write_json_atomic(d / "status.json",
                               {"state": state, "message": message, "updated_at": time.time()})
        except OSError as e:
            logging.warning("Could not write update status: %s", e)


def _download_and_run_setup() -> None:
    try:
        _set_status("running", "Checking release…")
        rel = fetch_latest_release(timeout=15)
        target = Path(tempfile.gettempdir()) / "AnyLoader-Update"
        target.mkdir(parents=True, exist_ok=True)
        for old in target.glob("*.exe"):
            try:
                old.unlink()
            except OSError:
                pass
        setup = target / rel["name"]
        h = hashlib.sha256()
        last = 0.0
        with requests.get(rel["url"], stream=True, timeout=30) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(setup, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if time.time() - last > 1:
                        last = time.time()
                        pct = f" ({done * 100 // total}%)" if total else ""
                        _set_status("running", f"Downloading {rel['version']}{pct}")
        if h.hexdigest().lower() != rel["sha256"]:
            setup.unlink(missing_ok=True)
            raise ValueError("Checksum mismatch — download discarded")
        _set_status("running", "Installing — AnyLoader restarts automatically")
        flags = (getattr(subprocess, "DETACHED_PROCESS", 0)
                 | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
                 | getattr(subprocess, "CREATE_NO_WINDOW", 0))
        subprocess.Popen(
            [str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
            creationflags=flags, close_fds=True)
        time.sleep(1.5)
        if _exit_hook:
            _exit_hook()
        else:
            os._exit(0)
    except Exception as e:
        logging.error("Update failed: %s", e)
        _set_status("failed", str(e)[:200])


def request_update() -> tuple[bool, str]:
    """Drop the trigger file (Linux) / start the setup download (Windows). Returns (ok, message)."""
    if not can_update():
        return False, "Automatic updates are not set up (run install.sh, or update manually)"
    if update_progress()["state"] in ("queued", "running"):
        return False, "An update is already running"
    if _paths.is_installed_windows_build():
        _set_status("queued", "Starting update…")
        threading.Thread(target=_download_and_run_setup, name="win-update", daemon=True).start()
        return True, "Update requested"
    d = update_dir()
    try:
        (d / "request" / "trigger").write_text(str(int(time.time())), encoding="utf-8")
    except OSError as e:
        return False, f"Could not request update: {e}"
    return True, "Update requested"


def start_update_checker(state_file: Path, get_version, enabled=lambda: True) -> None:
    """Background loop: first check ~60 s after start, then every CHECK_INTERVAL_S."""
    def _loop():
        time.sleep(60)
        while True:
            try:
                if enabled():
                    check_now(state_file, get_version())
            except Exception as e:
                logging.error("Update checker crashed: %s", e)
            time.sleep(CHECK_INTERVAL_S)

    threading.Thread(target=_loop, name="update-checker", daemon=True).start()
