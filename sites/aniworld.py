import html
import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urlparse

NAME = "aniworld.to"
BASE_URL = "https://aniworld.to"

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/ajax/seriesSearch?keyword={quote(query)}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json()
        if not isinstance(items, list):
            return []
        results = []
        for item in items:
            link = item.get("link", "")
            if not link:
                continue
            if not link.startswith("http"):
                link = BASE_URL +"/anime/stream/" + link
            cover = item.get("coverURL") or item.get("cover", "")
            if cover and not cover.startswith("http"):
                cover = BASE_URL + cover
            results.append({
                "title": html.unescape(item.get("name", "")),
                "url": link,
                "type": "series",
                "site": NAME,
                "cover": cover or None,
                "year": item.get("productionYear") or None,
            })
        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        links = []
        seen = set()

        for li in soup.select("li[data-lang-key]"):
            lang_key = str(li.get("data-lang-key", "1"))
            language = _LANG_MAP.get(lang_key, "de-dub")
            href = li.get("data-link-target", "")
            if not href:
                a = li.select_one("a.watchEpisode[href]")
                href = a.get("href", "") if a else ""
            if not href or href == "#":
                continue
            if href.startswith("/"):
                href = BASE_URL + href
            if href in seen:
                continue
            seen.add(href)
            try:
                r = requests.head(
                    href,
                    headers={**_HEADERS, "Referer": url},
                    allow_redirects=True,
                    timeout=8,
                )
                final = r.url
            except Exception:
                final = href
            domain = urlparse(final).netloc.lstrip("www.")
            if domain and "aniworld" not in domain:
                links.append({"hoster": domain, "url": final, "language": language})

        return links
    except Exception:
        return []
