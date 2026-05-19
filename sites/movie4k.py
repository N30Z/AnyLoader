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


def _slug(title: str) -> str:
    """Convert a movie title to a movie4k.sx URL slug."""
    slug = title.lower()
    slug = re.sub(r"[äÄ]", "a", slug)
    slug = re.sub(r"[öÖ]", "o", slug)
    slug = re.sub(r"[üÜ]", "u", slug)
    slug = re.sub(r"ß", "ss", slug)
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s-]+", "-", slug)
    return slug.strip("-")


def get_episodes(movie_url: str) -> dict:
    """movie4k.sx pages are single movies — return a one-entry movies list."""
    title = ""
    description = ""
    languages = ["Deutsch", "English"]

    try:
        resp = requests.get(movie_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)

        desc_el = (soup.select_one("#storyline span")
                   or soup.select_one("meta[name='description']")
                   or soup.select_one(".description"))
        if desc_el:
            description = desc_el.get("content", "") if desc_el.name == "meta" else desc_el.get_text(strip=True)
            description = str(description)

        movie_id = _movie_id_from_url(movie_url)
        if movie_id:
            lang_resp = requests.get(
                f"{BASE_URL}/data/langList/?_id={movie_id}",
                headers=_HEADERS, timeout=8,
            )
            lang_data = lang_resp.json()
            _label = {"de": "Deutsch", "en": "English", "de-sub": "German Sub"}
            if isinstance(lang_data, list):
                languages = [_label.get(l, l) for l in lang_data if l in _label]
    except Exception:
        pass

    return {
        "episodes": {},
        "movies": [{"movie": 1, "url": movie_url, "title": title or "Movie", "local_path": None}],
        "description": description,
        "available_languages": languages or ["Deutsch", "English"],
    }


def get_popular() -> dict:
    """Fetch trending movies from the movie4k.sx browse API."""
    headers = {
        **_HEADERS,
        "Referer": f"{BASE_URL}/browse?c=movie&m=filter&order_by=Trending&lang=&type=movies",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    api_url = f"{BASE_URL}/data/browse/?lang=2&keyword=&year=&rating=&votes=&genre=&country=&cast=&directors=&type=movies&order_by=trending&page=1&limit=20"

    resp = requests.get(api_url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    popular: list[dict] = []
    for m in data.get("movies", []):
        title = m.get("title", "")
        if not title:
            continue
        movie_id = m.get("_id", "")
        poster_path = m.get("poster_path", "")
        cover = f"https://image.tmdb.org/t/p/w92{poster_path}" if poster_path else None
        popular.append({
            "title": title,
            "cover": cover,
            "url": f"{BASE_URL}/watch/{_slug(title)}/{movie_id}",
            "site": NAME,
        })

    return {"popular": popular, "new": []}
