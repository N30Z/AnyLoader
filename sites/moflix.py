"""
Site module for moflix-stream.xyz (clean JSON API).

API base: https://moflix-stream.xyz/api/v1/

Key endpoints used:
  GET /search/{query}?loader=searchPage
      → {results: [{id, name, type, poster, is_series, year, ...}]}

  GET /titles/{id}?loader=titlePage
      → {title: {is_series, seasons_count, ...},
         seasons: {data: [{id, number, episodes_count}]},
         episodes: {data: [{id, name, season_number, episode_number, ...}]}}

  GET /titles/{id}/seasons/{s}/episodes/{e}?loader=episodePage
      → {episode: {id, name, season_number, episode_number,
                   videos: [{id, src, language, quality, ...}]}}

Episode URLs are stored as:
  https://moflix-stream.xyz/api/v1/titles/{id}/seasons/{s}/episodes/{e}

`get_links()` fetches that API URL and maps episode.videos → hoster links.
Known hosters include veev.to (existing extractor) and moflix.rpmplay.xyz /
moflix.upns.xyz (yt-dlp fallback).
"""

import re
from curl_cffi import requests
from urllib.parse import quote, urlparse

NAME = "moflix-stream.xyz"
BASE_URL = "https://moflix-stream.xyz"
_API = f"{BASE_URL}/api/v1"

_IMPERSONATE = "chrome120"
_REFERER = BASE_URL + "/"

# Map moflix language codes → AnyLoader language codes
_LANG_MAP = {
    "de": "de-dub",
    "en": "en-sub",
    "de-sub": "de-sub",
}


def search(query: str) -> list[dict]:
    search_url = f"{_API}/search/{quote(query)}?loader=searchPage"
    data = None
    try:
        resp = requests.get(
            search_url,
            impersonate=_IMPERSONATE,
            headers={"Referer": _REFERER},
            timeout=12,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception:
        data = None

    if data is None:
        # /search is the one moflix endpoint behind a real Cloudflare JS
        # challenge (title/episode routes answer curl_cffi fine) — fall
        # back to resolving it through a real browser.
        from sites.moflix_resolve import fetch_json
        data = fetch_json(search_url)
        if data is None:
            return []

    try:
        results = []
        seen: set[int] = set()
        for item in data.get("results", []):
            title_id = item.get("id")
            if not title_id or title_id in seen:
                continue
            # Skip person/cast results — their frontend URLs are /people/* not /titles/*
            model_type = str(item.get("model_type") or item.get("type") or "").lower()
            if "person" in model_type or "people" in model_type:
                continue
            if item.get("is_series") is None and not item.get("poster") and not item.get("backdrop"):
                continue
            seen.add(title_id)

            name = item.get("name", "")
            if not name:
                continue

            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            url = f"{BASE_URL}/titles/{title_id}/{slug}"

            cover = item.get("poster") or item.get("backdrop") or None
            year = None
            rd = item.get("release_date", "")
            if rd and len(rd) >= 4:
                year = rd[:4]

            media_type = "series" if item.get("is_series") else "movie"

            results.append({
                "title": name,
                "url": url,
                "type": media_type,
                "site": NAME,
                "cover": cover,
                "year": year,
            })

        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        if "/api/v1/" not in url:
            api_url = _spa_to_api(url)
            if not api_url:
                # Movie title URL — no season/episode in path
                title_id = _extract_title_id(url)
                return _get_movie_links(title_id) if title_id else []
        else:
            api_url = url

        resp = requests.get(
            api_url + "?loader=episodePage",
            impersonate=_IMPERSONATE,
            headers={"Referer": _REFERER},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        return _videos_to_links(data.get("episode", {}).get("videos", []))
    except Exception:
        return []


def _get_movie_links(title_id: int) -> list[dict]:
    try:
        resp = requests.get(
            f"{_API}/titles/{title_id}?loader=titlePage",
            impersonate=_IMPERSONATE,
            headers={"Referer": _REFERER},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        # Videos live at title.videos.data or title.videos (list)
        raw = data.get("title", {}).get("videos", {})
        if isinstance(raw, dict):
            videos = raw.get("data", [])
        elif isinstance(raw, list):
            videos = raw
        else:
            # Fallback: top-level "videos" key
            raw = data.get("videos", {})
            videos = raw.get("data", []) if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])

        return _videos_to_links(videos)
    except Exception:
        return []


def _videos_to_links(videos: list) -> list[dict]:
    links = []
    seen: set[str] = set()
    for v in videos:
        src = v.get("src", "").strip()
        if not src or src in seen:
            continue
        seen.add(src)
        lang_raw = v.get("language", "de")
        language = _LANG_MAP.get(lang_raw, "de-dub")
        domain = urlparse(src).netloc.removeprefix("www.")
        links.append({"hoster": domain, "url": src, "language": language})
    return links


def get_episodes(series_url: str) -> dict:
    """
    series_url: https://moflix-stream.xyz/titles/{id}/{slug}
    Fetches the title page and builds the episode tree from the episodes list.
    Per-episode API calls are deferred to get_links() time.
    """
    try:
        title_id = _extract_title_id(series_url)
        if not title_id:
            return {"episodes": {}, "movies": [], "description": "", "available_languages": []}

        resp = requests.get(
            f"{_API}/titles/{title_id}?loader=titlePage",
            impersonate=_IMPERSONATE,
            headers={"Referer": _REFERER},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()

        title_data = data.get("title", {})
        description = title_data.get("description", "").strip()

        # Collect all episodes from paginated list (page 1 usually enough for series ≤50 eps/season)
        ep_list = data.get("episodes", {})
        all_eps = ep_list.get("data", []) if isinstance(ep_list, dict) else []

        if not all_eps:
            return {"episodes": {}, "movies": [], "description": description, "available_languages": []}

        episodes: dict[str, list] = {}
        for ep in all_eps:
            s = ep.get("season_number")
            e = ep.get("episode_number")
            if s is None or e is None:
                continue
            ep_api_url = f"{_API}/titles/{title_id}/seasons/{s}/episodes/{e}"
            ep_dict = {
                "season": s,
                "episode": e,
                "url": ep_api_url,
                "title": ep.get("name", f"Episode {e}"),
                "local_path": None,
            }
            episodes.setdefault(str(s), []).append(ep_dict)

        # Sort each season's episodes by episode number
        for eps in episodes.values():
            eps.sort(key=lambda x: x["episode"])

        return {
            "episodes": episodes,
            "movies": [],
            "description": description,
            "available_languages": ["German Dub"],
        }
    except Exception:
        return {"episodes": {}, "movies": [], "description": "", "available_languages": []}


# ── helpers ───────────────────────────────────────────────────────────────────

def _extract_title_id(url: str) -> int | None:
    """Extract numeric title ID from any moflix URL form."""
    m = re.search(r'/titles/(\d+)', url)
    return int(m.group(1)) if m else None


def _spa_to_api(url: str) -> str:
    """
    Convert SPA episode URL to API URL:
      /titles/32844/from/season/1/episode/1  →  /api/v1/titles/32844/seasons/1/episodes/1
    """
    m = re.search(r'/titles/(\d+)/[^/]+/season/(\d+)/episode/(\d+)', url)
    if m:
        return f"{_API}/titles/{m.group(1)}/seasons/{m.group(2)}/episodes/{m.group(3)}"
    return ""
