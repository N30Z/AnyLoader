"""
Manages the download queue.

Flow per episode URL:
  1. Resolve site module from the URL's domain.
  2. Call site_module.get_links(url) → list of hoster links.
  3. Filter by requested language, then try each link in order.
  4. For each link, look up an extractor by hoster domain.
     Unknown hosters are logged to data/unknown_providers.json.
  5. Extract the direct media URL (m3u8 / mp4).
  6. Download the file, tracking byte-level progress.

Queue is stored in memory. The frontend polls /api/queue-status every 2 s.

Expected API contract (implemented by the Flask routes layer, not here):

  POST /api/download
    body: { episode_urls, language, anime_title, cover, provider }
    → { success: true, ids: ["uuid", ...] }

  GET /api/queue-status
    → { success: true, queue: { active: [...], completed: [...] } }

  POST /api/queue/cancel/<id>
    → { success: true }
"""

import json
import logging
import re
import subprocess
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

logger = logging.getLogger(__name__)

from core.cover_downloader import download_cover
from core.module_loader import (
    get_extractor_for_url,
    get_site_module_for_url,
    log_unknown_provider,
)

_lock = threading.Lock()
_queue: dict[str, dict] = {}  # id → entry

# Server-mode "direct download" staging (download → convert → fetch to device).
DIRECT_DOWNLOAD_LIMIT = 10
DIRECT_DOWNLOAD_TTL_S = 30 * 60


# ── public API ────────────────────────────────────────────────────────────────

def enqueue(
    episodes: list[dict],
    anime_title: str,
    language: str | None,
    preferences: dict,
    series_url: str = "",
    site: str = "",
    cover: str = "",
) -> list[str]:
    """
    Queue one download per episode dict.  Returns the list of assigned download IDs.

    Args:
        episodes:      List of dicts with at least "url", optionally "season",
                       "episode", and "all_urls" (list of {site, url} for multi-source).
        anime_title:   Display title used for grouping in the frontend.
        language:      Preferred language code ("de-dub", "en-sub", "de-sub").
        preferences:   Dict with at least "download_dir" and optionally
                       "preferred_hoster" (domain substring, e.g. "voe").
        cover:         Cover image URL from the search result, saved alongside
                       the downloaded media so the library can show it offline.
    """
    ids = []
    stagger = len(episodes) >= 3
    for i, ep in enumerate(episodes):
        url = ep["url"]
        season = ep.get("season")
        episode = ep.get("episode")
        all_urls = ep.get("all_urls")  # list of {site, url} or None
        logger.debug(
            "enqueue ep[%d]: url=%s  all_urls_count=%s  all_urls=%s",
            i, url, len(all_urls) if all_urls else 0, all_urls,
        )
        entry = _make_entry(url, anime_title, language, season, episode, all_urls, series_url, site, cover)
        with _lock:
            _queue[entry["id"]] = entry
        stagger_delay = int(preferences.get("stagger_delay", 1))
        start_delay = i * stagger_delay if stagger else 0
        t = threading.Thread(
            target=_worker,
            args=(entry["id"], url, language, preferences, start_delay),
            daemon=True,
        )
        t.start()
        ids.append(entry["id"])
    return ids


def get_queue_status(username: str | None = None) -> dict:
    """
    Return the queue split into active and completed lists.
    Matches the shape the frontend expects from /api/queue-status.

    When `username` is given (server mode), only entries owned by that user
    are returned.
    """
    active, completed = [], []
    with _lock:
        for entry in _queue.values():
            if username is not None and entry.get("username") != username:
                continue
            if entry["status"] in ("completed", "error", "cancelled"):
                completed.append(dict(entry))
            else:
                active.append(dict(entry))
    return {"active": active, "completed": completed}


def restart(download_id: str, preferences: dict, username: str | None = None) -> bool:
    """Re-queue a failed or cancelled download using the same URL and language."""
    with _lock:
        entry = _queue.get(download_id)
        if not entry or entry["status"] not in ("error", "cancelled"):
            return False
        if username is not None and entry.get("username") != username:
            return False
        entry.update({
            "status": "pending",
            "progress": 0.0,
            "current_episode_progress": 0.0,
            "downloaded_bytes": 0,
            "total_bytes": 0,
            "speed_bps": 0.0,
            "eta_s": None,
            "file_path": None,
            "error": None,
        })
        url = entry["url"]
        language = entry["language"]

    t = threading.Thread(
        target=_worker,
        args=(download_id, url, language, preferences),
        daemon=True,
    )
    t.start()
    return True


def cancel(download_id: str, username: str | None = None) -> bool:
    """Cancel an active download, or remove a finished one.

    For server-mode "direct download" entries, ``username`` must match the
    entry's owner. A finished direct-download entry is removed entirely
    (and its temp file deleted) — this is what the queue's "Remove" action
    triggers for ready-to-fetch items.
    """
    file_to_remove: str | None = None
    with _lock:
        entry = _queue.get(download_id)
        if not entry:
            return False
        if entry.get("is_direct"):
            if username is not None and entry.get("username") != username:
                return False
            if entry["status"] in ("completed", "error", "cancelled"):
                file_to_remove = entry.get("file_path")
                del _queue[download_id]
                ok = True
            else:
                entry["status"] = "cancelled"
                ok = True
        elif entry["status"] not in ("completed", "error", "cancelled"):
            entry["status"] = "cancelled"
            ok = True
        else:
            ok = False
    if file_to_remove:
        _safe_unlink(Path(file_to_remove))
    return ok


def get_entry(download_id: str) -> dict | None:
    with _lock:
        e = _queue.get(download_id)
        return dict(e) if e else None


def finish_direct_download(download_id: str, success: bool, error: str | None = None) -> None:
    if success:
        _set(download_id, status="completed", progress=100.0, current_episode_progress=100.0)
    else:
        _set(download_id, status="error", error=error or "Download failed")


def is_cancelled(download_id: str) -> bool:
    return _is_cancelled(download_id)


# ── server-mode staged direct downloads ─────────────────────────────────────
#
# Flow: client requests a download → server stages it (download to a per-user
# temp dir, converting to MP4 if needed) while a queue entry shows progress →
# once "ready", the client fetches the finished file and the temp file is
# removed (or expires after DIRECT_DOWNLOAD_TTL_S if never fetched).

def count_pending_direct_downloads(username: str) -> int:
    """Count this user's staged direct downloads that haven't been fetched yet
    (active, converting, or completed-but-not-yet-downloaded)."""
    with _lock:
        return sum(
            1 for e in _queue.values()
            if e.get("is_direct") and e.get("username") == username
            and e["status"] not in ("error", "cancelled")
        )


def register_staged_download(anime_title: str, season: int | None, episode: int | None,
                               username: str, series_url: str = "", site: str = "") -> str | None:
    """Add a queue entry for a staged server-mode direct download.

    Returns None if the user has reached DIRECT_DOWNLOAD_LIMIT pending entries.
    """
    if count_pending_direct_downloads(username) >= DIRECT_DOWNLOAD_LIMIT:
        return None
    entry = _make_entry("", anime_title, None, season, episode, None, series_url, site)
    entry.update({
        "status": "downloading",
        "is_direct": True,
        "username": username,
        "created_at": time.time(),
        "ready": False,
    })
    with _lock:
        _queue[entry["id"]] = entry
    return entry["id"]


