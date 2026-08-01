import concurrent.futures
import logging
import re
import threading
import time
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
from urllib.parse import quote, urlparse

logger = logging.getLogger(__name__)

NAME = "s.to"
BASE_URL = "https://s.to"

# s.to is periodically blocked by German ISPs at the DNS/domain level; these
# mirrors serve the same site under different domains (and one bare IP) as a
# workaround. MIRROR_DOMAINS is read by core.module_loader.get_site_module_for_url
# so URLs fetched from a mirror still resolve back to this module.
MIRROR_DOMAINS = ["serienstream.to", "serienstream.cx", "186.2.175.5"]
_CANDIDATE_BASE_URLS = [
    BASE_URL,
    "https://serienstream.to",
    "https://serienstream.cx",
    "http://186.2.175.5",
]

_IMPERSONATE = "chrome124"
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}
_LANGKEY_TO_LABEL = {"1": "German Dub", "2": "English Sub", "3": "German Sub"}

_EP_LANG_CACHE: dict = {}   # episode_url -> (langs: list[str], ts: float)
_EP_LANG_LOCK = threading.Lock()
_EP_LANG_TTL = 1800  # 30 min

# Which candidate domain last answered successfully — re-probed every
# _BASE_TTL seconds so the module keeps retrying the primary domain first and
# self-heals once s.to is reachable again, instead of sticking to a mirror
# forever.
_active_base = {"url": BASE_URL, "ts": 0.0}
_BASE_LOCK = threading.Lock()
_BASE_TTL = 600  # 10 min


def _strip_www(host: str) -> str:
    return host[4:] if host.startswith("www.") else host


def is_sto_redirect(url: str) -> bool:
    """True if url is an s.to-style /r?t=... redirect stub, on s.to or a mirror."""
    if not url or "?t=" not in url:
        return False
    parsed = urlparse(url)
    if parsed.path != "/r":
        return False
    host = _strip_www((parsed.hostname or "").lower())
    return host == "s.to" or host in MIRROR_DOMAINS


def _swap_netloc(url: str, new_base: str) -> str:
    """Rebuild url with new_base's scheme+netloc, keeping path/query/fragment."""
    parsed = urlparse(url)
    new_parsed = urlparse(new_base)
    return parsed._replace(scheme=new_parsed.scheme, netloc=new_parsed.netloc).geturl()


def _probe_candidates() -> str:
    """Return the first candidate base URL that answers without a connection error."""
    for candidate in _CANDIDATE_BASE_URLS:
        try:
            _session.get(candidate, timeout=8)
            return candidate
        except Exception:
            continue
    return BASE_URL


def _current_base() -> str:
    """Return the currently-active base URL, re-probing candidates if stale."""
    now = time.time()
    with _BASE_LOCK:
        if (now - _active_base["ts"]) < _BASE_TTL:
            return _active_base["url"]
    base = _probe_candidates()
    with _BASE_LOCK:
        _active_base["url"] = base
        _active_base["ts"] = now
    return base


def _page_base(resp) -> str:
    """Return the scheme+netloc a response actually landed on (post-redirect/failover)."""
    parsed = urlparse(resp.url)
    return f"{parsed.scheme}://{parsed.netloc}"


def _fetch_ep_langs(ep_url: str) -> list[str]:
    """Fetch one s.to episode page and return its available language labels."""
    now = time.time()
    with _EP_LANG_LOCK:
        hit = _EP_LANG_CACHE.get(ep_url)
    if hit and (now - hit[1]) < _EP_LANG_TTL:
        return hit[0]
    try:
        # Use a fresh session per probe to avoid shared-state concurrency issues
        sess = cffi_requests.Session(impersonate=_IMPERSONATE)
        origin = f"{urlparse(ep_url).scheme}://{urlparse(ep_url).netloc}"
        sess.headers.update({
            "accept-language": "de-DE,de;q=0.9,en;q=0.8",
            "referer": origin,
        })
        try:
            resp = sess.get(ep_url, timeout=10)
        except Exception:
            resp = None
            for candidate in _CANDIDATE_BASE_URLS:
                retry_url = _swap_netloc(ep_url, candidate)
                if retry_url == ep_url:
                    continue
                try:
                    resp = sess.get(retry_url, timeout=10)
                    break
                except Exception:
                    continue
            if resp is None:
                raise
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
    except Exception:
        out = []
    with _EP_LANG_LOCK:
        _EP_LANG_CACHE[ep_url] = (out, now)
    return out

# Persistent session so DDoS-Guard session cookies (e.g. __ddg2_) are kept
# across calls — losing them causes a fresh challenge on every request.
_session = cffi_requests.Session(impersonate=_IMPERSONATE)
_session.headers.update({
    "accept-language": "de-DE,de;q=0.9,en;q=0.8",
    "cache-control": "no-cache",
    "pragma": "no-cache",
    "sec-gpc": "1",
    "upgrade-insecure-requests": "1",
})


