"""
Site module for hdfilme.win — HTML-scraped German movie/series streaming site
(DataLife-Engine-based layout, like many German streaming sites).

Search is a POST to the DLE search endpoint; movie/series listings and
detail pages are parsed via CSS selectors. Streams are resolved through the
"_player-mirrors" server list — each entry embeds a hoster iframe (commonly
a VidHide rebrand such as meinecloud.click).
"""

import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from curl_cffi import requests

NAME = "hdfilme.win"
BASE_URL = "https://hdfilme.win"

_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
_HEADERS = {"User-Agent": _UA, "Referer": BASE_URL + "/"}
_IMPERSONATE = "chrome120"

_SEASON_RE = re.compile(r"Staffel\s+(\d+)", re.IGNORECASE)
_EPISODE_RE = re.compile(r"Folge\s+(\d+)", re.IGNORECASE)


def _abs_url(href: str | None) -> str | None:
    if not href:
        return None
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("http"):
        return href
    return BASE_URL + ("" if href.startswith("/") else "/") + href


def _content_type_from_url(url: str) -> str:
    return "series" if "/serien/" in url else "movie"


def search(query: str) -> list[dict]:
    try:
        resp = requests.post(
            f"{BASE_URL}/index.php?do=search",
            data={"do": "search", "subaction": "search", "story": query, "search_start": 0, "result_from": 1},
            headers=_HEADERS,
            impersonate=_IMPERSONATE,
            timeout=15,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        for card in soup.select("div.listing.grid[id=dle-content] div.item.relative.mt-3"):
            a = card.select_one("a[href]")
            if not a:
                continue
            href = _abs_url(a.get("href"))
            if not href:
                continue

            title_tag = card.select_one("h3.line-clamp-2") or card.select_one("h1.font-bold")
            title = title_tag.get_text(strip=True) if title_tag else a.get_text(strip=True)
            if not title:
                continue

            img = card.select_one("img[data-src]") or card.select_one("img")
            cover = _abs_url(img.get("data-src") or img.get("src")) if img else None

            results.append({
                "title": title,
                "url": href,
                "type": _content_type_from_url(href),
                "site": NAME,
                "cover": cover,
                "year": None,
            })
        return results
    except Exception:
        return []


def get_episodes(content_url: str) -> dict:
    empty = {"episodes": {}, "movies": [], "description": "", "available_languages": []}
    try:
        resp = requests.get(content_url, headers=_HEADERS, impersonate=_IMPERSONATE, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        title_tag = soup.select_one("h1.font-bold")
        title = title_tag.get_text(strip=True) if title_tag else "Unknown"

        desc_tag = soup.select_one("div.border-b.border-gray-700.font-extralight")
        description = desc_tag.get_text(" ", strip=True) if desc_tag else ""

        if _content_type_from_url(content_url) == "movie":
            return {
                "episodes": {},
                "movies": [{"movie": 1, "url": content_url, "title": title, "local_path": None}],
                "description": description,
                "available_languages": [],
            }

        episodes: dict[str, list] = {}
        for spoiler in soup.select("div#se-accordion div.su-spoiler"):
            header = spoiler.select_one(".su-spoiler-title")
            header_text = header.get_text(strip=True) if header else spoiler.get_text(" ", strip=True)
            sm = _SEASON_RE.search(header_text)
            season = int(sm.group(1)) if sm else len(episodes) + 1

            eps = []
            for i, link in enumerate(spoiler.select("a[href]"), start=1):
                ep_href = _abs_url(link.get("href"))
                if not ep_href:
                    continue
                ep_text = link.get_text(strip=True)
                em = _EPISODE_RE.search(ep_text)
                ep_num = int(em.group(1)) if em else i
                eps.append({
                    "season": season,
                    "episode": ep_num,
                    "url": ep_href,
                    "title": ep_text or f"Episode {ep_num}",
                    "local_path": None,
                })
            if eps:
                episodes[str(season)] = eps

        return {
            "episodes": episodes,
            "movies": [],
            "description": description,
            "available_languages": [],
        }
    except Exception:
        return empty


# meinecloud.click is itself an aggregator page — it serves the exact same
# "_player-mirrors" markup as hdfilme.win, re-exposing the real hosters
# (dr0pstream, supervideo, mixdrop, doodstream, …). Rather than surfacing the
# wrapper as an "unknown" hoster, we follow it and return its real mirrors.
_AGGREGATOR_DOMAINS = {"meinecloud.click"}


def _player_mirrors(soup: BeautifulSoup) -> list[dict]:
    links = []
    for item in soup.select("ul._player-mirrors li[data-link]"):
        link_url = _abs_url(item.get("data-link"))
        if not link_url:
            continue
        domain = urlparse(link_url).netloc.lower().lstrip("www.")
        links.append({"hoster": domain, "url": link_url, "language": "de-dub"})
    return links


def get_links(url: str) -> list[dict]:
    try:
        resp = requests.get(url, headers=_HEADERS, impersonate=_IMPERSONATE, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        links = _player_mirrors(soup)

        if not links:
            iframe = soup.select_one("iframe[src*='meinecloud.click']") or soup.select_one("iframe[src]")
            if iframe and iframe.get("src"):
                src = _abs_url(iframe["src"])
                domain = urlparse(src).netloc.lower().lstrip("www.")
                links.append({"hoster": domain, "url": src, "language": "de-dub"})

        resolved = []
        for link in links:
            if link["hoster"] in _AGGREGATOR_DOMAINS:
                try:
                    sub_resp = requests.get(
                        link["url"],
                        headers={**_HEADERS, "Referer": url},
                        impersonate=_IMPERSONATE,
                        timeout=15,
                    )
                    sub_resp.raise_for_status()
                    sub_links = _player_mirrors(BeautifulSoup(sub_resp.text, "html.parser"))
                    if sub_links:
                        resolved.extend(sub_links)
                        continue
                except Exception:
                    pass
            resolved.append(link)

        return resolved
    except Exception:
        return []
