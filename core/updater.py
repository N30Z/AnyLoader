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
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import requests

REPO = "N30Z/AnyLoader"
REMOTE_URL = f"https://raw.githubusercontent.com/{REPO}/main/core/routes.py"
REPO_URL = f"https://github.com/{REPO}"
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


def fetch_latest_version(timeout: float = 10.0) -> str:
    r = requests.get(REMOTE_URL, timeout=timeout, headers={"User-Agent": "anyloader-update-check"})
    r.raise_for_status()
    m = _VERSION_RE.search(r.text)
    if not m:
        raise ValueError("VERSION constant not found in remote routes.py")
    return m.group(1)


def update_dir() -> Path | None:
    d = os.environ.get("ANYLOADER_UPDATE_DIR", "").strip()
    return Path(d) if d else None


def can_update() -> bool:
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


def request_update() -> tuple[bool, str]:
    """Drop the trigger file. Returns (ok, message)."""
    if not can_update():
        return False, "Automatic updates are not set up (run install.sh, or update manually)"
    if update_progress()["state"] in ("queued", "running"):
        return False, "An update is already running"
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
