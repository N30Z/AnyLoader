import logging
import re
import time
from bs4 import BeautifulSoup
from curl_cffi import requests as cffi_requests
from urllib.parse import quote

logger = logging.getLogger(__name__)

NAME = "s.to"
BASE_URL = "https://s.to"

_IMPERSONATE = "chrome124"
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}
_LANGKEY_TO_LABEL = {"1": "German Dub", "2": "English Sub", "3": "German Sub"}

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
    return _session.get(url, timeout=15, **kwargs)



def search(query: str) -> list[dict]:
    try:
        resp = _get(f"{BASE_URL}/suche?term={quote(query)}")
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
        resp = _get(url, headers={"Referer": BASE_URL})
        resp.raise_for_status()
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

            fallback = raw_play if raw_play.startswith("http") else BASE_URL + raw_play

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

    for i, season_num in enumerate(sorted(season_nums)):
        if i > 0:
            time.sleep(0.8)  # avoid rate-trigger on rapid sequential hits
        season_url = series_url.rstrip("/") + f"/staffel-{season_num}"
        try:
            s_resp = _get(season_url, headers={"Referer": series_url})
            s_resp.raise_for_status()
            s_soup = BeautifulSoup(s_resp.text, "html.parser")
        except Exception:
            continue

        pattern = re.compile(rf"/staffel-{season_num}/episode-(\d+)")
        ep_lang_map: dict[int, set[str]] = {}

        for ul in s_soup.select("ul[data-lang-key]"):
            lk = str(ul.get("data-lang-key", ""))
            label = _LANGKEY_TO_LABEL.get(lk)
            if not label:
                continue
            available_languages.add(label)
            for a in ul.find_all("a", href=True):
                m = pattern.search(str(a["href"]))
                if m:
                    ep_lang_map.setdefault(int(m.group(1)), set()).add(label)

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
    resp = _get(BASE_URL)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    def _abs(href: str) -> str:
        return BASE_URL + href if href.startswith("/") else href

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
