"""
Extractor for devideosrc.co — a public "embed API for streaming websites"
(per its own meta description) used by hd-filme.stream (sites/hdfilme.py) to
serve movie/series streams without hosting them itself.

The embed URL (https://devideosrc.co/custom/movie/{imdb} or
.../custom/serial/{imdb}/{season}/{episode}) renders a <main class=
"player-shell"> carrying a fresh, per-request signed token:

    <main class="player-shell custom-player"
           data-type="movie" data-id="tt0499549"
           data-season="1" data-episode="1" data-mode="custom"
           data-resolve-endpoint="/api/resolve"
           data-resolve-token="bW92aWV8dHQwNDk5NTQ5...">

Its own player.js then POSTs {type, id, season, episode, mode, token} to
that resolve-endpoint to fetch the actual stream. This mirrors that POST.
"""

from typing import Optional
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests

DOMAINS = ["devideosrc.co"]

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def _first_stream_url(data: dict) -> Optional[str]:
    for key in ("url", "stream", "source", "file", "hls", "src"):
        val = data.get(key)
        if isinstance(val, str) and val:
            return val
    for key in ("sources", "data", "streams", "links"):
        val = data.get(key)
        if isinstance(val, list) and val:
            first = val[0]
            if isinstance(first, str):
                return first
            if isinstance(first, dict):
                nested = _first_stream_url(first)
                if nested:
                    return nested
    return None


def extract(url: str) -> Optional[str]:
    try:
        base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        headers = {"User-Agent": _UA, "Referer": "https://hd-filme.stream/"}

        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        shell = soup.select_one("main.player-shell")
        if not shell:
            return None

        media_id = shell.get("data-id")
        endpoint = shell.get("data-resolve-endpoint")
        token = shell.get("data-resolve-token")
        if not (media_id and endpoint and token):
            return None

        payload = {
            "type": shell.get("data-type"),
            "id": media_id,
            "mode": shell.get("data-mode"),
            "token": token,
        }
        season = shell.get("data-season")
        episode = shell.get("data-episode")
        if season:
            payload["season"] = int(season)
        if episode:
            payload["episode"] = int(episode)

        api_resp = requests.post(
            base + endpoint,
            json=payload,
            headers={**headers, "Origin": base, "Referer": url, "Content-Type": "application/json"},
            timeout=15,
        )
        api_resp.raise_for_status()
        data = api_resp.json()
        if not isinstance(data, dict):
            return None

        return _first_stream_url(data)
    except Exception:
        return None
