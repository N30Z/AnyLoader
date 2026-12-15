"""
Site module for aniworld.to (anime).

aniworld.to now runs on the exact same backend platform as s.to
(sites/s_to.py) — same search page shape (`/suche?term=...&type=shows`),
same `button.link-box[data-play-url]` hoster markup where `data-play-url`
is a `/r?t=...` redirect stub (not a real hoster URL), and the same
`player-iframe` used by sites/sto_resolve.py's Camoufox-based resolver.
get_links() returns those stubs unresolved, same as s_to.py — callers must
resolve them via sites.sto_resolve.resolve_link() before handing the URL to
an extractor (see sites/sto_resolve.py's is_redirect_stub()/resolve_redirect()
and its call sites in core/routes.py and core/download_manager.py).

Detail URLs are `/anime/{slug}` (previously `/anime/stream/{slug}`);
episode URLs are `/anime/{slug}/staffel-{n}/episode-{m}`, unchanged in shape.
Movies no longer have a separate `/filme` tab — they're just regular
episodes under some season (often "staffel-0"), so get_episodes() never
needs a separate movies list (mirrors s_to.py, which has the same property).
"""

import re
import time
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
from urllib.parse import quote, urlparse

NAME = "aniworld.to"
BASE_URL = "https://aniworld.to"

_IMPERSONATE = "chrome124"
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}
_LANGKEY_TO_LABEL = {"1": "German Dub", "2": "English Sub", "3": "German Sub"}

# Persistent session so DDoS-Guard/anti-bot cookies earned on one request are
# reused by later ones (and by sites.sto_resolve's HTTP fast path).
_session = cffi_requests.Session(impersonate=_IMPERSONATE)
_session.headers.update({
    "accept-language": "de-DE,de;q=0.9,en;q=0.8",
    "cache-control": "no-cache",
    "pragma": "no-cache",
    "sec-gpc": "1",
    "upgrade-insecure-requests": "1",
})


def _get(url: str, **kwargs):
    if url.startswith("/"):
        url = BASE_URL + url
    return _session.get(url, timeout=15, **kwargs)


