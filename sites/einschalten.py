"""
Site module for einschalten.in — JSON-API-based German movie streaming site.

Movies only — the upstream API's TV-show endpoints are unsupported/empty.
Search and metadata come from einschalten's own /api/* endpoints; the final
stream is resolved by following /api/movies/{id}/watch, which hands back a
DoodStream embed URL (handled downstream by extractors/doodstream.py).

URL conventions used internally:
  Movie : https://einschalten.in/movie/{id}
"""

import re
from urllib.parse import urlparse

from curl_cffi import requests

NAME = "einschalten.in"
BASE_URL = "https://einschalten.in"

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_HEADERS = {"User-Agent": _UA, "Content-Type": "application/json", "Referer": BASE_URL + "/"}
_IMPERSONATE = "chrome120"

_IMG_BASE = "https://image.tmdb.org/t/p/w342"


def search(query: str) -> list[dict]:
    try:
        resp = requests.post(
            f"{BASE_URL}/api/search",
            json={"query": query, "pageSize": 32, "pageNumber": 1},
            headers=_HEADERS,
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()

        results = []
        for item in resp.json().get("data", []):
            movie_id = item.get("id")
            title = item.get("title")
            if not movie_id or not title:
                continue

            poster = item.get("posterPath")
            cover = f"{_IMG_BASE}{poster}" if poster else None
            year = (item.get("releaseDate") or "")[:4] or None

            results.append({
                "title": title,
                "url": f"{BASE_URL}/movie/{movie_id}",
                "type": "movie",
                "site": NAME,
                "cover": cover,
                "year": year,
            })
        return results
    except Exception:
        return []


def get_episodes(content_url: str) -> dict:
    empty = {"episodes": {}, "movies": [], "description": "", "available_languages": []}
    try:
        m = re.search(r"/movie/(\d+)", content_url)
        if not m:
            return empty
        movie_id = m.group(1)

        resp = requests.get(
            f"{BASE_URL}/api/movies/{movie_id}",
            headers=_HEADERS,
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()
        movie = resp.json()

        return {
            "episodes": {},
            "movies": [{
                "movie": 1,
                "url": content_url,
                "title": movie.get("title", "Movie"),
                "local_path": None,
            }],
            "description": movie.get("overview", ""),
            "available_languages": [],
        }
    except Exception:
        return empty


def get_links(url: str) -> list[dict]:
    try:
        m = re.search(r"/movie/(\d+)", url)
        if not m:
            return []
        movie_id = m.group(1)

        resp = requests.get(
            f"{BASE_URL}/api/movies/{movie_id}/watch",
            headers=_HEADERS,
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()
        stream_url = resp.json().get("streamUrl", "")
        if not stream_url:
            return []

        domain = urlparse(stream_url).netloc.lower().removeprefix("www.")
        return [{"hoster": domain, "url": stream_url, "language": None}]
    except Exception:
        return []