def set_stage(download_id: str, stage: str) -> None:
    """Switch a staged direct download to its next stage ("converting"),
    resetting progress for that stage."""
    _set(download_id, status=stage, progress=0.0, current_episode_progress=0.0)


def download_to_temp(download_id: str, url: str, headers: dict, dest: Path) -> tuple[bool, str, str]:
    """Download `url` to `dest`, updating queue progress for `download_id`.

    Returns (success, detail, content_type) where detail is "cancelled" or an
    error message.
    """
    try:
        resp = requests.get(url, stream=True, timeout=30, headers=headers)
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "")
        total = int(resp.headers.get("Content-Length") or 0)
        downloaded = 0
        last_update = 0.0
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if _is_cancelled(download_id):
                    return False, "cancelled", content_type
                if not chunk:
                    continue
                f.write(chunk)
                downloaded += len(chunk)
                now = time.monotonic()
                if now - last_update > 0.3:
                    pct = round(min(downloaded / total * 100, 99.9), 1) if total else 0.0
                    _set(download_id, progress=pct, current_episode_progress=pct,
                         downloaded_bytes=downloaded, total_bytes=total)
                    last_update = now
        return True, "", content_type
    except Exception as exc:
        return False, str(exc), ""


def mark_ready(download_id: str, file_path: Path, filename: str) -> None:
    """Mark a staged direct download as finished and ready to be fetched."""
    size = file_path.stat().st_size if file_path.exists() else 0
    _set(
        download_id,
        status="completed",
        progress=100.0,
        current_episode_progress=100.0,
        file_path=str(file_path),
        download_filename=filename,
        file_size=size,
        ready=True,
        completed_at=time.time(),
    )


def get_ready_entry(download_id: str, username: str) -> dict | None:
    """Return a ready-to-fetch direct-download entry owned by `username`."""
    with _lock:
        e = _queue.get(download_id)
        if e and e.get("is_direct") and e.get("username") == username and e.get("ready"):
            return dict(e)
    return None


def delete_direct_download(download_id: str, username: str | None = None) -> bool:
    """Remove a staged direct-download entry and delete its temp file, if any."""
    with _lock:
        e = _queue.get(download_id)
        if not e or not e.get("is_direct"):
            return False
        if username is not None and e.get("username") != username:
            return False
        file_path = e.get("file_path")
        del _queue[download_id]
    if file_path:
        _safe_unlink(Path(file_path))
    return True


def cleanup_expired_direct_downloads() -> None:
    """Remove ready-but-unfetched direct downloads older than the TTL."""
    now = time.time()
    expired_ids = []
    with _lock:
        for did, e in _queue.items():
            if e.get("is_direct") and e.get("ready") and e.get("completed_at"):
                if now - e["completed_at"] > DIRECT_DOWNLOAD_TTL_S:
                    expired_ids.append(did)
    for did in expired_ids:
        delete_direct_download(did)


def start_direct_download_cleanup() -> None:
    """Start a background thread that periodically expires stale staged downloads."""
    def _loop():
        while True:
            time.sleep(60)
            try:
                cleanup_expired_direct_downloads()
            except Exception:
                logger.exception("direct-download cleanup failed")
    threading.Thread(target=_loop, daemon=True).start()


# ── helper HLS staging (server-side segment download for the Helper) ───────
#
# Flow: /api/helper/resolve registers a "pending" stage for an .m3u8
# candidate (cheap — no network yet). The Helper only starts the underlying
# download (get_or_start_hls_stage) once it actually polls the stage's
# status/file endpoints — i.e. when it has fallen through to this candidate.
# The background worker resolves the playlist (master → variant) and
# concatenates every segment into one raw .ts file, a plain sequential
# download/write like download_to_temp. The Helper polls /status until
# "ready", then downloads /file with its normal resumable ranged GET and
# remuxes the local .ts to MP4 with its own ffmpeg — no network I/O during
# that remux, so it can't hit the Cloudflare/SChannel TLS issues that affect
# a live ffmpeg fetch through /api/helper/stream-proxy or stream-remux.

HLS_STAGE_TTL_S = 30 * 60
HLS_STAGE_SEGMENT_RETRIES = 3
HLS_STAGE_PARALLEL_SEGS = 4   # segments fetched concurrently per batch

_hls_stage_lock = threading.Lock()

# Extraction cache: direct media URLs returned by extractors are valid for at
# least 30 minutes, so caching them avoids re-running the same extractor when
# a download retries or multiple workers race on the same episode.
_EXTRACTION_CACHE_TTL = 1800  # 30 min
_extraction_cache: dict[str, tuple[str, float]] = {}   # hoster_url → (direct_url, expires_at)
_extraction_cache_lock = threading.Lock()
_hls_stages: dict[str, dict] = {}


def register_hls_stage(m3u8_url: str, headers: dict, dest_dir: Path) -> str:
    """Register a pending HLS stage for `m3u8_url`. Returns a stage id used to
    build the /api/helper/hls-stage/<id>/{status,file} URLs. The download
    doesn't start until get_or_start_hls_stage() is first called, so a
    candidate the Helper never tries costs nothing."""
    stage_id = uuid.uuid4().hex
    with _hls_stage_lock:
        _hls_stages[stage_id] = {
            "status": "pending",
            "m3u8_url": m3u8_url,
            "headers": headers,
            "path": dest_dir / f"hls_stage_{stage_id}.ts",
            "bytes": 0,
            "error": None,
            "created_at": time.time(),
            "ready_at": None,
        }
    return stage_id


def get_or_start_hls_stage(stage_id: str) -> dict | None:
    """Return the stage's current state, starting its background download on
    first call. Returns None if stage_id is unknown (expired/never existed)."""
    start = False
    with _hls_stage_lock:
        entry = _hls_stages.get(stage_id)
        if not entry:
            return None
        if entry["status"] == "pending":
            entry["status"] = "downloading"
            start = True
        result = dict(entry)
    if start:
        threading.Thread(target=_run_hls_stage, args=(stage_id,), daemon=True).start()
    return result


def get_hls_stage(stage_id: str) -> dict | None:
    with _hls_stage_lock:
        entry = _hls_stages.get(stage_id)
        return dict(entry) if entry else None


def _set_hls_stage(stage_id: str, **kwargs) -> None:
    with _hls_stage_lock:
        if stage_id in _hls_stages:
            _hls_stages[stage_id].update(kwargs)


def delete_hls_stage(stage_id: str) -> bool:
    with _hls_stage_lock:
        entry = _hls_stages.pop(stage_id, None)
    if not entry:
        return False
    _safe_unlink(entry["path"])
    return True


def cleanup_expired_hls_stages() -> None:
    """Remove finished (ready/error) stages past the TTL, and abandoned
    pending/downloading stages that have been sitting around too long."""
    now = time.time()
    expired = []
    with _hls_stage_lock:
        for sid, e in _hls_stages.items():
            ts = e.get("ready_at") or e["created_at"]
            if now - ts > HLS_STAGE_TTL_S:
                expired.append(sid)
    for sid in expired:
        delete_hls_stage(sid)


