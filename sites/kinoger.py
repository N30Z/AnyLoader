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
from bs4 import BeautifulSoup
from curl_cffi import requests
from urllib.parse import quote, urlparse, parse_qs

NAME = "kinoger.com"
BASE_URL = "https://kinoger.com"

_IMPERSONATE = "chrome120"

# Only the search endpoint is gated behind a Cloudflare Turnstile challenge —
# detail/episode pages (/stream/...) answer plain requests fine, so only
# search() reaches into sites/kinoger_resolve.py's camoufox fallback.
def _is_challenge(resp) -> bool:
    if resp.status_code == 403:
        return True
    if resp.headers.get("cf-mitigated"):
        return True
    return "Just a moment" in resp.text[:2000]


# Regex to extract the JS array argument from pw.show(N, [...]) or fsst.show(N, [...])
_SHOW_RE = re.compile(
    r'(?:pw|fsst)\.show\s*\(\s*\d+\s*,\s*(\[\s*\[.*?\]\s*\])\s*\)',
    re.DOTALL,
)

# Fallback: capture first arg to pw.show / fsst.show
_SHOW_ALL_RE = re.compile(
    r'(?P<fn>pw|fsst)\.show\s*\(\s*\d+\s*,\s*(?P<arr>\[[\s\S]*?\]\s*\])\s*\)',
)


# Breadcrumb category block; series carry a /stream/serie/ link inside it.
_CATEGORY_RE = re.compile(r'<li class="category">(.*?)</li>', re.DOTALL | re.IGNORECASE)


def _detect_is_series(html: str, pw_seasons: list[list[str]]) -> bool:
    """
    Decide whether a kinoger page is a series or a single movie.

    kinoger encodes a movie as one "season" whose entries are alternative
    hoster mirrors of the same film — without this check those mirrors get
    listed as bogus episodes E1, E2, E3.  A real series either spans multiple
    season arrays or is tagged with the /stream/serie/ category in its
    breadcrumb (which a movie page never carries).
    """
    if len(pw_seasons) > 1:
        return True
    m = _CATEGORY_RE.search(html)
    if m and re.search(r'/stream/serie/', m.group(1), re.IGNORECASE):
        return True
    return False


def _extract_year(text: str) -> str | None:
    m = re.search(r'((?:19|20)\d{2})', text or "")
    return m.group(1) if m else None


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
            impersonate=_IMPERSONATE,
            timeout=12,
        )
        if _is_challenge(resp):
            from sites.kinoger_resolve import resolve_search

            html = resolve_search(query)
            if html is None:
                return []
        else:
            resp.raise_for_status()
            html = resp.text

        soup = BeautifulSoup(html, "html.parser")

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
                src = (img.get("data-src") or img.get("data-original")
                       or img.get("src") or "").strip()
                # Skip inline placeholders and the site's own chrome/logos so a
                # missing poster falls back to the TMDB resolver rather than a
                # broken template image.
                low = src.lower()
                if src and not low.startswith("data:") and "/templates/" not in low and "noimage" not in low:
                    cover = src if src.startswith("http") else BASE_URL + src

            # Extract year from "(2013)" pattern kinoger puts in movie titles
            year_m = re.search(r'\((\d{4})\)', title)
            year = year_m.group(1) if year_m else None

            # Kinoger appends " (YYYY) Film" to movie entries — use that as type signal
            is_movie = bool(re.search(r'\bFilm\s*$', title, re.IGNORECASE))
            media_type = "movie" if is_movie else "series"

            # Strip "(YYYY)" and trailing "Film" from the displayed title
            title = re.sub(r'\s*\(\d{4}\)\s*', ' ', title)
            if is_movie:
                title = re.sub(r'\s*\bFilm\s*$', '', title, flags=re.IGNORECASE)
            title = title.strip()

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
    url must be a kinoger series page URL with ?pw_s=<season_idx>&pw_e=<ep_idx>
    appended (both 0-indexed).  Returns hoster links for that episode.
    """
    try:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        s_idx = int(params.get("pw_s", ["0"])[0])
        e_idx = int(params.get("pw_e", ["0"])[0])
        # Movies carry pw_movie=1: every entry in season 0 is a hoster mirror of
        # the same film, so expose them all instead of just the first.
        is_movie = params.get("pw_movie", ["0"])[0] in ("1", "true")

        base_url = url.split("?")[0]
        resp = requests.get(base_url, impersonate=_IMPERSONATE, timeout=15)
        resp.raise_for_status()

        pw_seasons, fsst_seasons = _parse_player_arrays(resp.text)

        links = []
        seen: set[str] = set()

        def _add(embed_url: str) -> None:
            embed_url = embed_url.strip()
            if not embed_url or embed_url in seen:
                return
            domain = urlparse(embed_url).netloc.removeprefix("www.")
            if domain:
                seen.add(embed_url)
                links.append({"hoster": domain, "url": embed_url, "language": "de-dub"})

        if is_movie:
            # All mirrors of the film from both players (season 0).
            for season in (pw_seasons[:1] + fsst_seasons[:1]):
                for embed_url in season:
                    _add(embed_url)
            return links

        # fsst.online / incvideo1.online player (pw.show)
        if pw_seasons and s_idx < len(pw_seasons) and e_idx < len(pw_seasons[s_idx]):
            _add(pw_seasons[s_idx][e_idx])

        # kinoger.p2pplay.pro player (fsst.show)
        if fsst_seasons and s_idx < len(fsst_seasons) and e_idx < len(fsst_seasons[s_idx]):
            _add(fsst_seasons[s_idx][e_idx])

        return links
    except Exception:
        return []


def get_episodes(series_url: str) -> dict:
    """Parse the kinoger series page and return the full episode tree."""
    try:
        resp = requests.get(series_url, impersonate=_IMPERSONATE, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        # Grab description from OG or content
        description = ""
        og_desc = soup.find("meta", property="og:description")
        if og_desc:
            description = og_desc.get("content", "").strip()

        og_title = soup.find("meta", property="og:title")
        page_title = (og_title.get("content", "").strip() if og_title else "") or "Movie"

        pw_seasons, _fsst_seasons = _parse_player_arrays(resp.text)

        if not pw_seasons:
            return {"episodes": {}, "movies": [], "description": description, "available_languages": ["German Dub"]}

        # A single-season page that isn't tagged as a series is a movie whose
        # "episodes" are really mirror links — expose it as one movie entry.
        if not _detect_is_series(resp.text, pw_seasons):
            base = series_url.split("?")[0]
            return {
                "episodes": {},
                "movies": [{
                    "movie": 1,
                    "url": f"{base}?pw_s=0&pw_e=0&pw_movie=1",
                    "title": page_title,
                    "local_path": None,
                }],
                "description": description,
                "available_languages": ["German Dub"],
            }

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
