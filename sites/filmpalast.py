import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse

NAME = "filmpalast.to"
BASE_URL = "https://filmpalast.to"

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Series have a season/episode pattern in their URL slug (e.g. s01e08)
_SERIES_RE = re.compile(r's\d{1,2}e\d{1,2}', re.IGNORECASE)


def search(query: str) -> list[dict]:
    try:
        slug = query.replace(" ", "+")
        resp = requests.get(
            f"{BASE_URL}/search/title/{slug}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        container = soup.find("div", id="content")
        if not container:
            return []

        for article in container.select("article.liste"):
            a = article.select_one("h2 a")
            if not a:
                continue

            href = a.get("href", "")
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = BASE_URL + href

            title = a.get("title") or a.get_text(strip=True)

            cover_tag = article.select_one("img.cover-opacity")
            cover = None
            if cover_tag:
                src = cover_tag.get("src", "")
                cover = src if src.startswith("http") else BASE_URL + src

            content_type = "series" if _SERIES_RE.search(href) else "movie"

            results.append({
                "title": title,
                "url": href,
                "type": content_type,
                "site": NAME,
                "cover": cover,
                "year": None,
            })

        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        container = soup.find("div", id="grap-stream-list")
        if not container:
            return []

        links = []
        for ul in container.select("ul.currentStreamLinks"):
            # find the play button — URL is in href or data-player-url
            a = ul.select_one("li.streamPlayBtn a")
            if not a:
                continue

            hoster_url = a.get("href") or a.get("data-player-url", "")
            if not hoster_url or hoster_url == "#":
                continue

            domain = urlparse(hoster_url).netloc.lstrip("www.")

            links.append({
                "hoster": domain,
                "url": hoster_url,
                "language": "de-dub",  # filmpalast hosts German content only
            })

        return links
    except Exception:
        return []