def start_hls_stage_cleanup() -> None:
    """Start a background thread that periodically expires stale HLS stages."""
    def _loop():
        while True:
            time.sleep(60)
            try:
                cleanup_expired_hls_stages()
            except Exception:
                logger.exception("hls-stage cleanup failed")
    threading.Thread(target=_loop, daemon=True).start()


def _resolve_hls_segments(m3u8_url: str, headers: dict) -> tuple[list[str] | None, bool]:
    """Fetch m3u8_url (master or variant) and return (segment_urls, encrypted).

    Resolves a master playlist to its highest-bandwidth variant. encrypted is
    True if the variant has an #EXT-X-KEY with METHOD other than NONE — the
    raw-concatenation staging path can't handle AES-128 segments (no key is
    delivered to the Helper's local ffmpeg), so callers should skip staging in
    that case. Returns (None, False) if the playlist has no segments.
    """
    resp = requests.get(m3u8_url, headers=headers, timeout=30)
    resp.raise_for_status()
    text = resp.text
    base = m3u8_url
    lines = [l.strip() for l in text.splitlines() if l.strip()]

    if any(l.startswith("#EXT-X-STREAM-INF") for l in lines):
        best_url, best_bw = None, -1
        for i, l in enumerate(lines):
            if l.startswith("#EXT-X-STREAM-INF") and i + 1 < len(lines) and not lines[i + 1].startswith("#"):
                m = re.search(r"BANDWIDTH=(\d+)", l)
                bw = int(m.group(1)) if m else 0
                if bw > best_bw:
                    best_bw, best_url = bw, urljoin(base, lines[i + 1])
        if not best_url:
            return None, False
        resp = requests.get(best_url, headers=headers, timeout=30)
        resp.raise_for_status()
        text = resp.text
        base = best_url
        lines = [l.strip() for l in text.splitlines() if l.strip()]

    encrypted = any(
        l.startswith("#EXT-X-KEY") and "METHOD=NONE" not in l.upper()
        for l in lines
    )
    segments = [urljoin(base, l) for l in lines if l and not l.startswith("#")]
    return (segments or None), encrypted


def _fetch_hls_segment(seg_url: str, headers: dict) -> bytes:
    """Fetch one HLS segment with retry; raises on all failures."""
    last_exc: Exception | None = None
    for attempt in range(HLS_STAGE_SEGMENT_RETRIES):
        try:
            resp = requests.get(seg_url, headers=headers, timeout=30)
            resp.raise_for_status()
            return resp.content
        except Exception as exc:
            last_exc = exc
            time.sleep(0.5 * (attempt + 1))
    raise last_exc  # type: ignore[misc]


def _extract_one(
    link: dict, download_id: str, base_url: str
) -> tuple[str | None, str, bool]:
    """Attempt to resolve one hoster link to a direct media URL.

    Returns (direct_url | None, resolved_hoster_url, is_unknown_hoster).
    is_unknown_hoster=True means no extractor exists; the caller should add
    the link to the yt-dlp fallback list.
    """
    hoster_url = link.get("url", "")
    if not hoster_url:
        return None, hoster_url, False

    # If the site already provided a pre-resolved direct URL, use it.
    direct_from_link = link.get("direct") or link.get("direct_url")
    if direct_from_link:
        return direct_from_link, hoster_url, False

    # Check extraction cache before hitting the network.
    with _extraction_cache_lock:
        if hoster_url in _extraction_cache:
            cached_url, exp = _extraction_cache[hoster_url]
            if time.time() < exp:
                return cached_url, hoster_url, False

    # Resolve s.to /r?t=... redirect tokens (Camoufox-based, may be slow).
    resolved_url = hoster_url
    from sites import s_to as _s_to_module
    if _s_to_module.is_sto_redirect(hoster_url):
        from sites.sto_resolve import resolve_link as _sto_resolve
        episode_url = link.get("_episode_url") or base_url
        _set(download_id, status="resolving")
        try:
            resolved_url = _sto_resolve(
                hoster_url,
                session=_s_to_module._session,
                episode_url=episode_url,
            )
        except Exception as exc:
            logger.warning("s.to resolve_link failed for %s: %s", hoster_url[:60], exc)
            return None, hoster_url, False

    extractor = get_extractor_for_url(resolved_url)
    # Special-case: Filmo minted tokens (filmo.to/n/...) that reference hosters
    # like Byse may still be on the filmo domain but need the hoster extractor.
    if (not extractor) and "/n/" in resolved_url:
        hoster_name = (link.get('hoster') or '').lower()
        if 'byse' in hoster_name:
            try:
                ext = get_extractor_for_url('https://byse.to')
                if ext and hasattr(ext, 'extract'):
                    direct = ext.extract(resolved_url)
                    if direct:
                        return direct, resolved_url, False
            except Exception:
                pass
    if not extractor:
        log_unknown_provider(resolved_url)
        return None, resolved_url, True  # is_unknown — caller adds to unknown_links

    _set(download_id, status="extracting")
    try:
        direct_url = extractor.extract(resolved_url)
    except Exception as exc:
        logger.warning("Extractor failed for %s: %s", resolved_url[:60], exc)
        return None, resolved_url, False

    if direct_url:
        with _extraction_cache_lock:
            _extraction_cache[resolved_url] = (direct_url, time.time() + _EXTRACTION_CACHE_TTL)
    return direct_url, resolved_url, False


def _run_hls_stage(stage_id: str) -> None:
    entry = get_hls_stage(stage_id)
    if not entry:
        return
    path: Path = entry["path"]
    headers = entry["headers"]
    try:
        segments, encrypted = _resolve_hls_segments(entry["m3u8_url"], headers)
        if not segments or encrypted:
            _set_hls_stage(stage_id, status="error", ready_at=time.time(),
                            error="encrypted playlist" if encrypted else "no segments found")
            return

        seg_headers = dict(headers)
        seg_headers["Accept-Encoding"] = "identity"
        total = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            for batch_start in range(0, len(segments), HLS_STAGE_PARALLEL_SEGS):
                if get_hls_stage(stage_id) is None:
                    _safe_unlink(path)
                    return
                batch = segments[batch_start : batch_start + HLS_STAGE_PARALLEL_SEGS]
                # Fetch up to HLS_STAGE_PARALLEL_SEGS segments concurrently; write in order.
                with ThreadPoolExecutor(max_workers=len(batch)) as pool:
                    futures = [pool.submit(_fetch_hls_segment, u, seg_headers) for u in batch]
                    seg_data = [f.result() for f in futures]  # raises on any failure
                for data in seg_data:
                    f.write(data)
                    total += len(data)
                _set_hls_stage(stage_id, bytes=total)

        _set_hls_stage(stage_id, status="ready", bytes=total, ready_at=time.time())
    except Exception as exc:
        _safe_unlink(path)
        _set_hls_stage(stage_id, status="error", error=str(exc), ready_at=time.time())
        logger.error("hls-stage: failed for %s: %s", entry["m3u8_url"], exc)


def remux_hls_to_mp4(download_id: str, url: str, user_agent: str, dest: Path) -> tuple[bool, str]:
    """
    Remux an HLS stream to `dest` as MP4 via ffmpeg, updating queue progress for
    `download_id` as it goes. Retries once without the aac_adtstoasc bitstream
    filter if the first attempt fails (for non-AAC audio).

    Returns (success, detail) where detail is "cancelled" or an ffmpeg stderr tail.
    """
    detail = ""
    for extra_args in (["-bsf:a", "aac_adtstoasc"], []):
        dest.unlink(missing_ok=True)
        ok, detail = _run_ffmpeg_remux(download_id, url, user_agent, dest, extra_args)
        if ok or detail == "cancelled":
            return ok, detail
    return False, detail


