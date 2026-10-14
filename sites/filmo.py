import re
import json
from urllib.parse import quote
from bs4 import BeautifulSoup
from curl_cffi import requests
from urllib.parse import urlparse
from core import module_loader

NAME = "filmo.to"
BASE_URL = "https://filmo.to"

_IMPERSONATE = "chrome120"

# Common genre tokens that may be prefixed onto titles in the UI
GENRES = [
    "Action", "Adventure", "Comedy", "Drama", "Horror", "Sci-Fi", "SciFi", "Romance",
    "Thriller", "Animation", "Documentary", "Family", "Fantasy", "Crime", "Mystery",
    "Biography", "Music", "War", "Western", "Sport", "History", "Short"
]


def _abs(href: str) -> str:
    if not href:
        return href
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        return BASE_URL + href
    return href


def search(query: str) -> list[dict]:
    try:
        resp = requests.get(f"{BASE_URL}/search", params={"q": query}, impersonate=_IMPERSONATE, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        results = []
        seen = set()
        # Filmo uses several card styles; include spotlight and video-card
        for card in soup.select(".popular-spotlight-card, .video-card, .movie-card, .search-result, .card"):
            a = card.select_one("a[href]")
            if not a:
                continue
            href = _abs(a.get("href", ""))
            # Title may live in different spots
            title_tag = card.select_one(".popular-spotlight-card__title, .swiper-card-title, .ft-packshot-title, .title, h4, h3, a")
            title = (title_tag or a).get_text(strip=True)
            if not title or not href:
                continue
            # Clean titles that have a leading genre token glued to the title (e.g. 'ActionAvatar')
            for g in GENRES:
                if title.lower().startswith(g.lower()):
                    cleaned = title[len(g):].strip()
                    # also strip leading punctuation like ':' or '-' if present
                    cleaned = re.sub(r"^[\s:\-]+", "", cleaned)
                    if cleaned:
                        title = cleaned
                    break
            # Heuristic: if URL contains /movies/ treat as movie
            ctype = "movie" if "/movies/" in href or "/film/" in href else "series"
            cover_tag = card.select_one("img")
            cover = None
            if cover_tag:
                src = cover_tag.get("data-src") or cover_tag.get("src") or ""
                cover = _abs(src) if src else None

            key = (title.lower().strip(), href)
            if key in seen:
                continue
            seen.add(key)

            results.append({
                "title": title,
                "url": href,
                "type": ctype,
                "site": NAME,
                "cover": cover,
                "year": None,
            })
        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        resp = requests.get(url, impersonate=_IMPERSONATE, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        links = []
        # helper: find openMint URL from inlined JS (window.filmoLibrary)
        def _extract_json_from_text(text: str, start_key: str) -> dict | None:
            i = text.find(start_key)
            if i == -1:
                return None
            # find first brace after the key
            b = text.find('{', i)
            if b == -1:
                return None
            depth = 0
            for j in range(b, len(text)):
                if text[j] == '{':
                    depth += 1
                elif text[j] == '}':
                    depth -= 1
                    if depth == 0:
                        snippet = text[b:j+1]
                        try:
                            return json.loads(snippet)
                        except Exception:
                            return None
            return None

        def _find_open_mint(soup):
            scripts = soup.find_all('script')
            for s in scripts:
                txt = s.get_text() if s else ''
                if not txt:
                    continue
                if 'window.filmoLibrary' in txt:
                    obj = _extract_json_from_text(txt, 'window.filmoLibrary')
                    if obj:
                        urls = obj.get('urls', {})
                        return urls.get('openMint')
            return None

        open_mint = _find_open_mint(soup)
        seen_chips: set[str] = set()
        # Provider chips are rendered as interactive elements; extract from provider-chip blocks
        for chip in soup.select("[data-provider-chip], .provider-chip, .label-container.provider-chip, .provider-chip__name"):
            # The chip may be the container or the name span
            if chip.name == 'a' or chip.name == 'button' or chip.get('data-p'):
                container = chip
            else:
                # try to find enclosing provider-chip
                container = chip.find_parent(class_=re.compile(r"provider-chip")) or chip

            # Each chip is rendered twice (two layouts) and its name span matches the
            # selector again; mint every hoster link only once.
            chip_key = container.get('data-movie-link-id') or container.get('data-p') or str(id(container))
            if chip_key in seen_chips:
                continue
            seen_chips.add(chip_key)

            name_tag = container.select_one('.provider-chip__name') or container
            hoster_name = name_tag.get_text(strip=True)

            # Some chips include an encoded payload in data-p which we can ignore; the selection gives the provider name
            data_href = container.get('data-href') or container.get('data-p') or container.get('data-movie-link-id')
            # The actual playback URL often requires JavaScript; fall back to site movie-links reporting prefix or leave URL blank
            href = None
            # try to find <a> inside chip
            inner_a = container.select_one('a[href]')
            if inner_a:
                href = _abs(inner_a.get('href'))

            # If we have a data-p payload, try to mint an iframe URL via the site's openMint endpoint
            resolved_url = href
            if not resolved_url and data_href and open_mint:
                try:
                    # POST JSON {p: <data-p>} — the frontend uses axios.post(openMint, {p: l})
                    # Need to send the same session cookies and CSRF token found in the page
                    csrf = None
                    try:
                        csrf_tag = soup.select_one('meta[name=csrf-token]')
                        if csrf_tag:
                            csrf = csrf_tag.get('content')
                    except Exception:
                        csrf = None

                    headers = {"Referer": url}
                    if csrf:
                        headers["X-CSRF-TOKEN"] = csrf

                    r = requests.post(open_mint, json={"p": data_href}, headers=headers, cookies=resp.cookies, impersonate=_IMPERSONATE, timeout=10)
                    r.raise_for_status()
                    resp_json = r.json()
                    token = resp_json.get('x') or (resp_json.get('data') or {}).get('x')
                    if token:
                        iframe_url = open_mint.rstrip('/') + '/' + quote(token, safe='')
                        # construct iframe URL (useful even if we can't execute JS); try to follow it to find provider
                        resolved_url = iframe_url
                        # Request without auto-redirect so we can inspect Location header.
                        iframe_headers = {
                            "Referer": url,
                            "Sec-Fetch-Dest": "iframe",
                            "Sec-Fetch-Mode": "navigate",
                            "Sec-Fetch-Site": "same-origin",
                            "Upgrade-Insecure-Requests": "1",
                        }
                        r2 = requests.get(iframe_url, headers=iframe_headers, cookies=resp.cookies, impersonate=_IMPERSONATE, timeout=10, allow_redirects=False)
                        # If the minted URL immediately redirects (302) to a hoster (e.g. voe.sx), use that Location
                        if 300 <= getattr(r2, 'status_code', 0) < 400:
                            loc = r2.headers.get('location') or r2.headers.get('Location')
                            if loc:
                                resolved_url = _abs(loc)
                                # attempt to follow to get HTML for deeper parsing if needed
                                try:
                                    r3 = requests.get(resolved_url, headers=iframe_headers, cookies=resp.cookies, impersonate=_IMPERSONATE, timeout=10, allow_redirects=True)
                                    r3.raise_for_status()
                                    final_html = r3.text
                                except Exception:
                                    final_html = None
                        else:
                            # No redirect: follow normally and parse HTML
                            r2 = requests.get(iframe_url, impersonate=_IMPERSONATE, timeout=10, allow_redirects=True)
                            r2.raise_for_status()
                            final_url = r2.url
                        # try to parse iframe inside returned HTML
                        try:
                            inner_soup = BeautifulSoup(r2.text, 'html.parser')
                            frame = inner_soup.select_one('iframe[src]')
                            if frame:
                                resolved_url = _abs(frame.get('src'))
                            else:
                                # try meta refresh
                                meta = inner_soup.select_one('meta[http-equiv]')
                                if meta and meta.get('http-equiv', '').lower() == 'refresh':
                                    content = meta.get('content', '')
                                    m = re.search(r'url=(.+)', content, re.IGNORECASE)
                                    if m:
                                        candidate = m.group(1).strip()
                                        candidate = candidate.strip('"').strip("'")
                                        resolved_url = _abs(candidate)
                                # try common JS redirects (window.location / location.href)
                                if not resolved_url:
                                    js_text = '\n'.join([s.get_text() or '' for s in inner_soup.find_all('script')])
                                    m = re.search(r"(https?://[^'\"\s]+(?:voe\.|byse|mixdrop|streamtape|playmogo|vido|veev|vidhide|vidoza|vidmoly)[^'\"\s]*)", js_text, re.IGNORECASE)
                                    if m:
                                        resolved_url = m.group(1)
                                # fallback: scan any absolute URLs in the HTML and pick one matching known hosters
                                if not resolved_url:
                                    found = re.findall(r"https?://[^'\"\s<>]+", r2.text)
                                    for u in found:
                                        for token in ('voe.', 'byse', 'mixdrop', 'streamtape', 'playmogo', 'vido', 'veev', 'vidhide', 'vidoza', 'vidmoly'):
                                            if token in u:
                                                resolved_url = u
                                                break
                                        if resolved_url:
                                            break
                        except Exception:
                            # preserve any resolved_url we already set (iframe_url), fallback to final_url
                            if not resolved_url:
                                resolved_url = final_url
                except Exception:
                    # keep existing resolved_url (iframe_url) if available, otherwise fallback
                    if not resolved_url:
                        resolved_url = href

                # If the resolved_url points at a known extractor domain, attempt to extract a direct playable URL
                try:
                    if resolved_url:
                        ext = module_loader.get_extractor_for_url(resolved_url)
                        if ext and hasattr(ext, 'extract'):
                            try:
                                direct = ext.extract(resolved_url)
                                if direct:
                                    resolved_url = direct
                            except Exception:
                                pass
                except Exception:
                    pass

            links.append({"hoster": hoster_name, "url": resolved_url, "language": None, "meta": data_href})

        # Post-process minted /n/ links for known hosters (Byse etc.): follow redirects
        # and call extractor if available so the download manager sees a resolved URL.
        for link in links:
            try:
                url_val = link.get("url") or ""
                hoster = (link.get("hoster") or "").lower()
                # If this is a filmo minted token (filmo.to/n/...), follow redirects to discover the final hoster
                if url_val and "/n/" in url_val:
                    try:
                        r = requests.get(url_val, impersonate=_IMPERSONATE, timeout=10, allow_redirects=True, cookies=resp.cookies, headers={"Referer": url})
                        final = getattr(r, 'url', None) or url_val
                    except Exception:
                        final = url_val

                    # If final URL points to a known extractor, use it
                    try:
                        ext = module_loader.get_extractor_for_url(final)
                        if ext and hasattr(ext, 'extract'):
                            try:
                                direct = ext.extract(final)
                                if direct:
                                    link['url'] = direct
                                    continue
                            except Exception:
                                pass
                    except Exception:
                        pass

                    # If final URL is a direct m3u8, use it
                    if final and ('.m3u8' in final.lower() or final.lower().endswith('.mp4')):
                        link['url'] = final
                        continue

                    # Heuristic: if hoster name mentions byse, try the byse extractor directly on the filmo /n/ page
                    if 'byse' in hoster:
                        try:
                            byse_ext = module_loader.get_extractor_for_url('https://byse.to')
                            if byse_ext and hasattr(byse_ext, 'extract'):
                                direct = byse_ext.extract(url_val)
                                if direct:
                                    link['url'] = direct
                        except Exception:
                            pass
            except Exception:
                continue

        return links
    except Exception:
        return []


def get_episodes(content_url: str) -> dict:
    # Try to fetch episode list from the content page
    try:
        resp = requests.get(content_url, impersonate=_IMPERSONATE, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        episodes = {}
        movies = []
        description = ""
        # description
        d = soup.select_one("meta[name=description]")
        if d:
            description = d.get("content", "")

        # movies: if URL or page indicates a movie, return single movie entry
        path = urlparse(content_url).path
        if "/movies/" in path or "/film/" in path:
            title = (soup.select_one("h1") or soup.select_one(".title") or soup).get_text(strip=True)
            movies.append({"movie": 1, "url": content_url, "title": title or "Movie", "local_path": None})
            return {"episodes": {}, "movies": movies, "description": description, "available_languages": []}

        # series: try to find episode list elements
        for li in soup.select("ul.episodes li, .episode-list li, .episodes li"):
            a = li.select_one("a[href]")
            if not a:
                continue
            href = _abs(a.get("href"))
            text = a.get_text(strip=True)
            # attempt to parse season/episode numbers
            m = re.search(r"S(\d{1,2})E(\d{1,3})", text, re.IGNORECASE) or re.search(r"(\d+)\.\s*Folge", text)
            if m and m.groups():
                try:
                    s = int(m.group(1)) if m.lastindex >= 2 else 1
                    e = int(m.group(2) if m.lastindex >= 2 else m.group(1))
                except Exception:
                    s, e = 1, 1
            else:
                # fallback: season 1, incrementing episode index based on appearance
                s, e = 1, 1

            episodes.setdefault(s, []).append({"season": s, "episode": e, "url": href, "title": text or f"Episode {e}", "local_path": None})

        for eps in episodes.values():
            eps.sort(key=lambda x: x["episode"])

        return {"episodes": episodes, "movies": movies, "description": description, "available_languages": []}
    except Exception:
        return {"episodes": {}, "movies": [], "description": "", "available_languages": []}


def get_popular() -> dict:
    try:
        resp = requests.get(BASE_URL, impersonate=_IMPERSONATE, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        def _parse_section(sel: str) -> list:
            items = []
            for card in soup.select(sel):
                a = card.select_one("a[href]")
                if not a:
                    continue
                href = _abs(a.get("href"))
                title = (card.select_one(".title") or a).get_text(strip=True)
                for g in GENRES:
                    if title.lower().startswith(g.lower()):
                        t = title[len(g):].strip()
                        t = re.sub(r"^[\s:\-]+", "", t)
                        if t:
                            title = t
                        break
                img = card.select_one("img")
                cover = None
                if img:
                    src = img.get("data-src") or img.get("src") or ""
                    cover = _abs(src) if src else None
                items.append({"title": title, "cover": cover, "url": href, "site": NAME})
            return items

        popular = _parse_section(".popular .card, .popular .movie-card, .slider li")
        new = _parse_section(".new .card, .new .movie-card")
        return {"popular": popular, "new": new}
    except Exception:
        return {"popular": [], "new": []}
