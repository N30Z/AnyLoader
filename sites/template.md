# Site Module — Build Instructions

This file is a guide for an AI agent building a new site module for AnyLoader.
Site modules live in `sites/` and are auto-loaded at runtime.
Each module covers one website (e.g., aniworld.to, s.to, movie4k.sx).

---

## Step 1 — Gather site-specific information

Before writing any code, visit the target site and collect the following.
Open the page in a browser with DevTools → Elements and Network tabs open.

### Search

1. **Search URL pattern** — Perform a test search on the site and copy the resulting URL.
   Examples:
   - `https://example.com/search?q=attack+on+titan`
   - `https://example.com/search/attack-on-titan`
   Record the exact format and whether spaces are `+`, `%20`, or `-`.

2. **Result container** — Inspect the page after a search. Find the HTML element that
   wraps all result cards. Record its tag, class, or id.
   Example: `<div class="search-results">` or `<ul id="results-list">`

3. **Per-result element** — Find the element that represents one single result card.
   Example: `<div class="search-item">` or `<li class="result">`

4. **Title** — Within one result card, where is the title text?
   Example: inside `<h3>`, inside `.title`, or as the text of the `<a>` tag.

5. **Link** — Within one result card, find the `href` that leads to the content detail page.
   Note whether it is relative (`/anime/attack-on-titan`) or absolute.

6. **Thumbnail/cover** — Where is the cover image `src`? Note whether it is relative or absolute.

7. **Movie vs. series detection** — How does the site signal whether a result is a movie or
   a series? Look for:
   - A badge or tag element (e.g., `<span class="type">Movie</span>`)
   - A URL path keyword (e.g., `/filme/` vs. `/anime/`)
   - A data attribute (e.g., `data-type="movie"`)
   Record the exact indicator.

8. **Year / additional metadata** — Is a release year shown on the card? Where?

### Download links

9. **Content detail page** — Open one result's detail page (for a series: one episode page;
   for a movie: the movie page). Find the div/section that lists the available streaming
   hosters/providers (e.g., VOE, Doodstream, Streamtape).

10. **Hoster link container** — Record the HTML element wrapping all hoster buttons/links.
    Example: `<div class="hosterSiteVideo">` or `<ul class="stream-list">`

11. **Per-hoster element** — What element is each individual hoster entry?
    Find the `href` that links to the external hoster page.
    Example: `<li><a href="https://voe.sx/abc123">VOE</a></li>`

12. **Language label** — Is the language (German Dub, English Sub, etc.) attached to the
    hoster link or its container? How is it marked?
    Example: `data-lang="1"` (where 1 = de-dub, 2 = en-sub, 3 = de-sub) or a sibling element.

---

## Step 2 — Implement the module

Create the file `sites/<sitename>.py` (use the primary domain without TLD, e.g. `aniworld.py`).

### Required interface

```python
import requests
from bs4 import BeautifulSoup

NAME = "aniworld.to"          # display name shown in the frontend and used to tag results
BASE_URL = "https://aniworld.to"  # no trailing slash


def search(query: str) -> list[dict]:
    """Search the site and return a list of result dicts."""
    ...


def get_links(url: str) -> list[dict]:
    """
    Given an episode/movie page URL, return all available hoster links.
    Used by the download manager to find a streamable source.
    """
    ...
```

### Optional: mirror domains

If the site has known alternate/mirror domains (common for sites that get
blocked by ISPs at the DNS level), declare them so URLs fetched from a mirror
still resolve back to this module and `core.module_loader.get_site_module_for_url`
doesn't lose track of them:

```python
MIRROR_DOMAINS = ["mirror-one.example", "mirror-two.example", "203.0.113.5"]
```

See `sites/s_to.py` for a full example: it probes `BASE_URL` and each mirror
in order, caches whichever one answered, and re-probes the primary
periodically so it self-heals once reachable again.

### Optional interface

These functions are called by the API routes when present. Implement them
if the site supports the corresponding feature.

```python
def get_episodes(content_url: str) -> dict:
    """
    Scrape the full episode/season tree (for series) or movie metadata (for movies).
    Called by GET /api/episodes.
    Returns a dict with keys: episodes, movies, description, available_languages.
    """
    ...


def get_popular() -> dict:
    """
    Fetch the popular/new content lists from the site's homepage.
    Called by GET /api/popular-new-<site>.
    Returns {"popular": [...], "new": [...]}.
    """
    ...
```