_FFMPEG_HLS_EXT_ARGS: list[str] | None = None


def ffmpeg_hls_extension_args() -> list[str]:
    """-allowed_extensions ALL, plus -allowed_segment_extensions ALL and
    -extension_picky 0 on ffmpeg builds that support them (added in FFmpeg 8),
    so the hls demuxer doesn't reject playlists/segments whose URLs don't end
    in a recognized extension — e.g. the query-string-bearing URLs from
    /api/stream-proxy. FFmpeg 8's test_segment() returns immediately if
    extension_picky is 0, which alone disables both the
    "not in allowed_segment_extensions" and "detected format ... mismatches
    allowed extensions" errors; allowed_segment_extensions ALL is kept too for
    defense in depth. Probed once and cached, since older ffmpeg errors out
    entirely on these unrecognized options.
    """
    global _FFMPEG_HLS_EXT_ARGS
    if _FFMPEG_HLS_EXT_ARGS is None:
        args = ["-allowed_extensions", "ALL"]
        try:
            out = subprocess.run(
                ["ffmpeg", "-hide_banner", "-h", "demuxer=hls"],
                capture_output=True, text=True, timeout=10,
            ).stdout
            if "allowed_segment_extensions" in out:
                args += ["-allowed_segment_extensions", "ALL"]
            if "extension_picky" in out:
                args += ["-extension_picky", "0"]
        except Exception:
            pass
        _FFMPEG_HLS_EXT_ARGS = args
    return _FFMPEG_HLS_EXT_ARGS


def ffmpeg_hls_stability_args() -> list[str]:
    """Input-side ffmpeg options that stabilize HLS segment fetches over
    flaky/proxied connections.

    -seekable 0 tells ffmpeg's http protocol the input isn't seekable, so it
    never issues a Range request for a segment in the first place — segments
    are always fetched as a plain full GET, matching the proxy's verbatim
    passthrough (_proxy_segment in core/routes.py) and avoiding the
    byte-splicing that corrupts the mpegts/AAC stream ffmpeg is assembling.
    On a network error mid-segment, -reconnect/-reconnect_streamed/
    -reconnect_on_network_error/-reconnect_on_http_error make ffmpeg reopen
    the same segment URL from scratch instead of aborting — this is what
    turns a transient "tls: bad record MAC" / SChannel 0x80090330 / "Packet
    corrupt" / AAC ADTS error into a transparent retry instead of a failed
    download. -rw_timeout bounds how long ffmpeg waits on a stalled read
    before treating it as an error worth reconnecting over.
    """
    return [
        "-seekable", "0",
        "-reconnect", "1",
        "-reconnect_streamed", "1",
        "-reconnect_on_network_error", "1",
        "-reconnect_on_http_error", "4xx,5xx",
        "-reconnect_delay_max", "2",
        "-rw_timeout", "15000000",
    ]


def _run_ffmpeg_remux(download_id: str, url: str, user_agent: str, dest: Path,
                       extra_args: list[str]) -> tuple[bool, str]:
    cmd = [
        "ffmpeg", "-y",
        "-headers", f"User-Agent: {user_agent}\r\n",
        *ffmpeg_hls_extension_args(),
        *ffmpeg_hls_stability_args(),
        "-fflags", "+genpts",
        "-i", url,
        "-c", "copy",
        *extra_args,
        "-movflags", "+faststart",
        "-f", "mp4",
        str(dest),
    ]
    return _run_ffmpeg_progress(download_id, cmd, dest)


