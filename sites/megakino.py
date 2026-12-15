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
import threading
from bs4 import BeautifulSoup
from curl_cffi import requests
from urllib.parse import quote, urlparse, parse_qs

NAME = "megakino4.org"
# megakino4.org now redirects here; BASE_URL kept pointed at the live domain
# while NAME stays as-is since it's used as a stored site identifier elsewhere.
BASE_URL = "https://megakino32.com"

_IMPERSONATE = "chrome120"

# Matches: /serials/6248-from-4-staffel.html  →  base="6248-from", season=4
_SEASON_URL_RE = re.compile(r'/serials/(.+)-(\d+)-staffel\.html', re.I)

# The site gates plain GETs behind a JS challenge that fetches this endpoint
# to obtain a `yg_token` cookie, then reloads the original page. POSTs (the
# search endpoint) aren't gated, but every GET is — so GETs go through a
# shared session that bootstraps the cookie once and re-bootstraps if a
# response comes back as the challenge stub instead of real content.
_session: "requests.Session | None" = None
_session_lock = threading.Lock()


def _get_session() -> "requests.Session":
    global _session
    with _session_lock:
        if _session is None:
            _session = requests.Session(impersonate=_IMPERSONATE)
            try:
                _session.get(f"{BASE_URL}/index.php?yg=token", timeout=8)
            except Exception:
                pass
        return _session


def _is_challenge_page(text: str) -> bool:
    return len(text) < 500 and "yg=token" in text


def _get(url: str, **kwargs):
    session = _get_session()
    kwargs.setdefault("timeout", 15)
    resp = session.get(url, **kwargs)
    if _is_challenge_page(resp.text):
        try:
            session.get(f"{BASE_URL}/index.php?yg=token", timeout=8)
        except Exception:
            pass
        resp = session.get(url, **kwargs)
    return resp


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
            r = _get(url, allow_redirects=True)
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
            impersonate=_IMPERSONATE,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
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

            # Result cards wrap the whole entry in <a class="poster"> with the
            # title, year and cover inside. Scope to that anchor when present so
            # we don't pick up a neighbouring card's data via a shared parent.
            scope = a if a.find(["h2", "h3", "h4", "h5", "li", "img"]) else (
                a.find_parent("article")
                or a.find_parent("div", class_=re.compile(r"card|item|news|poster"))
                or a.parent
            )

            title = ""
            if scope:
                h = scope.find(["h2", "h3", "h4", "h5"])
                if h:
                    title = h.get_text(strip=True)
            if not title:
                title = a.get("title", "") or a.get_text(strip=True)
            if not title:
                continue

            # Year: poster cards list it as the first <li> of poster__subtitle,
            # e.g. <ul class="poster__subtitle"><li>2013</li><li>genres…</li></ul>.
            year = None
            if scope:
                for li in scope.find_all("li"):
                    txt = li.get_text(strip=True)
                    if re.fullmatch(r"(?:19|20)\d{2}", txt):
                        year = txt
                        break

            cover = None
            img = (scope or a).find("img")
            if img:
                src = (img.get("data-src") or img.get("data-original")
                       or img.get("src") or "").strip()
                low = src.lower()
                if src and not low.startswith("data:") and "no-img" not in low and "/templates/" not in low:
                    cover = src if src.startswith("http") else BASE_URL + src

            media_type = "movie" if "/films/" in href else "series"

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


def get_links(url: str) -> list[dict]:
    """
    For series: url must be a megakino season page with ?ep=<n> appended
    (1-indexed), reading hoster URLs from the select#ep{n} dropdown.
    For movies (/films/...): reads hoster iframes straight off the detail
    page's .pmovie__player tabs instead, since movies carry no ep-select.
    """
    base_url = url.split("?")[0].split("#")[0]
    if "/films/" in base_url:
        try:
            resp = _get(base_url)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            player = soup.find("div", class_=re.compile(r"\bpmovie__player\b"))
            if not player:
                return []

            links = []
            seen: set[str] = set()
            for frame in player.find_all("iframe"):
                hoster_url = (frame.get("data-src") or frame.get("src") or "").strip()
                if not hoster_url or not hoster_url.startswith("http") or hoster_url in seen:
                    continue
                seen.add(hoster_url)
                domain = urlparse(hoster_url).netloc.removeprefix("www.")
                links.append({"hoster": domain, "url": hoster_url, "language": "de-dub"})

            return links
        except Exception:
            return []

    try:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        ep_idx = int(params.get("ep", ["1"])[0])

        resp = _get(base_url)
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
            domain = urlparse(hoster_url).netloc.removeprefix("www.")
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
            resp = _get(season_url)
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
