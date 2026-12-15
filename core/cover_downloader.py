"""
TMDB-first cover image resolver.

Fetches HD poster URLs from The Movie Database; falls back to the cover URL
that the source site already provides.

TMDB poster sizes: w92 w154 w185 w342 w500 w780 original
HD default is w780 (~1170 × 1755 equivalent poster resolution).
"""

import html
import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote

import requests

from core.log_levels import TMDB, COVER

logger = logging.getLogger(__name__)

_API_KEY = os.environ.get("TMDB_API_KEY", "382956036af4dcc39ae06e5c1a6083d9")
_TMDB_BASE = "https://api.themoviedb.org/3"
_IMG_BASE = "https://image.tmdb.org/t/p"
HD_SIZE = "w780"  # override with "original" for maximum resolution

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json",
}

# ── TMDB search cache ──────────────────────────────────────────────────────
#
# The frontend now fires one /api/search request per enabled site in
# parallel, and the same title frequently needs a TMDB identity lookup
# (resolve_tmdb, via merge_results) or cover lookup (get_cover_url, via
# enrich_results) more than once per search — and again on a near-immediate
# repeat search. Cache the raw TMDB network call by (endpoint, title, year)
# for a few minutes so concurrent/repeated lookups for the same title don't
# each pay full network latency. Plain in-process dict guarded by a lock:
# this is called from multiple ThreadPoolExecutor worker threads.
_TMDB_CACHE_TTL = 300.0  # seconds
_tmdb_cache: dict[tuple[str, str, str], tuple[float, list[dict]]] = {}
_tmdb_cache_lock = threading.Lock()


def _tmdb_cache_get(key: tuple[str, str, str]) -> list[dict] | None:
    now = time.monotonic()
    with _tmdb_cache_lock:
        entry = _tmdb_cache.get(key)
        if entry is None:
            return None
        ts, value = entry
        if now - ts >= _TMDB_CACHE_TTL:
            _tmdb_cache.pop(key, None)
            return None
        return value


def _tmdb_cache_put(key: tuple[str, str, str], value: list[dict]) -> None:
    now = time.monotonic()
    with _tmdb_cache_lock:
        _tmdb_cache[key] = (now, value)
        # Opportunistic cleanup so the cache doesn't grow unbounded across a
        # long-running process — cheap relative to the network call it saves.
        if len(_tmdb_cache) > 500:
            expired = [k for k, (ts, _) in _tmdb_cache.items() if now - ts >= _TMDB_CACHE_TTL]
            for k in expired:
                _tmdb_cache.pop(k, None)


# ── internal helpers ──────────────────────────────────────────────────────────

def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, a.lower().strip(), b.lower().strip()).ratio()


def _tmdb_search(title: str, year: int | str | None, endpoint: str) -> list[dict]:
    cache_key = (endpoint, title.strip().lower(), str(year) if year else "")
    cached = _tmdb_cache_get(cache_key)
    if cached is not None:
        logger.log(TMDB, "TMDB cache hit: endpoint=%s title=%r year=%s", endpoint, title, year)
        return cached

    params: dict = {"api_key": _API_KEY, "query": title, "page": 1}
    if year:
        year_key = "primary_release_year" if "movie" in endpoint else "first_air_date_year"
        params[year_key] = str(year)
    logger.log(TMDB, "TMDB search: endpoint=%s title=%r year=%s", endpoint, title, year)
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/{endpoint}",
            params=params,
            headers=_HEADERS,
            timeout=8,
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        logger.log(TMDB, "TMDB search returned %d result(s) for %r", len(results), title)
        _tmdb_cache_put(cache_key, results)
        return results
    except Exception as exc:
        logger.log(TMDB, "TMDB search failed for %r via %s: %s", title, endpoint, exc)
        return []


def _best_result(results: list[dict], title: str, name_field: str) -> dict | None:
    """Return the result with the highest title similarity that has a poster."""
    candidates = [(r, _similarity(title, r.get(name_field) or ""))
                  for r in results if r.get("poster_path")]
    if not candidates:
        logger.log(TMDB, "No TMDB candidates with poster for %r", title)
        return None
    best, score = max(candidates, key=lambda x: x[1])
    logger.log(
        TMDB,
        "Best TMDB match for %r: %r (score=%.2f, id=%s)",
        title, best.get(name_field) or best.get("title"), score, best.get("id"),
    )
    return best


def _poster_url(result: dict, size: str) -> str:
    path = result.get("poster_path", "")
    return f"{_IMG_BASE}/{size}{path}" if path else ""


