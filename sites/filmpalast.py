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

            href = str(a.get("href", ""))
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = BASE_URL + href

            title = str(a.get("title") or a.get_text(strip=True))

            cover_tag = article.select_one("img.cover-opacity")
            cover = None
            if cover_tag:
                src = str(cover_tag.get("src", ""))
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

            hoster_url = str(a.get("href") or a.get("data-player-url", ""))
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


def get_episodes(movie_url: str) -> dict:
    """filmpalast.to pages are single movies — return a one-entry movies list."""
    title = ""
    description = ""
    try:
        resp = requests.get(movie_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)

        desc_el = (soup.select_one("span[itemprop='description']")
                   or soup.select_one("meta[name='description']")
                   or soup.select_one(".beschreibung"))
        if desc_el:
            description = desc_el.get("content", "") if desc_el.name == "meta" else desc_el.get_text(strip=True)
    except Exception:
        pass

    return {
        "episodes": {},
        "movies": [{"movie": 1, "url": movie_url, "title": title or "Movie", "local_path": None}],
        "description": description,
        "available_languages": ["German Dub"],
    }


def get_popular() -> dict:
    """Fetch popular and newly added movies from the filmpalast.to homepage."""
    resp = requests.get(BASE_URL, headers=_HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    def _parse_slider(slider_id: str) -> list[dict]:
        ul = soup.find("ul", id=slider_id)
        if not ul:
            return []
        items: list[dict] = []
        for li in ul.select("li.slider-li"):
            title_tag = li.select_one("div.slidermoviedetails span.title")
            name = title_tag.get_text(strip=True) if title_tag else ""
            if not name:
                continue
            a_cover = li.select_one("a:not(.moviSliderPlay)")
            img = a_cover.find("img") if a_cover else None
            cover = None
            if img:
                src = str(img.get("src", ""))
                if src.startswith("/"):
                    cover = BASE_URL + src
                elif src.startswith("http"):
                    cover = src
            href = str(a_cover.get("href", "")) if a_cover else ""
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = BASE_URL + href
            if name and href:
                items.append({"title": name, "cover": cover, "url": href, "site": NAME})
        return items

    return {
        "popular": _parse_slider("sliderTop"),
        "new": _parse_slider("sliderDla"),
    }