def _get(url: str, **kwargs):
    """Fetch url, resolving a root-relative path against the active mirror and
    retrying other mirrors on a connection-level failure."""
    if url.startswith("/"):
        url = _current_base() + url
    try:
        return _session.get(url, timeout=15, **kwargs)
    except Exception as first_exc:
        last_exc = first_exc
        for candidate in _CANDIDATE_BASE_URLS:
            retry_url = _swap_netloc(url, candidate)
            if retry_url == url:
                continue
            try:
                resp = _session.get(retry_url, timeout=15, **kwargs)
            except Exception as exc:
                last_exc = exc
                continue
            with _BASE_LOCK:
                _active_base["url"] = candidate
                _active_base["ts"] = time.time()
            return resp
        raise last_exc



# s.to's search results are paginated (Laravel-style `?page=N`) and mix in
# other content types unless explicitly filtered to series via `tab=shows`.
_SEARCH_MAX_PAGES = 10


def _parse_search_page(soup: BeautifulSoup, base: str, seen: set) -> list[dict]:
    container = soup.select_one("div.search-results-list > div > div.row.g-3")
    if not container:
        return []

    page_results = []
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
                cover = src if src.startswith("http") else base + src

        year = None
        if col:
            y = col.find("span", class_="year") or col.find(class_="productionYear")
            if y:
                year = y.get_text(strip=True) or None

        page_results.append({
            "title": name,
            "url": f"{base}/serie/{slug}",
            "type": "series",
            "site": NAME,
            "cover": cover or None,
            "year": year,
        })
    return page_results


def _next_search_page(soup: BeautifulSoup, current_page: int) -> int | None:
    """Return the next page number if a pagination link to it exists, else None."""
    for a in soup.find_all("a", href=re.compile(r"[?&]page=\d+")):
        m = re.search(r"[?&]page=(\d+)", a.get("href", ""))
        if m and int(m.group(1)) == current_page + 1:
            return current_page + 1
    return None


def search(query: str) -> list[dict]:
    results: list[dict] = []
    try:
        seen: set = set()
        page = 1
        while page <= _SEARCH_MAX_PAGES:
            path = f"/suche?term={quote(query)}&tab=shows"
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

            next_page = _next_search_page(soup, page)
            if next_page is None:
                break
            page = next_page
        return results
    except Exception:
        return results


def get_links(url: str) -> list[dict]:
    # s.to's `data-play-url` is an internal redirect stub (/r?t=...), not the
    # real hoster domain — the site only reveals the actual hoster after a
    # client-side hop. Callers must resolve it via sites.sto_resolve.resolve_link
    # before passing the URL to an extractor (see core/routes.py's
    # _resolve_direct_url and core/download_manager.py for the special-casing).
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

            final = fallback
            hoster_label = hoster

            links.append({"hoster": hoster_label, "url": final, "language": language})

        return links
    except Exception:
        return []


def get_episodes(series_url: str) -> dict:
    """Scrape the full season/episode tree from an s.to series page."""
    resp = _get(series_url)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    description = ""
    seri_des = soup.select_one("p.seri_des[data-full-description]")
    if seri_des:
        description = str(seri_des.get("data-full-description") or "").strip()
    if not description:
        for sel in ("span.description-text", ".seriesDescription", "meta[name='description']"):
            el = soup.select_one(sel)
            if el:
                description = el.get("content", "") if el.name == "meta" else el.get_text(strip=True)
                break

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
            time.sleep(0.8)  # avoid rate-trigger on rapid sequential hits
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

        # Probe episode pages for per-episode language data.
        # Always probe episode 1; for the latest season also probe the last 5
        # episodes (currently-airing series often release new episodes language-incomplete).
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
    """Fetch trending and new series from the s.to homepage."""
    resp = _get("/")
    resp.raise_for_status()
    base = _page_base(resp)
    soup = BeautifulSoup(resp.text, "html.parser")

    def _abs(href: str) -> str:
        return base + href if href.startswith("/") else href

    popular: list[dict] = []
    for card in soup.select("article.trend-card"):
        a_title = card.select_one("h3.trend-title a")
        if not a_title:
            continue
        name = a_title.get_text(strip=True)
        href = a_title.get("href", "")
        img = card.select_one("div.trend-cover img")
        cover = None
        if img:
            src = img.get("data-src") or img.get("src") or ""
            cover = _abs(src) if src else None
        if name and href:
            popular.append({"title": name, "cover": cover, "url": _abs(href), "site": NAME})

    new: list[dict] = []
    for card in soup.select("section.new-shows-slider article.continue-card"):
        a_cover = card.select_one("a.continue-cover")
        a_title = card.select_one("h3.continue-title a")
        if not a_title:
            continue
        name = a_title.get_text(strip=True)
        href = (a_cover or a_title).get("href", "")
        img = card.select_one("a.continue-cover picture img")
        cover = None
        if img:
            src = img.get("src") or img.get("data-src") or ""
            cover = _abs(src) if src else None
        if name and href:
            new.append({"title": name, "cover": cover, "url": _abs(href), "site": NAME})

    return {"popular": popular, "new": new}
