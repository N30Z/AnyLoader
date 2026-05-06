import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urlparse

NAME = "s.to"
BASE_URL = "https://s.to"

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/suche?term={quote(query)}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        container = soup.select_one("div.search-results-list > div > div.row.g-3")
        if not container:
            return []

        results = []
        seen = set()
        for a in container.find_all("a", href=re.compile(r"/serie/[^/]+")):
            href = a.get("href", "")
            if not href or "/serie/" not in href:
                continue
            slug = href.rstrip("/").split("/serie/")[-1]
            if "/" in slug or not slug or slug in seen:
                continue
            seen.add(slug)

            col = a.find_parent("div", class_=re.compile(r"col")) or a.parent

            name = ""
            if col:
                h = col.find(["h6", "h5", "h4", "h3"])
                if h:
                    name = h.get_text(strip=True)
            name = name or a.get("title", "") or a.get_text(strip=True) or slug.replace("-", " ").title()

            cover = ""
            img = (col or a).find("img")
            if img:
                src = img.get("data-src") or img.get("src") or ""
                if src and not src.startswith("data:"):
                    cover = src if src.startswith("http") else BASE_URL + src

            year = None
            if col:
                y = col.find("span", class_="year") or col.find(class_="productionYear")
                if y:
                    year = y.get_text(strip=True) or None

            results.append({
                "title": name,
                "url": f"{BASE_URL}/serie/{slug}",
                "type": "series",
                "site": NAME,
                "cover": cover or None,
                "year": year,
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

        for btn in soup.select("button.link-box[data-play-url]"):
            play_url = btn.get("data-play-url", "")
            if not play_url or play_url == "#":
                continue
            lang_id = str(btn.get("data-language-id", "1"))
            language = _LANG_MAP.get(lang_id, "de-dub")
            if play_url.startswith("/"):
                play_url = BASE_URL + play_url
            if play_url in seen:
                continue
            seen.add(play_url)
            try:
                r = requests.head(
                    play_url,
                    headers={**_HEADERS, "Referer": url},
                    allow_redirects=True,
                    timeout=8,
                )
                final = r.url
            except Exception:
                final = play_url
            domain = urlparse(final).netloc.lstrip("www.")
            if domain and "s.to" not in domain:
                links.append({"hoster": domain, "url": final, "language": language})

        return links
    except Exception:
        return []
