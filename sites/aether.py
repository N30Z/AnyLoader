"""
Site module for aether.mom — TMDB-powered streaming frontend.

Architecture:
  - Search and metadata come from the TMDB API.
  - Streams come from tik.aether.mom, which accepts TMDB IDs and returns
    an HLS master.m3u8 URL directly (no hoster intermediary).

URL conventions used internally:
  Series detail : https://aether.mom/tv/{tmdb_id}
  Episode       : https://aether.mom/tv/{tmdb_id}/{season}/{episode}
  Movie         : https://aether.mom/movie/{tmdb_id}

TMDB API key is shared with core.cover_downloader via the TMDB_API_KEY
environment variable (falls back to the project-wide default).
"""

import os
import re
from curl_cffi import requests

NAME = "aether.mom"
BASE_URL = "https://aether.mom"
_TMDB_BASE = "https://api.themoviedb.org/3"
_TIK_BASE = "https://tik.aether.mom"
_IMG_BASE = "https://image.tmdb.org/t/p/w342"

_IMPERSONATE = "chrome120"

# tik.aether.mom enforces CORS — Origin + Referer are required
_TIK_HEADERS = {
    "Origin": BASE_URL,
    "Referer": BASE_URL + "/",
}

_API_KEY = os.environ.get("TMDB_API_KEY", "382956036af4dcc39ae06e5c1a6083d9")


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/search/multi",
            params={
                "api_key": _API_KEY,
                "query": query,
                "include_adult": "false",
                "page": 1,
                "language": "de-DE",
            },
            impersonate=_IMPERSONATE,
            timeout=10,
        )
        resp.raise_for_status()

        results = []
        for item in resp.json().get("results", []):
            media_type = item.get("media_type", "")
            if media_type not in ("tv", "movie"):
                continue

            tmdb_id = item.get("id")
            if not tmdb_id:
                continue

            if media_type == "tv":
                title = item.get("name", "")
                url = f"{BASE_URL}/tv/{tmdb_id}"
                content_type = "series"
                year = (item.get("first_air_date") or "")[:4] or None
            else:
                title = item.get("title", "")
                url = f"{BASE_URL}/movie/{tmdb_id}"
                content_type = "movie"
                year = (item.get("release_date") or "")[:4] or None

            if not title:
                continue

            poster = item.get("poster_path")
            cover = f"{_IMG_BASE}{poster}" if poster else None

            results.append({
                "title": title,
                "url": url,
                "type": content_type,
                "site": NAME,
                "cover": cover,
                "year": year,
            })

        return results
    except Exception:
        return []


def get_popular() -> dict:
    """Trending movies (popular) and now-playing movies (new) from TMDB."""
    popular: list = []
    new: list = []
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/trending/movie/week",
            params={"api_key": _API_KEY, "language": "de-DE"},
            impersonate=_IMPERSONATE,
            timeout=10,
        )
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            title = item.get("title", "")
            if not title:
                continue
            poster = item.get("poster_path")
            popular.append({
                "title": title,
                "cover": f"https://image.tmdb.org/t/p/w342{poster}" if poster else None,
                "url": f"{BASE_URL}/movie/{item['id']}",
                "site": NAME,
            })
    except Exception:
        pass
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/movie/now_playing",
            params={"api_key": _API_KEY, "language": "de-DE", "region": "DE"},
            impersonate=_IMPERSONATE,
            timeout=10,
        )
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            title = item.get("title", "")
            if not title:
                continue
            poster = item.get("poster_path")
            new.append({
                "title": title,
                "cover": f"https://image.tmdb.org/t/p/w342{poster}" if poster else None,
                "url": f"{BASE_URL}/movie/{item['id']}",
                "site": NAME,
            })
    except Exception:
        pass
    return {"popular": popular, "new": new}


