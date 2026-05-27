import concurrent.futures
import html
import re
import threading
import time as _time
from bs4 import BeautifulSoup
from curl_cffi import requests
from urllib.parse import quote, urlparse

NAME = "aniworld.to"
BASE_URL = "https://aniworld.to"

_IMPERSONATE = "chrome120"
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}
_LANGKEY_TO_LABEL = {"1": "German Dub", "2": "English Sub", "3": "German Sub"}

_EP_LANG_CACHE: dict = {}   # episode_url -> (langs: list[str], ts: float)
_EP_LANG_LOCK = threading.Lock()
_EP_LANG_TTL = 1800  # 30 min


def _fetch_ep_langs(ep_url: str) -> list[str]:
    """Fetch one aniworld episode page and return its available language labels."""
    now = _time.time()
    with _EP_LANG_LOCK:
        hit = _EP_LANG_CACHE.get(ep_url)
    if hit and (now - hit[1]) < _EP_LANG_TTL:
        return hit[0]
    try:
        resp = requests.get(ep_url, impersonate=_IMPERSONATE, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        seen: set = set()
        out: list = []
        for li in soup.select("li[data-lang-key]"):
            lk = str(li.get("data-lang-key", ""))
            label = _LANGKEY_TO_LABEL.get(lk)
            if label and lk not in seen:
                seen.add(lk)
                out.append(label)
    except Exception:
        out = []
    with _EP_LANG_LOCK:
        _EP_LANG_CACHE[ep_url] = (out, now)
    return out


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/ajax/seriesSearch?keyword={quote(query)}",
            impersonate=_IMPERSONATE,
            timeout=10,
        )
        resp.raise_for_status()
        items = resp.json()
        if not isinstance(items, list):
            return []
        results = []
        for item in items:
            link = item.get("link", "")
            if not link:
                continue
            if not link.startswith("http"):
                link = BASE_URL +"/anime/stream/" + link
            cover = item.get("coverURL") or item.get("cover", "")
            if cover and not cover.startswith("http"):
                cover = BASE_URL + cover
            results.append({
                "title": html.unescape(item.get("name", "")),
                "url": link,
                "type": "series",
                "site": NAME,
                "cover": cover or None,
                "year": item.get("productionYear") or None,
            })
        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        resp = requests.get(url, impersonate=_IMPERSONATE, timeout=10)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        links = []
        seen = set()

        for li in soup.select("li[data-lang-key]"):
            lang_key = str(li.get("data-lang-key", "1"))
            language = _LANG_MAP.get(lang_key, "de-dub")
            href = li.get("data-link-target", "")
            if not href:
                a = li.select_one("a.watchEpisode[href]")
                href = a.get("href", "") if a else ""
            if not href or href == "#":
                continue
            if href.startswith("/"):
                href = BASE_URL + href
            if href in seen:
                continue
            seen.add(href)
            try:
                r = requests.head(
                    href,
                    impersonate=_IMPERSONATE,
                    headers={"Referer": url},
                    allow_redirects=True,
                    timeout=8,
                )
                final = r.url
            except Exception:
                final = href
            domain = urlparse(final).netloc.lstrip("www.")
            if domain and "aniworld" not in domain:
                links.append({"hoster": domain, "url": final, "language": language})

        return links
    except Exception:
        return []


def _img_cover(item, base_url: str) -> str | None:
    """Extract cover URL from a coverListItem, preferring data-src over noscript over src."""
    img = item.find("img")
    cover = img.get("data-src") if img else None
    if not cover or cover.startswith("data:"):
        ns = item.find("noscript")
        if ns:
            ns_img = BeautifulSoup(ns.decode_contents(), "html.parser").find("img")
            cover = ns_img.get("src") if ns_img else None
    if not cover or cover.startswith("data:"):
        cover = img.get("src") if img else None
    if not cover or cover.startswith("data:"):
        cover = None
    if cover and cover.startswith("/"):
        cover = base_url + cover
    return cover


