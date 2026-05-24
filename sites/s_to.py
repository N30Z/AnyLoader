import re
from bs4 import BeautifulSoup
from curl_cffi import requests
from urllib.parse import quote, urlparse

NAME = "s.to"
BASE_URL = "https://s.to"

_IMPERSONATE = "chrome120"
_LANG_MAP = {"1": "de-dub", "2": "en-sub", "3": "de-sub"}
_LANGKEY_TO_LABEL = {"1": "German Dub", "2": "English Sub", "3": "German Sub"}


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(
            f"{BASE_URL}/suche?term={quote(query)}",
            impersonate=_IMPERSONATE,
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
        resp = requests.get(url, impersonate=_IMPERSONATE, timeout=10)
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
                    impersonate=_IMPERSONATE,
                    headers={"Referer": url},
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


def get_episodes(series_url: str) -> dict:
    """Scrape the full season/episode tree from an s.to series page."""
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

    episodes: dict[str, list] = {}
    available_languages: set[str] = set()

    for season_num in sorted(season_nums):
        season_url = series_url.rstrip("/") + f"/staffel-{season_num}"
        try:
            s_resp = requests.get(season_url, impersonate=_IMPERSONATE, timeout=15)
            s_resp.raise_for_status()
            s_soup = BeautifulSoup(s_resp.text, "html.parser")
        except Exception:
            continue

        for ul in s_soup.select("ul[data-lang-key]"):
            lk = str(ul.get("data-lang-key", ""))
            label = _LANGKEY_TO_LABEL.get(lk)
            if label:
                available_languages.add(label)

        ep_links: dict[int, str] = {}
        ep_titles: dict[int, str] = {}
        pattern = re.compile(rf"/staffel-{season_num}/episode-(\d+)")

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
        for i, (de_tag, en_tag) in enumerate(zip(de_tags, en_tags), start=1):
            de_text = de_tag.get_text(strip=True)
            en_text = en_tag.get_text(strip=True)
            if de_text and en_text:
                ep_titles[i] = f"{de_text} / {en_text}"
            elif de_text:
                ep_titles[i] = de_text
            elif en_text:
                ep_titles[i] = en_text

        eps = []
        for ep_num in sorted(ep_links):
            eps.append({
                "season": season_num,
                "episode": ep_num,
                "url": ep_links[ep_num],
                "title": ep_titles.get(ep_num, f"Episode {ep_num}"),
                "local_path": None,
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
    resp = requests.get(BASE_URL, impersonate=_IMPERSONATE, timeout=15)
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
