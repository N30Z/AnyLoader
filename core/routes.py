"""
All HTTP route handlers for AnyLoader.

Call register_routes(app) from app.py to attach them to the Flask app.
Endpoint names are unqualified (no blueprint prefix) so Jinja url_for()
calls in templates work without modification.
"""

import base64
import binascii
import copy
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import uuid
from datetime import datetime
from functools import wraps
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from flask import Response, abort, jsonify, make_response, redirect, render_template, request, send_file, send_from_directory, session, stream_with_context, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from core import download_manager, search_manager
from core.cover_downloader import download_cover, get_cover_url
from core.log_levels import HELPER
from core.module_loader import get_all_site_modules, get_extractor_for_url, get_site_module_for_url, reload_modules
import sites.aniworld as _site_aniworld
import sites.s_to as _site_sto
import sites.movie4k as _site_movie4k
import sites.filmpalast as _site_filmpalast
try:
    import sites.kinoger as _site_kinoger
except ImportError:
    _site_kinoger = None
try:
    import sites.megakino as _site_megakino
except ImportError:
    _site_megakino = None
try:
    import sites.moflix as _site_moflix
except ImportError:
    _site_moflix = None

logger = logging.getLogger(__name__)

try:
    from core import push as _push
except Exception as e:
    logger.warning("Optional push module not available: %s", e)
    _push = None

# ── constants ─────────────────────────────────────────────────────────────────

VERSION = "1.20.0"

# Cache-busting token for static assets (?v=...). Computed once at import so the
# browser can cache the ~330 KB of JSX between page loads within a server run;
# it changes on restart (i.e. per deploy), which is the intended behaviour.
STATIC_VERSION = f"{VERSION}-{int(time.time())}"

from core import updater as _updater  # noqa: E402

from core import paths as _paths  # noqa: E402

_APP_ROOT = _paths.APP_ROOT
DATA_DIR = _paths.DATA_DIR
PREFS_FILE = DATA_DIR / "preferences.json"
PROGRESS_FILE = DATA_DIR / "watch_progress.json"
SUBS_FILE = DATA_DIR / "subscriptions.json"
FAVS_FILE = DATA_DIR / "favourites.json"
NOTIFS_FILE = DATA_DIR / "notifications.json"
USERS_FILE = DATA_DIR / "users.json"
USERS_DIR = DATA_DIR / "users"

# Long-lived (non-session) cookie used to tell apart browsers/devices a user
# has logged in from, for the admin Users stats panel — see _touch_user_activity.
DEVICE_COOKIE = "al_device"
DEVICE_COOKIE_MAX_AGE = 10 * 365 * 24 * 3600
# Episode tree cache — global (not per-user): the scraped content for a given
# series_url is identical regardless of who's asking, so it's keyed only by
# series_url and shared across subscriptions, favourites, downloaded series,
# and every server-mode user.
EPISODE_CACHE_FILE = DATA_DIR / "episode_cache.json"

# Max persisted notifications per user — older entries are dropped.
_MAX_NOTIFICATIONS = 200

# Set by register_routes() — controls auth enforcement and per-user data.
_SERVER_MODE = False

_VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".webm", ".ts", ".m4v", ".mov"}
_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

_M3U8_URI_ATTR_RE = re.compile(r'URI="([^"]+)"')

# How long a signed /api/helper/stream-proxy URL stays valid, in seconds —
# long enough to cover a full-episode HLS remux.
_HELPER_PROXY_TTL = 6 * 3600

# Bytes to buffer from /api/helper/stream-remux's ffmpeg before committing to
# a 200 response — large enough that an empty_moov-only header (a few KB)
# from a failed input fetch is distinguished from real stream data.
_HELPER_REMUX_PROBE_BYTES = 65536

# Cap on the helper.log uploaded by /api/helper/log — mirrors the Helper's
# own per-file rotation size (helper/internal/logging/logfile.go's
# DefaultMaxBytes), so a single upload can never exceed one log rotation.
_HELPER_LOG_MAX_BYTES = 5 * 1024 * 1024

# ── AniSkip — in-process caches for MAL-ID and skip-time lookups ──────────────
# MAL IDs are looked up once via AniList GraphQL and cached for 24 h; skip-time
# results from api.aniskip.com are cached per (malId, episode) for 6 h so that
# replaying an episode doesn't hit the external API again.
_ANISKIP_MAL_TTL    = 86400          # 24 h
_ANISKIP_RESULT_TTL = 6 * 3600       # 6 h
_aniskip_lock       = threading.Lock()
_aniskip_mal_cache: dict[str, tuple[int | None, float]] = {}   # title  → (malId, exp)
_aniskip_result_cache: dict[str, tuple[dict, float]]    = {}   # "id:ep" → (result, exp)
_aniskip_session    = requests.Session()

HELPER_PROXY_KEY_FILE = DATA_DIR / ".helper_proxy_key"
_helper_proxy_key: bytes | None = None


def _helper_proxy_secret() -> bytes:
    """Lazily load (or create) the HMAC key used to sign /api/helper/stream-proxy
    URLs. Independent of the Flask session secret so it works in single-user
    mode too, where app.secret_key isn't set."""
    global _helper_proxy_key
    if _helper_proxy_key is not None:
        return _helper_proxy_key
    try:
        if HELPER_PROXY_KEY_FILE.exists():
            _helper_proxy_key = HELPER_PROXY_KEY_FILE.read_bytes()
        else:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            _helper_proxy_key = secrets.token_bytes(32)
            HELPER_PROXY_KEY_FILE.write_bytes(_helper_proxy_key)
    except OSError:
        _helper_proxy_key = secrets.token_bytes(32)
    return _helper_proxy_key


def _sign_helper_proxy(url: str, exp: int) -> str:
    return hmac.new(_helper_proxy_secret(), f"{url}|{exp}".encode(), hashlib.sha256).hexdigest()


def _helper_proxy_url(url: str, exp: int, is_segment: bool = False) -> str:
    """Build a signed, unauthenticated /api/helper/stream-proxy URL for url,
    valid until exp (epoch seconds). is_segment marks HLS media
    segments/keys/init-sections (see _rewrite_m3u8) so
    /api/helper/stream-proxy relays them byte-for-byte (_proxy_segment)
    instead of treating them as a seekable direct-media stream
    (_emulate_range_response) — it's only a routing hint, not part of the
    HMAC signature."""
    sig = _sign_helper_proxy(url, exp)
    suffix = "&_seg=1" if is_segment else ""
    return f"/api/helper/stream-proxy?url={quote(url, safe='')}&exp={exp}&sig={sig}{suffix}"


def _helper_remux_url(url: str, exp: int) -> str:
    """Build a signed, unauthenticated /api/helper/stream-remux URL for url,
    valid until exp (epoch seconds). The target url is base64-encoded so the
    candidate URL never contains the literal ".m3u8" substring the Helper
    uses to detect HLS candidates (downloadCandidate in chunked.go) — this
    endpoint always returns an already-remuxed MP4 stream, which the Helper
    downloads as a plain file."""
    sig = _sign_helper_proxy(url, exp)
    token = base64.urlsafe_b64encode(url.encode()).decode()
    return f"/api/helper/stream-remux?url={quote(token, safe='')}&exp={exp}&sig={sig}"


def _hls_stage_dir(username: str | None) -> Path:
    """Temp directory for server-side HLS staging (see
    download_manager.register_hls_stage) — per-user in server mode, shared in
    single-user mode."""
    if _SERVER_MODE and username:
        return _user_dir(username) / "tmp"
    return DATA_DIR / "tmp"


def _sign_hls_stage(stage_id: str, exp: int) -> str:
    return _sign_helper_proxy(f"hls-stage:{stage_id}", exp)


def _hls_stage_file_url(stage_id: str, exp: int) -> str:
    sig = _sign_hls_stage(stage_id, exp)
    return f"/api/helper/hls-stage/{stage_id}/file?exp={exp}&sig={sig}"


def _hls_stage_status_url(stage_id: str, exp: int) -> str:
    sig = _sign_hls_stage(stage_id, exp)
    return f"/api/helper/hls-stage/{stage_id}/status?exp={exp}&sig={sig}"


def _check_hls_stage_sig(stage_id: str) -> bool:
    exp_raw = request.args.get("exp", "")
    sig = request.args.get("sig", "")
    if not exp_raw or not sig:
        return False
    try:
        exp = int(exp_raw)
    except ValueError:
        return False
    return time.time() <= exp and hmac.compare_digest(sig, _sign_hls_stage(stage_id, exp))


def _probe_remux_stdout(proc: subprocess.Popen, probe_bytes: int) -> tuple[bytes, bool]:
    """Read up to *probe_bytes* from *proc*'s stdout, or until it hits EOF.

    Returns ``(buffered, failed)``. ``failed`` is True only if EOF was reached
    (the process finished) with a non-zero exit code before *probe_bytes* was
    reached — i.e. ffmpeg wrote nothing but its empty-moov header before
    failing to read its input.
    """
    buf = b""
    while len(buf) < probe_bytes:
        chunk = proc.stdout.read(65536)
        if not chunk:
            proc.wait()
            return buf, proc.returncode != 0
        buf += chunk
    return buf, False


def _rewrite_m3u8(text: str, base_url: str, wrap_url) -> str:
    """Rewrite all playlist/segment/key URIs in an HLS playlist by passing each
    resolved absolute URL through wrap_url(url, is_segment), so the client only
    ever talks to our own origin (used by both /api/stream-proxy and
    /api/helper/stream-proxy). is_segment is True for everything that isn't
    itself a nested .m3u8 playlist (media segments, encryption keys, init
    sections) — proxy routes use it to relay those byte-for-byte without Range
    emulation (see _proxy_segment)."""
    out_lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            out_lines.append(line)
        elif stripped.startswith("#"):
            if "URI=" in stripped:
                stripped = _M3U8_URI_ATTR_RE.sub(
                    lambda m: 'URI="%s"' % wrap_url(urljoin(base_url, m.group(1)), True),
                    stripped,
                )
            out_lines.append(stripped)
        else:
            abs_url = urljoin(base_url, stripped)
            is_segment = not urlparse(abs_url).path.endswith(".m3u8")
            out_lines.append(wrap_url(abs_url, is_segment))
    return "\n".join(out_lines)


# Shared connection-pooled session for relaying HLS media segments/keys/init
# sections to upstream CDNs (the _seg=1 branch of api_stream_proxy /
# api_helper_stream_proxy, via _proxy_segment). Reusing pooled keep-alive
# connections instead of opening a fresh TLS connection per segment cuts down
# on the handshake churn that otherwise surfaces to ffmpeg/clients as
# "tls: bad record MAC" / SChannel 0x80090330.
_proxy_session = requests.Session()


def _proxy_segment(target_url: str, base_headers: dict) -> Response:
    """Relay an HLS media segment/key/init-section request byte-for-byte.

    Unlike _emulate_range_response (used for direct MP4/seek playback),
    segment responses are never sliced, reconstructed, or recombined from a
    fresh upstream fetch — that byte manipulation is what corrupts the mpegts/
    AAC stream ffmpeg is assembling. ffmpeg's HLS input is configured with
    -seekable 0 (see ffmpeg_hls_stability_args in core/download_manager.py),
    so it never sends a Range request for a segment in the first place and
    instead reopens the segment from scratch on error. Whatever the upstream
    returns — status, headers (including a genuine Content-Range if it does
    honor a client Range), and body — is passed straight through unchanged,
    so signed-URL query strings and CDN-specific framing survive untouched.
    """
    headers = dict(base_headers)
    range_header = request.headers.get("Range")
    if range_header:
        headers["Range"] = range_header
    upstream = _proxy_session.get(target_url, stream=True, timeout=(10, 30), headers=headers)
    if upstream.status_code >= 400:
        upstream.close()
        return jsonify({"error": f"Upstream returned {upstream.status_code}"}), upstream.status_code

    resp_headers = {"Content-Type": upstream.headers.get("Content-Type", "application/octet-stream")}
    for h in ("Content-Length", "Content-Range", "Accept-Ranges"):
        if h in upstream.headers:
            resp_headers[h] = upstream.headers[h]

    def body():
        try:
            for chunk in upstream.iter_content(65536):
                yield chunk
        except Exception as exc:
            # A read error here (e.g. a dropped TLS connection mid-segment)
            # simply ends this response early. ffmpeg sees a short read /
            # closed connection, not a recombined byte stream, and — with
            # -seekable 0 -reconnect_streamed 1 -reconnect_on_network_error 1
            # — reopens the same segment URL from byte 0 on its own.
            logger.debug("stream-proxy segment read interrupted: %s", exc)
        finally:
            upstream.close()

    return Response(stream_with_context(body()), headers=resp_headers, status=upstream.status_code)


def _emulate_range_response(upstream: "requests.Response", range_header: str | None, resp_headers: dict) -> tuple:
    """Emulate a 206 Partial Content response for direct MP4/seek playback if
    range_header was requested but the upstream ignored it and returned a
    plain 200 with the full body.

    This is ONLY used for the direct-media (non-HLS-segment) branch of
    api_stream_proxy / api_helper_stream_proxy — i.e. real Range/seek requests
    against a plain MP4 file. HLS segments (the _seg=1 branch, _proxy_segment)
    must never go through this: slicing a segment from a freshly refetched
    upstream response is exactly what corrupts the mpegts/AAC stream ffmpeg is
    assembling from a sequence of segments.

    Some CDNs (e.g. cloudwindow-route.com) don't honor Range on signed media
    URLs. When a player retries a partially-read file with "Range: bytes=N-",
    passing through the CDN's 200-with-full-body response makes it append
    those bytes at its current (non-zero) read offset, corrupting the file
    it's reconstructing. Skipping to the requested offset ourselves and
    returning 206 keeps the byte stream the player sees contiguous.

    Returns (body_iterable, status_code); mutates resp_headers in place.
    """
    if not range_header or upstream.status_code != 200:
        def body1():
            try:
                yield from upstream.iter_content(65536)
            finally:
                upstream.close()

        return body1(), upstream.status_code

    m = re.match(r"bytes=(\d+)-(\d*)", range_header)
    if not m or (m.group(1) == "0" and not m.group(2)):
        return upstream.iter_content(65536), upstream.status_code

    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) else None
    total_header = upstream.headers.get("Content-Length")
    total = int(total_header) if total_header is not None else None
    length = (end - start + 1) if end is not None else (total - start if total is not None else None)

    def body():
        try:
            skip = start
            remaining = length

            for chunk in upstream.iter_content(
                chunk_size=65536,
                decode_unicode=False,
                    ):
                if skip:
                    if len(chunk) <= skip:
                        skip -= len(chunk)
                        continue
                    chunk = chunk[skip:]
                    skip = 0

                if remaining is not None:
                    if remaining <= 0:
                        break

                    if len(chunk) > remaining:
                        chunk = chunk[:remaining]

                    remaining -= len(chunk)

                yield chunk

        finally:
            upstream.close()

    if total is not None:
        range_end = end if end is not None else total - 1
        resp_headers["Content-Range"] = f"bytes {start}-{range_end}/{total}"
        if length is not None:
            resp_headers["Content-Length"] = str(length)
        else:
            resp_headers.pop("Content-Length", None)
    else:
        resp_headers.pop("Content-Length", None)
        resp_headers["Content-Range"] = f"bytes {start}-{end if end is not None else ''}/*"

    return body(), 206


DEFAULT_PREFS: dict = {
    "theme": "dark",
    "accent_color": "purple",
    "custom_accent_hex": "",
    "download_dir": str(Path.home() / "Downloads" / "AnyLoader"),
    "default_language": "",
    "preferred_hoster": "",
    "chunks": 10,
    "stagger_delay": 1,
    "animations_enabled": True,
    "auto_redirect_mobile": True,
    "plex_enabled": False,
    "plex_token": "",
    "check_interval": 6,
    "update_check_enabled": True,   # local mode: background update check + banner
}

# Keys settable via POST /api/preferences. A superset of DEFAULT_PREFS:
# these are read/written by the V3 frontend (providers, density, accent,
# retries, auto_start) but don't need a server-side default since they're
# always read with a fallback or only ever consumed client-side.
_ALLOWED_PREF_KEYS: set[str] = set(DEFAULT_PREFS) | {
    "providers", "density", "accent", "retries", "auto_start",
}

# Maps frontend language labels → download_manager language codes
_LANG_LABEL_TO_CODE: dict[str, str] = {
    "German Dub": "de-dub",
    "Deutsch": "de-dub",
    "English Sub": "en-sub",
    "English": "en-sub",
    "German Sub": "de-sub",
    "English Dub": "en-sub",
}

# ── thread-safety primitives ──────────────────────────────────────────────────

_prefs_lock = threading.Lock()
_progress_lock = threading.Lock()
_subs_lock = threading.Lock()
_favs_lock = threading.Lock()
_users_lock = threading.Lock()
_notifications_lock = threading.Lock()
_helper_log_lock = threading.Lock()
_episode_cache_lock = threading.Lock()
_stats_lock = threading.Lock()

# Throttles disk writes from _touch_user_activity (called on every
# authenticated request) to at most once per (user, device) per interval.
_ACTIVITY_TOUCH_INTERVAL_S = 60
_last_activity_touch: dict[str, float] = {}

# Guards against overlapping _check_subscriptions_once() runs for the same
# user (or the global scope in single-user mode) — without this, a manual
# "check now" overlapping with the background checker (or a double-click)
# can race and create duplicate notifications for the same new episode.
_subs_check_lock = threading.Lock()
_subs_checking: set = set()

