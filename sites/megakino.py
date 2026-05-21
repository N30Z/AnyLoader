"""
Site module for megakino4.org (DLE-based German streaming site).

Series pages follow the URL pattern:
  /serials/{id}-{title-slug}-{season_num}-staffel.html

Each season page contains a Playerjs select widget:
  <select class="se-select">           ← picks episode number
    <option value="ep1">Episode 1</option>
    ...
  </select>
  <select id="ep1">                    ← hoster URLs for that episode
    <option value="https://voe.sx/...">Voe</option>
  </select>

`get_episodes()` iterates seasons (staffel-1, staffel-2, ...) until 404
and stores each episode as:
  url = https://megakino4.org/serials/{slug}?ep={n}   (1-indexed)

`get_links()` re-fetches the season page and reads the select#ep{n} element.
"""

import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urlparse, parse_qs

NAME = "megakino4.org"
BASE_URL = "https://megakino4.org"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}

# Matches: /serials/6248-from-4-staffel.html  →  base="6248-from", season=4
_SEASON_URL_RE = re.compile(r'/serials/(.+)-(\d+)-staffel\.html', re.I)


def _season_urls_for(series_url: str) -> list[tuple[int, str]]:
    """
    Given any season page URL, build URLs for all existing seasons (1 … max).
    Returns list of (season_num, full_url) sorted by season.
    """
    m = _SEASON_URL_RE.search(series_url)
    if not m:
        return [(1, series_url)]

    base_slug = m.group(1)
    results = []
    for n in range(1, 20):
        url = f"{BASE_URL}/serials/{base_slug}-{n}-staffel.html"
        try:
            r = requests.head(url, headers=_HEADERS, allow_redirects=True, timeout=8)
            if r.status_code == 200:
                results.append((n, url))
            elif r.status_code == 404:
                break
        except Exception:
            break
    return results or [(1, series_url)]


def search(query: str) -> list[dict]:
    try:
        resp = requests.post(
            f"{BASE_URL}/index.php?do=search",
            headers={**_HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
            data=f"do=search&subaction=search&story={quote(query)}",
            timeout=12,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        seen: set[str] = set()

        for a in soup.find_all("a", href=re.compile(r"/(serials|films)/\d+.*\.html")):
            href = a.get("href", "")
            if not href or href in seen:
                continue
            seen.add(href)
            if not href.startswith("http"):
                href = BASE_URL + href

            card = (
                a.find_parent("article")
                or a.find_parent("div", class_=re.compile(r"card|item|news|poster"))
                or a.parent
            )

            title = ""
            if card:
                h = card.find(["h2", "h3", "h4", "h5"])
                if h:
                    title = h.get_text(strip=True)
            if not title:
                title = a.get("title", "") or a.get_text(strip=True)
            if not title:
                continue

            cover = None
            img = (card or a).find("img") if card else None
            if img:
                src = img.get("data-src") or img.get("src") or ""
                if src and not src.startswith("data:"):
                    cover = src if src.startswith("http") else BASE_URL + src

            media_type = "movie" if "/films/" in href else "series"

            results.append({
                "title": title,
                "url": href,
                "type": media_type,
                "site": NAME,
                "cover": cover,
                "year": None,
            })

        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    """
    url must be a megakino season page with ?ep=<n> appended (1-indexed).
    Returns hoster links for that episode.
    """
    try:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        ep_idx = int(params.get("ep", ["1"])[0])

        base_url = url.split("?")[0]
        resp = requests.get(base_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        sel = soup.find("select", id=f"ep{ep_idx}")
        if not sel:
            return []

        links = []
        seen: set[str] = set()
        for opt in sel.find_all("option"):
            hoster_url = opt.get("value", "").strip()
            if not hoster_url or not hoster_url.startswith("http"):
                continue
            if hoster_url in seen:
                continue
            seen.add(hoster_url)
            domain = urlparse(hoster_url).netloc.lstrip("www.")
            links.append({"hoster": domain, "url": hoster_url, "language": "de-dub"})

        return links
    except Exception:
        return []


def get_episodes(series_url: str) -> dict:
    """Iterate all seasons and build the full episode tree."""
    try:
        description = ""
        episodes: dict[str, list] = {}

        season_pages = _season_urls_for(series_url)
        for season_num, season_url in season_pages:
            resp = requests.get(season_url, headers=_HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")

            if not description:
                og_desc = soup.find("meta", property="og:description")
                if og_desc:
                    description = og_desc.get("content", "").strip()

            # Count episodes from the se-select dropdown
            se_select = soup.find("select", attrs={"name": "pmovie__select-items",
                                                    "class": re.compile(r"se-select")})
            ep_count = 0
            if se_select:
                ep_count = len(se_select.find_all("option"))

            if ep_count == 0:
                # Fall back: count select#ep* elements
                for s in soup.find_all("select", id=re.compile(r"^ep\d+$")):
                    ep_count += 1

            eps = []
            for ep_num in range(1, ep_count + 1):
                ep_url = f"{season_url}?ep={ep_num}"
                eps.append({
                    "season": season_num,
                    "episode": ep_num,
                    "url": ep_url,
                    "title": f"Episode {ep_num}",
                    "local_path": None,
                })
            if eps:
                episodes[str(season_num)] = eps

        return {
            "episodes": episodes,
            "movies": [],
            "description": description,
            "available_languages": ["German Dub"],
        }
    except Exception:
        return {"episodes": {}, "movies": [], "description": "", "available_languages": []}
