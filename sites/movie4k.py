import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urlparse

NAME = "movie4k.sx"
BASE_URL = "https://movie4k.sx"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Encoding": "gzip, deflate",
}

# Lang codes returned by the /data/watch/ and /data/langList/ APIs
_LANG_MAP = {
    "de": "de-dub",
    "en": "en-sub",
    "de-sub": "de-sub",
    "1": "en-sub",
    "2": "de-dub",
    "3": "de-sub",
}


def _movie_id_from_url(url: str) -> str | None:
    # /watch/{slug}/{movie_id}
    m = re.search(r"/watch/[^/]+/([a-f0-9]{24})", url)
    return m.group(1) if m else None


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/browse?keyword={quote(query)}&type=movies",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        seen = set()
        for a in soup.find_all("a", href=re.compile(r"/watch/[^/]+/[a-f0-9]+")):
            href = a.get("href", "")
            parts = href.strip("/").split("/")
            if len(parts) < 3 or parts[0] != "watch":
                continue
            slug, movie_id = parts[1], parts[2]
            if slug in seen:
                continue
            seen.add(slug)

            parent = a.find_parent(["div", "article", "li"])
            name = ""
            if parent:
                h = parent.find(["h1", "h2", "h3", "h4", "h5"])
                if h:
                    name = h.get_text(strip=True)
            name = name or a.get("title", "") or a.get_text(strip=True) or slug.replace("-", " ").title()

            cover = ""
            img = (parent or a).find("img") if parent else a.find("img")
            if img:
                src = img.get("data-src") or img.get("src") or ""
                cover = src if src.startswith("http") else (BASE_URL + src if src else "")

            year = None
            if parent:
                m_year = re.search(r"\((\d{4})\)", parent.get_text())
                if m_year:
                    year = m_year.group(1)

            results.append({
                "title": name,
                "url": f"{BASE_URL}/watch/{slug}/{movie_id}",
                "type": "movie",
                "site": NAME,
                "cover": cover or None,
                "year": year,
            })
        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        movie_id = _movie_id_from_url(url)
        if not movie_id:
            return []

        resp = requests.get(
            f"{BASE_URL}/data/watch/?_id={movie_id}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        links = []
        for stream in data.get("streams", []):
            hoster_url = stream.get("stream", "")
            if not hoster_url:
                continue
            if not hoster_url.startswith("http"):
                hoster_url = "https:" + hoster_url
            domain = urlparse(hoster_url).netloc.lstrip("www.")
            lang_raw = str(stream.get("lang", "")) or str(stream.get("language", ""))
            language = _LANG_MAP.get(lang_raw)
            links.append({"hoster": domain, "url": hoster_url, "language": language})

        return links
    except Exception:
        return []