def get_popular_series() -> dict:
    """Trending TV shows (popular) and currently airing shows (new) from TMDB."""
    popular: list = []
    new: list = []
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/trending/tv/week",
            params={"api_key": _API_KEY, "language": "de-DE"},
            impersonate=_IMPERSONATE,
            timeout=10,
        )
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            title = item.get("name", "")
            if not title:
                continue
            poster = item.get("poster_path")
            popular.append({
                "title": title,
                "cover": f"https://image.tmdb.org/t/p/w342{poster}" if poster else None,
                "url": f"{BASE_URL}/tv/{item['id']}",
                "site": NAME,
            })
    except Exception:
        pass
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/tv/on_the_air",
            params={"api_key": _API_KEY, "language": "de-DE"},
            impersonate=_IMPERSONATE,
            timeout=10,
        )
        resp.raise_for_status()
        for item in resp.json().get("results", []):
            title = item.get("name", "")
            if not title:
                continue
            poster = item.get("poster_path")
            new.append({
                "title": title,
                "cover": f"https://image.tmdb.org/t/p/w342{poster}" if poster else None,
                "url": f"{BASE_URL}/tv/{item['id']}",
                "site": NAME,
            })
    except Exception:
        pass
    return {"popular": popular, "new": new}


def get_links(url: str) -> list[dict]:
    """
    url: https://aether.mom/tv/{tmdb_id}/{season}/{episode}
         https://aether.mom/movie/{tmdb_id}
    Calls tik.aether.mom to resolve the HLS master playlist.
    """
    try:
        m = re.search(r"/tv/(\d+)/(\d+)/(\d+)", url)
        if m:
            tik_url = f"{_TIK_BASE}/tv/{m.group(1)}/{m.group(2)}/{m.group(3)}"
        else:
            m = re.search(r"/movie/(\d+)", url)
            if not m:
                return []
            tik_url = f"{_TIK_BASE}/movie/{m.group(1)}"

        resp = requests.get(tik_url, impersonate=_IMPERSONATE, headers=_TIK_HEADERS, timeout=15)
        resp.raise_for_status()
        stream_url = resp.json().get("stream", "")
        if not stream_url:
            return []

        return [{"hoster": "tik.aether.mom", "url": stream_url, "language": None}]
    except Exception:
        return []


def get_episodes(content_url: str) -> dict:
    empty = {"episodes": {}, "movies": [], "description": "", "available_languages": []}
    try:
        m_movie = re.search(r"/movie/(\d+)", content_url)
        if m_movie:
            return _get_movie_detail(int(m_movie.group(1)))

        m_tv = re.search(r"/tv/(\d+)", content_url)
        if not m_tv:
            return empty
        return _get_series_detail(int(m_tv.group(1)))
    except Exception:
        return empty


# ── helpers ───────────────────────────────────────────────────────────────────

def _get_series_detail(tmdb_id: int) -> dict:
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/tv/{tmdb_id}",
            params={"api_key": _API_KEY, "language": "de-DE"},
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()
        show = resp.json()

        description = show.get("overview", "")
        num_seasons = show.get("number_of_seasons", 0)

        episodes: dict[str, list] = {}
        for s in range(1, num_seasons + 1):
            try:
                sresp = requests.get(
                    f"{_TMDB_BASE}/tv/{tmdb_id}/season/{s}",
                    params={"api_key": _API_KEY, "language": "de-DE"},
                    impersonate=_IMPERSONATE,
                    timeout=10,
                )
                sresp.raise_for_status()
                eps = []
                for ep in sresp.json().get("episodes", []):
                    e_num = ep.get("episode_number")
                    if e_num is None:
                        continue
                    eps.append({
                        "season": s,
                        "episode": e_num,
                        "url": f"{BASE_URL}/tv/{tmdb_id}/{s}/{e_num}",
                        "title": ep.get("name") or f"Episode {e_num}",
                        "local_path": None,
                    })
                if eps:
                    episodes[str(s)] = eps
            except Exception:
                continue

        return {
            "episodes": episodes,
            "movies": [],
            "description": description,
            "available_languages": [],
        }
    except Exception:
        return {"episodes": {}, "movies": [], "description": "", "available_languages": []}


def _get_movie_detail(tmdb_id: int) -> dict:
    try:
        resp = requests.get(
            f"{_TMDB_BASE}/movie/{tmdb_id}",
            params={"api_key": _API_KEY, "language": "de-DE"},
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()
        movie = resp.json()

        return {
            "episodes": {},
            "movies": [{
                "movie": 1,
                "url": f"{BASE_URL}/movie/{tmdb_id}",
                "title": movie.get("title", "Movie"),
                "local_path": None,
            }],
            "description": movie.get("overview", ""),
            "available_languages": [],
        }
    except Exception:
        return {"episodes": {}, "movies": [], "description": "", "available_languages": []}