# Updated by the subscription checker loop — epoch seconds of the next
# scheduled check. Exposed via /api/subscriptions for the UI countdown.
_next_check_at: float = time.time() + 30

# ── helpers: preferences ──────────────────────────────────────────────────────

_LANG_CODE_TO_LABEL: dict[str, str] = {v: k for k, v in _LANG_LABEL_TO_CODE.items() if k in ("German Dub", "English Sub", "German Sub")}

def _load_prefs() -> dict:
    """Load preferences. A corrupt file is never silently replaced by defaults (that would
    e.g. reset download_dir): the last good copy (.bak) is tried first and the broken file is kept
    aside as *.corrupt for inspection."""
    bak = PREFS_FILE.with_suffix(PREFS_FILE.suffix + ".bak")
    for candidate in (PREFS_FILE, bak):
        if not candidate.exists():
            continue
        try:
            prefs = {**DEFAULT_PREFS, **json.loads(candidate.read_text(encoding="utf-8"))}
            # Normalize legacy code values (e.g. "de-dub") to display labels
            prefs["default_language"] = _LANG_CODE_TO_LABEL.get(prefs["default_language"], prefs["default_language"])
            return prefs
        except Exception as e:
            logging.error("Could not read %s: %s", candidate, e)
            if candidate == PREFS_FILE:
                try:
                    os.replace(candidate, candidate.with_suffix(candidate.suffix + ".corrupt"))
                except OSError:
                    pass
    return dict(DEFAULT_PREFS)


def _save_prefs(prefs: dict) -> None:
    """Atomic write (tmp file + rename) so a crash/kill mid-write cannot corrupt the file;
    the previous valid version is kept as preferences.json.bak."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = PREFS_FILE.with_suffix(PREFS_FILE.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(prefs, indent=2))
        f.flush()
        os.fsync(f.fileno())
    if PREFS_FILE.exists():
        try:
            json.loads(PREFS_FILE.read_text(encoding="utf-8"))  # only back up a valid file
            shutil.copy2(PREFS_FILE, PREFS_FILE.with_suffix(PREFS_FILE.suffix + ".bak"))
        except Exception:
            pass
    os.replace(tmp, PREFS_FILE)


# Providers that are loaded but opted out of by default (user can re-enable
# them in Preferences → Providers).
DEFAULT_DISABLED_PROVIDERS: set[str] = set()


def _enabled_site_names(prefs: dict | None = None) -> list[str]:
    """Site module NAMEs the user has enabled, honoring per-provider
    preferences and the default-disabled list above."""
    providers = (prefs if prefs is not None else _load_prefs()).get("providers", {})
    return [
        m.NAME for m in get_all_site_modules()
        if providers.get(m.NAME, m.NAME not in DEFAULT_DISABLED_PROVIDERS)
    ]


# ── helpers: progress ─────────────────────────────────────────────────────────

def _load_progress(username: str | None = None) -> dict:
    target = _user_dir(username) / "watch_progress.json" if (_SERVER_MODE and username) else PROGRESS_FILE
    try:
        if target.exists():
            return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_progress(progress: dict, username: str | None = None) -> None:
    target = _user_dir(username) / "watch_progress.json" if (_SERVER_MODE and username) else PROGRESS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(progress, indent=2), encoding="utf-8")


def _progress_is_finished(p: dict | None) -> bool:
    """An entry counts as fully watched once playback reached the last
    minute of runtime — mirrors the "credits" window used for Continue
    Watching (`_shouldResumeProgress` in shared.jsx), just inverted."""
    if not p:
        return False
    duration = p.get("duration") or 0
    current = p.get("current_time") or 0
    pct = p.get("percentage") or 0
    return pct > 1 and duration > 0 and (duration - current) <= 60


def _is_watched(progress: dict, *candidate_keys: str | None) -> bool:
    """True if any of the given watch-progress keys (local file path, hoster
    URL, mirror URLs) for one episode/movie is marked finished."""
    return any(_progress_is_finished(progress.get(key)) for key in candidate_keys if key)


# ── helpers: subscriptions ────────────────────────────────────────────────────

def _load_subs(username: str | None = None) -> list:
    target = _user_dir(username) / "subscriptions.json" if (_SERVER_MODE and username) else SUBS_FILE
    try:
        if target.exists():
            return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _save_subs(subs: list, username: str | None = None) -> None:
    target = _user_dir(username) / "subscriptions.json" if (_SERVER_MODE and username) else SUBS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(subs, indent=2, ensure_ascii=False), encoding="utf-8")


# ── helpers: favourites ───────────────────────────────────────────────────────

def _load_favourites(username: str | None = None) -> list:
    target = _user_dir(username) / "favourites.json" if (_SERVER_MODE and username) else FAVS_FILE
    try:
        if target.exists():
            return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _save_favourites(picks: list, username: str | None = None) -> None:
    target = _user_dir(username) / "favourites.json" if (_SERVER_MODE and username) else FAVS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(picks, indent=2, ensure_ascii=False), encoding="utf-8")


# ── helpers: notifications ────────────────────────────────────────────────────

def _load_notifications(username: str | None = None) -> list:
    target = _user_dir(username) / "notifications.json" if (_SERVER_MODE and username) else NOTIFS_FILE
    try:
        if target.exists():
            return json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _save_notifications(notifs: list, username: str | None = None) -> None:
    target = _user_dir(username) / "notifications.json" if (_SERVER_MODE and username) else NOTIFS_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(notifs, indent=2, ensure_ascii=False), encoding="utf-8")


def _add_notification(notif: dict, username: str | None = None) -> dict:
    """Persist a new notification (unread, newest-first) for *username* (or local mode)."""
    with _notifications_lock:
        notifs = _load_notifications(username)
        new_id = max((n.get("id", 0) for n in notifs), default=0) + 1
        entry = {
            "id": new_id,
            "read": False,
            "created_at": datetime.now().isoformat(),
            **notif,
        }
        notifs.insert(0, entry)
        del notifs[_MAX_NOTIFICATIONS:]
        _save_notifications(notifs, username)
        return entry


# ── helpers: users ────────────────────────────────────────────────────────────

def _user_dir(username: str) -> Path:
    return USERS_DIR / username


def _helper_log_path(username: str | None = None) -> Path:
    """Where the AnyLoader Helper's relayed helper.log is stored — see
    api_helper_log (POST /api/helper/log)."""
    return _user_dir(username) / "helper.log" if (_SERVER_MODE and username) else DATA_DIR / "helper.log"


def _load_users() -> list:
    try:
        if USERS_FILE.exists():
            return json.loads(USERS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _save_users(users: list) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    USERS_FILE.write_text(json.dumps(users, indent=2), encoding="utf-8")


def _get_user(username: str) -> dict | None:
    return next((u for u in _load_users() if u["username"] == username), None)


def _load_user_downloads(username: str) -> list:
    f = _user_dir(username) / "downloads.json"
    try:
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _save_user_downloads(username: str, downloads: list) -> None:
    f = _user_dir(username) / "downloads.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(downloads, indent=2, ensure_ascii=False), encoding="utf-8")


def _record_user_download(username: str, entry: dict) -> None:
    downloads = _load_user_downloads(username)
    key = entry.get("key", "")
    series_url = entry.get("series_url", "")
    existing = next(
        (d for d in downloads if d.get("key") == key and d.get("series_url") == series_url),
        None
    )
    if existing:
        existing.update(entry)
    else:
        downloads.append(entry)
    _save_user_downloads(username, downloads)


def _top_series_for_user(username: str, limit: int = 3) -> list[dict]:
    """Most-downloaded series/anime for a user, derived from downloads.json
    (grouped by series_url, falling back to series_title for legacy/movie
    entries with no series_url)."""
    counts: dict[str, dict] = {}
    for d in _load_user_downloads(username):
        key = d.get("series_url") or d.get("series_title") or ""
        if not key:
            continue
        bucket = counts.setdefault(key, {"title": d.get("series_title") or "Unknown", "count": 0})
        bucket["count"] += 1
    ranked = sorted(counts.values(), key=lambda b: b["count"], reverse=True)
    return ranked[:limit]


# ── helpers: per-user activity stats (server mode) ────────────────────────────

def _stats_path(username: str) -> Path:
    return _user_dir(username) / "stats.json"


def _load_user_stats(username: str) -> dict:
    f = _stats_path(username)
    try:
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_user_stats(username: str, stats: dict) -> None:
    f = _stats_path(username)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")


def _get_or_create_device_id() -> tuple[str, bool]:
    """Returns (device_id, is_new) — device_id comes from the long-lived
    al_device cookie, or a fresh uuid4 if the browser has none yet."""
    device_id = request.cookies.get(DEVICE_COOKIE)
    if device_id:
        return device_id, False
    return uuid.uuid4().hex, True


def _client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.remote_addr or ""


def _touch_user_activity(username: str, device_id: str) -> None:
    """Records first-login/last-seen + per-device IP/UA for the admin Users
    stats panel. Called from login_required/admin_required on every
    authenticated request, throttled so polling endpoints don't hammer disk."""
    throttle_key = f"{username}:{device_id}"
    now = time.time()
    last = _last_activity_touch.get(throttle_key, 0)
    if now - last < _ACTIVITY_TOUCH_INTERVAL_S:
        return
    _last_activity_touch[throttle_key] = now

    now_iso = datetime.now().isoformat()
    ip = _client_ip()
    user_agent = request.headers.get("User-Agent", "")[:300]
    with _stats_lock:
        stats = _load_user_stats(username)
        stats.setdefault("first_login_at", now_iso)
        stats["last_seen_at"] = now_iso
        devices = stats.setdefault("devices", {})
        device = devices.setdefault(device_id, {"first_seen": now_iso, "helper_installed": False})
        device["ip"] = ip
        device["user_agent"] = user_agent
        device["last_seen"] = now_iso
        _save_user_stats(username, stats)


def _add_watch_seconds(username: str, seconds: float) -> None:
    if seconds <= 0:
        return
    with _stats_lock:
        stats = _load_user_stats(username)
        stats["total_seconds_streamed"] = stats.get("total_seconds_streamed", 0) + seconds
        _save_user_stats(username, stats)


def _record_login_event(username: str) -> None:
    """Called from POST /api/auth/login on successful credential check —
    distinct from _touch_user_activity, which tracks ongoing session
    activity without requiring a fresh login."""
    now_iso = datetime.now().isoformat()
    with _stats_lock:
        stats = _load_user_stats(username)
        stats.setdefault("first_login_at", now_iso)
        stats["last_login_at"] = now_iso
        stats["login_count"] = stats.get("login_count", 0) + 1
        _save_user_stats(username, stats)


def _user_stats_summary(username: str) -> dict:
    """Compact per-user stats for the admin Users list — heavier detail
    (devices, top series) lives behind GET /api/admin/users/<u>/stats."""
    stats = _load_user_stats(username)
    devices = stats.get("devices", {})
    return {
        "first_login_at": stats.get("first_login_at", ""),
        "last_seen_at": stats.get("last_seen_at", ""),
        "minutes_streamed": round(stats.get("total_seconds_streamed", 0) / 60),
        "downloads_count": len(_load_user_downloads(username)),
        "device_count": len(devices),
        "helper_installed": any(d.get("helper_installed") for d in devices.values()),
    }


def _resolve_hoster_links(source_urls: list[str], language: str | None = None,
                           preferred_hoster: str | None = None) -> list[dict]:
    """Gather deduped hoster links across all source URLs, preferring the requested language.

    ``preferred_hoster`` (domain substring, e.g. "voe") sorts matching links first
    without discarding the rest, so extraction still falls back to another hoster
    if the preferred one fails.
    """
    links: list[dict] = []
    seen_hoster_urls: set[str] = set()
    for src_url in source_urls:
        mod = get_site_module_for_url(src_url)
        if not mod or not hasattr(mod, "get_links"):
            continue
        try:
            for link in (mod.get_links(src_url) or []):
                hoster_url = link.get("url", "")
                if hoster_url and hoster_url not in seen_hoster_urls:
                    seen_hoster_urls.add(hoster_url)
                    link["_episode_url"] = src_url
                    links.append(link)
        except Exception as exc:
            logger.debug("get_links failed for %s: %s", src_url, exc)
    if language:
        preferred = [l for l in links if l.get("language") == language]
        links = preferred or links
    if preferred_hoster:
        ph = preferred_hoster.lower()
        links.sort(key=lambda l: 0 if ph in (l.get("hoster") or "").lower() else 1)
    return links


def _resolve_direct_url(links: list[dict], episode_url: str) -> str | None:
    """Try each hoster link in order (resolving s.to-platform redirects first); return the first successfully extracted direct media URL."""
    for link in links:
        hoster_url = link.get("url", "")
        if not hoster_url:
            continue
        from sites.sto_resolve import is_redirect_stub, resolve_redirect
        if is_redirect_stub(hoster_url):
            try:
                hoster_url = resolve_redirect(
                    hoster_url,
                    episode_url=link.get("_episode_url") or episode_url,
                )
            except Exception as exc:
                logger.debug("s.to-platform resolve_link failed: %s", exc)
                continue
        extractor = get_extractor_for_url(hoster_url)
        if not extractor:
            continue
        try:
            direct_url = extractor.extract(hoster_url)
        except Exception as exc:
            logger.debug("extractor failed for %s: %s", hoster_url, exc)
            continue
        if direct_url:
            return direct_url
    return None


def _count_total_episodes(series_url: str) -> int:
    cache_entry = _get_global_episode_cache(series_url)
    if cache_entry is not None and not _cache_entry_is_stale(cache_entry):
        data = cache_entry["cached_episodes"]
        return sum(len(eps) for eps in data.get("episodes", {}).values()) + len(data.get("movies", []))
    try:
        mod = get_site_module_for_url(series_url)
        if not mod or not hasattr(mod, "get_episodes"):
            return -1
        data = mod.get_episodes(series_url)
        return sum(len(eps) for eps in data["episodes"].values()) + len(data["movies"])
    except Exception as e:
        logging.warning("Failed to count episodes for %s: %s", series_url, e)
        return -1


def _episode_lang_keys(data: dict, lang_label: str) -> set[str]:
    """
    Stable keys for every episode/movie available in *lang_label*.

    An empty label means "any language". When an episode doesn't advertise its
    own language list, the series-level ``available_languages`` is used as a
    fallback so sites that only report languages at the series level still work.
    """
    avail = data.get("available_languages", []) or []
    keys: set[str] = set()
    for eps in data.get("episodes", {}).values():
        for ep in eps:
            ep_langs = ep.get("languages")
            if ep_langs:
                ok = (not lang_label) or (lang_label in ep_langs)
            else:
                ok = (not lang_label) or (lang_label in avail)
            if ok:
                keys.add(f"S{ep.get('season')}E{ep.get('episode')}")
    for i, mv in enumerate(data.get("movies", []) or []):
        keys.add(f"M{mv.get('url') or i}")
    return keys


def _key_to_episode_info(data: dict, key: str) -> dict | None:
    """Resolve a stable episode/movie key (see ``_episode_lang_keys``) back to
    a small dict describing it, for use in notification payloads."""
    m = re.match(r"^S(\d+)E(\d+)$", key)
    if m:
        season, episode = int(m.group(1)), int(m.group(2))
        for eps in data.get("episodes", {}).values():
            for ep in eps:
                if ep.get("season") == season and ep.get("episode") == episode:
                    return {"season": season, "episode": episode, "title": ep.get("title", "")}
        return {"season": season, "episode": episode, "title": ""}
    if key.startswith("M"):
        ident = key[1:]
        for i, mv in enumerate(data.get("movies", []) or []):
            if str(mv.get("url") or i) == ident:
                return {"movie": True, "title": mv.get("title", ""), "url": mv.get("url", "")}
        return {"movie": True, "title": "", "url": ""}
    return None


def _check_subscriptions_once(username: str | None = None) -> None:
    with _subs_check_lock:
        if username in _subs_checking:
            return
        _subs_checking.add(username)
    try:
        _check_subscriptions_once_inner(username)
    finally:
        with _subs_check_lock:
            _subs_checking.discard(username)