def _page_base(resp) -> str:
    parsed = urlparse(resp.url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _fetch_ep_langs(ep_url: str) -> list[str]:
    """Fetch one aniworld episode page and return its available language labels."""
    try:
        resp = _get(ep_url, headers={"Referer": BASE_URL + "/"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        seen: set = set()
        out: list = []
        for btn in soup.select("button.link-box[data-language-id]"):
            lid = str(btn.get("data-language-id", ""))
            label = _LANGKEY_TO_LABEL.get(lid)
            if label and lid not in seen:
                seen.add(lid)
                out.append(label)
        return out
    except Exception:
        return []


# aniworld's search page is paginated (`?page=N`, exposed via a
# `rel="next"` pager link) and mixes in episode/people/FAQ results unless
# explicitly filtered to shows via `type=shows`.
_SEARCH_MAX_PAGES = 10


def _parse_search_page(soup: BeautifulSoup, base: str, seen: set) -> list[dict]:
    container = soup.select_one("section[aria-labelledby='search-block-shows'] div.row.g-3")
    if not container:
        return []

    page_results = []
    for a in container.find_all("a", href=re.compile(r"^/anime/[^/]+$")):
        href = a.get("href", "")
        if not href or "/anime/" not in href:
            continue
        slug = href.rstrip("/").split("/anime/")[-1]
        if "/" in slug or not slug or slug in seen:
            continue
        seen.add(slug)

        card = a.find_parent("div", class_=re.compile(r"\bcard\b")) or a.parent

        name = ""
        if card:
            h = card.find(["h6", "h5", "h4", "h3"])
            if h:
                name = h.get("title", "") or h.get_text(strip=True)
        name = name or a.get_text(strip=True) or slug.replace("-", " ").title()

        cover = ""
        img = (card or a).find("img")
        if img:
            src = img.get("src") or ""
            if src and not src.startswith("data:"):
                cover = src if src.startswith("http") else base + src

        page_results.append({
            "title": name,
            "url": f"{base}/anime/{slug}",
            "type": "series",
            "site": NAME,
            "cover": cover or None,
            "year": None,
        })
    return page_results


def _next_search_page(soup: BeautifulSoup) -> int | None:
    """Return the next page number if a `rel="next"` pager link exists, else None."""
    a = soup.select_one("a.pager-btn[rel='next']")
    if not a:
        return None
    m = re.search(r"[?&]page=(\d+)", a.get("href", ""))
    return int(m.group(1)) if m else None


def search(query: str) -> list[dict]:
    results: list[dict] = []
    try:
        seen: set = set()
        page = 1
        while page <= _SEARCH_MAX_PAGES:
            path = f"/suche?term={quote(query)}&type=shows"
            if page > 1:
                path += f"&page={page}"
            resp = _get(path)
            resp.raise_for_status()
            base = _page_base(resp)
            soup = BeautifulSoup(resp.text, "html.parser")

            page_results = _parse_search_page(soup, base, seen)
            if not page_results:
                break
            results.extend(page_results)

            next_page = _next_search_page(soup)
            if next_page is None:
                break
            page = next_page
        return results
    except Exception:
        return results


def get_links(url: str) -> list[dict]:
    # aniworld's `data-play-url` is an internal redirect stub (/r?t=...), not
    # the real hoster domain, exactly like s.to. Callers must resolve it via
    # sites.sto_resolve.resolve_redirect() before passing the URL to an
    # extractor (see that module's call sites in core/routes.py and
    # core/download_manager.py).
    try:
        origin = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
        resp = _get(url, headers={"Referer": origin})
        resp.raise_for_status()
        base = _page_base(resp)
        soup = BeautifulSoup(resp.text, "html.parser")

        links = []
        seen = set()

        for btn in soup.select("button.link-box[data-play-url]"):
            raw_play = str(btn.get("data-play-url", ""))
            if not raw_play or raw_play == "#":
                continue

            provider = str(btn.get("data-provider-name", "")).strip()
            if not provider:
                provider = btn.get_text(strip=True)
            hoster = provider.lower().replace(" ", "")
            if not hoster:
                continue

            fallback = raw_play if raw_play.startswith("http") else base + raw_play
            if fallback in seen:
                continue
            seen.add(fallback)

            lang_id = str(btn.get("data-language-id", "1"))
            language = _LANG_MAP.get(lang_id, "de-dub")

            links.append({"hoster": hoster, "url": fallback, "language": language})

        return links
    except Exception:
        return []


def get_episodes(series_url: str) -> dict:
    """Scrape the full season/episode tree from an aniworld.to series page."""
    resp = _get(series_url)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    description = ""
    desc_el = soup.select_one("span[data-desc-body]")
    if desc_el:
        description = desc_el.get_text(strip=True)
    if not description:
        meta_desc = soup.select_one("meta[name='description']")
        if meta_desc:
            description = str(meta_desc.get("content", "")).strip()

    season_nums: set[int] = set()
    for a in soup.find_all("a", href=True):
        m = re.search(r"/staffel-(\d+)", str(a["href"]))
        if m:
            season_nums.add(int(m.group(1)))

    episodes: dict[str, list] = {}
    available_languages: set[str] = set()
    sorted_seasons = sorted(season_nums)

    for i, season_num in enumerate(sorted_seasons):
        if i > 0:
            time.sleep(0.5)  # avoid rate-trigger on rapid sequential hits
        season_url = series_url.rstrip("/") + f"/staffel-{season_num}"
        try:
            s_resp = _get(season_url, headers={"Referer": series_url})
            s_resp.raise_for_status()
            season_base = _page_base(s_resp)
            s_soup = BeautifulSoup(s_resp.text, "html.parser")
        except Exception:
            continue

        pattern = re.compile(rf"/staffel-{season_num}/episode-(\d+)")
        ep_lang_map: dict[int, set[str]] = {}

        ep_links: dict[int, str] = {}
        ep_titles: dict[int, str] = {}

        for a in s_soup.find_all("a", href=True):
            href = str(a["href"])
            m = pattern.search(href)
            if not m:
                continue
            ep_num = int(m.group(1))
            if ep_num in ep_links:
                continue
            ep_links[ep_num] = href if href.startswith("http") else season_base + href

        de_tags = s_soup.select("strong.episode-title-ger")
        en_tags = s_soup.select("span.episode-title-eng")
        for j, (de_tag, en_tag) in enumerate(zip(de_tags, en_tags), start=1):
            de_text = de_tag.get_text(strip=True)
            en_text = en_tag.get_text(strip=True)
            if de_text and en_text:
                ep_titles[j] = f"{de_text} / {en_text}"
            elif de_text:
                ep_titles[j] = de_text
            elif en_text:
                ep_titles[j] = en_text

        # Probe episode pages for per-episode language data: always probe the
        # first episode; for the latest season also probe the last 5 (shows
        # still airing often release new episodes language-incomplete).
        is_last = (season_num == sorted_seasons[-1])
        nums = sorted(ep_links.keys())
        probe_set: set[int] = set()
        if nums:
            probe_set.add(nums[0])
        if is_last and len(nums) > 1:
            for n in nums[-5:]:
                probe_set.add(n)
        probe_items = [(n, ep_links[n]) for n in probe_set]

        if probe_items:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(len(probe_items), 5)) as pool:
                fut_map = {pool.submit(_fetch_ep_langs, url): ep_num for ep_num, url in probe_items}
                for fut in concurrent.futures.as_completed(fut_map):
                    ep_num = fut_map[fut]
                    try:
                        langs = fut.result(timeout=15)
                    except Exception:
                        langs = []
                    if langs:
                        ep_lang_map[ep_num] = set(langs)
                        available_languages.update(langs)

        eps = []
        for ep_num in sorted(ep_links):
            eps.append({
                "season": season_num,
                "episode": ep_num,
                "url": ep_links[ep_num],
                "title": ep_titles.get(ep_num, f"Episode {ep_num}"),
                "local_path": None,
                "languages": sorted(ep_lang_map.get(ep_num, set())),
            })
        if eps:
            episodes[str(season_num)] = eps

    return {
        "episodes": episodes,
        "movies": [],
        "description": description,
        "available_languages": sorted(available_languages),
    }


def get_popular() -> dict:
    """Fetch trending and newly added anime from the aniworld.to homepage."""
    resp = _get("/")
    resp.raise_for_status()
    base = _page_base(resp)
    soup = BeautifulSoup(resp.text, "html.parser")

    def _abs(href: str) -> str:
        return base + href if href.startswith("/") else href

    def _cards(section_id: str) -> list[dict]:
        section = soup.select_one(f"section[aria-labelledby='{section_id}']")
        if not section:
            return []
        out = []
        for a in section.select("li.v2-shelf__item a.v2-poster[href]"):
            title_el = a.select_one(".v2-poster__title")
            name = (title_el.get("title") if title_el else "") or (title_el.get_text(strip=True) if title_el else "")
            if not name:
                continue
            img = a.select_one("img")
            cover = _abs(img.get("src")) if img and img.get("src") else None
            out.append({"title": name, "cover": cover, "url": _abs(a["href"]), "site": NAME})
        return out

    return {
        "popular": _cards("v2-trending-title"),
        "new": _cards("v2-new-title"),
    }