### Return formats

**`search()` result dict** — one entry per result card:

```python
{
    "title": str,           # display title, e.g. "Attack on Titan"
    "url": str,             # absolute URL to the content detail/episode page
    "type": "movie" | "series",
    "site": str,            # set this to NAME — used by the frontend for display and routing
    "cover": str | None,    # absolute URL to cover image (None if unavailable)
    "year": str | None,     # release year as string, or None
}
```

**`get_links()` result dict** — one entry per hoster button:

```python
{
    "hoster": str,          # domain of the hoster, e.g. "voe.sx" or "doodstream.com"
    "url": str,             # absolute URL to the hoster page, e.g. "https://voe.sx/abc123"
    "language": str | None, # "de-dub", "en-sub", "de-sub", or None if unknown
}
```

**`get_episodes()` return dict**:

```python
{
    "episodes": {           # keyed by season number string, e.g. "1", "2"
        "1": [
            {
                "season": int,
                "episode": int,
                "url": str,         # absolute URL to the episode page
                "title": str,       # episode title or "Episode N"
                "local_path": None, # always None; app.py fills this in post-processing
            },
            ...
        ],
    },
    "movies": [             # for movie-only sites; empty list for series sites
        {
            "movie": int,   # film number (1-based)
            "url": str,
            "title": str,
            "local_path": None,
        },
    ],
    "description": str,     # series/movie synopsis, empty string if unavailable
    "available_languages": list[str],  # e.g. ["German Dub", "English Sub"]
}
```

**`get_popular()` return dict**:

```python
{
    "popular": [
        {"title": str, "cover": str | None, "url": str, "site": str},
        ...
    ],
    "new": [
        {"title": str, "cover": str | None, "url": str, "site": str},
        ...
    ],
}
```

---

## Step 3 — Implementation rules

- Use `requests` for all HTTP calls. Add `BeautifulSoup` only when the site serves HTML.
  For JSON-API-based sites, parse `resp.json()` directly — no BeautifulSoup needed.
- Pass a realistic `User-Agent` header to every request:
  `"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"`
- All URLs in return values must be **absolute**. Prepend `BASE_URL` for relative hrefs.
- `search()` must return `[]` on any error (network failure, unexpected HTML, etc.) — never raise.
- `get_links()` must return `[]` on any error.
- If movie vs. series cannot be determined with certainty, default to `"series"`.
- `get_links()` must return links from **all** languages found on the page, not just one.
  The download manager applies the language filter.
- If the site uses TMDB for metadata, reuse the project-wide API key instead of hardcoding a new one:
  ```python
  import os
  _API_KEY = os.environ.get("TMDB_API_KEY", "382956036af4dcc39ae06e5c1a6083d9")
  ```

---

## Example skeleton

```python
import requests
from bs4 import BeautifulSoup

NAME = "example.to"
BASE_URL = "https://example.to"

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

_LANG_MAP = {
    "1": "de-dub",
    "2": "en-sub",
    "3": "de-sub",
}


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(f"{BASE_URL}/search", params={"q": query}, headers=_HEADERS, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        for card in soup.select("div.search-item"):   # ← replace with actual selector
            a = card.select_one("a")
            if not a:
                continue
            href = a["href"]
            if not href.startswith("http"):
                href = BASE_URL + href
            title = card.select_one(".title")
            cover_tag = card.select_one("img")
            cover = cover_tag["src"] if cover_tag else None
            if cover and not cover.startswith("http"):
                cover = BASE_URL + cover

            # detect type from URL or badge
            content_type = "movie" if "/filme/" in href else "series"

            results.append({
                "title": title.get_text(strip=True) if title else a.get_text(strip=True),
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

        links = []
        for item in soup.select("div.hosterSiteVideo li"):   # ← replace with actual selector
            a = item.select_one("a[href]")
            if not a:
                continue
            hoster_url = a["href"]
            if not hoster_url.startswith("http"):
                hoster_url = BASE_URL + hoster_url
            from urllib.parse import urlparse
            hoster_domain = urlparse(hoster_url).netloc.removeprefix("www.")
            lang_key = item.get("data-lang", "")            # ← replace with actual attribute
            links.append({
                "hoster": hoster_domain,
                "url": hoster_url,
                "language": _LANG_MAP.get(lang_key),
            })
        return links
    except Exception:
        return []
```