def _check_subscriptions_once_inner(username: str | None = None) -> None:
    with _subs_lock:
        subs = _load_subs(username)
    changed = False
    for sub in subs:
        if not sub.get("notify") and not sub.get("auto_download"):
            continue
        try:
            mod = get_site_module_for_url(sub["series_url"])
            if not mod or not hasattr(mod, "get_episodes"):
                continue
            data = mod.get_episodes(sub["series_url"])
            avail_langs = data.get("available_languages", [])
            total_count = sum(len(eps) for eps in data["episodes"].values()) + len(data.get("movies", []))

            # ── auto-download with language filtering (disabled in server mode) ──
            if sub.get("auto_download") and not _SERVER_MODE:
                # Each subscription remembers its own language (chosen when
                # subscribing / when auto-download was turned on) — use that
                # instead of the global default_language preference, which
                # may differ per series and can drift after the subscription
                # was created, silently auto-downloading the wrong language.
                prefs = _load_prefs()
                lang_label = sub.get("language") or prefs.get("default_language", "")
                lang_code = _LANG_LABEL_TO_CODE.get(lang_label, lang_label) or None

                if "auto_downloaded_keys" not in sub:
                    # First run: seed baseline so we don't flood-download existing episodes
                    sub["auto_downloaded_keys"] = [
                        f"S{ep['season']}E{ep['episode']}"
                        for eps in data["episodes"].values()
                        for ep in eps
                    ]
                    sub["pending_lang_keys"] = {}
                    sub["last_episode_count"] = total_count
                    sub["last_checked"] = datetime.now().isoformat()
                    changed = True
                    continue

                auto_dl_keys = set(sub.get("auto_downloaded_keys", []))
                pending = dict(sub.get("pending_lang_keys", {}))
                to_dl = []

                for eps in data["episodes"].values():
                    for ep in eps:
                        key = f"S{ep['season']}E{ep['episode']}"
                        if key in auto_dl_keys:
                            continue
                        ep_langs = ep.get("languages")
                        has_lang = (lang_label in ep_langs) if ep_langs else (lang_label in avail_langs)
                        if has_lang:
                            to_dl.append(ep)
                            auto_dl_keys.add(key)
                            pending.pop(key, None)
                        elif key not in pending:
                            pending[key] = {
                                "season": ep["season"],
                                "episode": ep["episode"],
                                "url": ep.get("url", ""),
                                "title": ep.get("title", ""),
                            }

                if to_dl:
                    try:
                        download_manager.enqueue(
                            to_dl, sub["title"], lang_code, prefs,
                            series_url=sub["series_url"], site=sub.get("site", ""),
                        )
                        _add_notification({
                            "type": "auto_download",
                            "sub_id": sub["id"],
                            "title": sub["title"],
                            "series_url": sub["series_url"],
                            "site": sub.get("site", ""),
                            "cover": sub.get("cover", ""),
                            "language": lang_label,
                            "episodes": [
                                {"season": ep["season"], "episode": ep["episode"], "title": ep.get("title", "")}
                                for ep in to_dl
                            ],
                            "count": len(to_dl),
                        }, username=username)
                        if _push:
                            _push.send_push_to_all({
                                "title": "AnyLoader Auto-Download",
                                "body": f"Downloading {len(to_dl)} episode(s) of {sub['title']}",
                                "tag": f"autodl-{sub['id']}",
                                "url": "/",
                            })
                    except Exception as e:
                        logging.error("Auto-download enqueue failed for '%s': %s", sub.get("title"), e)

                sub["auto_downloaded_keys"] = list(auto_dl_keys)
                sub["pending_lang_keys"] = pending

            # ── notify on new episodes / newly-added preferred language ────────
            if sub.get("notify"):
                lang_label = sub.get("language", "") or ""
                cur_keys = _episode_lang_keys(data, lang_label)
                cur_all_keys = _episode_lang_keys(data, "")
                prev = sub.get("notified_lang_keys")
                prev_all = set(sub.get("all_episode_keys", []))
                if prev is None:
                    # First check: seed the baseline silently so we don't
                    # notify about the entire existing back-catalogue.
                    sub["notified_lang_keys"] = sorted(cur_keys)
                    sub["all_episode_keys"] = sorted(cur_all_keys)
                else:
                    new_keys = cur_keys - set(prev)
                    if new_keys:
                        # Episodes that already existed (in another language) vs.
                        # episodes that are entirely new to the series.
                        brand_new = sorted(k for k in new_keys if k not in prev_all)
                        lang_added = sorted(k for k in new_keys if k in prev_all)

                        def _notify_keys(keys: list[str], ntype: str) -> None:
                            episodes = [info for k in keys if (info := _key_to_episode_info(data, k))]
                            _add_notification({
                                "type": ntype,
                                "sub_id": sub["id"],
                                "title": sub["title"],
                                "series_url": sub["series_url"],
                                "site": sub.get("site", ""),
                                "cover": sub.get("cover", ""),
                                "language": lang_label,
                                "episodes": episodes,
                                "count": len(episodes),
                            }, username=username)

                        if brand_new:
                            _notify_keys(brand_new, "new_episode")
                        if lang_added:
                            _notify_keys(lang_added, "lang_added")

                        if _push:
                            try:
                                _push.send_push_to_all({
                                    "title": sub["title"],
                                    "body": f"{len(new_keys)} new episode(s) available"
                                            + (f" in {lang_label}" if lang_label else ""),
                                    "tag": f"newep-{sub['id']}",
                                    "url": "/",
                                })
                            except Exception as e:
                                logging.error("Push notification failed for '%s': %s", sub.get("title"), e)
                    sub["notified_lang_keys"] = sorted(cur_keys)
                    sub["all_episode_keys"] = sorted(cur_all_keys)

            sub["last_episode_count"] = total_count
            sub["last_checked"] = datetime.now().isoformat()
            _set_global_episode_cache(sub["series_url"], sub.get("site", ""), sub["title"],
                                       _episode_cache_payload(data))
            changed = True
        except Exception as e:
            logging.error("Subscription check failed for '%s': %s", sub.get("title"), e)
    if changed:
        with _subs_lock:
            _save_subs(subs, username)


def _check_interval_seconds() -> float:
    """Read the configured subscription-check interval (hours) from prefs."""
    try:
        hours = float(_load_prefs().get("check_interval") or 6)
    except (TypeError, ValueError):
        hours = 6
    return max(hours, 0.05) * 3600


def start_update_checker() -> None:
    """Local mode only: periodic background check for a newer AnyLoader version."""
    if _SERVER_MODE:
        return
    _updater.start_update_checker(
        DATA_DIR / "update_status.json",
        lambda: VERSION,
        lambda: bool(_load_prefs().get("update_check_enabled", True)),
    )


def start_subscription_checker() -> None:
    global _next_check_at

    def _loop():
        global _next_check_at
        time.sleep(30)
        while True:
            try:
                if _SERVER_MODE:
                    with _users_lock:
                        users = _load_users()
                    for user in users:
                        try:
                            _check_subscriptions_once(username=user["username"])
                        except Exception as e:
                            logging.error("Subscription check failed for user '%s': %s", user["username"], e)
                        try:
                            _recache_library_once(username=user["username"])
                        except Exception as e:
                            logging.error("Library recache failed for user '%s': %s", user["username"], e)
                else:
                    _check_subscriptions_once()
                    _recache_library_once()
                try:
                    # Run once per cycle (not once per user) and only once every
                    # user's library has been accounted for above, so pruning
                    # sees the full picture of still-referenced series — see
                    # `_prune_stale_episode_cache_entries` for why.
                    _prune_stale_episode_cache_entries()
                except Exception as e:
                    logging.error("Episode cache pruning failed: %s", e)
            except Exception as e:
                logging.error("Subscription checker error: %s", e)
            interval = _check_interval_seconds()
            _next_check_at = time.time() + interval
            time.sleep(interval)
    _next_check_at = time.time() + 30
    threading.Thread(target=_loop, daemon=True, name="subscription-checker").start()


# ── helpers: files ────────────────────────────────────────────────────────────

def _video_count(directory: Path) -> int:
    return sum(1 for f in directory.rglob("*") if f.is_file() and f.suffix.lower() in _VIDEO_EXTS)


def _find_cover(series_dir: Path) -> str | None:
    for stem in ("cover", "poster", "folder", "thumb"):
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = series_dir / f"{stem}{ext}"
            if p.exists():
                return f"/api/files/stream?path={quote(str(p), safe='')}"
    return None


def _find_local_file(base_path: str, season: int, episode: int) -> str | None:
    """Look for an already-downloaded file matching this season/episode."""
    base = Path(base_path)
    if not base.is_dir():
        return None
    patterns = [
        re.compile(rf"[Ss]{season:02d}[Ee]{episode:02d}", re.I),
        re.compile(rf"staffel.{season}.*episode.{episode}", re.I),
        re.compile(rf"s{season}e{episode}", re.I),
        re.compile(rf"episode.?0*{episode}(?!\d)", re.I),
    ]
    for f in sorted(base.rglob("*")):
        if f.is_file() and f.suffix.lower() in _VIDEO_EXTS:
            for pat in patterns:
                if pat.search(f.name):
                    return str(f)
    return None


def _find_local_movie(download_dir: str, title: str) -> str | None:
    """Look for an already-downloaded movie file matching the title."""
    movies_dir = Path(download_dir) / "Movies"
    if not movies_dir.is_dir():
        return None
    needle = re.sub(r"[\s.\-_]+", "", title).lower()
    for f in sorted(movies_dir.rglob("*")):
        if f.is_file() and f.suffix.lower() in _VIDEO_EXTS:
            hay = re.sub(r"[\s.\-_]+", "", f.stem).lower()
            if needle in hay or hay in needle:
                return str(f)
    return None


# ── helpers: continue-watching ────────────────────────────────────────────────

# Matches the season/episode segments used by aniworld.to and s.to URLs,
# e.g. ".../staffel-3/episode-8".
_STREAM_SE_RE = re.compile(r"staffel-(\d+)/episode-(\d+)", re.I)
_HEX_HASH_RE = re.compile(r"^[0-9a-f]{16,}$", re.I)

# Cache of resolved TMDB covers for continue-watching titles (process lifetime).
_cw_cover_cache: dict[tuple[str, str], str | None] = {}
_cw_cover_lock = threading.Lock()


def _progress_in_credits(p: dict) -> bool:
    duration = p.get("duration") or 0
    current_time = p.get("current_time") or 0
    return bool(duration) and (duration - current_time) <= 60


def _progress_in_progress(p: dict) -> bool:
    return (p.get("percentage") or 0) > 1 and not _progress_in_credits(p)


def _humanize_slug(slug: str) -> str:
    return re.sub(r"[._-]+", " ", slug).strip().title()


_TRAILING_YEAR_RE = re.compile(r"-((?:19|20)\d{2})$")


def _movie_slug_from_parts(parts: list[str]) -> tuple[str, str | None]:
    """Best-effort title slug (and release year, if present) from the last path
    segment(s) of a hoster URL, e.g. "10993-rush-alles-fur-den-sieg-stream.html"
    -> ("rush-alles-fur-den-sieg", None), "wonka-2023.html" -> ("wonka", "2023")."""
    if not parts:
        return "", None
    cand = re.sub(r"\.\w+$", "", parts[-1])
    if _HEX_HASH_RE.match(cand) and len(parts) >= 2:
        cand = re.sub(r"\.\w+$", "", parts[-2])
    cand = re.sub(r"^\d+-", "", cand)
    cand = re.sub(r"-stream$", "", cand, flags=re.I)
    year = None
    m = _TRAILING_YEAR_RE.search(cand)
    if m:
        year = m.group(1)
        cand = cand[:m.start()]
    return cand, year


def _continue_watching_group(file_key: str) -> dict:
    """Classify a watch-progress key as either a streamed episode URL or a
    locally downloaded file, returning grouping/display info so episodes of
    the same series collapse into a single "pick back up" entry."""
    if file_key.startswith(("http://", "https://")):
        parsed = urlparse(file_key)
        parts = [p for p in parsed.path.split("/") if p]
        season = episode = None
        m = _STREAM_SE_RE.search(parsed.path)
        if m:
            season, episode = int(m.group(1)), int(m.group(2))

        # Series URLs look like ".../<slug>/staffel-N/episode-M" or
        # ".../<slug>/filme/film-N" — the slug is the segment right before that.
        slug = None
        for i, part in enumerate(parts):
            if part.lower().startswith("staffel-") or part.lower() == "filme":
                slug = parts[i - 1] if i > 0 else None
                break

        if slug:
            return {
                "group_key": f"stream:{parsed.netloc}:{slug}",
                "title": _humanize_slug(slug),
                "kind": "series",
                "season": season, "episode": episode, "year": None,
                "is_stream": True,
            }

        slug, year = _movie_slug_from_parts(parts)
        return {
            "group_key": f"file:{file_key}",
            "title": _humanize_slug(slug) if slug else parsed.netloc,
            "kind": "movie",
            "season": None, "episode": None, "year": year,
            "is_stream": True,
        }

    parts = re.split(r"[\\/]", file_key)
    lower = [p.lower() for p in parts]
    if "series" in lower:
        idx = lower.index("series")
        if idx + 1 < len(parts):
            return {
                "group_key": f"series:{parts[idx + 1]}",
                "title": parts[idx + 1],
                "kind": "series",
                "season": None, "episode": None, "year": None,
                "is_stream": False,
            }
    return {
        "group_key": f"file:{file_key}",
        "title": None,
        "kind": "movie",
        "season": None, "episode": None, "year": None,
        "is_stream": False,
    }


def _cw_cover(title: str, kind: str, year: str | None = None) -> str | None:
    media_type = "series" if kind == "series" else "movie"
    cache_key = (title.lower(), media_type, year)
    with _cw_cover_lock:
        if cache_key in _cw_cover_cache:
            return _cw_cover_cache[cache_key]
    cover = get_cover_url(title, year=year, media_type=media_type)
    with _cw_cover_lock:
        _cw_cover_cache[cache_key] = cover
    return cover


def _build_continue_watching_item(file_key: str, p: dict, info: dict, download_dir: str) -> dict:
    title, season, episode = info["title"], info["season"], info["episode"]

    if info["is_stream"]:
        cover = _cw_cover(title, info["kind"], info.get("year"))
        file_path, episode_url = None, file_key
    else:
        name = Path(file_key).stem
        if season is None:
            m = re.search(r"S(\d+)E(\d+)", name, re.I)
            if m:
                season, episode = int(m.group(1)), int(m.group(2))
        if not title:
            title = re.sub(r"[._]", " ", name).strip()

        cover = None
        if info["kind"] == "series":
            cover = _find_cover(Path(download_dir) / "Series" / title)
        if not cover:
            sidecar = Path(file_key).with_suffix(".jpg")
            if sidecar.exists():
                cover = f"/api/files/stream?path={quote(str(sidecar), safe='')}"
        if not cover:
            cover = _cw_cover(title, info["kind"])
        file_path, episode_url = file_key, None

    left = max(0, round(((p.get("duration") or 0) - (p.get("current_time") or 0)) / 60))
    if season is not None and episode is not None:
        ep_label = f"S{season:02d}E{episode:02d}"
        sub = f"S{season} · E{episode} · {left} min left"
    else:
        ep_label = ""
        sub = f"{left} min left"

    return {
        "id": file_key,
        "title": title,
        "sub": sub,
        "epLabel": ep_label,
        "progress": (p.get("percentage") or 0) / 100,
        "kind": info["kind"],
        "cover": cover,
        "file_path": file_path,
        "episode_url": episode_url,
    }


def _build_continue_watching(progress: dict, download_dir: str) -> list[dict]:
    """Collapse the raw watch-progress map (keyed by file path or episode URL)
    into up to 4 "pick back up" entries, one per series/movie."""
    groups: dict[str, dict] = {}
    for file_key, p in progress.items():
        if not _progress_in_progress(p):
            continue
        info = _continue_watching_group(file_key)
        last_watched = p.get("last_watched") or 0
        existing = groups.get(info["group_key"])
        if not existing or last_watched > (existing["p"].get("last_watched") or 0):
            groups[info["group_key"]] = {"file_key": file_key, "p": p, "info": info}

    selected = sorted(
        groups.values(), key=lambda g: g["p"].get("last_watched") or 0, reverse=True
    )[:4]
    if not selected:
        return []

    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(selected)) as ex:
        return list(ex.map(
            lambda g: _build_continue_watching_item(g["file_key"], g["p"], g["info"], download_dir),
            selected,
        ))


def _search_fallback_sources(title: str) -> list[dict]:
    """When a series/movie has no known URL (not cached, not subscribed),
    look it up by title via the search providers and return the `sources`
    of the best title match, so its episode tree can still be resolved."""
    try:
        results = search_manager.search(title, _enabled_site_names())
    except Exception as exc:
        logger.debug("Search fallback failed for %r: %s", title, exc)
        return []
    norm = title.lower().strip()
    match = (
        next((r for r in results if r.get("sources") and r.get("title", "").lower().strip() == norm), None)
        or next((r for r in results if r.get("sources")), None)
    )
    return match["sources"] if match else []


def _episode_cache_payload(data: dict) -> dict:
    """Extract the cacheable subset of an /api/episodes result (no per-user
    local-file/download flags), suitable for storing in the global episode
    cache."""
    return {
        "available_languages": data.get("available_languages", []),
        "episodes": data.get("episodes", {}),
        "movies": data.get("movies", []),
        "description": data.get("description", ""),
    }


# How long a globally-cached episode tree is considered usable before it's
# treated as a cache miss and re-scraped synchronously. The cache is keyed
# only by series_url (not per-user), so the same scrape is shared by every
# subscription, favourite, downloaded series, and server-mode user that
# references that URL.
_CACHE_MAX_AGE_SECONDS = 30 * 24 * 3600


# In-process memoized copy of the episode-cache store, so the (potentially
# large) JSON file is read and parsed from disk at most once per process,
# instead of on every single `_get_global_episode_cache`/`_set_global_episode_cache`
# call (which previously meant one full file read+parse per subscribed/
# favourite series on every `/api/subscriptions` or `/api/favourites` request).
# `None` means "not loaded yet"; every read/write of this goes through
# `_load_episode_cache_store`/`_save_episode_cache_store`, and every caller of
# those two functions already holds `_episode_cache_lock`, so no extra
# synchronization is needed here.
_episode_cache_store_memo: dict | None = None


