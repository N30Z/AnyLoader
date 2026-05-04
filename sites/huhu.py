import requests
from urllib.parse import quote, urlparse, parse_qs

NAME = "huhu.to"
BASE_URL = "https://huhu.to"

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "*/*",
    "Accept-Language": "de-DE,de;q=0.9",
    "Origin": BASE_URL,
    "Referer": f"{BASE_URL}/web-vod/",
    "api-key": "TC2AJpYciVIFw6POgjNpiJfsnSnw",
}

_LANG_MAP = {"de": "de-dub", "en": "en-sub"}


def _movie_id_from_url(url: str) -> str | None:
    # https://huhu.to/web-vod/item?id=movie.{tmdb_id}
    params = parse_qs(urlparse(url).query)
    return params.get("id", [None])[0]


def search(query: str) -> list[dict]:
    try:
        search_id = f"movie.popular.search={query}"
        resp = requests.get(
            f"{BASE_URL}/web-vod/api/list?id={quote(search_id, safe='')}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        data = resp.json()

        results = []
        for item in data.get("data", []):
            item_id = item.get("id", "")
            if not item_id:
                continue
            release_date = item.get("releaseDate", "")
            year = release_date[:4] if release_date else None
            results.append({
                "title": item.get("name") or item.get("originalName", "Unknown"),
                "url": f"{BASE_URL}/web-vod/item?id={item_id}",
                "type": "movie",
                "site": NAME,
                "cover": item.get("poster") or None,
                "year": year,
            })
        return results
    except Exception:
        return []


def get_links(url: str) -> list[dict]:
    try:
        movie_id = _movie_id_from_url(url)
        if not movie_id:
            return []

        resp = requests.get(
            f"{BASE_URL}/web-vod/api/links?id={movie_id}",
            headers=_HEADERS,
            timeout=10,
        )
        resp.raise_for_status()
        link_objects = resp.json()

        links = []
        for obj in link_objects:
            token = obj.get("url", "")
            if not token:
                continue
            lang_raw = obj.get("language", "")
            language = _LANG_MAP.get(lang_raw)

            # Resolve token to actual hoster URL via redirect
            try:
                r = requests.get(
                    f"{BASE_URL}/web-vod/api/get?link={token}",
                    headers=_HEADERS,
                    allow_redirects=True,
                    timeout=8,
                    verify=False,
                )
                final = r.url
                if BASE_URL in final:
                    continue  # token did not resolve (rate-limited or invalid)
            except Exception:
                continue

            domain = urlparse(final).netloc.lstrip("www.")
            if domain:
                links.append({"hoster": domain, "url": final, "language": language})

        return links
    except Exception:
        return []
