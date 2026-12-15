"""
Site module for hdfilme.win — the domain now redirects to hd-filme.stream, a
full Next.js rebuild (the old DataLife-Engine HTML/API this module used to
scrape is dead). NAME is kept as the stable "hdfilme.win" identifier (stored
in preferences/history); only BASE_URL points at the live domain.

Search and detail pages are server-rendered (plain curl_cffi + BeautifulSoup
works). Season/episode data isn't in the visible DOM though — it's embedded
as a JSON-ish blob inside a React Server Components streaming payload
(`self.__next_f.push([1, "...escaped JSON..."])`), with each `"key":` written
as `\"key\":` in the raw HTML (backslash-escaped for the JS string literal
that wraps it). `_extract_json_value()` locates one such key, unescapes just
that slice, and lets `json.JSONDecoder.raw_decode` parse exactly one JSON
value from it (far more robust than hand-rolled bracket counting, since the
real parser — not a hand-rolled scanner — handles nested strings/escapes).

The site's entire video backend is a third-party embed service,
devideosrc.co ("free embed API for streaming websites" per its own meta
description — a public service meant to be called by sites like this one,
not an authenticated private backend), keyed by IMDb id:
  - Movies: the detail page's player component embeds the ready-made iframe
    src directly — `https://devideosrc.co/custom/movie/{imdb}` — no lookup
    needed, just regex it out of the RSC payload.
  - Series: the detail page instead carries the bare IMDb id (in its
    `iniziale.imdb` player-init object) and season/episode numbers come from
    the episode url built below; the embed URL is constructed as
    `https://devideosrc.co/custom/serial/{imdb}/{season}/{episode}`
    (confirmed against devideosrc.co's own homepage, which documents both
    `custom/movie/{id}` and `custom/serial/{id}/{season}/{episode}`).
get_links() returns that embed URL as a "devideosrc.co" hoster link, same as
any other site module returning a hoster iframe URL for an extractor to
resolve — see extractors/devideosrc.py for the resolve step (it fetches the
embed page for a fresh per-request signed token, then posts it to
devideosrc.co's own /api/resolve to get the actual stream).
"""

import json
import re
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests

NAME = "hdfilme.win"
BASE_URL = "https://hd-filme.stream"

_IMPERSONATE = "chrome120"


def _abs_url(href: str | None) -> str | None:
    if not href:
        return None
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http"):
        return href
    return BASE_URL + ("" if href.startswith("/") else "/") + href


def _content_type_from_url(url: str) -> str:
    return "series" if "/serie/" in url else "movie"


def _extract_json_value(html: str, key: str, span: int = 60_000):
    """
    Pull one `"<key>": <value>` pair out of the page's embedded (and
    backslash-escaped) React Server Components payload. <value> may be a
    plain JSON string, number, object or array — whatever it is, unescape
    just that slice and let json's own decoder find where it ends.
    """
    marker = f'\\"{key}\\":'
    idx = html.find(marker)
    if idx == -1:
        return None
    chunk = html[idx + len(marker):idx + len(marker) + span]
    unescaped = chunk.replace('\\"', '"').replace('\\\\', '\\')
    start = next((i for i, c in enumerate(unescaped) if not c.isspace()), None)
    if start is None:
        return None
    try:
        value, _end = json.JSONDecoder().raw_decode(unescaped, start)
        return value
    except Exception:
        return None


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/suche",
            params={"q": query},
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        for a in soup.select("div.grid > a.cv"):
            href = _abs_url(a.get("href"))
            if not href:
                continue

            title_tag = a.select_one(".cv-t")
            title = (title_tag.get_text(strip=True) if title_tag else "") or a.get("title", "")
            if not title:
                continue

            img = a.select_one("img")
            cover = img.get("src") if img else None

            is_series = bool(a.select_one(".tag-serie")) or "/serie/" in href
            media_type = "series" if is_series else "movie"

            year = None
            if not is_series:
                meta = a.select_one(".cv-m")
                if meta:
                    txt = meta.get_text(strip=True)
                    if re.fullmatch(r"(19|20)\d{2}", txt):
                        year = txt

            results.append({
                "title": title,
                "url": href,
                "type": media_type,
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
        resp = requests.get(content_url, impersonate=_IMPERSONATE, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        title_tag = soup.select_one("h1.dh1")
        title = title_tag.get_text(strip=True) if title_tag else "Unknown"

        desc_tag = soup.select_one("p.dsyn")
        description = desc_tag.get_text(" ", strip=True) if desc_tag else ""

        if _content_type_from_url(content_url) == "movie":
            return {
                "episodes": {},
                "movies": [{"movie": 1, "url": content_url, "title": title, "local_path": None}],
                "description": description,
                "available_languages": [],
            }

        base = content_url.split("?")[0].rstrip("/")
        # Strip a trailing /staffel-N the caller might have passed, so season
        # pages are always fetched from the canonical series URL.
        base = re.sub(r"/staffel-\d+$", "", base)

        stagioni = _extract_json_value(resp.text, "stagioni") or []
        season_nums = sorted(s.get("season_number") for s in stagioni if s.get("season_number"))
        if not season_nums:
            season_nums = [1]

        episodes: dict[str, list] = {}
        for season_num in season_nums:
            if season_num == 1:
                season_html = resp.text
            else:
                try:
                    s_resp = requests.get(f"{base}/staffel-{season_num}", impersonate=_IMPERSONATE, timeout=15)
                    s_resp.raise_for_status()
                    season_html = s_resp.text
                except Exception:
                    continue

            episodi = _extract_json_value(season_html, "episodi") or []
            eps = []
            for ep in episodi:
                ep_num = ep.get("episode_number")
                if ep_num is None:
                    continue
                eps.append({
                    "season": season_num,
                    "episode": ep_num,
                    "url": f"{base}/staffel-{season_num}?episode={ep_num}",
                    "title": ep.get("name") or f"Episode {ep_num}",
                    "local_path": None,
                })
            if eps:
                episodes[str(season_num)] = eps

        return {
            "episodes": episodes,
            "movies": [],
            "description": description,
            "available_languages": [],
        }
    except Exception:
        return empty


_MOVIE_EMBED_RE = re.compile(r'devideosrc\.co/custom/movie/(tt\d+)')
# Loose on purpose — the imdb value sits inside a backslash-escaped RSC JSON
# blob (see module docstring), so the exact run of escape characters before
# the quote varies; just skip forward to the next "tt..." id.
_IMDB_RE = re.compile(r'imdb[^t]{1,6}(tt\d+)')


def get_links(url: str) -> list[dict]:
    try:
        parsed = urlparse(url)
        base = url.split("?")[0]
        resp = requests.get(base, impersonate=_IMPERSONATE, timeout=15)
        resp.raise_for_status()

        if _content_type_from_url(url) == "movie":
            m = _MOVIE_EMBED_RE.search(resp.text)
            if not m:
                return []
            embed_url = f"https://devideosrc.co/custom/movie/{m.group(1)}"
        else:
            m = _IMDB_RE.search(resp.text)
            if not m:
                return []
            season_m = re.search(r"/staffel-(\d+)", parsed.path)
            season = int(season_m.group(1)) if season_m else 1
            episode = int(parse_qs(parsed.query).get("episode", ["1"])[0])
            embed_url = f"https://devideosrc.co/custom/serial/{m.group(1)}/{season}/{episode}"

        return [{"hoster": "devideosrc.co", "url": embed_url, "language": None}]
    except Exception:
        return []
