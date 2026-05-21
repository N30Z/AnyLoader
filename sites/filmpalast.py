import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse

NAME = "filmpalast.to"
BASE_URL = "https://filmpalast.to"

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

# Matches SxxExx patterns in URL slugs/titles (e.g. s01e08, S1E3)
_SE_CODE_RE = re.compile(r's(\d{1,2})e(\d{1,2})', re.IGNORECASE)


def _parse_articles(soup) -> list[dict]:
    container = soup.find("div", id="content")
    if not container:
        return []

    items = []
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

        items.append({"title": title, "url": href, "cover": cover})

    return items


def _fetch_raw(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/search/title/{query.replace(' ', '+')}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        return _parse_articles(BeautifulSoup(resp.text, "html.parser"))
    except Exception:
        return []


def search(query: str) -> list[dict]:
    raw = _fetch_raw(query)

    seen: dict[str, bool] = {}
    results = []

    for item in raw:
        title = item["title"]
        href = item["url"]
        slug = urlparse(href).path.rstrip('/').rsplit('/', 1)[-1]

        m = _SE_CODE_RE.search(slug)
        if m:
            # Strip SxxExx from title and slug to get the base series title
            base_title = _SE_CODE_RE.sub('', title).strip(' -–—:')
            content_type = "series"
        else:
            base_title = title
            content_type = "movie"

        norm = base_title.lower().strip()
        if norm in seen:
            continue
        seen[norm] = True

        results.append({
            "title": base_title,
            "url": href,
            "type": content_type,
            "site": NAME,
            "cover": item["cover"],
            "year": None,
        })

    return results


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
                "language": "de-dub",
            })

        return links
    except Exception:
        return []


def get_episodes(series_url: str) -> dict:
    slug = urlparse(series_url).path.rstrip('/').rsplit('/', 1)[-1]

    m = _SE_CODE_RE.search(slug)
    if not m:
        return _get_movie_episodes(series_url)

    # Extract base series slug, e.g. "from" from "from-s01e08"
    base_slug = slug[:m.start()].rstrip('-')
    all_raw = _fetch_raw(base_slug.replace('-', ' '))

    episodes: dict[int, list] = {}
    seen_eps: set[tuple] = set()
    cover = None

    for r in all_raw:
        r_slug = urlparse(r["url"]).path.rstrip('/').rsplit('/', 1)[-1]
        em = _SE_CODE_RE.search(r_slug)
        if not em:
            continue
        # Only include episodes belonging to this series
        if not r_slug.lower().startswith(base_slug.lower()):
            continue

        s_num = int(em.group(1))
        e_num = int(em.group(2))

        if (s_num, e_num) in seen_eps:
            continue
        seen_eps.add((s_num, e_num))

        if not cover and r.get("cover"):
            cover = r["cover"]

        ep_title = _SE_CODE_RE.sub('', r["title"]).strip(' -–—:') or f"Episode {e_num}"

        episodes.setdefault(s_num, []).append({
            "episode": e_num,
            "season": s_num,
            "title": ep_title,
            "url": r["url"],
            "local_path": None,
        })

    for eps in episodes.values():
        eps.sort(key=lambda e: e["episode"])

    return {
        "episodes": episodes,
        "movies": [],
        "description": "",
        "available_languages": ["German Dub"],
    }


def _get_movie_episodes(movie_url: str) -> dict:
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
            description = (desc_el.get("content", "") if desc_el.name == "meta"
                           else desc_el.get_text(strip=True))
    except Exception:
        pass

    return {
        "episodes": {},
        "movies": [{"movie": 1, "url": movie_url, "title": title or "Movie", "local_path": None}],
        "description": description,
        "available_languages": ["German Dub"],
    }


def get_popular() -> dict:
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
                cover = BASE_URL + src if src.startswith("/") else (src if src.startswith("http") else None)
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