def get_episodes(series_url: str) -> dict:
    """Scrape the full season/episode tree from an aniworld.to series page."""
    resp = requests.get(series_url, impersonate=_IMPERSONATE, timeout=15)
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

    has_movies = any("/filme" in str(a.get("href", "")) for a in soup.find_all("a", href=True))

    episodes: dict[str, list] = {}
    movies: list[dict] = []
    available_languages: set[str] = set()
    sorted_seasons = sorted(season_nums)

    for season_num in sorted_seasons:
        season_url = series_url.rstrip("/") + f"/staffel-{season_num}"
        try:
            s_resp = requests.get(season_url, impersonate=_IMPERSONATE, timeout=15)
            s_resp.raise_for_status()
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
            ep_links[ep_num] = href if href.startswith("http") else BASE_URL + href

        for td in s_soup.select("td.seasonEpisodeTitle"):
            link = td.find("a", href=True)
            if not link:
                continue
            m = pattern.search(str(link.get("href", "")))
            if not m:
                continue
            ep_num = int(m.group(1))
            strong = link.find("strong")
            span = link.find("span")
            g_text = strong.get_text(strip=True) if strong else ""
            e_text = span.get_text(strip=True) if span else ""
            if g_text and e_text:
                ep_titles[ep_num] = f"{g_text} / {e_text}"
            elif g_text:
                ep_titles[ep_num] = g_text
            elif e_text:
                ep_titles[ep_num] = e_text

        # Probe episode pages for language data.
        # Always probe episode 1; for the latest season also probe the last 5
        # episodes (currently-airing series often add languages to new episodes late).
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

    if has_movies:
        movie_url = series_url.rstrip("/") + "/filme"
        try:
            m_resp = requests.get(movie_url, impersonate=_IMPERSONATE, timeout=15)
            m_resp.raise_for_status()
            m_soup = BeautifulSoup(m_resp.text, "html.parser")

            movie_links: dict[int, str] = {}
            movie_titles: dict[int, str] = {}
            mpat = re.compile(r"/filme/film-(\d+)")

            for a in m_soup.find_all("a", href=True):
                href = str(a["href"])
                mm = mpat.search(href)
                if not mm:
                    continue
                mn = int(mm.group(1))
                if mn in movie_links:
                    continue
                movie_links[mn] = href if href.startswith("http") else BASE_URL + href
                td = a.find_parent("td")
                if td:
                    strong = td.find("strong")
                    if strong:
                        movie_titles[mn] = strong.get_text(strip=True)

            for mn in sorted(movie_links):
                movies.append({
                    "movie": mn,
                    "url": movie_links[mn],
                    "title": movie_titles.get(mn, f"Film {mn}"),
                    "local_path": None,
                })
        except Exception:
            pass

    return {
        "episodes": episodes,
        "movies": movies,
        "description": description,
        "available_languages": sorted(available_languages),
    }


def get_popular() -> dict:
    """Fetch popular and newly added series from the aniworld.to homepage."""
    resp = requests.get(BASE_URL, impersonate=_IMPERSONATE, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    popular: list = []
    new: list = []

    for carousel in soup.select("div.carousel"):
        h2 = carousel.find("h2")
        if not h2:
            continue
        heading = h2.get_text(strip=True).lower()
        if "beliebt" in heading:
            target = popular
        elif "neu" in heading:
            target = new
        else:
            continue

        for item in carousel.select("div.coverListItem"):
            a = item.find("a", href=True)
            if not a:
                continue
            h3 = item.find("h3")
            name = h3.get_text(strip=True) if h3 else ""
            if not name:
                name = (
                    a.get("title", "")
                    .split(" alle Folgen")[0]
                    .split(" jetzt")[0]
                    .strip()
                )
            cover = _img_cover(item, BASE_URL)
            href = str(a["href"])
            url = BASE_URL + href if href.startswith("/") else href
            if name:
                target.append({"title": name, "cover": cover, "url": url, "site": NAME})

    return {"popular": popular, "new": new}