def _load_episode_cache_store() -> dict:
    """Return the parsed episode-cache store, reading it from disk only the
    first time this process calls it. Callers must hold `_episode_cache_lock`."""
    global _episode_cache_store_memo
    if _episode_cache_store_memo is not None:
        return _episode_cache_store_memo
    if not EPISODE_CACHE_FILE.exists():
        _episode_cache_store_memo = {}
        return _episode_cache_store_memo
    try:
        _episode_cache_store_memo = json.loads(EPISODE_CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _episode_cache_store_memo = {}
    return _episode_cache_store_memo


def _save_episode_cache_store(store: dict) -> None:
    """Write-through: update the in-memory copy immediately, then persist to
    disk atomically (write to a temp file + replace) so a crash mid-write
    can't corrupt `episode_cache.json`. Callers must hold `_episode_cache_lock`."""
    global _episode_cache_store_memo
    _episode_cache_store_memo = store
    try:
        tmp_path = EPISODE_CACHE_FILE.with_suffix(f".{uuid.uuid4().hex}.tmp")
        tmp_path.write_text(json.dumps(store, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(EPISODE_CACHE_FILE)
    except OSError as exc:
        logger.debug("Could not write episode cache store: %s", exc)


def _get_global_episode_cache(series_url: str) -> dict | None:
    """Return the global cache entry for `series_url`, or None if there is
    none. Entry shape: {title, site, cached_episodes, cached_at}."""
    if not series_url:
        return None
    with _episode_cache_lock:
        store = _load_episode_cache_store()
    return store.get(series_url)


def _set_global_episode_cache(series_url: str, site: str, title: str, cache_payload: dict) -> None:
    """Write/replace the global cache entry for `series_url`."""
    if not series_url:
        return
    with _episode_cache_lock:
        store = _load_episode_cache_store()
        store[series_url] = {
            "title": title,
            "site": site,
            "cached_episodes": cache_payload,
            "cached_at": datetime.now().isoformat(),
        }
        _save_episode_cache_store(store)


def _cache_entry_is_stale(entry: dict | None, max_age_seconds: float = _CACHE_MAX_AGE_SECONDS) -> bool:
    """True if a global cache entry is missing, empty (caching failed/never
    ran), or older than `max_age_seconds`."""
    if not entry:
        return True
    cached_episodes = entry.get("cached_episodes")
    if not cached_episodes:
        return True
    if not cached_episodes.get("episodes") and not cached_episodes.get("movies"):
        return True
    cached_at = entry.get("cached_at")
    if not cached_at:
        return True
    try:
        age = (datetime.now() - datetime.fromisoformat(cached_at)).total_seconds()
    except ValueError:
        return True
    return age > max_age_seconds


def _with_cached_episodes(item: dict, url: str, snake: bool) -> dict:
    """Return a copy of `item` (a subscription or favourite) enriched with the
    global cache's `cached_episodes`/`cached_at` for `url`, looked up at read
    time rather than persisted onto the entry itself."""
    entry = _get_global_episode_cache(url) if url else None
    out = dict(item)
    if snake:
        out["cached_episodes"] = entry.get("cached_episodes") if entry else None
        out["cached_at"] = entry.get("cached_at", "") if entry else ""
    else:
        out["cachedEpisodes"] = entry.get("cached_episodes") if entry else None
        out["cachedAt"] = entry.get("cached_at", "") if entry else ""
    return out


def _refresh_episode_cache(title: str, series_url: str = "", site: str = "",
                            sources: list[dict] | None = None) -> dict | None:
    """Resolve a fresh episode tree for a title and return a cache payload,
    or None if nothing could be fetched.

    Uses `series_url`/`site` (or explicit `sources`) when known, otherwise
    falls back to a title search to (re)discover where this title lives.
    """
    if not sources:
        sources = [{"url": series_url, "site": site}] if series_url else _search_fallback_sources(title)
    if not sources:
        return None
    source_data = _fetch_episodes_multi(sources)
    if not source_data:
        return None
    merged = _merge_episode_trees(source_data)
    if not merged.get("episodes") and not merged.get("movies"):
        return None
    return _episode_cache_payload(merged)


def _collect_candidate_series(username: str | None = None) -> dict[str, dict]:
    """Return {series_url: {title, site}} for every series referenced by
    `username`'s (or the single local library's, if `username` is None)
    subscriptions, favourites, and downloaded series."""
    candidates: dict[str, dict] = {}

    with _subs_lock:
        subs = _load_subs(username)
    for sub in subs:
        url = sub.get("series_url", "")
        if url:
            candidates[url] = {"title": sub.get("title", ""), "site": sub.get("site", "")}

    with _favs_lock:
        picks = _load_favourites(username)
    for pick in picks:
        url = pick.get("url") or pick.get("series_url", "")
        if url:
            candidates.setdefault(url, {"title": pick.get("title", ""), "site": pick.get("site", "")})

    prefs = _load_prefs()
    series_dir = Path(prefs.get("download_dir", "downloads")) / "Series"
    if series_dir.is_dir():
        for d in series_dir.iterdir():
            if not d.is_dir():
                continue
            meta_file = d / "series.json"
            meta = {}
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    meta = {}
            url = meta.get("series_url", "")
            if url:
                candidates.setdefault(url, {"title": meta.get("title") or d.name, "site": meta.get("site", "")})

    return candidates


def _recache_library_once(username: str | None = None, force: bool = False) -> None:
    """Refresh the global episode cache for every series referenced by this
    user's subscriptions/favourites and by downloaded series, where the
    cache is missing, empty, or stale (or unconditionally, if `force` is
    set — e.g. for a user-triggered "re-cache" action)."""
    candidates = _collect_candidate_series(username)

    for url, info in candidates.items():
        entry = _get_global_episode_cache(url)
        if not force and not _cache_entry_is_stale(entry):
            continue
        payload = _refresh_episode_cache(info["title"], url, info["site"])
        if payload is None:
            continue
        _set_global_episode_cache(url, info["site"], info["title"], payload)


def _prune_stale_episode_cache_entries() -> None:
    """Bound the on-disk/in-memory episode-cache store, which otherwise only
    ever grows: evict entries that are BOTH stale (per `_cache_entry_is_stale`,
    i.e. untouched for `_CACHE_MAX_AGE_SECONDS`) AND no longer referenced by
    any subscription, favourite, or downloaded series for ANY user.

    We require both conditions rather than pruning everything outside the
    current candidate set, because `_set_global_episode_cache` is also called
    from `/api/episodes` for plain search-result lookups (any series a user
    opens, subscribed or not) — pruning on "not a candidate" alone would
    evict a recently-viewed, still-fresh entry the user is likely to reopen.
    Requiring staleness too means only genuinely cold, orphaned entries (an
    unsubscribed/undownloaded series nobody has looked at in 30+ days) get
    removed, which is the actual source of unbounded growth.

    Must be called with a full picture of every user's library (not a single
    user's `candidates`, which — in server mode — only ever reflects that one
    user and would otherwise cause this to wrongly evict cache entries still
    relevant to a different user's subscriptions)."""
    known_urls: set[str] = set()
    if _SERVER_MODE:
        with _users_lock:
            usernames = [u["username"] for u in _load_users()]
        for uname in usernames:
            known_urls.update(_collect_candidate_series(uname).keys())
    else:
        known_urls.update(_collect_candidate_series(None).keys())

    with _episode_cache_lock:
        store = _load_episode_cache_store()
        to_drop = [
            url for url, entry in store.items()
            if url not in known_urls and _cache_entry_is_stale(entry)
        ]
        if not to_drop:
            return
        for url in to_drop:
            del store[url]
        _save_episode_cache_store(store)
    logger.debug("Pruned %d stale/orphaned episode cache entries", len(to_drop))


def _run_direct_download(queue_id: str, direct_url: str, is_hls: bool, user_agent: str,
                          tmp_dir: Path, filename_stem: str, username: str,
                          language: str | None = None) -> None:
    """Background worker for a staged server-mode direct download.

    Downloads `direct_url` into `tmp_dir` (a per-user temp directory),
    converting to MP4 if needed, updating `queue_id`'s queue entry with
    progress for each stage. On success, marks the entry "ready" so the
    user can fetch the finished file via /api/download-direct/fetch/<id>.
    """
    tmp_path = tmp_dir / f"{uuid.uuid4().hex}.mp4"
    filename = f"{filename_stem}.mp4"
    try:
        if is_hls:
            ok, detail = download_manager.remux_hls_to_mp4(queue_id, direct_url, user_agent, tmp_path)
            if not ok:
                tmp_path.unlink(missing_ok=True)
                if detail == "cancelled":
                    download_manager.delete_direct_download(queue_id, username)
                else:
                    download_manager.finish_direct_download(queue_id, False, error="ffmpeg remux failed")
                    logger.error("download-direct: ffmpeg remux failed for %s\n%s", direct_url, detail)
                return
        else:
            raw_path = tmp_dir / f"{uuid.uuid4().hex}.download"
            ok, detail, content_type = download_manager.download_to_temp(
                queue_id, direct_url, {"User-Agent": user_agent}, raw_path)
            if not ok:
                raw_path.unlink(missing_ok=True)
                if detail == "cancelled":
                    download_manager.delete_direct_download(queue_id, username)
                else:
                    download_manager.finish_direct_download(queue_id, False, error=f"Download failed: {detail}")
                    logger.error("download-direct: download failed for %s: %s", direct_url, detail)
                return

            already_mp4 = "mp4" in content_type.lower() or direct_url.lower().split("?")[0].endswith(".mp4")
            if already_mp4:
                raw_path.replace(tmp_path)
            else:
                download_manager.set_stage(queue_id, "converting")
                ok, detail = download_manager.convert_to_mp4(queue_id, raw_path, tmp_path)
                raw_path.unlink(missing_ok=True)
                if not ok:
                    tmp_path.unlink(missing_ok=True)
                    if detail == "cancelled":
                        download_manager.delete_direct_download(queue_id, username)
                    else:
                        download_manager.finish_direct_download(queue_id, False, error="Conversion to MP4 failed")
                        logger.error("download-direct: mp4 conversion failed for %s\n%s", direct_url, detail)
                    return
        download_manager.tag_language_metadata(tmp_path, language)
        download_manager.mark_ready(queue_id, tmp_path, filename)
    except Exception as exc:
        tmp_path.unlink(missing_ok=True)
        download_manager.finish_direct_download(queue_id, False, error=str(exc))
        logger.error("download-direct: worker error for %s: %s", direct_url, exc)


def _scan_folder_episodes(folder_path: str) -> dict:
    """Scan a local folder and return episode data for the download modal."""
    base = Path(folder_path)
    if not base.is_dir():
        return {"episodes": {}, "movies": [], "description": ""}

    SxEx_pat = re.compile(r"[Ss](\d+)[Ee](\d+)", re.I)
    ep_pat = re.compile(r"(?:episode|ep|folge)[\s._-]?0*(\d+)", re.I)

    files = sorted(
        f for f in base.rglob("*")
        if f.is_file() and f.suffix.lower() in _VIDEO_EXTS
    )

    episodes: dict = {}
    for idx, f in enumerate(files, 1):
        m = SxEx_pat.search(f.name)
        if m:
            season, episode = int(m.group(1)), int(m.group(2))
        else:
            m2 = ep_pat.search(f.name)
            season = 1
            episode = int(m2.group(1)) if m2 else idx

        episodes.setdefault(season, []).append({
            "season": season,
            "episode": episode,
            "title": f.stem,
            "url": "",
            "local": True,
            "local_path": str(f),
        })

    for eps in episodes.values():
        eps.sort(key=lambda e: e["episode"])

    return {"episodes": episodes, "movies": [], "description": ""}


# ── helpers: popular cache ────────────────────────────────────────────────────

_popular_cache: dict = {}
_cache_lock = threading.Lock()
_CACHE_TTL = 3600  # seconds


def _cached(key: str, fetcher, force: bool) -> dict:
    with _cache_lock:
        entry = _popular_cache.get(key)
        if entry and not force and (time.time() - entry["ts"]) < _CACHE_TTL:
            return entry["data"]
    try:
        data = fetcher()
    except Exception as exc:
        logger.warning("popular fetch failed [%s]: %s", key, exc)
        return {"popular": [], "new": []}
    if data.get("popular") or data.get("new"):
        with _cache_lock:
            _popular_cache[key] = {"data": data, "ts": time.time()}
    else:
        logger.warning("popular fetch returned empty [%s]", key)
    return data


# ── helpers: misc ─────────────────────────────────────────────────────────────

def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n //= 1024
    return f"{n:.1f} PB"


# ── helpers: multi-source episode fetching & merging ─────────────────────────

def _fetch_episodes_multi(sources: list[dict]) -> list[dict]:
    """
    Call get_episodes() for each source in parallel.
    Returns list of {"site": str, "data": dict} for sources that succeeded.
    """
    import concurrent.futures

    def _fetch_one(src: dict):
        src_url = src.get("url", "").strip()
        if not src_url:
            return None
        mod = get_site_module_for_url(src_url)
        if not mod or not hasattr(mod, "get_episodes"):
            return None
        try:
            data = mod.get_episodes(src_url)
            if data.get("episodes") or data.get("movies"):
                return {"site": src.get("site", ""), "data": data}
        except Exception as exc:
            logger.debug("get_episodes failed for %s: %s", src_url, exc)
        return None

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(sources)) as ex:
        for r in ex.map(_fetch_one, sources):
            if r is not None:
                results.append(r)
    return results


def _merge_episode_trees(source_data: list[dict]) -> dict:
    """
    Merge episode trees from multiple sources into one dict.
    Episodes with the same (season, episode_number) are merged; the primary
    URL is kept at ep["url"] and all source URLs collected in ep["all_urls"].
    """
    merged: dict[tuple, dict] = {}  # (season, episode) → ep dict
    movie_sources: list[dict] = []  # [{site, url}, ...] — all mirrors of the film
    movie_title = ""
    best_description = ""
    languages: set[str] = set()

    for src in source_data:
        site = src["site"]
        data = src["data"]

        if not best_description:
            best_description = data.get("description", "")

        for lang in data.get("available_languages", []):
            languages.add(lang)

        for season_str, eps in data.get("episodes", {}).items():
            for ep in eps:
                key = (int(ep.get("season", 0)), int(ep.get("episode", 0)))
                if key not in merged:
                    ep_copy = dict(ep)
                    ep_copy["all_urls"] = [{"site": site, "url": ep["url"]}]
                    merged[key] = ep_copy
                else:
                    merged[key]["all_urls"].append({"site": site, "url": ep["url"]})
                    if ep.get("languages"):
                        existing = set(merged[key].get("languages") or [])
                        existing.update(ep["languages"])
                        merged[key]["languages"] = sorted(existing)

        # A title is either a series or a movie; collect every source's movie
        # entry so a merged film keeps all its mirror URLs in `all_urls`.
        for mv in data.get("movies", []) or []:
            mv_url = mv.get("url", "")
            if mv_url:
                movie_sources.append({"site": site, "url": mv_url})
            if not movie_title and mv.get("title"):
                movie_title = mv["title"]

    episodes: dict[str, list] = {}
    for (season, ep_num), ep in sorted(merged.items()):
        episodes.setdefault(str(season), []).append(ep)

    movies: list[dict] = []
    if movie_sources:
        movies = [{
            "movie": 1,
            "title": movie_title or "Movie",
            "url": movie_sources[0]["url"],
            "all_urls": movie_sources,
            "local_path": None,
        }]

    return {
        "episodes": episodes,
        "movies": movies,
        "description": best_description,
        "available_languages": sorted(languages),
    }


# ── AniSkip helper ───────────────────────────────────────────────────────────

def _lookup_aniskip_mal_id(title: str) -> int | None:
    """Return the MyAnimeList ID for an anime title, via AniList GraphQL.

    Results are cached in-process for _ANISKIP_MAL_TTL seconds. Returns None
    if the title can't be resolved (non-anime content, network error, etc.).
    """
    now = time.time()
    with _aniskip_lock:
        if title in _aniskip_mal_cache:
            mal_id, exp = _aniskip_mal_cache[title]
            if now < exp:
                return mal_id

    query = "query ($t: String) { Media(search: $t, type: ANIME) { idMal } }"
    try:
        r = _aniskip_session.post(
            "https://graphql.anilist.co",
            json={"query": query, "variables": {"t": title}},
            timeout=5,
        )
        r.raise_for_status()
        media = (r.json().get("data") or {}).get("Media")
        mal_id = media.get("idMal") if media else None
    except Exception:
        mal_id = None

    with _aniskip_lock:
        _aniskip_mal_cache[title] = (mal_id, now + _ANISKIP_MAL_TTL)
    return mal_id


# ── route registration ────────────────────────────────────────────────────────

def register_routes(app) -> None:
    """Attach all route handlers to the given Flask app instance."""
    global _SERVER_MODE
    _SERVER_MODE = app.config.get("SERVER_MODE", False)

    server_mode = _SERVER_MODE  # local alias for closures

    # ── auth decorator ────────────────────────────────────────────────────────

    def _track_and_wrap(view_result):
        """Touches last-seen/device stats for the current session (for the
        admin Users stats panel) and attaches the al_device cookie to the
        response if this is a new device — shared by login_required and
        admin_required."""
        device_id, is_new_device = _get_or_create_device_id()
        _touch_user_activity(session["username"], device_id)
        if not is_new_device:
            return view_result
        resp = make_response(view_result)
        resp.set_cookie(DEVICE_COOKIE, device_id, max_age=DEVICE_COOKIE_MAX_AGE, httponly=True, samesite="Lax")
        return resp

    def login_required(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not server_mode:
                return f(*args, **kwargs)
            if not session.get("username"):
                if request.path.startswith("/api/"):
                    return jsonify({"success": False, "error": "Authentication required"}), 401
                return redirect("/login")
            return _track_and_wrap(f(*args, **kwargs))
        return decorated

    def admin_required(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if not server_mode:
                return f(*args, **kwargs)
            if not session.get("username"):
                return jsonify({"success": False, "error": "Authentication required"}), 401
            user = _get_user(session["username"])
            if not user or not user.get("is_admin"):
                return jsonify({"success": False, "error": "Admin access required"}), 403
            return _track_and_wrap(f(*args, **kwargs))
        return decorated

    # ── auth routes (server mode only) ───────────────────────────────────────

    @app.route("/login")
    def login_page():
        if not server_mode:
            return redirect("/")
        if session.get("username"):
            return redirect("/")
        error = request.args.get("error", "")
        return render_template("login.html", error=error)

    @app.route("/api/auth/login", methods=["POST"])
    def api_auth_login():
        body = request.get_json(force=True, silent=True) or {}
        username = (body.get("username") or "").strip()
        password = body.get("password") or ""
        if not username or not password:
            return jsonify({"success": False, "error": "Username and password required"}), 400
        with _users_lock:
            users = _load_users()
        user = next((u for u in users if u["username"] == username), None)
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"success": False, "error": "Invalid credentials"}), 401
        session.permanent = True
        session["username"] = username
        session["is_admin"] = user.get("is_admin", False)
        _record_login_event(username)
        return jsonify({"success": True, "username": username, "is_admin": user.get("is_admin", False)})

    @app.route("/api/auth/logout", methods=["POST"])
    def api_auth_logout():
        session.clear()
        return jsonify({"success": True})

    @app.route("/api/auth/status")
    def api_auth_status():
        if not server_mode:
            return jsonify({"success": True, "server_mode": False, "logged_in": True, "username": None, "is_admin": True})
        username = session.get("username")
        is_admin = session.get("is_admin", False)
        return jsonify({
            "success": True,
            "server_mode": True,
            "logged_in": bool(username),
            "username": username,
            "is_admin": is_admin,
        })

    # ── admin user management (server mode only) ──────────────────────────────

    @app.route("/api/admin/users", methods=["GET"])
    @admin_required
    def api_admin_users_list():
        with _users_lock:
            users = _load_users()
        safe = []
        for u in users:
            entry = {"username": u["username"], "is_admin": u.get("is_admin", False), "created_at": u.get("created_at", "")}
            entry.update(_user_stats_summary(u["username"]))
            safe.append(entry)
        return jsonify({"success": True, "users": safe})

    @app.route("/api/admin/users/<username>/stats", methods=["GET"])
    @admin_required
    def api_admin_user_stats(username):
        if not _get_user(username):
            return jsonify({"success": False, "error": "User not found"}), 404
        stats = _load_user_stats(username)
        devices = [{"device_id": did, **info} for did, info in stats.get("devices", {}).items()]
        devices.sort(key=lambda d: d.get("last_seen", ""), reverse=True)
        return jsonify({
            "success": True,
            "first_login_at": stats.get("first_login_at", ""),
            "last_login_at": stats.get("last_login_at", ""),
            "last_seen_at": stats.get("last_seen_at", ""),
            "login_count": stats.get("login_count", 0),
            "minutes_streamed": round(stats.get("total_seconds_streamed", 0) / 60),
            "downloads_count": len(_load_user_downloads(username)),
            "top_series": _top_series_for_user(username),
            "devices": devices,
        })

    @app.route("/api/admin/users", methods=["POST"])
    @admin_required
    def api_admin_users_create():
        body = request.get_json(force=True, silent=True) or {}
        username = (body.get("username") or "").strip()
        password = body.get("password") or ""
        is_admin = bool(body.get("is_admin", False))
        if not username or not password:
            return jsonify({"success": False, "error": "Username and password required"}), 400
        if len(password) < 6:
            return jsonify({"success": False, "error": "Password must be at least 6 characters"}), 400
        if not re.match(r'^[a-zA-Z0-9_\-\.]+$', username):
            return jsonify({"success": False, "error": "Username may only contain letters, numbers, _ - ."}), 400
        with _users_lock:
            users = _load_users()
            if any(u["username"] == username for u in users):
                return jsonify({"success": False, "error": "Username already exists"}), 409
            users.append({
                "username": username,
                "password_hash": generate_password_hash(password),
                "is_admin": is_admin,
                "created_at": datetime.now().isoformat(),
            })
            _save_users(users)
        _user_dir(username).mkdir(parents=True, exist_ok=True)
        return jsonify({"success": True, "username": username})

    @app.route("/api/admin/users/<username>", methods=["DELETE"])
    @admin_required
    def api_admin_users_delete(username):
        current = session.get("username")
        if username == current:
            return jsonify({"success": False, "error": "Cannot delete your own account"}), 400
        with _users_lock:
            users = _load_users()
            new_users = [u for u in users if u["username"] != username]
            if len(new_users) == len(users):
                return jsonify({"success": False, "error": "User not found"}), 404
            _save_users(new_users)
        return jsonify({"success": True})

    @app.route("/api/admin/users/<username>/password", methods=["PUT"])
    @login_required
    def api_admin_users_password(username):
        current = session.get("username")
        user = _get_user(current)
        if username != current and not (user and user.get("is_admin")):
            return jsonify({"success": False, "error": "Permission denied"}), 403
        body = request.get_json(force=True, silent=True) or {}
        new_password = body.get("password") or ""
        if len(new_password) < 6:
            return jsonify({"success": False, "error": "Password must be at least 6 characters"}), 400
        with _users_lock:
            users = _load_users()
            for u in users:
                if u["username"] == username:
                    u["password_hash"] = generate_password_hash(new_password)
                    _save_users(users)
                    return jsonify({"success": True})
        return jsonify({"success": False, "error": "User not found"}), 404

    # ── user download history (server mode only) ──────────────────────────────

    @app.route("/api/user/downloads")
    @login_required
    def api_user_downloads():
        if not server_mode:
            return jsonify({"success": True, "downloads": []})
        username = session.get("username")
        downloads = _load_user_downloads(username)
        return jsonify({"success": True, "downloads": downloads})

    @app.route("/api/user/stats")
    @login_required
    def api_user_stats():
        """Self-service stats for the current user — deliberately a subset
        of the admin view (no devices/IPs/login history)."""
        if not server_mode:
            return jsonify({"success": True, "minutes_streamed": 0, "downloads_count": 0, "top_series": []})
        username = session.get("username")
        stats = _load_user_stats(username)
        return jsonify({
            "success": True,
            "minutes_streamed": round(stats.get("total_seconds_streamed", 0) / 60),
            "downloads_count": len(_load_user_downloads(username)),
            "top_series": _top_series_for_user(username),
        })

    # ── server-mode direct download ───────────────────────────────────────────

    @app.route("/api/download-direct")
    @login_required
    def api_download_direct():
        if not server_mode:
            abort(404)
        episode_url = request.args.get("url", "").strip()
        language_label = request.args.get("lang", "").strip()
        anime_title = request.args.get("title", "Unknown")
        season = request.args.get("season", type=int)
        episode_num = request.args.get("episode", type=int)
        series_url = request.args.get("series_url", "").strip()
        preferred_hoster = request.args.get("hoster", "").strip()
        if not episode_url:
            return "Missing url parameter", 400
        language = _LANG_LABEL_TO_CODE.get(language_label, language_label) or None
        username = session.get("username")

        # all_urls is JSON-encoded so it survives in a query param.
        import json as _json
        try:
            all_url_entries = _json.loads(request.args.get("all_urls", "[]") or "[]")
        except Exception:
            all_url_entries = []

        # Build ordered source list: primary first, then extras (deduped).
        seen_su: set[str] = {episode_url}
        source_urls: list[str] = [episode_url]
        for entry in all_url_entries:
            u = (entry.get("url") or entry) if isinstance(entry, dict) else entry
            if u and u not in seen_su:
                seen_su.add(u)
                source_urls.append(u)

        try:
            links = _resolve_hoster_links(source_urls, language, preferred_hoster)
            if not links:
                return "No hoster links found", 404
            direct_url = _resolve_direct_url(links, episode_url)
            if not direct_url:
                return "Could not resolve a direct media URL", 404
            safe_title = re.sub(r'[\\/:*?"<>|]', "", anime_title)
            is_movie = season is None and episode_num is None
            if is_movie:
                dl_key = "movie"
                filename_stem = safe_title
            else:
                s_str = str(season).zfill(2)
                e_str = str(episode_num).zfill(2)
                dl_key = f"S{s_str}E{e_str}"
                filename_stem = f"{safe_title} S{s_str}E{e_str}"
            # Stage the download server-side: a background worker downloads
            # (and converts to MP4 if needed) into the user's temp dir, with
            # progress visible in the download queue. Once "ready", the
            # client fetches the finished file via /api/download-direct/fetch/<id>.
            queue_id = download_manager.register_staged_download(
                anime_title, season, episode_num, username, series_url=series_url)
            if queue_id is None:
                return jsonify({
                    "success": False,
                    "error": f"Limit of {download_manager.DIRECT_DOWNLOAD_LIMIT} pending "
                             f"downloads reached. Save or remove an existing item first.",
                }), 429

            _record_user_download(username, {
                "key": dl_key,
                "series_title": anime_title,
                "series_url": series_url,
                "season": season,
                "episode": episode_num,
                "downloaded_at": datetime.now().isoformat(),
            })

            tmp_dir = _user_dir(username) / "tmp"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            _ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            is_hls = ".m3u8" in direct_url
            threading.Thread(
                target=_run_direct_download,
                args=(queue_id, direct_url, is_hls, _ua, tmp_dir, filename_stem, username, language),
                daemon=True,
            ).start()
            return jsonify({"success": True, "id": queue_id})
        except Exception as exc:
            logger.error("download-direct error: %s", exc)
            return jsonify({"success": False, "error": f"Extraction failed: {exc}"}), 500

    @app.route("/api/download-direct/fetch/<queue_id>")
    @login_required
    def api_download_direct_fetch(queue_id):
        if not server_mode:
            abort(404)
        username = session.get("username")
        entry = download_manager.get_ready_entry(queue_id, username)
        if not entry:
            abort(404)
        file_path = Path(entry["file_path"])
        if not file_path.exists():
            download_manager.delete_direct_download(queue_id, username)
            abort(404)
        filename = entry.get("download_filename") or f"{file_path.stem}.mp4"
        resp_headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": "video/mp4",
            "Content-Length": str(file_path.stat().st_size),
        }
        def _stream_and_cleanup():
            try:
                with open(file_path, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        yield chunk
            finally:
                download_manager.delete_direct_download(queue_id, username)
        return Response(stream_with_context(_stream_and_cleanup()),
                        headers=resp_headers, status=200)

    # ── inline streaming (resolve hoster link → proxied stream URL) ────────────

    @app.route("/api/stream-play", methods=["GET", "POST"])
    @login_required
    def api_stream_play():
        """Resolve hoster links for an episode and return a proxied stream URL.

        Accepts GET (?url=...&lang=...&hoster=...) or POST JSON body with the same fields
        plus an optional ``all_urls`` list ([{site, url}, ...]) so that merged
        results (episode/movie found on multiple providers) are all tried before
        giving up.

        ``hoster`` (optional) is a preferred hoster name substring (e.g. "voe") that
        sorts matching links first without discarding others — allows per-episode
        source picker in the UI to target a specific hoster.
        """
        if request.method == "POST":
            body = request.get_json(force=True, silent=True) or {}
            episode_url = (body.get("url") or "").strip()
            language_label = (body.get("lang") or "").strip()
            all_url_entries = body.get("all_urls") or []
            preferred_hoster = (body.get("hoster") or "").strip()
        else:
            episode_url = request.args.get("url", "").strip()
            language_label = request.args.get("lang", "").strip()
            all_url_entries = []
            preferred_hoster = request.args.get("hoster", "").strip()

        if not episode_url:
            return jsonify({"success": False, "error": "Missing url"}), 400
        language = _LANG_LABEL_TO_CODE.get(language_label, language_label) or None

        # Build the ordered list of source URLs to try: primary first, then extras.
        source_urls = [episode_url]
        for entry in all_url_entries:
            u = (entry.get("url") or entry) if isinstance(entry, dict) else entry
            if u and u != episode_url:
                source_urls.append(u)

        try:
            links = _resolve_hoster_links(source_urls, language, preferred_hoster)
            if not links:
                return jsonify({"success": False, "error": "No hoster links found"}), 404
            direct_url = _resolve_direct_url(links, episode_url)
            if not direct_url:
                return jsonify({"success": False, "error": "Could not resolve a direct media URL"}), 404
            is_hls = ".m3u8" in direct_url
            # Proxy through the server to support Range requests and avoid CORS
            # issues — many CDNs reject cross-origin playlist/segment requests.
            stream_url = "/api/stream-proxy?url=" + quote(direct_url, safe="")
            return jsonify({"success": True, "url": stream_url, "is_hls": is_hls})
        except Exception as exc:
            logger.error("stream-play error: %s", exc)
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.route("/api/hosters", methods=["POST"])
    @login_required
    def api_hosters():
        """List the hoster domains available for an episode/movie, so the
        download modal can offer a per-download hoster preference.

        Accepts JSON body: {url, lang?, all_urls?}. Mirrors the source-url
        gathering used by stream-play/download but only needs `get_links()`,
        no extraction — fast enough to call on modal open.

        Returns both:
        - hosters: list of hoster name strings (language-filtered, existing behavior)
        - sources: full source details [{ site, hoster, language, url }] (unfiltered,
          for per-episode source picker in the download modal)
        """
        body = request.get_json(force=True, silent=True) or {}
        episode_url = (body.get("url") or "").strip()
        language_label = (body.get("lang") or "").strip()
        all_url_entries = body.get("all_urls") or []
        if not episode_url:
            return jsonify({"success": False, "error": "Missing url"}), 400
        language = _LANG_LABEL_TO_CODE.get(language_label, language_label) or None

        source_urls = [episode_url]
        for entry in all_url_entries:
            u = (entry.get("url") or entry) if isinstance(entry, dict) else entry
            if u and u != episode_url:
                source_urls.append(u)

        try:
            # Get all links unfiltered for the full sources list
            all_links = _resolve_hoster_links(source_urls, language=None)

            # Get language-filtered links for the hosters list (backward compat)
            filtered_links = _resolve_hoster_links(source_urls, language)

            # Build hosters list from filtered links (unchanged behavior)
            hosters: list[str] = []
            for link in filtered_links:
                h = link.get("hoster")
                if h and h not in hosters:
                    hosters.append(h)

            # Build sources list from all links (unfiltered), mapping _episode_url back to site
            sources: list[dict] = []
            site_map = {entry.get("url"): entry.get("site") for entry in all_url_entries if isinstance(entry, dict)}

            for link in all_links:
                episode_url_from_link = link.get("_episode_url", "")
                site_name = site_map.get(episode_url_from_link)
                if not site_name and episode_url_from_link:
                    # Fallback: extract domain from URL (e.g. "aniworld.to" from a full URL)
                    try:
                        site_name = urlparse(episode_url_from_link).netloc or "Unknown"
                    except:
                        site_name = "Unknown"

                sources.append({
                    "site": site_name or "Unknown",
                    "hoster": link.get("hoster", "Unknown"),
                    "language": link.get("language", ""),
                    "url": link.get("url", ""),
                })

            return jsonify({
                "success": True,
                "hosters": hosters,
                "sources": sources,
            })
        except Exception as exc:
            logger.error("hosters error: %s", exc)
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.route("/api/stream-proxy")
    @login_required
    def api_stream_proxy():
        """Proxy a CDN media URL for inline playback.

        HLS playlists (.m3u8) are fetched, parsed, and rewritten so that every
        referenced playlist/segment/key URL also routes back through this proxy —
        otherwise the browser would hit the CDN cross-origin directly and most
        CDNs either reject it (no CORS headers) or return 403 for foreign referrers.

        Segment/key/init-section URLs (marked with _seg=1 by _rewrite_m3u8) are
        relayed byte-for-byte via _proxy_segment — no Range emulation, no body
        manipulation. Range request support (_emulate_range_response) is only
        used for direct MP4 playback/seeking.
        """
        target_url = request.args.get("url", "").strip()
        if not target_url:
            return "Missing url", 400
        _ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        try:
            if urlparse(target_url).path.endswith(".m3u8"):
                upstream = requests.get(target_url, timeout=30, headers={
                    "User-Agent": _ua,
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                })
                if not upstream.ok:
                    return jsonify({"error": f"Upstream returned {upstream.status_code}"}), upstream.status_code
                body = _rewrite_m3u8(
                    upstream.text, target_url,
                    lambda u, is_seg: "/api/stream-proxy?url=" + quote(u, safe="") + ("&_seg=1" if is_seg else ""),
                )
                return Response(
                    body,
                    headers={"Content-Type": "application/vnd.apple.mpegurl"},
                    status=200,
                )

            if request.args.get("_seg") == "1":
                return _proxy_segment(target_url, {"User-Agent": _ua, "Accept-Encoding": "identity"})

            upstream_headers = {
                "User-Agent": _ua,
                "Accept-Encoding": "identity",
                "Connection": "close",
            }
            range_header = request.headers.get("Range")
            if range_header:
                upstream_headers["Range"] = range_header
            upstream = requests.get(target_url, stream=True, timeout=30, headers=upstream_headers)
            if not upstream.ok:
                return jsonify({"error": f"Upstream returned {upstream.status_code}"}), upstream.status_code
            content_type = upstream.headers.get("Content-Type", "video/mp4")
            resp_headers = {"Content-Type": content_type, "Accept-Ranges": "bytes"}
            for h in ("Content-Length", "Content-Range"):
                if h in upstream.headers:
                    resp_headers[h] = upstream.headers[h]
            body_iter, status = _emulate_range_response(upstream, range_header, resp_headers)
            return Response(
                stream_with_context(body_iter),
                headers=resp_headers,
                status=status,
            )
        except Exception as exc:
            logger.error("stream-proxy error: %s", exc)
            return jsonify({"error": str(exc)}), 502

    # ── template routes ───────────────────────────────────────────────────────

    @app.route("/favicon.ico")
    def favicon():
        return send_from_directory(
            str(_APP_ROOT / "web" / "templates"),
            "favicon.ico",
            mimetype="image/png",
        )

    @app.route("/")
    @app.route("/v3")
    @login_required
    def index():
        username = session.get("username") if server_mode else None
        is_admin = session.get("is_admin", False) if server_mode else False
        return render_template(
            "anyloader.html",
            preferences=_load_prefs(),
            static_version=STATIC_VERSION,
            server_mode=server_mode,
            current_user=username,
            is_admin=is_admin,
        )

    @app.route("/legacy")
    @login_required
    def legacy():
        # Server mode confines users to the anyloader.html SPA only.
        if server_mode:
            return redirect("/")
        return render_template("legacy.html", preferences=_load_prefs())

    @app.route("/mobile")
    @login_required
    def mobile():
        if server_mode:
            return redirect("/")
        return render_template("mobile.html", preferences=_load_prefs())

    @app.route("/preferences")
    @login_required
    def preferences():
        # Server mode confines users to the anyloader.html SPA only.
        if server_mode:
            return redirect("/")
        return render_template("preferences.html", preferences=_load_prefs())

    @app.route("/offline")
    def offline():
        return render_template("offline.html", server_mode=server_mode)

    # ── API: info ─────────────────────────────────────────────────────────────

    @app.route("/api/info")
    def api_info():
        username = session.get("username") if server_mode else None
        is_admin = session.get("is_admin", False) if server_mode else False
        return jsonify({
            "version": VERSION,
            "is_newest": True,
            "latest_version": None,
            "server_mode": server_mode,
            "current_user": username,
            "is_admin": is_admin,
        })

    # ── API: update checker (local mode only) ─────────────────────────────────

    UPDATE_STATE_FILE = DATA_DIR / "update_status.json"

    def _update_guard():
        if server_mode:
            return jsonify({"success": False, "error": "Updates are only available in local mode"}), 404
        return None

    @app.route("/api/update/status")
    def api_update_status():
        denied = _update_guard()
        if denied:
            return denied
        st = _updater.get_status(UPDATE_STATE_FILE, VERSION)
        st["enabled"] = bool(_load_prefs().get("update_check_enabled", True))
        return jsonify({"success": True, **st})

    @app.route("/api/update/check", methods=["POST"])
    def api_update_check():
        denied = _update_guard()
        if denied:
            return denied
        if not request.is_json:  # forces a CORS preflight for cross-site callers
            return jsonify({"success": False, "error": "JSON body required"}), 415
        _updater.check_now(UPDATE_STATE_FILE, VERSION)
        st = _updater.get_status(UPDATE_STATE_FILE, VERSION)
        st["enabled"] = bool(_load_prefs().get("update_check_enabled", True))
        return jsonify({"success": True, **st})

    @app.route("/api/update/start", methods=["POST"])
    def api_update_start():
        denied = _update_guard()
        if denied:
            return denied
        if not request.is_json:
            return jsonify({"success": False, "error": "JSON body required"}), 415
        ok, msg = _updater.request_update()
        return jsonify({"success": ok, "message": msg, **({} if ok else {"error": msg})}), (200 if ok else 409)

    # ── API: helper companion ──────────────────────────────────────────────────

    HELPER_RELEASES_DIR = DATA_DIR / "helper_releases"

    @app.route("/api/helper/manifest")
    def api_helper_manifest():
        """Serve the Helper release manifest (versions/assets/checksums) — used by
        the SPA for download buttons and by the Helper's self-updater. No auth,
        analog to /api/info."""
        manifest_file = HELPER_RELEASES_DIR / "manifest.json"
        if not manifest_file.exists():
            return jsonify({"error": "No helper releases configured"}), 404
        return send_from_directory(str(HELPER_RELEASES_DIR), "manifest.json", mimetype="application/json")

    @app.route("/api/helper/releases/<path:asset_path>")
    def api_helper_release_asset(asset_path):
        """Serve Helper installer/update binaries referenced by the manifest. No auth."""
        return send_from_directory(str(HELPER_RELEASES_DIR), asset_path)

    @app.route("/api/helper/resolve", methods=["POST"])
    @login_required
    def api_helper_resolve():
        """Resolve an episode/movie to direct media URLs for the AnyLoader Helper.

        Mirrors the hoster-failover resolution used by stream-play/download, but
        returns the raw direct URL(s) + request headers instead of streaming or
        proxying — the Helper downloads these candidates itself on the user's device.
        """
        body = request.get_json(force=True, silent=True) or {}
        episode_url = (body.get("url") or "").strip()
        language_label = (body.get("lang") or "").strip()
        all_url_entries = body.get("all_urls") or []
        preferred_hoster = (body.get("hoster") or "").strip()
        username = session.get("username")
        if not episode_url:
            return jsonify({"success": False, "error": "Missing url"}), 400
        language = _LANG_LABEL_TO_CODE.get(language_label, language_label) or None
        logger.log(HELPER, "helper/resolve: request for %s (lang=%s, %d alt url(s))",
                   episode_url, language_label or "any", len(all_url_entries))

        source_urls = [episode_url]
        for entry in all_url_entries:
            u = (entry.get("url") or entry) if isinstance(entry, dict) else entry
            if u and u != episode_url:
                source_urls.append(u)

        links = _resolve_hoster_links(source_urls, language, preferred_hoster)
        if not links:
            logger.log(HELPER, "helper/resolve: no hoster links found for %s", episode_url)
            return jsonify({"success": False, "error": "No hoster links found"}), 404

        candidates: list[dict] = []
        for link in links:
            if len(candidates) >= 4:
                break
            hoster_url = link.get("url", "")
            if not hoster_url:
                continue
            from sites.sto_resolve import is_redirect_stub, resolve_redirect
            if is_redirect_stub(hoster_url):
                try:
                    hoster_url = resolve_redirect(
                        hoster_url,
                        episode_url=link.get("_episode_url") or episode_url,
                    )
                except Exception as exc:
                    logger.log(HELPER, "helper/resolve: s.to-platform resolve_link failed: %s", exc)
                    continue
            extractor = get_extractor_for_url(hoster_url)
            if not extractor:
                continue
            try:
                direct_url = extractor.extract(hoster_url)
            except Exception as exc:
                logger.log(HELPER, "helper/resolve: extractor failed for %s: %s", hoster_url, exc)
                continue
            if direct_url:
                candidates.append({"url": direct_url, "headers": _HEADERS})
                if ".m3u8" in direct_url:
                    exp = int(time.time()) + _HELPER_PROXY_TTL

                    # Server-side staged raw-segment download: concatenate the
                    # HLS stream's segments into one .ts file server-side (no
                    # ffmpeg, no live network fetch driven by the Helper's
                    # ffmpeg — so it can't hit the Cloudflare/SChannel TLS
                    # issues affecting the proxy/remux candidates below), then
                    # let the Helper download that file with its normal
                    # resumable GET and remux it locally with its own ffmpeg.
                    stage_id = download_manager.register_hls_stage(
                        direct_url, _HEADERS, _hls_stage_dir(username))
                    stage_url = request.host_url.rstrip("/") + _hls_stage_file_url(stage_id, exp)
                    status_url = request.host_url.rstrip("/") + _hls_stage_status_url(stage_id, exp)
                    candidates.append({"url": stage_url, "status_url": status_url, "headers": _HEADERS, "remux": True})

                    # Some HLS CDNs (e.g. cloudwindow-route.com) sign playlist/
                    # segment URLs to the IP/ASN of the resolver — this server,
                    # not the Helper's machine — so a direct fetch 403s. Offer a
                    # same-server proxy as a fallback candidate; the Helper tries
                    # candidates in order and falls over to this on failure.
                    proxy_url = request.host_url.rstrip("/") + _helper_proxy_url(direct_url, exp)
                    candidates.append({"url": proxy_url, "headers": _HEADERS})
                    # Some CDNs sign variant playlists separately from the
                    # master and reject independent re-fetches even from the
                    # resolver's own IP/ASN, so /api/helper/stream-proxy can
                    # fail on the variant levels even though it succeeds for
                    # the master playlist. As a last resort, have this server
                    # fetch + remux the whole stream itself (the same ffmpeg
                    # invocation used for staged direct downloads, which
                    # already works against these CDNs) and stream the
                    # resulting MP4 to the Helper as a plain file.
                    remux_url = request.host_url.rstrip("/") + _helper_remux_url(direct_url, exp)
                    candidates.append({"url": remux_url, "headers": _HEADERS})

        if not candidates:
            logger.log(HELPER, "helper/resolve: could not resolve a direct media URL for %s", episode_url)
            return jsonify({"success": False, "error": "Could not resolve a direct media URL"}), 404

        logger.log(HELPER, "helper/resolve: resolved %d candidate(s) for %s", len(candidates), episode_url)
        return jsonify({"success": True, "candidates": candidates})

    @app.route("/api/helper/stream-proxy")
    def api_helper_stream_proxy():
        """Unauthenticated, signature-scoped proxy for AnyLoader Helper HLS
        downloads — see the proxy fallback candidate added by /api/helper/resolve.

        Some HLS CDNs bind signed playlist/segment URLs to the IP/ASN that
        requested them. /api/helper/resolve runs on this server, so a direct
        fetch from the Helper's machine (a different address) gets a 403.
        Re-fetching through this server reuses the resolver's address. Since
        the Helper has no AnyLoader session, access is gated by an HMAC
        signature + expiry embedded in the URL (_helper_proxy_url) instead of
        @login_required.
        """
        target_url = request.args.get("url", "").strip()
        exp_raw = request.args.get("exp", "")
        sig = request.args.get("sig", "")
        if not target_url or not exp_raw or not sig:
            abort(403)
        try:
            exp = int(exp_raw)
        except ValueError:
            abort(403)
        if time.time() > exp or not hmac.compare_digest(sig, _sign_helper_proxy(target_url, exp)):
            abort(403)

        try:
            if urlparse(target_url).path.endswith(".m3u8"):
                upstream = requests.get(target_url, timeout=30, headers=_HEADERS)
                if not upstream.ok:
                    return jsonify({"error": f"Upstream returned {upstream.status_code}"}), upstream.status_code
                body = _rewrite_m3u8(
                    upstream.text, target_url,
                    lambda u, is_seg: _helper_proxy_url(u, exp, is_seg),
                )
                return Response(
                    body,
                    headers={"Content-Type": "application/vnd.apple.mpegurl"},
                    status=200,
                )

            if request.args.get("_seg") == "1":
                seg_headers = dict(_HEADERS)
                # requests advertises gzip/deflate by default and transparently
                # decompresses in iter_content(), but the upstream Content-Length
                # would still reflect the compressed size — a mismatch that
                # makes ffmpeg truncate segments mid-read. identity avoids that.
                seg_headers["Accept-Encoding"] = "identity"
                return _proxy_segment(target_url, seg_headers)

            upstream_headers = dict(_HEADERS)
            # requests advertises gzip/deflate by default and transparently
            # decompresses in iter_content(), but the upstream Content-Length
            # below would still reflect the compressed size — a mismatch that
            # makes ffmpeg truncate segments mid-read. identity avoids that.
            upstream_headers["Accept-Encoding"] = "identity"
            range_header = request.headers.get("Range")
            if range_header:
                upstream_headers["Range"] = range_header
            upstream = requests.get(target_url, stream=True, timeout=30, headers=upstream_headers)
            if not upstream.ok:
                return jsonify({"error": f"Upstream returned {upstream.status_code}"}), upstream.status_code
            resp_headers = {"Content-Type": upstream.headers.get("Content-Type", "application/octet-stream"), "Accept-Ranges": "bytes"}
            for h in ("Content-Length", "Content-Range"):
                if h in upstream.headers:
                    resp_headers[h] = upstream.headers[h]
            body_iter, status = _emulate_range_response(upstream, range_header, resp_headers)
            return Response(
                stream_with_context(body_iter),
                headers=resp_headers,
                status=status,
            )
        except Exception as exc:
            logger.error("helper/stream-proxy error: %s", exc)
            return jsonify({"error": str(exc)}), 502

    @app.route("/api/helper/stream-remux", methods=["GET", "HEAD"])
    def api_helper_stream_remux():
        """Unauthenticated, signature-scoped fallback for AnyLoader Helper HLS
        downloads — see the remux candidate added by /api/helper/resolve.

        Some CDNs (e.g. cloudwindow-route.com) sign each playlist level
        separately and reject independent re-fetches of variant playlists even
        from the resolver's own IP/ASN, so /api/helper/stream-proxy can fail on
        those even though it succeeds for the master playlist. This endpoint
        instead lets ffmpeg fetch the whole stream itself — master, variants,
        and segments, "as is" — from this server (whose IP/ASN the CDN already
        trusts) and remuxes it to MP4 on the fly, streaming the result to the
        Helper as a plain file. The target URL is base64-encoded in `url` so it
        never contains ".m3u8" (see _helper_remux_url) — the Helper downloads
        this as a regular file instead of treating it as an HLS candidate.
        """
        token = request.args.get("url", "").strip()
        exp_raw = request.args.get("exp", "")
        sig = request.args.get("sig", "")
        if not token or not exp_raw or not sig:
            abort(403)
        try:
            target_url = base64.urlsafe_b64decode(token).decode("utf-8")
            exp = int(exp_raw)
        except (ValueError, binascii.Error, UnicodeDecodeError):
            abort(403)
        if time.time() > exp or not hmac.compare_digest(sig, _sign_helper_proxy(target_url, exp)):
            abort(403)

        if request.method == "HEAD":
            return Response(status=200, headers={"Content-Type": "video/mp4"})

        cmd = [
            "ffmpeg", "-loglevel", "error",
            "-headers", f"User-Agent: {_HEADERS['User-Agent']}\r\n",
            *download_manager.ffmpeg_hls_extension_args(),
            *download_manager.ffmpeg_hls_stability_args(),
            "-fflags", "+genpts",
            "-i", target_url,
            "-c", "copy",
            "-movflags", "frag_keyframe+empty_moov+default_base_moof",
            "-f", "mp4",
            "pipe:1",
        ]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as exc:
            logger.error("helper/stream-remux: ffmpeg launch failed: %s", exc)
            return jsonify({"error": "ffmpeg unavailable"}), 502

        # With -movflags empty_moov, ffmpeg writes the mp4 header (a few KB)
        # before it ever reads from -i, so a failed input fetch (e.g. the same
        # 403s stream-proxy can hit) still produces a small but non-empty
        # stdout. Buffer the first chunk(s) here, before committing to a 200
        # response, so that an early ffmpeg exit with a non-zero status is
        # reported as a failure instead of being saved by the Helper as a
        # "completed" multi-KB stub file.
        buf, ffmpeg_failed = _probe_remux_stdout(proc, _HELPER_REMUX_PROBE_BYTES)

        if ffmpeg_failed:
            proc.stdout.close()
            logger.error("helper/stream-remux: ffmpeg exited %s for %s", proc.returncode, target_url)
            return jsonify({"error": "remux failed"}), 502

        def generate():
            try:
                if buf:
                    yield buf
                while True:
                    chunk = proc.stdout.read(65536)
                    if not chunk:
                        break
                    yield chunk
            finally:
                proc.stdout.close()
                if proc.poll() is None:
                    proc.kill()
                proc.wait()

        return Response(stream_with_context(generate()), headers={"Content-Type": "video/mp4"}, status=200)

    @app.route("/api/helper/hls-stage/<stage_id>/status")
    def api_helper_hls_stage_status(stage_id):
        """Unauthenticated, signature-scoped status check for a staged HLS
        download — see the "remux" candidate added by /api/helper/resolve.
        Lazily starts the background segment-concatenation job on first poll.
        """
        if not _check_hls_stage_sig(stage_id):
            abort(403)
        entry = download_manager.get_or_start_hls_stage(stage_id)
        if not entry:
            return jsonify({"status": "error", "error": "unknown or expired stage"}), 404
        return jsonify({"status": entry["status"], "bytes": entry["bytes"], "error": entry.get("error")})

    @app.route("/api/helper/hls-stage/<stage_id>/file")
    def api_helper_hls_stage_file(stage_id):
        """Unauthenticated, signature-scoped fetch of a staged HLS download's
        concatenated .ts file — see the "remux" candidate added by
        /api/helper/resolve. Serves the file with Range support once ready;
        the Helper downloads it with its normal resumable GET and remuxes it
        locally with its own ffmpeg."""
        if not _check_hls_stage_sig(stage_id):
            abort(403)
        entry = download_manager.get_or_start_hls_stage(stage_id)
        if not entry:
            abort(404)
        if entry["status"] == "error":
            return jsonify({"error": entry.get("error") or "staging failed"}), 502
        if entry["status"] != "ready":
            return jsonify({"status": entry["status"], "bytes": entry["bytes"]}), 425
        return send_file(entry["path"], mimetype="video/mp2t", conditional=True)

    @app.route("/api/helper/log", methods=["POST"])
    @login_required
    def api_helper_log():
        """Receive the AnyLoader Helper's local helper.log (relayed
        periodically by the SPA via GET /api/v1/log on the paired Helper) and
        persist it under the current user's data directory for support and
        debugging. Unlike the other /api/helper/* routes above, this one is an
        authenticated AnyLoader session endpoint, not a signature-scoped
        Helper-facing one."""
        body = request.get_json(force=True, silent=True) or {}
        log_text = body.get("log") or ""
        log_bytes = log_text.encode("utf-8")[:_HELPER_LOG_MAX_BYTES]

        username = session.get("username") if server_mode else None
        target = _helper_log_path(username)
        with _helper_log_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(log_bytes)
        return jsonify({"success": True})

    @app.route("/api/helper/checkin", methods=["POST"])
    @login_required
    def api_helper_checkin():
        """Lightweight ping sent periodically by useHelper()'s detection loop
        (web/static/anyloader/helper.jsx) whenever the local Helper is
        reachable — marks the current device as having the Helper installed,
        for the admin Users stats panel (GET /api/admin/users/<u>/stats)."""
        if not server_mode:
            return jsonify({"success": True})
        body = request.get_json(force=True, silent=True) or {}
        username = session.get("username")
        device_id, _ = _get_or_create_device_id()
        now_iso = datetime.now().isoformat()
        with _stats_lock:
            stats = _load_user_stats(username)
            devices = stats.setdefault("devices", {})
            device = devices.setdefault(device_id, {"first_seen": now_iso})
            device["helper_installed"] = True
            device["helper_last_seen"] = now_iso
            device["helper_version"] = str(body.get("helper_version") or device.get("helper_version") or "")[:50]
            device["helper_platform"] = str(body.get("helper_platform") or device.get("helper_platform") or "")[:50]
            _save_user_stats(username, stats)
        return jsonify({"success": True})

    # ── API: preferences ──────────────────────────────────────────────────────

    @app.route("/api/preferences", methods=["GET", "POST"])
    @login_required
    def api_preferences():
        if request.method == "GET":
            with _prefs_lock:
                prefs = _load_prefs()
            return jsonify({"success": True, "preferences": prefs})

        body = request.get_json(force=True, silent=True) or {}
        updates = body.get("preferences", body)
        updates = {k: v for k, v in updates.items() if k in _ALLOWED_PREF_KEYS}
        if server_mode and not session.get("is_admin"):
            # Non-admins can't redirect their own download_dir to an arbitrary
            # server path — /api/files/stream trusts it for path containment.
            updates.pop("download_dir", None)
        with _prefs_lock:
            prefs = _load_prefs()
            prefs.update(updates)
            _save_prefs(prefs)
        return jsonify({"success": True})

    # ── API: providers ────────────────────────────────────────────────────────

    @app.route("/api/providers")
    @login_required
    def api_providers():
        names = [m.NAME for m in get_all_site_modules()]
        return jsonify({"success": True, "providers": names})

    # ── API: search ───────────────────────────────────────────────────────────

    @app.route("/api/search", methods=["POST"])
    @login_required
    def api_search():
        body = request.get_json(force=True, silent=True) or {}
        query = body.get("query", "").strip()
        sites = body.get("sites") or None
        if not query:
            return jsonify({"success": False, "error": "No query provided"})
        if not sites:
            sites = _enabled_site_names()
        results = search_manager.search(query, sites)
        return jsonify({"success": True, "results": results})

    # ── API: direct URL ───────────────────────────────────────────────────────

    @app.route("/api/direct", methods=["POST"])
    @login_required
    def api_direct():
        body = request.get_json(force=True, silent=True) or {}
        url = body.get("url", "").strip()
        if not url:
            return jsonify({"success": False, "error": "No URL provided"})
        mod = get_site_module_for_url(url)
        if not mod:
            return jsonify({"success": False, "error": "Unrecognised URL — no matching site module"})
        slug = url.rstrip("/").split("/")[-1]
        title = slug.replace("-", " ").title()
        media_type = "movie" if "movie4k" in urlparse(url).netloc else "series"
        return jsonify({"success": True, "result": {
            "title": title,
            "url": url,
            "type": media_type,
            "site": mod.NAME,
            "cover": None,
            "year": None,
        }})

    # ── API: episodes ─────────────────────────────────────────────────────────

    @app.route("/api/episodes", methods=["POST"])
    @login_required
    def api_episodes():
        body = request.get_json(force=True, silent=True) or {}
        series_url = (body.get("series_url") or "").strip()
        folder_path = body.get("folder_path")
        force_refresh = bool(body.get("force_refresh"))
        # sources: [{"site": "...", "url": "..."}, ...] from merged search results
        sources: list[dict] = body.get("sources") or []

        # Build a unified sources list: explicit sources OR fall back to series_url
        if not sources and series_url:
            sources = [{"url": series_url, "site": ""}]

        # Local-only mode: no URL provided — try subscription lookup, then a fresh
        # search by folder name, else fall back to scanning local files.
        if not sources and folder_path:
            folder_name = Path(folder_path).name
            with _subs_lock:
                subs = _load_subs()
            sub = next((s for s in subs if s.get("title", "").lower() == folder_name.lower()), None)
            if sub:
                sources = [{"url": sub["series_url"], "site": sub.get("site", "")}]
                series_url = sub["series_url"]
            else:
                sources = _search_fallback_sources(folder_name)
                if not sources:
                    try:
                        data = _scan_folder_episodes(folder_path)
                        return jsonify({"success": True, **data})
                    except Exception as exc:
                        return jsonify({"success": False, "error": str(exc)})

        if not sources:
            return jsonify({"success": False, "error": "No URL provided"})

        # Primary URL for folder-matching fallback
        primary_url = series_url or sources[0].get("url", "")
        # Global cache is keyed by the canonical series_url so it's shared
        # across subscriptions, favourites, downloaded series, and every
        # server-mode user that looks this title up.
        cache_key = series_url or primary_url

        try:
            cache_entry = _get_global_episode_cache(cache_key) if cache_key else None
            served_from_cache = (
                not force_refresh
                and cache_entry is not None
                and not _cache_entry_is_stale(cache_entry)
            )

            if served_from_cache:
                data = copy.deepcopy(cache_entry["cached_episodes"])
                cache_site = cache_entry.get("site", "")
            else:
                # Fetch episodes from each source in parallel
                source_data = _fetch_episodes_multi(sources)
                if source_data:
                    data = _merge_episode_trees(source_data)
                    cache_site = next((s.get("site", "") for s in sources if s.get("site")), "")
                elif cache_entry is not None:
                    # Live scrape failed (site down/blocked) — fall back to
                    # whatever is cached instead of erroring out.
                    data = copy.deepcopy(cache_entry["cached_episodes"])
                    cache_site = cache_entry.get("site", "")
                    served_from_cache = True
                else:
                    return jsonify({"success": False, "error": "No episode scraper available for this URL"})

            prefs = _load_prefs()
            download_dir = prefs.get("download_dir", "downloads")

            if folder_path:
                series_base = folder_path
                cache_title = Path(folder_path).name
            else:
                anime_title = primary_url.rstrip("/").split("/")[-1].replace("-", " ").title()
                series_base = str(Path(download_dir) / "Series" / anime_title)
                cache_title = anime_title

            if not served_from_cache and cache_key and (data.get("episodes") or data.get("movies")):
                _set_global_episode_cache(cache_key, cache_site, cache_title, _episode_cache_payload(copy.deepcopy(data)))

            for eps in data["episodes"].values():
                for ep in eps:
                    local = _find_local_file(series_base, ep["season"], ep["episode"])
                    ep["local"] = bool(local)
                    ep["local_path"] = local

            for movie in data.get("movies", []):
                local = _find_local_movie(download_dir, movie.get("title", ""))
                movie["local"] = bool(local)
                movie["local_path"] = local

            with _progress_lock:
                progress = _load_progress(session.get("username") if server_mode else None)
            for eps in data["episodes"].values():
                for ep in eps:
                    ep["watched"] = _is_watched(
                        progress, ep.get("local_path"), ep.get("url"),
                        *[u.get("url") for u in (ep.get("all_urls") or []) if isinstance(u, dict)],
                    )
            for movie in data.get("movies", []):
                movie["watched"] = _is_watched(
                    progress, movie.get("local_path"), movie.get("url"),
                    *[u.get("url") for u in (movie.get("all_urls") or []) if isinstance(u, dict)],
                )

            if server_mode:
                username = session.get("username")
                if username:
                    user_downloads = _load_user_downloads(username)
                    dl_keys = {
                        d["key"]
                        for d in user_downloads
                        if d.get("series_url") == primary_url or d.get("series_url") == (series_url or "")
                    }
                    for eps in data["episodes"].values():
                        for ep in eps:
                            key = f"S{ep['season']}E{ep['episode']}"
                            if key in dl_keys:
                                ep["downloaded_by_user"] = True

            return jsonify({"success": True, **data, "cached": served_from_cache})
        except Exception as exc:
            return jsonify({"success": False, "error": str(exc)})

    # ── API: download ─────────────────────────────────────────────────────────

    @app.route("/api/download", methods=["POST"])
    @login_required
    def api_download():
        body = request.get_json(force=True, silent=True) or {}
        episodes = body.get("episodes") or []
        # Backward compat: old clients sent a flat episode_urls list
        if not episodes:
            episodes = [{"url": u} for u in body.get("episode_urls", [])]
        anime_title = body.get("anime_title", "Unknown")
        language_label = body.get("language") or ""
        series_url = (body.get("series_url") or "").strip()
        site = (body.get("site") or "").strip()
        cover = (body.get("cover") or "").strip()
        hoster = (body.get("hoster") or "").strip()
        if not episodes:
            return jsonify({"success": False, "error": "No episode URLs provided"})

        language = _LANG_LABEL_TO_CODE.get(language_label, language_label) or None

        for i, ep in enumerate(episodes):
            all_urls = ep.get("all_urls")
            logger.debug(
                "api_download ep[%d]: url=%s  all_urls_count=%s  all_urls=%s",
                i, ep.get("url"), len(all_urls) if all_urls else 0, all_urls,
            )

        prefs = _load_prefs()
        if hoster:
            # Per-request override — doesn't touch the saved preference.
            prefs = {**prefs, "preferred_hoster": hoster}
        ids = download_manager.enqueue(episodes, anime_title, language, prefs, series_url=series_url, site=site, cover=cover)
        return jsonify({"success": True, "ids": ids})

    # ── API: queue ────────────────────────────────────────────────────────────

    @app.route("/api/queue-status")
    @login_required
    def api_queue_status():
        username = session.get("username") if server_mode else None
        status = download_manager.get_queue_status(username)
        return jsonify({"success": True, "queue": status})

    @app.route("/api/queue/cancel/<download_id>", methods=["POST"])
    @login_required
    def api_queue_cancel(download_id):
        username = session.get("username") if server_mode else None
        ok = download_manager.cancel(download_id, username)
        return jsonify({"success": ok})

    @app.route("/api/queue/restart/<download_id>", methods=["POST"])
    @login_required
    def api_queue_restart(download_id):
        username = session.get("username") if server_mode else None
        prefs = _load_prefs()
        ok = download_manager.restart(download_id, prefs, username)
        return jsonify({"success": ok})

    # ── API: download-path ────────────────────────────────────────────────────

    @app.route("/api/download-path")
    @admin_required
    def api_download_path():
        prefs = _load_prefs()
        return jsonify({"path": prefs.get("download_dir", "downloads")})

    # ── API: browse-folder ────────────────────────────────────────────────────
    # Walks the server's local filesystem — restricted to admins in server mode
    # so other users can't enumerate directories outside their own data.

    @app.route("/api/browse-folder", methods=["POST"])
    @admin_required
    def api_browse_folder():
        body = request.get_json(force=True, silent=True) or {}
        path_str = body.get("path", "").strip()
        target = Path(path_str) if path_str else None

        if not target or not target.is_dir():
            # Walk up to the nearest existing ancestor
            candidate = target
            while candidate and candidate != candidate.parent:
                candidate = candidate.parent
                if candidate.is_dir():
                    target = candidate
                    break
            else:
                target = Path.home()

        try:
            entries = list(target.iterdir())
        except PermissionError:
            entries = []
        dirs = sorted(
            [{"name": d.name, "path": str(d)} for d in entries
             if d.is_dir() and not d.name.startswith(".")],
            key=lambda x: x["name"].lower(),
        )
        return jsonify({
            "success": True,
            "dirs": dirs,
            "current": str(target),
            "parent": str(target.parent),
        })

    # ── API: files ────────────────────────────────────────────────────────────

    @app.route("/api/files")
    @login_required
    def api_files():
        prefs = _load_prefs()
        download_dir = Path(prefs.get("download_dir", "downloads"))
        path_param = request.args.get("path")

        if path_param:
            target = Path(path_param)
            try:
                target.resolve().relative_to(download_dir.resolve())
            except ValueError:
                return jsonify({"success": False, "error": "Path is outside the download directory"}), 403
            if not target.is_dir():
                return jsonify({"success": False, "error": "Directory not found"})
            files = []
            for f in sorted(target.rglob("*"), key=lambda x: x.name):
                if f.is_file() and f.suffix.lower() in _VIDEO_EXTS:
                    files.append({"name": f.name, "path": str(f), "size": f.stat().st_size})
            return jsonify({"success": True, "folders": [], "files": files})

        if not download_dir.is_dir():
            return jsonify({"success": True, "series": [], "movies": [], "files": []})

        def _tmdb_cache(title: str, dest: Path, media_type: str) -> None:
            download_cover(title, dest, media_type=media_type)

        def _folder_entry(d: Path, media_type: str = "series") -> dict:
            local_cover = _find_cover(d)
            remote_cover: str | None = None
            if not local_cover:
                remote_cover = get_cover_url(d.name, media_type=media_type)
                if remote_cover:
                    threading.Thread(
                        target=_tmdb_cache,
                        args=(d.name, d / "cover.jpg", media_type),
                        daemon=True,
                    ).start()
            series_url = ""
            series_site = ""
            cached_episodes = None
            cached_at = ""
            meta_file = d / "series.json"
            if meta_file.exists():
                try:
                    meta = json.loads(meta_file.read_text(encoding="utf-8"))
                    series_url = meta.get("series_url", "")
                    series_site = meta.get("site", "")
                except (OSError, ValueError):
                    pass
            if series_url:
                cache_entry = _get_global_episode_cache(series_url)
                if cache_entry:
                    cached_episodes = cache_entry.get("cached_episodes")
                    cached_at = cache_entry.get("cached_at", "")
            return {
                "name": d.name,
                "path": str(d),
                "cover": remote_cover,
                "local_cover": local_cover,
                "video_count": _video_count(d),
                "series_url": series_url,
                "site": series_site,
                "cached_episodes": cached_episodes,
                "cached_at": cached_at,
            }

        def _movie_entry(f: Path) -> dict:
            sidecar = f.with_suffix(".jpg")
            if sidecar.exists():
                local_cover = f"/api/files/stream?path={quote(str(sidecar), safe='')}"
                remote_cover = None
            else:
                local_cover = None
                remote_cover = get_cover_url(f.stem, media_type="movie")
                if remote_cover:
                    threading.Thread(
                        target=_tmdb_cache,
                        args=(f.stem, sidecar, "movie"),
                        daemon=True,
                    ).start()
            return {
                "name": f.name,
                "path": str(f),
                "size": f.stat().st_size,
                "cover": remote_cover,
                "local_cover": local_cover,
            }

        series_dir = download_dir / "Series"
        movies_dir = download_dir / "Movies"

        series = [
            _folder_entry(d, media_type="series")
            for d in sorted(series_dir.iterdir(), key=lambda x: x.name.lower())
            if d.is_dir()
        ] if series_dir.is_dir() else []

        movies = [
            _movie_entry(f)
            for f in sorted(movies_dir.iterdir(), key=lambda x: x.name.lower())
            if f.is_file() and f.suffix.lower() in _VIDEO_EXTS
        ] if movies_dir.is_dir() else []

        loose_files = [
            {"name": f.name, "path": str(f), "size": f.stat().st_size}
            for f in sorted(download_dir.iterdir(), key=lambda x: x.name.lower())
            if f.is_file() and f.suffix.lower() in _VIDEO_EXTS
        ]

        return jsonify({"success": True, "series": series, "movies": movies, "files": loose_files})

    @app.route("/api/files/delete", methods=["POST"])
    @login_required
    def api_files_delete():
        body = request.get_json(force=True, silent=True) or {}
        path_str = body.get("path", "")
        if not path_str:
            return jsonify({"success": False, "error": "No path provided"})

        target = Path(path_str)
        prefs = _load_prefs()
        download_dir = Path(prefs.get("download_dir", "downloads")).resolve()

        try:
            target.resolve().relative_to(download_dir)
        except ValueError:
            return jsonify({"success": False, "error": "Path is outside the download directory"})

        if not target.exists():
            return jsonify({"success": False, "error": "File not found"})
        if not target.is_file():
            return jsonify({"success": False, "error": "Path is not a file"})

        target.unlink()
        return jsonify({"success": True})

    @app.route("/api/files/stream")
    @login_required
    def api_files_stream():
        # Passed as a query param (not a path segment) because absolute paths
        # start with "/" — Werkzeug's merge_slashes redirect would otherwise
        # strip that leading slash and turn the path relative, breaking lookups.
        file_path = request.args.get("path", "")
        if not file_path:
            abort(404)
        target = Path(file_path)
        prefs = _load_prefs()
        download_dir = Path(prefs.get("download_dir", "downloads")).resolve()
        try:
            target.resolve().relative_to(download_dir)
        except ValueError:
            abort(403)
        if not target.exists() or not target.is_file():
            abort(404)
        return send_file(str(target.resolve()), conditional=True)

    # ── API: watch progress ───────────────────────────────────────────────────

    @app.route("/api/watch-progress", methods=["GET", "POST"])
    @login_required
    def api_watch_progress():
        username = session.get("username") if server_mode else None
        if request.method == "GET":
            with _progress_lock:
                progress = _load_progress(username)
            return jsonify({"success": True, "progress": progress})

        body = request.get_json(force=True, silent=True) or {}
        file_path = body.get("file", "")
        current_time = float(body.get("current_time", 0))
        duration = float(body.get("duration", 0))
        percentage = round(current_time / duration * 100, 2) if duration > 0 else 0

        with _progress_lock:
            progress = _load_progress(username)
            previous = progress.get(file_path)
            progress[file_path] = {
                "current_time": current_time,
                "duration": duration,
                "percentage": percentage,
                "last_watched": time.time(),
            }
            _save_progress(progress, username)

        # Pings fire every 5s during playback (see shared.jsx saveProgress) —
        # accumulate the elapsed playback time for the admin Users stats
        # panel, capping the delta so a seek doesn't inflate the total.
        if server_mode and username and previous:
            delta = current_time - previous.get("current_time", current_time)
            _add_watch_seconds(username, min(max(delta, 0), 15))
        return jsonify({"success": True})

    @app.route("/api/continue-watching")
    @login_required
    def api_continue_watching():
        username = session.get("username") if server_mode else None
        with _progress_lock:
            progress = _load_progress(username)
        prefs = _load_prefs()
        items = _build_continue_watching(progress, prefs.get("download_dir", "downloads"))
        return jsonify({"success": True, "items": items})

    # ── API: popular & new (homepage grids) ───────────────────────────────────

    @app.route("/api/popular-new")
    @login_required
    def api_popular_new():
        force = request.args.get("force") == "true"
        data = _cached("aniworld", _site_aniworld.get_popular, force)
        return jsonify({"success": True, **data})

    @app.route("/api/popular-new-sto")
    @login_required
    def api_popular_new_sto():
        force = request.args.get("force") == "true"
        data = _cached("sto", _site_sto.get_popular, force)
        return jsonify({"success": True, **data})

    @app.route("/api/popular-new-movie4k")
    @login_required
    def api_popular_new_movie4k():
        force = request.args.get("force") == "true"
        data = _cached("movie4k", _site_movie4k.get_popular, force)
        return jsonify({"success": True, **data})

    @app.route("/api/popular-new-filmpalast")
    @login_required
    def api_popular_new_filmpalast():
        force = request.args.get("force") == "true"
        data = _cached("filmpalast", _site_filmpalast.get_popular, force)
        return jsonify({"success": True, **data})

    # ── API: media stats ──────────────────────────────────────────────────────

    @app.route("/api/media-stats")
    @login_required
    def api_media_stats():
        prefs = _load_prefs()
        download_dir = Path(prefs.get("download_dir", "downloads"))
        if not download_dir.is_dir():
            return jsonify({"success": True, "series": 0, "seasons": 0, "episodes": 0, "size": "0 B"})

        series_count = season_count = episode_count = total_size = 0

        for series_dir in download_dir.iterdir():
            if not series_dir.is_dir():
                continue
            series_count += 1
            for sub in series_dir.iterdir():
                if sub.is_dir():
                    vids = [f for f in sub.iterdir() if f.is_file() and f.suffix.lower() in _VIDEO_EXTS]
                    if vids:
                        season_count += 1
                        episode_count += len(vids)
                        total_size += sum(f.stat().st_size for f in vids)
                elif sub.is_file() and sub.suffix.lower() in _VIDEO_EXTS:
                    episode_count += 1
                    total_size += sub.stat().st_size

        return jsonify({
            "success": True,
            "series": series_count,
            "seasons": season_count,
            "episodes": episode_count,
            "size": _human_size(total_size),
        })

    # ── API: admin ────────────────────────────────────────────────────────────

    @app.route("/api/admin/reload", methods=["POST"])
    @login_required
    def api_admin_reload():
        reload_modules()
        return jsonify({"success": True})

    @app.route("/api/debug/links", methods=["POST"])
    @login_required
    def api_debug_links():
        """Return raw get_links() output + page HTML snippet for a given episode URL."""
        body = request.get_json(force=True, silent=True) or {}
        url = body.get("url", "").strip()
        if not url:
            return jsonify({"success": False, "error": "No URL provided"})

        mod = get_site_module_for_url(url)
        if not mod:
            return jsonify({"success": False, "error": f"No site module for {url}"})

        try:
            resp = requests.get(url, headers=_HEADERS, timeout=15)
            page_html = resp.text
            status_code = resp.status_code
        except Exception as exc:
            page_html = f"[fetch error: {exc}]"
            status_code = 0

        soup = BeautifulSoup(page_html, "html.parser")
        lang_uls = soup.select("ul[data-lang-key]")
        lang_ul_html = [str(ul)[:500] for ul in lang_uls[:5]]

        links = mod.get_links(url)

        return jsonify({
            "success": True,
            "url": url,
            "site_module": mod.NAME,
            "http_status": status_code,
            "lang_ul_count": len(lang_uls),
            "lang_ul_html": lang_ul_html,
            "links_found": len(links),
            "links": links,
            "page_length": len(page_html),
            "page_snippet": page_html[:2000],
        })

    # ── API: push notifications ───────────────────────────────────────────────

    @app.route("/api/push/vapid-key")
    def api_push_vapid_key():
        if not _push:
            return jsonify({"success": False, "error": "Push not available"}), 503
        try:
            return jsonify({"success": True, "public_key": _push.get_vapid_public_key()})
        except Exception as exc:
            logger.exception("Failed to load/generate VAPID key")
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.route("/api/push/subscribe", methods=["POST"])
    @login_required
    def api_push_subscribe():
        if not _push:
            return jsonify({"success": False, "error": "Push not available"}), 503
        sub = request.get_json(force=True, silent=True) or {}
        if not sub.get("endpoint") or not sub.get("keys"):
            return jsonify({"success": False, "error": "Invalid subscription object"}), 400
        sub["username"] = session.get("username") if server_mode else None
        try:
            _push.add_subscription(sub)
            return jsonify({"success": True})
        except Exception as exc:
            logger.exception("Failed to store push subscription")
            return jsonify({"success": False, "error": str(exc)}), 500

    @app.route("/api/push/unsubscribe", methods=["POST"])
    @login_required
    def api_push_unsubscribe():
        if not _push:
            return jsonify({"success": False, "error": "Push not available"}), 503
        body = request.get_json(force=True, silent=True) or {}
        endpoint = body.get("endpoint", "")
        if endpoint:
            _push.remove_subscription(endpoint)
        return jsonify({"success": True})

    @app.route("/api/notifications/test", methods=["POST"])
    @login_required
    def api_test_notification():
        """Send a one-off notification to the caller's own notification center
        and their own push-subscribed device(s) — lets any user verify both
        delivery paths themselves without waiting for a real event."""
        if not _push:
            return jsonify({"success": False, "error": "Push not available"}), 503
        body = request.get_json(force=True, silent=True) or {}
        title = (body.get("title") or "Test Notification").strip()[:200] or "Test Notification"
        message = (body.get("body") or "This is a test notification from AnyLoader.").strip()[:500]

        username = session.get("username") if server_mode else None
        notif = _add_notification({"type": "test", "title": title, "body": message}, username=username)

        push_result = {"sent": 0, "total": 0}
        try:
            subs = _push.load_subscriptions()
            if username is not None:
                subs = [s for s in subs if s.get("username") == username]
            push_result["total"] = len(subs)
            push_result["sent"] = _push.send_push_to_user(username, {
                "title": title, "body": message, "tag": "test-notification", "url": "/",
            })
        except Exception:
            logger.exception("Test push notification failed")

        return jsonify({"success": True, "notification": notif, "push": push_result})

    # ── API: subscriptions ────────────────────────────────────────────────────

    @app.route("/api/subscriptions", methods=["GET", "POST"])
    @login_required
    def api_subscriptions():
        username = session.get("username") if server_mode else None
        if request.method == "POST":
            data = request.get_json(force=True, silent=True) or {}
            series_url = (data.get("series_url") or "").strip()
            title = (data.get("title") or "").strip()
            if not series_url or not title:
                return jsonify({"success": False, "error": "series_url and title are required"}), 400
            with _subs_lock:
                subs = _load_subs(username)
                if any(s["series_url"] == series_url for s in subs):
                    return jsonify({"success": False, "error": "Already subscribed"}), 409
                new_id = max((s.get("id", 0) for s in subs), default=0) + 1
                episode_count = _count_total_episodes(series_url)
                new_sub = {
                    "id": new_id,
                    "series_url": series_url,
                    "title": title,
                    "cover": data.get("cover") or "",
                    "site": data.get("site") or "",
                    "language": data.get("language") or "de-sub",
                    "notify": bool(data.get("notify", True)),
                    "auto_download": bool(data.get("auto_download", False)),
                    "last_episode_count": max(episode_count, 0),
                    # auto_downloaded_keys/pending_lang_keys are intentionally
                    # left unset — the subscription checker's first pass seeds
                    # them from the episodes that exist at that moment (see
                    # _check_subscriptions_once_inner), so auto-download only
                    # ever fires for episodes that show up *after* activation,
                    # never the existing back-catalogue.
                    "last_checked": datetime.now().isoformat(),
                    "created_at": datetime.now().isoformat(),
                }
                subs.append(new_sub)
                _save_subs(subs, username)
            if new_sub["auto_download"] and not _SERVER_MODE:
                threading.Thread(target=_check_subscriptions_once, args=(username,), daemon=True).start()
            return jsonify({"success": True, "subscription": new_sub})
        # GET
        with _subs_lock:
            subs = _load_subs(username)
        subs = [_with_cached_episodes(s, s.get("series_url", ""), snake=True) for s in subs]
        return jsonify({
            "success": True,
            "subscriptions": subs,
            "next_check_at": _next_check_at,
            "check_interval": _load_prefs().get("check_interval", 6),
        })

    # ── API: favourites ───────────────────────────────────────────────────────

    @app.route("/api/favourites", methods=["GET", "POST"])
    @login_required
    def api_favourites():
        username = session.get("username") if server_mode else None
        if request.method == "POST":
            data = request.get_json(force=True, silent=True) or {}
            picks = data.get("picks")
            if not isinstance(picks, list):
                return jsonify({"success": False, "error": "picks must be a list"}), 400
            with _favs_lock:
                _save_favourites(picks, username)
            return jsonify({"success": True})
        # GET
        with _favs_lock:
            picks = _load_favourites(username)
        picks = [_with_cached_episodes(p, p.get("url") or p.get("series_url", ""), snake=False) for p in picks]
        return jsonify({"success": True, "picks": picks})

    @app.route("/api/subscriptions/check-url", methods=["GET", "POST"])
    @login_required
    def api_subscriptions_check_url():
        username = session.get("username") if server_mode else None
        data = request.get_json(force=True, silent=True) or {}
        url = (data.get("series_url") or request.args.get("series_url") or "").strip()
        if not url:
            return jsonify({"success": True, "subscription": None})
        with _subs_lock:
            subs = _load_subs(username)
        found = next((s for s in subs if s["series_url"] == url), None)
        return jsonify({"success": True, "subscription": found})

    @app.route("/api/subscriptions/check", methods=["POST"])
    @login_required
    def api_subscriptions_check():
        username = session.get("username") if server_mode else None
        threading.Thread(target=_check_subscriptions_once, args=(username,), daemon=True).start()
        return jsonify({"success": True, "message": "Subscription check started"})

    # ── API: library recache ─────────────────────────────────────────────────

    @app.route("/api/library/recache", methods=["POST"])
    @login_required
    def api_library_recache():
        username = session.get("username") if server_mode else None
        threading.Thread(target=_recache_library_once, args=(username, True), daemon=True).start()
        return jsonify({"success": True, "message": "Library recache started"})

    # ── API: notifications ─────────────────────────────────────────────────────

    @app.route("/api/notifications")
    @login_required
    def api_notifications():
        username = session.get("username") if server_mode else None
        with _notifications_lock:
            notifs = _load_notifications(username)
        return jsonify({"success": True, "notifications": notifs})

    @app.route("/api/notifications/read-all", methods=["POST"])
    @login_required
    def api_notifications_read_all():
        username = session.get("username") if server_mode else None
        with _notifications_lock:
            notifs = _load_notifications(username)
            for n in notifs:
                n["read"] = True
            _save_notifications(notifs, username)
        return jsonify({"success": True})

    @app.route("/api/notifications/<int:notif_id>", methods=["PUT", "DELETE"])
    @login_required
    def api_notification_item(notif_id):
        username = session.get("username") if server_mode else None
        with _notifications_lock:
            notifs = _load_notifications(username)
            if request.method == "DELETE":
                notifs = [n for n in notifs if n.get("id") != notif_id]
                _save_notifications(notifs, username)
                return jsonify({"success": True})
            data = request.get_json(force=True, silent=True) or {}
            for n in notifs:
                if n.get("id") == notif_id:
                    if "read" in data:
                        n["read"] = bool(data["read"])
                    _save_notifications(notifs, username)
                    return jsonify({"success": True, "notification": n})
        return jsonify({"success": False, "error": "Not found"}), 404

    @app.route("/api/subscriptions/<int:sub_id>", methods=["GET", "PUT", "DELETE"])
    @login_required
    def api_subscription_item(sub_id):
        username = session.get("username") if server_mode else None
        if request.method == "DELETE":
            with _subs_lock:
                subs = _load_subs(username)
                subs = [s for s in subs if s.get("id") != sub_id]
                _save_subs(subs, username)
            return jsonify({"success": True})
        if request.method == "PUT":
            data = request.get_json(force=True, silent=True) or {}
            newly_activated = False
            with _subs_lock:
                subs = _load_subs(username)
                for s in subs:
                    if s.get("id") == sub_id:
                        if "language" in data:
                            s["language"] = data["language"]
                        if "notify" in data:
                            s["notify"] = bool(data["notify"])
                        if "auto_download" in data:
                            new_auto = bool(data["auto_download"])
                            if new_auto and not s.get("auto_download"):
                                newly_activated = True
                                # Re-arm the baseline so the checker re-seeds it from
                                # scratch on its next pass — only episodes that appear
                                # from this activation onward (in the language just
                                # chosen above) get auto-downloaded, never the
                                # existing back-catalogue.
                                s.pop("auto_downloaded_keys", None)
                                s.pop("pending_lang_keys", None)
                            s["auto_download"] = new_auto
                        _save_subs(subs, username)
                        if newly_activated and not _SERVER_MODE:
                            threading.Thread(target=_check_subscriptions_once, args=(username,), daemon=True).start()
                        return jsonify({"success": True, "subscription": s})
            return jsonify({"success": False, "error": "Not found"}), 404
        # GET
        with _subs_lock:
            subs = _load_subs(username)
        sub = next((s for s in subs if s.get("id") == sub_id), None)
        if not sub:
            return jsonify({"success": False, "error": "Not found"}), 404
        return jsonify({"success": True, "subscription": sub})

    # ── API: AniSkip ──────────────────────────────────────────────────────────

    @app.route("/api/aniskip")
    @login_required
    def api_aniskip():
        """Resolve anime OP/ED skip-timestamps for a given title + episode via
        AniList (MAL-ID lookup) and api.aniskip.com.  Returns
          { "success": true, "op": {"start": N, "end": N} | null,
                             "ed": {"start": N, "end": N} | null }
        On any lookup failure (non-anime, no data, network error) both fields
        are null — the caller shows no button.
        """
        title   = (request.args.get("title") or "").strip()
        episode = request.args.get("episode", type=int)

        empty = jsonify({"success": True, "op": None, "ed": None})
        if not title or episode is None or episode < 1:
            return empty

        cache_key = f"{title}\x00{episode}"
        now = time.time()
        with _aniskip_lock:
            if cache_key in _aniskip_result_cache:
                result, exp = _aniskip_result_cache[cache_key]
                if now < exp:
                    return jsonify({"success": True, **result})

        mal_id = _lookup_aniskip_mal_id(title)
        if not mal_id:
            return empty

        try:
            r = _aniskip_session.get(
                f"https://api.aniskip.com/v2/skip-times/{mal_id}/{episode}",
                params=[("types[]", "op"), ("types[]", "ed"), ("episodeLength", 0)],
                timeout=5,
            )
            r.raise_for_status()
            data = r.json()
        except Exception:
            return empty

        op = ed = None
        if data.get("found"):
            for item in data.get("results", []):
                iv  = item.get("interval", {})
                st  = item.get("skipType", "")
                seg = {"start": iv.get("startTime", 0), "end": iv.get("endTime", 0)}
                if st in ("op", "mixed-op") and op is None:
                    op = seg
                elif st in ("ed", "mixed-ed") and ed is None:
                    ed = seg

        result = {"op": op, "ed": ed}
        with _aniskip_lock:
            _aniskip_result_cache[cache_key] = (result, now + _ANISKIP_RESULT_TTL)
        return jsonify({"success": True, **result})