def resolve_tmdb(
    title: str,
    year: int | str | None = None,
    media_type: str | None = None,
    min_score: float = 0.62,
    size: str = HD_SIZE,
) -> dict | None:
    """
    Resolve *title* to a canonical TMDB identity for cross-site deduplication.

    Returns ``{"media_type": "movie"|"tv", "id": int, "poster_url": str}`` for
    the best match whose title similarity clears *min_score*, or ``None`` when
    nothing confident is found (lookup failure, low score, or no poster).

    The numeric id is only unique within a media type, so callers must key on
    the ``(media_type, id)`` pair.
    """
    if not title:
        return None
    title = html.unescape(title)
    is_movie = media_type == "movie"
    is_series = media_type in ("series", "tv", "anime")

    if is_movie:
        best = _best_result(_tmdb_search(title, year, "search/movie"), title, "title")
        mt = "movie"
    elif is_series:
        best = _best_result(_tmdb_search(title, year, "search/tv"), title, "name")
        mt = "tv"
    else:
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_movie = ex.submit(_tmdb_search, title, year, "search/movie")
            f_tv = ex.submit(_tmdb_search, title, year, "search/tv")
        best_movie = _best_result(f_movie.result(), title, "title")
        best_tv = _best_result(f_tv.result(), title, "name")
        sim_m = _similarity(title, (best_movie or {}).get("title") or "") if best_movie else -1.0
        sim_t = _similarity(title, (best_tv or {}).get("name") or "") if best_tv else -1.0
        best, mt = (best_movie, "movie") if sim_m >= sim_t else (best_tv, "tv")

    if not best or best.get("id") is None:
        return None
    name = best.get("title") if mt == "movie" else best.get("name")
    if _similarity(title, name or "") < min_score:
        logger.log(TMDB, "TMDB identity for %r below threshold (%s)", title, name)
        return None
    return {"media_type": mt, "id": int(best["id"]), "poster_url": _poster_url(best, size)}


# ── public API ────────────────────────────────────────────────────────────────

def get_cover_url(
    title: str,
    year: int | str | None = None,
    media_type: str | None = None,
    fallback_url: str | None = None,
    size: str = HD_SIZE,
) -> str | None:
    """
    Return the best available cover URL.

    Priority: site cover (*fallback_url*) → TMDB.  TMDB is only queried when
    no site cover is available, avoiding unnecessary API calls.

    Args:
        title:        Show or movie title to look up.
        year:         Release/air year (improves match accuracy).
        media_type:   "movie", "series", "tv", or "anime". None searches both.
        fallback_url: Site-scraped cover URL; returned immediately when set.
        size:         TMDB image size token (default: HD_SIZE = w780).

    Returns:
        HTTPS poster URL, or None.
    """
    if not title:
        return fallback_url

    # Site cover is primary — return it immediately without hitting TMDB.
    if fallback_url:
        logger.log(COVER, "Using site cover for %r: %s", title, fallback_url)
        return fallback_url

    title = html.unescape(title)
    is_movie = media_type == "movie"
    is_series = media_type in ("series", "tv", "anime")

    if is_movie:
        results = _tmdb_search(title, year, "search/movie")
        best = _best_result(results, title, "title")

    elif is_series:
        results = _tmdb_search(title, year, "search/tv")
        best = _best_result(results, title, "name")

    else:
        # Unknown type: query movie and TV in parallel, take the higher-scoring hit
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_movie = ex.submit(_tmdb_search, title, year, "search/movie")
            f_tv = ex.submit(_tmdb_search, title, year, "search/tv")
        best_movie = _best_result(f_movie.result(), title, "title")
        best_tv = _best_result(f_tv.result(), title, "name")

        if best_movie and best_tv:
            sim_m = _similarity(title, best_movie.get("title") or "")
            sim_t = _similarity(title, best_tv.get("name") or "")
            best = best_movie if sim_m >= sim_t else best_tv
        else:
            best = best_movie or best_tv

    if best:
        url = _poster_url(best, size)
        if url:
            logger.log(COVER, "Cover resolved via TMDB fallback for %r: %s", title, url)
            return url

    logger.log(COVER, "No cover found for %r", title)
    return None


def enrich_results(results: list[dict], size: str = HD_SIZE) -> list[dict]:
    """
    Return *results* with each entry's ``cover`` set to the best available
    image: the site's own cover when present, TMDB poster when not.
    Lookups run in parallel (up to 10 threads).
    """
    if not results:
        return results

    def _enrich(entry: dict) -> dict:
        entry = dict(entry)
        entry["cover"] = get_cover_url(
            title=entry.get("title", ""),
            year=entry.get("year"),
            media_type=entry.get("type"),
            fallback_url=entry.get("cover"),
            size=size,
        )
        return entry

    if len(results) == 1:
        # Skip the thread-pool setup for the common single-result case.
        return [_enrich(results[0])]

    enriched: list[dict | None] = [None] * len(results)
    with ThreadPoolExecutor(max_workers=min(10, len(results))) as executor:
        futures = {executor.submit(_enrich, r): i for i, r in enumerate(results)}
        for future in as_completed(futures):
            enriched[futures[future]] = future.result()

    return enriched  # type: ignore[return-value]


def download_cover(
    title: str,
    dest_path: str | Path,
    year: int | str | None = None,
    media_type: str | None = None,
    fallback_url: str | None = None,
    size: str = HD_SIZE,
) -> str | None:
    """
    Resolve and download the best available cover for *title* to *dest_path*.

    Returns the destination path as a string on success, or None on failure.
    """
    url = get_cover_url(title, year=year, media_type=media_type,
                        fallback_url=fallback_url, size=size)
    if not url:
        logger.log(COVER, "download_cover: no URL resolved for %r, skipping download", title)
        return None

    dest = Path(dest_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    logger.log(COVER, "download_cover: fetching %s -> %s", url, dest)

    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15, stream=True)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
        logger.log(COVER, "download_cover: saved %s (%d bytes)", dest, dest.stat().st_size)
        return str(dest)
    except Exception as exc:
        logger.log(COVER, "download_cover: failed for %r: %s", title, exc)
        return None