def convert_to_mp4(download_id: str, src: Path, dest: Path) -> tuple[bool, str]:
    """Remux a local file to MP4 (no re-encode), updating queue progress for
    `download_id`. Used for the "convert" stage of a staged direct download
    when the downloaded file isn't already an MP4.

    Returns (success, detail) where detail is "cancelled" or an ffmpeg stderr tail.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", str(src),
        "-c", "copy",
        "-movflags", "+faststart",
        "-f", "mp4",
        str(dest),
    ]
    return _run_ffmpeg_progress(download_id, cmd, dest)


def _run_ffmpeg_progress(download_id: str, cmd: list[str], dest: Path) -> tuple[bool, str]:
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    stderr_tail: list[str] = []
    duration_s: float | None = None
    buf = b""
    while True:
        chunk = proc.stderr.read(4096)
        if not chunk:
            break
        buf += chunk
        while b"\r" in buf or b"\n" in buf:
            idx_r = buf.find(b"\r")
            idx_n = buf.find(b"\n")
            if idx_r == -1:
                idx = idx_n
            elif idx_n == -1:
                idx = idx_r
            else:
                idx = min(idx_r, idx_n)
            line = buf[:idx].decode("utf-8", errors="replace")
            buf = buf[idx + 1:]
            if not line.strip():
                continue
            if _is_cancelled(download_id):
                proc.kill()
                proc.wait()
                return False, "cancelled"
            stderr_tail.append(line.rstrip())
            if len(stderr_tail) > 20:
                stderr_tail.pop(0)
            if duration_s is None:
                m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", line)
                if m:
                    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
                    duration_s = h * 3600 + mn * 60 + s
            m = re.search(r"time=(\d+):(\d+):(\d+\.?\d*)", line)
            if m and duration_s:
                h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
                elapsed = h * 3600 + mn * 60 + s
                pct = round(min(elapsed / duration_s * 100, 99.9), 1)
                _set(download_id, progress=pct, current_episode_progress=pct)
    if buf:
        line = buf.decode("utf-8", errors="replace").strip()
        if line:
            stderr_tail.append(line)
            if len(stderr_tail) > 20:
                stderr_tail.pop(0)
    proc.wait()
    if _is_cancelled(download_id):
        return False, "cancelled"
    if proc.returncode == 0 and dest.exists() and dest.stat().st_size > 0:
        return True, ""
    return False, "\n".join(stderr_tail[-10:])


# ── language metadata tagging ───────────────────────────────────────────────
#
# The language AnyLoader downloaded ("de-dub" / "en-sub" / "de-sub") is known
# from the site module's link metadata, but the hoster's own file almost never
# carries it — players/libraries (Plex, Jellyfin, mpv, VLC) then show the
# audio/subtitle tracks as "und" (undefined) instead of the correct language.
# After a download finishes, stamp the container's stream language tags to
# match what was actually requested.
#
# "-sub" variants pair foreign-language audio with German subtitles (that's
# what these sites mean by "German Sub" / "English Sub"), so only the
# subtitle track's language is known for "de-sub"; the audio's original
# language isn't reported and is left untouched.
_AUDIO_LANG_FOR_CODE: dict[str, str] = {
    "de-dub": "deu",
    "en-sub": "eng",
}
_SUB_LANG_FOR_CODE: dict[str, str] = {
    "en-sub": "deu",
    "de-sub": "deu",
}


def tag_language_metadata(dest: Path, language: str | None) -> None:
    """Best-effort: stamp `dest`'s audio/subtitle stream language tags to match
    `language` ("de-dub" / "en-sub" / "de-sub"). No-op if the language is
    unknown, the container isn't one ffmpeg can remux in place, or nothing
    needs tagging. Never raises — a tagging failure shouldn't fail the
    download that already succeeded.
    """
    if not language or dest.suffix.lower() not in (".mp4", ".m4v", ".mkv"):
        return
    audio_lang = _AUDIO_LANG_FOR_CODE.get(language)
    sub_lang = _SUB_LANG_FOR_CODE.get(language)
    if not audio_lang and not sub_lang:
        return

    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a,s",
             "-show_entries", "stream=index,codec_type", "-of", "csv=p=0", str(dest)],
            capture_output=True, text=True, timeout=30,
        )
        if probe.returncode != 0:
            return
        rows = [line.split(",") for line in probe.stdout.strip().splitlines() if line]
    except Exception as exc:
        logger.debug("tag_language_metadata: ffprobe failed for %s: %s", dest, exc)
        return

    metadata_args: list[str] = []
    audio_i = sub_i = 0
    for row in rows:
        codec_type = row[-1] if row else ""
        if codec_type == "audio":
            if audio_lang:
                metadata_args += [f"-metadata:s:a:{audio_i}", f"language={audio_lang}"]
            audio_i += 1
        elif codec_type == "subtitle":
            if sub_lang:
                metadata_args += [f"-metadata:s:s:{sub_i}", f"language={sub_lang}"]
            sub_i += 1
    if not metadata_args:
        return

    tmp = dest.with_name(dest.name + ".langtag.tmp")
    cmd = ["ffmpeg", "-y", "-i", str(dest), "-map", "0", "-c", "copy", *metadata_args, str(tmp)]
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=1800)
        if proc.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
            tmp.replace(dest)
        else:
            logger.debug("tag_language_metadata: ffmpeg remux failed for %s: %s",
                         dest, proc.stderr.decode("utf-8", errors="replace")[-500:])
            _safe_unlink(tmp)
    except Exception as exc:
        logger.debug("tag_language_metadata: ffmpeg remux errored for %s: %s", dest, exc)
        _safe_unlink(tmp)


# ── internal helpers ──────────────────────────────────────────────────────────

def _make_entry(url: str, anime_title: str, language: str | None,
                season: int | None = None, episode: int | None = None,
                all_urls: list | None = None,
                series_url: str = "", site: str = "", cover: str = "") -> dict:
    return {
        "id": str(uuid.uuid4()),
        "anime_title": anime_title,
        "title": anime_title,
        "url": url,
        "all_urls": all_urls,  # [{site, url}, ...] for multi-source episodes
        "series_url": series_url,
        "site": site,
        "cover": cover,
        "language": language,
        "season": season,
        "episode": episode,
        "episode_number": episode,
        "status": "pending",
        "progress": 0.0,
        "current_episode_progress": 0.0,
        "downloaded_bytes": 0,
        "total_bytes": 0,
        "speed_bps": 0.0,
        "eta_s": None,
        "file_path": None,
        "error": None,
    }


def _set(download_id: str, **kwargs) -> None:
    with _lock:
        if download_id in _queue:
            _queue[download_id].update(kwargs)


def _update_stats(download_id: str, downloaded_bytes: int, total_bytes: int) -> None:
    """Update progress, speed (EMA), and ETA. Safe to call from multiple threads."""
    now = time.monotonic()
    with _lock:
        entry = _queue.get(download_id)
        if not entry:
            return

        last_t = entry.get("_last_t", now)
        last_b = entry.get("_last_bytes", 0)
        dt = now - last_t

        if dt >= 0.5:
            instant = (downloaded_bytes - last_b) / dt
            prev = entry.get("speed_bps", 0.0)
            # EMA: weight new sample at 30 % to smooth short-term spikes
            speed = 0.3 * instant + 0.7 * prev if prev > 0 else instant
            entry["speed_bps"] = max(0.0, speed)
            entry["_last_t"] = now
            entry["_last_bytes"] = downloaded_bytes

        speed = entry.get("speed_bps", 0.0)
        pct = round(downloaded_bytes / total_bytes * 100, 1) if total_bytes else 0
        eta = round((total_bytes - downloaded_bytes) / speed) if speed > 0 and total_bytes > 0 else None

        entry["progress"] = pct
        entry["current_episode_progress"] = pct
        entry["downloaded_bytes"] = downloaded_bytes
        entry["total_bytes"] = total_bytes
        entry["eta_s"] = eta


def _safe_unlink(dest: Path) -> None:
    for attempt in range(5):
        try:
            dest.unlink(missing_ok=True)
            return
        except FileNotFoundError:
            return
        except OSError as exc:
            if attempt == 4:
                logger.warning("Failed to remove partial file %s after %d attempts: %s", dest, attempt + 1, exc)
                return
            time.sleep(0.1 * (attempt + 1))


def _temp_path_for(dest: Path) -> Path:
    return dest.with_suffix(dest.suffix + ".part")


def _commit_temp_file(temp_path: Path, dest: Path) -> bool:
    try:
        temp_path.replace(dest)
        return True
    except OSError as exc:
        logger.warning("Failed to promote %s to %s: %s", temp_path, dest, exc)
        _safe_unlink(temp_path)
        return False


def cleanup_orphaned_temp_files(root: Path) -> None:
    if not root.exists():
        return
    for path in root.rglob("*.part"):
        _safe_unlink(path)


def _is_cancelled(download_id: str) -> bool:
    with _lock:
        return _queue.get(download_id, {}).get("status") == "cancelled"


def _sanitize_path_component(value: str | None) -> str:
    text = "" if value is None else str(value)
    text = "".join(ch if ch.isprintable() and ch != "\x00" else "_" for ch in text)
    text = re.sub(r'[<>:"/\\|?*]', "_", text)
    text = text.strip(" .")
    text = re.sub(r"\s+", " ", text)
    if not text:
        text = "download"

    reserved_names = {"CON", "PRN", "AUX", "NUL"}
    reserved_names.update({f"COM{i}" for i in range(1, 10)})
    reserved_names.update({f"LPT{i}" for i in range(1, 10)})
    if text.upper() in reserved_names:
        text = f"_{text}"
    return text


# ── worker ────────────────────────────────────────────────────────────────────

def _download_succeeded(download_id: str) -> bool:
    with _lock:
        return _queue.get(download_id, {}).get("status") == "completed"


def _download_error(download_id: str) -> str:
    with _lock:
        return _queue.get(download_id, {}).get("error", "") or ""


def _attempt_download(download_id: str, direct_url: str, preferences: dict) -> bool:
    """Run one download attempt and report success, never raising.

    Returns True iff the attempt produced the final file. A failure — whether the
    download function set status=error or raised — returns False so the caller can
    fail over to the next hoster.
    """
    try:
        _download_file(download_id, direct_url, preferences)
    except Exception as exc:
        logger.warning("Download attempt errored for %s: %s", download_id[:8], exc)
        _set(download_id, status="error", error=str(exc))
    return _download_succeeded(download_id)


def _worker(download_id: str, url: str, language: str | None, preferences: dict,
            start_delay: int = 0) -> None:
    if start_delay > 0:
        time.sleep(start_delay)
        if _is_cancelled(download_id):
            return

    try:
        # Determine all episode source URLs (primary + additional from merged sources)
        with _lock:
            entry = _queue.get(download_id, {})
            all_url_entries = entry.get("all_urls") or [{"url": url}]

        logger.debug(
            "Download %s: primary_url=%s  all_url_entries_count=%d  all_url_entries=%s",
            download_id[:8], url, len(all_url_entries), all_url_entries,
        )

        # 1 — collect hoster links from ALL source URLs
        _set(download_id, status="fetching_links")
        links: list[dict] = []
        seen_hoster_urls: set[str] = set()

        for src in all_url_entries:
            src_url = src.get("url", url) if isinstance(src, dict) else src
            site = get_site_module_for_url(src_url)
            if not site:
                logger.debug("Download %s: no site module for src_url=%s — skipping", download_id[:8], src_url)
                continue
            try:
                src_links = site.get_links(src_url) or []
                logger.debug(
                    "Download %s: get_links(%s) → %d link(s): %s",
                    download_id[:8], src_url, len(src_links),
                    [l.get("url", "") for l in src_links],
                )
                for link in src_links:
                    hoster_url = link.get("url", "")
                    if hoster_url and hoster_url not in seen_hoster_urls:
                        seen_hoster_urls.add(hoster_url)
                        link["_episode_url"] = src_url
                        links.append(link)
            except Exception as exc:
                logger.debug("get_links failed for %s: %s", src_url, exc)

        if not links:
            # Last-ditch: try the primary URL alone even without a registered module
            site = get_site_module_for_url(url)
            if site:
                links = site.get_links(url) or []
            if not links:
                msg = "No hoster links found on page"
                logger.error("Download %s failed: %s  url=%s", download_id[:8], msg, url)
                _set(download_id, status="error", error=msg)
                return

        # 2 — apply language filter (fall back to all if none match)
        if language:
            preferred = [l for l in links if l.get("language") == language]
            links = preferred or links

        # 3 — sort preferred hoster first
        preferred_hoster = preferences.get("preferred_hoster", "").lower()
        if preferred_hoster:
            links.sort(key=lambda l: (0 if preferred_hoster in l.get("hoster", "") else 1))

        # 4 — extract all hosters in parallel, then try downloads in preferred order.
        #     Unknown hosters are collected and handed to yt-dlp afterwards.
        unknown_links: list[dict] = []
        last_error = "No extractor could resolve a media URL"

        extracted_results: dict[int, tuple[str | None, str, bool]] = {}
        with ThreadPoolExecutor(max_workers=min(4, len(links) or 1)) as pool:
            futures = {pool.submit(_extract_one, link, download_id, url): i
                       for i, link in enumerate(links)}
            for future in as_completed(futures):
                idx = futures[future]
                try:
                    extracted_results[idx] = future.result()
                except Exception as exc:
                    extracted_results[idx] = (None, links[idx].get("url", ""), False)
                    logger.debug("Extraction future failed: %s", exc)

        if _is_cancelled(download_id):
            return

        _set(download_id, status="downloading")
        for i, link in enumerate(links):
            if _is_cancelled(download_id):
                return
            direct_url, hoster_url, is_unknown = extracted_results.get(
                i, (None, link.get("url", ""), False)
            )
            if is_unknown:
                unknown_links.append({**link, "url": hoster_url})
                continue
            if not direct_url:
                if hoster_url:
                    last_error = f"Extractor returned no URL ({urlparse(hoster_url).netloc})"
                continue
            _set(download_id, status="downloading")
            if _attempt_download(download_id, direct_url, preferences):
                return
            last_error = _download_error(download_id) or "Download failed"
            logger.info("Download %s: hoster %s failed (%s) — trying next",
                        download_id[:8], urlparse(hoster_url).netloc, last_error)

        if _is_cancelled(download_id):
            return

        # 5 — fall back to yt-dlp directly on each unknown hoster, in turn.
        for link in unknown_links:
            if _is_cancelled(download_id):
                return
            hoster_url = link.get("url", "")
            if not hoster_url:
                continue
            logger.info("Download %s: trying yt-dlp on unknown hoster %s",
                        download_id[:8], urlparse(hoster_url).netloc)
            dest = _make_dest_path(download_id, preferences)
            _set(download_id, status="downloading")
            _try_ytdlp(download_id, hoster_url, dest, preferences)
            if _download_succeeded(download_id):
                return
            last_error = f"yt-dlp could not download from {urlparse(hoster_url).netloc}"

        if _is_cancelled(download_id):
            return

        # 6 — every hoster across every site has been exhausted.
        logger.error("Download %s failed: all hosters exhausted (last: %s)  url=%s",
                     download_id[:8], last_error, url)
        _set(download_id, status="error", error=last_error)
        return

    except Exception as exc:
        error_msg = str(exc)
        logger.error("Download %s failed: %s\n%s", download_id[:8], error_msg, traceback.format_exc())
        _set(download_id, status="error", error=error_msg)


def _write_series_meta(download_id: str, dest_dir: Path, title: str) -> None:
    """Write series.json into the series folder so the library screen can look up the source URL."""
    meta_file = dest_dir / "series.json"
    if meta_file.exists():
        return
    with _lock:
        entry = _queue.get(download_id, {})
        series_url = entry.get("series_url", "")
        site = entry.get("site", "")
    if not series_url:
        return
    try:
        meta_file.write_text(
            json.dumps({"title": title, "series_url": series_url, "site": site}, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError as exc:
        logger.debug("Could not write series.json for %s: %s", title, exc)


def _save_cover_if_missing(download_id: str, dest_dir: Path, filename_stem: str,
                            title: str, media_type: str) -> None:
    """Save the cover that was shown in search results next to the downloaded
    media, so the library can display it without depending on a later TMDB
    lookup. No-op if a cover file is already present or none was supplied."""
    dest = dest_dir / f"{filename_stem}.jpg"
    if dest.exists():
        return
    with _lock:
        entry = _queue.get(download_id, {})
        cover_url = entry.get("cover", "")
    if not cover_url:
        return
    try:
        download_cover(title, dest, media_type=media_type, fallback_url=cover_url)
    except Exception as exc:
        logger.debug("Could not save cover for %s: %s", title, exc)


def _make_dest_path(download_id: str, preferences: dict) -> Path:
    """Construct the destination path for a download from its queue entry."""
    base_dir = Path(preferences.get("download_dir", "downloads"))
    with _lock:
        entry = _queue.get(download_id, {})
        title = entry.get("anime_title", download_id)
        season = entry.get("season")
        episode = entry.get("episode")
    safe_title = _sanitize_path_component(title)
    is_series = season is not None and episode is not None
    if is_series:
        dest_dir = base_dir / "Series" / safe_title
        filename_base = f"S{season:02d}E{episode:02d}"
    else:
        dest_dir = base_dir / "Movies"
        filename_base = safe_title
    dest_dir.mkdir(parents=True, exist_ok=True)
    return dest_dir / f"{filename_base}.mp4"


# ── download helpers ──────────────────────────────────────────────────────────

def _download_file(download_id: str, url: str, preferences: dict) -> None:
    base_dir = Path(preferences.get("download_dir", "downloads"))

    with _lock:
        entry = _queue[download_id]
        title = entry.get("anime_title", download_id)
        season = entry.get("season")
        episode = entry.get("episode")
        language = entry.get("language")

    safe_title = _sanitize_path_component(title)
    is_series = season is not None and episode is not None

    if is_series:
        dest_dir = base_dir / "Series" / safe_title
        filename_base = f"S{season:02d}E{episode:02d}"
    else:
        dest_dir = base_dir / "Movies"
        filename_base = safe_title

    dest_dir.mkdir(parents=True, exist_ok=True)

    if is_series:
        _write_series_meta(download_id, dest_dir, safe_title)
        _save_cover_if_missing(download_id, dest_dir, "cover", safe_title, "series")
    else:
        _save_cover_if_missing(download_id, dest_dir, filename_base, safe_title, "movie")

    if ".m3u8" in url:
        dest = dest_dir / f"{filename_base}.mp4"
        _download_m3u8(download_id, url, dest, preferences)
    else:
        ext = Path(urlparse(url).path).suffix or ".mp4"
        dest = dest_dir / f"{filename_base}{ext}"
        _download_direct(download_id, url, dest, preferences)

    if _download_succeeded(download_id):
        # yt-dlp (one of _download_m3u8's fallbacks) may have picked a
        # different container extension than `dest` — the queue entry's
        # file_path always reflects the file actually written, so prefer it.
        with _lock:
            actual_path = _queue.get(download_id, {}).get("file_path")
        tag_language_metadata(Path(actual_path) if actual_path else dest, language)


def _download_direct(download_id: str, url: str, dest: Path, preferences: dict) -> None:
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    chunks = max(1, int(preferences.get("chunks", 10)))

    if chunks > 1:
        try:
            head = requests.head(url, headers=headers, timeout=15, allow_redirects=True)
            head.raise_for_status()
            total = int(head.headers.get("content-length", 0))
            if total and head.headers.get("accept-ranges", "").lower() == "bytes":
                _download_parallel(download_id, url, dest, headers, total, chunks)
                return
        except Exception:
            pass  # server doesn't support ranges — fall through to simple

    _download_simple(download_id, url, dest, headers)


def _download_parallel(download_id: str, url: str, dest: Path,
                        headers: dict, total: int, chunks: int) -> None:
    temp_path = _temp_path_for(dest)
    completed = False
    try:
        # Pre-allocate file (sparse on NTFS/ext4 — no actual disk write for the gap)
        with open(temp_path, "wb") as f:
            f.seek(total - 1)
            f.write(b"\x00")

        chunk_size = total // chunks
        ranges = [
            (i, i * chunk_size, (i + 1) * chunk_size - 1 if i < chunks - 1 else total - 1)
            for i in range(chunks)
        ]
        progress_lock = threading.Lock()
        downloaded_total = [0]

        def fetch(idx: int, start: int, end: int) -> None:
            with requests.get(
                url,
                headers={**headers, "Range": f"bytes={start}-{end}"},
                stream=True,
                timeout=60,
            ) as resp:
                resp.raise_for_status()
                with open(temp_path, "r+b") as f:
                    f.seek(start)
                    for data in resp.iter_content(chunk_size=65536):
                        if _is_cancelled(download_id):
                            return
                        f.write(data)
                        with progress_lock:
                            downloaded_total[0] += len(data)
                            _update_stats(download_id, downloaded_total[0], total)

        error: list[str] = []
        with ThreadPoolExecutor(max_workers=chunks) as executor:
            futures = {executor.submit(fetch, idx, start, end): idx for idx, start, end in ranges}
            for future in as_completed(futures):
                if _is_cancelled(download_id):
                    return
                exc = future.exception()
                if exc and not error:
                    error.append(str(exc))

        if error:
            msg = f"Parallel download failed: {error[0]}"
            logger.error("Download %s failed: %s", download_id[:8], msg)
            _set(download_id, status="error", error=msg)
            return

        if not _commit_temp_file(temp_path, dest):
            _set(download_id, status="error", error=f"Failed to finalize download: {dest}")
            return

        completed = True
        _set(download_id, status="completed", progress=100.0, current_episode_progress=100.0,
             file_path=str(dest))
    finally:
        if not completed:
            _safe_unlink(temp_path)


def _download_simple(download_id: str, url: str, dest: Path, headers: dict) -> None:
    temp_path = _temp_path_for(dest)
    completed = False
    try:
        with requests.get(url, stream=True, timeout=30, headers=headers) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0))
            downloaded = 0
            with open(temp_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=65536):
                    if _is_cancelled(download_id):
                        return
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        _update_stats(download_id, downloaded, total)

        if not _commit_temp_file(temp_path, dest):
            _set(download_id, status="error", error=f"Failed to finalize download: {dest}")
            return

        completed = True
        _set(download_id, status="completed", progress=100.0, current_episode_progress=100.0,
             downloaded_bytes=total or downloaded, total_bytes=total,
             speed_bps=0.0, eta_s=0, file_path=str(dest))
    finally:
        if not completed:
            _safe_unlink(temp_path)


_YTDLP_RE = re.compile(
    r'\[download\]\s+([\d.]+)%\s+of\s+~?\s*([\d.]+\s*\S+)\s+at\s+([\d.]+\s*\S+/s)\s+ETA\s+(\d+:\d+(?::\d+)?)'
)
_SIZE_UNITS = {
    "B": 1, "KiB": 1024, "MiB": 1024**2, "GiB": 1024**3, "TiB": 1024**4,
    "KB": 1000, "MB": 1000**2, "GB": 1000**3, "TB": 1000**4,
}


def _parse_size(s: str) -> int:
    m = re.match(r'([\d.]+)\s*(\w+)', s.strip())
    if not m:
        return 0
    return int(float(m.group(1)) * _SIZE_UNITS.get(m.group(2), 1))


def _parse_eta(s: str) -> int:
    parts = s.split(":")
    try:
        if len(parts) == 2:
            return int(parts[0]) * 60 + int(parts[1])
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    except (ValueError, IndexError):
        return 0


def _download_m3u8(download_id: str, url: str, dest: Path, preferences: dict) -> None:
    """Download an HLS stream: yt-dlp → ffmpeg → pure-Python segments.

    The fallbacks cover transient yt-dlp failures (e.g. a CDN 5xx on the
    playlist fetch), not just a missing yt-dlp binary — so a momentary
    Bad Gateway no longer aborts the whole download.
    """
    if _try_ytdlp(download_id, url, dest, preferences):
        return
    if _is_cancelled(download_id):
        return
    try:
        _download_m3u8_ffmpeg(download_id, url, dest)
    except FileNotFoundError:
        _download_m3u8_segments(download_id, url, dest.with_suffix(".ts"))


def _try_ytdlp(download_id: str, url: str, dest: Path, preferences: dict) -> bool:
    """
    Attempt download with yt-dlp.
    Returns True only if yt-dlp produced the file (or the job was cancelled).
    Returns False if yt-dlp is not installed OR ran but failed, so the caller
    can fall back to ffmpeg / the next source.
    --concurrent-fragments matches the chunks preference for parallel segment fetching.
    """
    chunks = max(1, int(preferences.get("chunks", 10)))
    # Use stem as template; yt-dlp appends the correct container extension
    out_tmpl = str(dest.parent / (dest.stem + ".%(ext)s"))
    cmd = [
        "yt-dlp",
        "--newline",
        "--no-warnings",
        "--concurrent-fragments", str(chunks),
        # Survive transient CDN hiccups (e.g. HTTP 502 on the playlist/fragments)
        # instead of failing the whole download on the first error.
        "--retries", "5",
        "--fragment-retries", "10",
        "--extractor-retries", "3",
        "--retry-sleep", "3",
        "-o", out_tmpl,
        url,
    ]
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
    except FileNotFoundError:
        return False  # yt-dlp not installed

    ytdlp_completed = False
    output_tail: list[str] = []
    try:
        for line in proc.stdout:
            if _is_cancelled(download_id):
                proc.kill()
                return True  # finally cleans up all stem files

            line = line.rstrip()
            if not line:
                continue

            m = _YTDLP_RE.search(line)
            if m:
                pct         = float(m.group(1))
                total_bytes = _parse_size(m.group(2))
                speed_bps   = _parse_size(m.group(3).replace("/s", ""))
                eta_s       = _parse_eta(m.group(4))
                dl_bytes    = int(total_bytes * pct / 100) if total_bytes else 0
                _set(download_id,
                     progress=pct, current_episode_progress=pct,
                     downloaded_bytes=dl_bytes, total_bytes=total_bytes,
                     speed_bps=speed_bps, eta_s=eta_s)
                continue

            # Non-progress output (extractor/error messages). Keep a rolling tail
            # so a failing download can actually be diagnosed instead of just
            # reporting an exit code with no context.
            output_tail.append(line)
            if len(output_tail) > 25:
                output_tail.pop(0)

        proc.wait()
        if proc.returncode == 0:
            results = [f for f in dest.parent.glob(dest.stem + ".*") if f.suffix != ".part"]
            file_path = str(results[0]) if results else str(dest)
            _set(download_id, status="completed", progress=100.0, current_episode_progress=100.0,
                 speed_bps=0.0, eta_s=0, file_path=file_path)
            ytdlp_completed = True
        else:
            tail = "\n".join(output_tail[-15:])
            logger.error(
                "yt-dlp failed for %s (exit code %s) on %s\n%s",
                download_id[:8], proc.returncode, url, tail or "(no output captured)",
            )
            # Don't set status=error here — returning False lets the caller fall
            # back to ffmpeg / the segment downloader / the next hoster, which is
            # the real failure path. That fallback reports the final error.
    finally:
        if not ytdlp_completed:
            for f in dest.parent.glob(dest.stem + ".*"):
                _safe_unlink(f)
    return ytdlp_completed


def _download_m3u8_ffmpeg(download_id: str, url: str, dest: Path) -> None:
    temp_path = _temp_path_for(dest)
    cmd = [
        "ffmpeg", "-y",
        "-headers", "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64)\r\nReferer: https://aniworld.to/\r\n",
        *ffmpeg_hls_extension_args(),
        *ffmpeg_hls_stability_args(),
        "-fflags", "+genpts",
        "-i", url,
        "-c", "copy",
        "-f", "mp4",
        str(temp_path),
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)

    completed = False
    stderr_tail: list[str] = []
    try:
        duration_s: float | None = None
        for line in proc.stderr:
            if _is_cancelled(download_id):
                proc.kill()
                break

            stderr_tail.append(line.rstrip())
            if len(stderr_tail) > 20:
                stderr_tail.pop(0)

            if duration_s is None:
                m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", line)
                if m:
                    h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
                    duration_s = h * 3600 + mn * 60 + s

            m = re.search(r"time=(\d+):(\d+):(\d+\.?\d*)", line)
            if m and duration_s:
                h, mn, s = int(m.group(1)), int(m.group(2)), float(m.group(3))
                elapsed = h * 3600 + mn * 60 + s
                pct = round(min(elapsed / duration_s * 100, 99.9), 1)
                _set(download_id, progress=pct, current_episode_progress=pct)

        proc.wait()
        if proc.returncode == 0 and not _is_cancelled(download_id):
            if not _commit_temp_file(temp_path, dest):
                _set(download_id, status="error", error=f"Failed to finalize download: {dest}")
                return
            completed = True
            _set(download_id, status="completed", progress=100.0, current_episode_progress=100.0,
                 file_path=str(dest))
        elif not _is_cancelled(download_id):
            error_line = next(
                (l for l in reversed(stderr_tail) if l and not l.startswith("frame=") and "time=" not in l),
                None,
            )
            detail = f": {error_line}" if error_line else ""
            logger.error("ffmpeg failed for %s: code=%s%s", download_id[:8], proc.returncode, detail)
            _set(download_id, status="error", error=f"ffmpeg error (code {proc.returncode}){detail}")
    finally:
        if not completed:
            _safe_unlink(temp_path)


def _download_m3u8_segments(download_id: str, url: str, dest: Path) -> None:
    """Pure-Python HLS downloader: fetches segments and concatenates into a .ts file."""
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    def _fetch(u: str) -> requests.Response:
        r = requests.get(u, headers=headers, timeout=20)
        r.raise_for_status()
        return r

    def _base(u: str) -> str:
        return u.rsplit("/", 1)[0] + "/"

    # Fetch master playlist
    resp = _fetch(url)
    playlist = resp.text
    base = _base(url)

    # If master playlist references sub-playlists, pick the last one (highest bandwidth)
    sub_urls = [
        line.strip() for line in playlist.splitlines()
        if line.strip() and not line.startswith("#")
        and (".m3u8" in line or "m3u8" in line)
    ]
    if sub_urls:
        best = sub_urls[-1] if sub_urls[-1].startswith("http") else base + sub_urls[-1]
        resp = _fetch(best)
        playlist = resp.text
        base = _base(best)

    # Collect segment URLs
    segments = [
        (line.strip() if line.strip().startswith("http") else base + line.strip())
        for line in playlist.splitlines()
        if line.strip() and not line.startswith("#")
    ]

    if not segments:
        _set(download_id, status="error", error="No segments found in m3u8 playlist")
        return

    total_segs = len(segments)
    downloaded_bytes = 0
    speed_bps = 0.0
    speed_t = time.monotonic()
    speed_b = 0

    temp_path = _temp_path_for(dest)
    completed = False
    try:
        with open(temp_path, "wb") as f:
            for i, seg_url in enumerate(segments):
                if _is_cancelled(download_id):
                    return  # finally cleans up
                data = _fetch(seg_url).content
                f.write(data)
                downloaded_bytes += len(data)
                pct = round((i + 1) / total_segs * 100, 1)

                now = time.monotonic()
                dt = now - speed_t
                if dt >= 0.5:
                    speed_bps = (downloaded_bytes - speed_b) / dt
                    speed_t = now
                    speed_b = downloaded_bytes

                _set(download_id, progress=pct, current_episode_progress=pct,
                     downloaded_bytes=downloaded_bytes, total_bytes=0, speed_bps=speed_bps)

        if not _commit_temp_file(temp_path, dest):
            _set(download_id, status="error", error=f"Failed to finalize download: {dest}")
            return

        completed = True
        _set(download_id, status="completed", progress=100.0, current_episode_progress=100.0,
             downloaded_bytes=downloaded_bytes, total_bytes=0,
             speed_bps=0.0, eta_s=0, file_path=str(dest))
    finally:
        if not completed:
            _safe_unlink(temp_path)
