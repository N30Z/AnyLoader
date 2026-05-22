"""
Site module for kinoger.com (DLE-based German streaming site).

Episode structure on kinoger is unique: ALL episodes of a series live on
ONE page (`/stream/{id}-{slug}.html`).  Two JavaScript arrays encode the
episode embed URLs:

  pw.show(numSeasons, [
    [s1e1_url, s1e2_url, ...],   // season 1
    [s2e1_url, ...],              // season 2
    ...
  ]);
  fsst.show(numSeasons, [ same shape, different player ]);

`get_episodes()` parses both arrays and encodes the season/episode index in
query params:  `.../stream/11872-from-stream.html?pw_s=0&pw_e=0`

`get_links()` re-fetches the series page, resolves the indexed entry from
both player arrays, and returns them as hoster links.  The fsst.online /
incvideo1.online extractor resolves the MP4 URL from the PlayerJS embed.
"""

import re
import requests
from bs4 import BeautifulSoup
from urllib.parse import quote, urlparse, parse_qs

NAME = "kinoger.com"
BASE_URL = "https://kinoger.com"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}

# Regex to extract the JS array argument from pw.show(N, [...]) or fsst.show(N, [...])
_SHOW_RE = re.compile(
    r'(?:pw|fsst)\.show\s*\(\s*\d+\s*,\s*(\[\s*\[.*?\]\s*\])\s*\)',
    re.DOTALL,
)

# Fallback: capture first arg to pw.show / fsst.show
_SHOW_ALL_RE = re.compile(
    r'(?P<fn>pw|fsst)\.show\s*\(\s*\d+\s*,\s*(?P<arr>\[[\s\S]*?\]\s*\])\s*\)',
)


def _parse_player_arrays(html: str) -> tuple[list[list[str]], list[list[str]]]:
    """Return (pw_seasons, fsst_seasons) where each is list-of-list-of-URLs."""
    pw: list[list[str]] = []
    fsst: list[list[str]] = []

    for m in _SHOW_ALL_RE.finditer(html):
        fn = m.group("fn")
        raw = m.group("arr").strip()
        try:
            # Find all inner arrays
            inner = re.findall(r'\[([^\[\]]*)\]', raw)
            seasons = []
            for chunk in inner:
                urls = [u.strip().strip("'\"") for u in chunk.split(",") if u.strip().strip("'\"").startswith("http")]
                if urls:
                    seasons.append(urls)
            if fn == "pw":
                pw = seasons
            else:
                fsst = seasons
        except Exception:
            pass

    return pw, fsst


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/index.php?do=search&story={quote(query)}&subaction=search",
            headers=_HEADERS,
            timeout=12,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        seen: set[str] = set()

        # Restrict to the main content area — sidebars contain unrelated latest/popular links
        container = (
            soup.find("div", id="dle-content")
            or soup.find("div", class_=re.compile(r"^(content|search.result)"))
            or soup
        )

        for a in container.find_all("a", href=re.compile(r"/stream/\d+-.*\.html")):
            href = a.get("href", "")
            # Skip comment anchors and fragment-only links
            if not href or "#" in href or href in seen:
                continue
            seen.add(href)
            if not href.startswith("http"):
                href = BASE_URL + href

            # Try to find a parent card
            card = (
                a.find_parent("article")
                or a.find_parent("div", class_=re.compile(r"news|card|item"))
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
                slug = href.rstrip("/").split("/stream/")[-1]
                # strip leading id
                slug = re.sub(r"^\d+-", "", slug).replace("-stream.html", "").replace("-", " ").title()
                title = slug

            cover = None
            img = (card or a).find("img") if card else a.find("img")
            if img:
                src = img.get("data-src") or img.get("src") or ""
                if src and not src.startswith("data:"):
                    cover = src if src.startswith("http") else BASE_URL + src

            results.append({
                "title": title,
                "url": href,
                "type": "series",
                "site": NAME,
                "cover": cover,
                "year": None,
            })

        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    """
    url must be a kinoger series page URL with ?pw_s=<season_idx>&pw_e=<ep_idx>
    appended (both 0-indexed).  Returns hoster links for that episode.
    """
    try:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        s_idx = int(params.get("pw_s", ["0"])[0])
        e_idx = int(params.get("pw_e", ["0"])[0])

        base_url = url.split("?")[0]
        resp = requests.get(base_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()

        pw_seasons, fsst_seasons = _parse_player_arrays(resp.text)

        links = []

        # fsst.online / incvideo1.online player (pw.show)
        if pw_seasons and s_idx < len(pw_seasons) and e_idx < len(pw_seasons[s_idx]):
            embed_url = pw_seasons[s_idx][e_idx].strip()
            domain = urlparse(embed_url).netloc.lstrip("www.")
            if domain:
                links.append({"hoster": domain, "url": embed_url, "language": "de-dub"})

        # kinoger.p2pplay.pro player (fsst.show)
        if fsst_seasons and s_idx < len(fsst_seasons) and e_idx < len(fsst_seasons[s_idx]):
            embed_url = fsst_seasons[s_idx][e_idx].strip()
            domain = urlparse(embed_url).netloc.lstrip("www.")
            if domain and domain != urlparse(links[0]["url"] if links else "").netloc.lstrip("www."):
                links.append({"hoster": domain, "url": embed_url, "language": "de-dub"})

        return links
    except Exception:
        return []


def get_episodes(series_url: str) -> dict:
    """Parse the kinoger series page and return the full episode tree."""
    try:
        resp = requests.get(series_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Grab description from OG or content
        description = ""
        og_desc = soup.find("meta", property="og:description")
        if og_desc:
            description = og_desc.get("content", "").strip()

        pw_seasons, _fsst_seasons = _parse_player_arrays(resp.text)

        if not pw_seasons:
            return {"episodes": {}, "movies": [], "description": description, "available_languages": ["German Dub"]}

        episodes: dict[str, list] = {}
        for s_idx, season_eps in enumerate(pw_seasons):
            season_num = s_idx + 1
            eps = []
            for e_idx in range(len(season_eps)):
                ep_url = f"{series_url.split('?')[0]}?pw_s={s_idx}&pw_e={e_idx}"
                eps.append({
                    "season": season_num,
                    "episode": e_idx + 1,
                    "url": ep_url,
                    "title": f"Episode {e_idx + 1}",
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
