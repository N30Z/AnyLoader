"""
AnyLoader — Flask application entry point.

Serves the web UI and wires all /api/* routes to the core modules.
"""

import json
import logging
import re
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, abort, g, jsonify, render_template, request, send_file

from core import download_manager, search_manager
from core.cover_downloader import download_cover, get_cover_url
from core.module_loader import get_all_site_modules, get_site_module_for_url, reload_modules

# ── logging setup ─────────────────────────────────────────────────────────────

class _ColourFormatter(logging.Formatter):
    _RESET = "\033[0m"
    _GREY = "\033[90m"
    _LEVEL_COLOURS = {
        logging.DEBUG:    "\033[90m",    # dark grey
        logging.INFO:     "\033[32m",    # green
        logging.WARNING:  "\033[33m",    # yellow
        logging.ERROR:    "\033[31m",    # red
        logging.CRITICAL: "\033[1;31m",  # bold red
    }

    def format(self, record: logging.LogRecord) -> str:
        colour = self._LEVEL_COLOURS.get(record.levelno, "")
        record = logging.makeLogRecord(record.__dict__)
        record.levelname = f"{colour}{record.levelname:<8}{self._RESET}"
        record.name = f"{self._GREY}{record.name}{self._RESET}"
        return super().format(record)


def _setup_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(_ColourFormatter(
        fmt="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    ))
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(handler)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    logging.getLogger("charset_normalizer").setLevel(logging.WARNING)


_setup_logging()
logger = logging.getLogger(__name__)

# ── app setup ─────────────────────────────────────────────────────────────────

app = Flask(__name__, template_folder="web/templates", static_folder="web/static")


_SILENT_PATHS = {"/api/queue-status"}

@app.before_request
def _before_request():
    g._start_time = time.monotonic()
    if request.path in _SILENT_PATHS:
        return
    if request.method in ("POST", "PUT", "PATCH"):
        body = request.get_data(as_text=True)
        preview = body[:200].replace("\n", " ") if body else ""
        logger.debug("→ %s %s  body=%s", request.method, request.path, preview or "(empty)")
    else:
        logger.debug("→ %s %s", request.method, request.path)


@app.after_request
def _after_request(response):
    if request.path in _SILENT_PATHS:
        return response
    elapsed_ms = (time.monotonic() - g._start_time) * 1000
    status = response.status_code
    colour = "\033[32m" if status < 400 else "\033[31m"
    logger.debug(
        "← %s%d\033[0m %s  %.1fms",
        colour, status, request.path, elapsed_ms,
    )
    return response

VERSION = "1.0.0"
DATA_DIR = Path(__file__).parent / "data"
PREFS_FILE = DATA_DIR / "preferences.json"
PROGRESS_FILE = DATA_DIR / "watch_progress.json"

_VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".webm", ".ts", ".m4v", ".mov"}

_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

DEFAULT_PREFS: dict = {
    "theme": "dark",
    "accent_color": "purple",
    "custom_accent_hex": "",
    "download_dir": str(Path.home() / "Downloads" / "AnyLoader"),
    "default_language": "",
    "preferred_hoster": "",
    "chunks": 10,
    "animations_enabled": True,
    "plex_enabled": False,
    "plex_token": "",
}

# Maps frontend language labels → download_manager language codes
_LANG_LABEL_TO_CODE: dict[str, str] = {
    "German Dub": "de-dub",
    "Deutsch": "de-dub",
    "English Sub": "en-sub",
    "English": "en-sub",
    "German Sub": "de-sub",
    "English Dub": "en-sub",
}

# Maps aniworld/s.to data-lang-key → frontend label
_LANGKEY_TO_LABEL: dict[str, str] = {
    "1": "German Dub",
    "2": "English Sub",
    "3": "German Sub",
}

_prefs_lock = threading.Lock()
_progress_lock = threading.Lock()


# ── helpers: preferences & progress ──────────────────────────────────────────

def _load_prefs() -> dict:
    try:
        if PREFS_FILE.exists():
            return {**DEFAULT_PREFS, **json.loads(PREFS_FILE.read_text(encoding="utf-8"))}
    except Exception:
        pass
    return dict(DEFAULT_PREFS)


def _save_prefs(prefs: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PREFS_FILE.write_text(json.dumps(prefs, indent=2), encoding="utf-8")


def _load_progress() -> dict:
    try:
        if PROGRESS_FILE.exists():
            return json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_progress(progress: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROGRESS_FILE.write_text(json.dumps(progress, indent=2), encoding="utf-8")


# ── template routes ───────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html", preferences=_load_prefs())


@app.route("/mobile")
def mobile():
    return render_template("mobile.html", preferences=_load_prefs())


@app.route("/preferences")
def preferences():
    return render_template("preferences.html", preferences=_load_prefs())


# ── API: info ─────────────────────────────────────────────────────────────────

@app.route("/api/info")
def api_info():
    return jsonify({"version": VERSION, "is_newest": True, "latest_version": None})


# ── API: preferences ──────────────────────────────────────────────────────────

@app.route("/api/preferences", methods=["GET", "POST"])
def api_preferences():
    if request.method == "GET":
        with _prefs_lock:
            prefs = _load_prefs()
        return jsonify({"success": True, "preferences": prefs})

    body = request.get_json(force=True, silent=True) or {}
    updates = body.get("preferences", body)
    with _prefs_lock:
        prefs = _load_prefs()
        prefs.update(updates)
        _save_prefs(prefs)
    return jsonify({"success": True})


# ── API: providers ────────────────────────────────────────────────────────────

@app.route("/api/providers")
def api_providers():
    names = [m.NAME for m in get_all_site_modules()]
    return jsonify({"success": True, "providers": names})


# ── API: search ───────────────────────────────────────────────────────────────

@app.route("/api/search", methods=["POST"])
def api_search():
    body = request.get_json(force=True, silent=True) or {}
    query = body.get("query", "").strip()
    sites = body.get("sites") or None
    if not query:
        return jsonify({"success": False, "error": "No query provided"})
    results = search_manager.search(query, sites)
    return jsonify({"success": True, "results": results})


# ── API: direct URL ───────────────────────────────────────────────────────────

@app.route("/api/direct", methods=["POST"])
def api_direct():
    body = request.get_json(force=True, silent=True) or {}
    url = body.get("url", "").strip()
    if not url:
        return jsonify({"success": False, "error": "No URL provided"})
    mod = get_site_module_for_url(url)
    if not mod:
        return jsonify({"success": False, "error": "Unrecognised URL — no matching site module"})
    slug = url.rstrip("/").split("/")[-1]
    title = slug.replace("-", " ").title()
    media_type = "movie" if "movie4k" in urlparse(url).netloc else "series"
    return jsonify({"success": True, "result": {
        "title": title,
        "url": url,
        "type": media_type,
        "site": mod.NAME,
        "cover": None,
        "year": None,
    }})


# ── API: episodes ─────────────────────────────────────────────────────────────

def _find_local_file(download_dir: str, anime_title: str, season: int, episode: int) -> str | None:
    """Look for an already-downloaded file matching this season/episode."""
    base = Path(download_dir) / anime_title
    if not base.is_dir():
        return None
    patterns = [
        re.compile(rf"[Ss]{season:02d}[Ee]{episode:02d}", re.I),
        re.compile(rf"staffel.{season}.*episode.{episode}", re.I),
        re.compile(rf"s{season}e{episode}", re.I),
        re.compile(rf"episode.?0*{episode}(?!\d)", re.I),
    ]
    for f in sorted(base.rglob("*")):
        if f.is_file() and f.suffix.lower() in _VIDEO_EXTS:
            for pat in patterns:
                if pat.search(f.name):
                    return str(f)
    return None


def _scrape_series_episodes(series_url: str, folder_path: str | None, prefs: dict) -> dict:
    """
    Scrape episode tree from aniworld.to or s.to.
    Both sites share the /staffel-N/episode-M URL scheme.
    """
    resp = requests.get(series_url, headers=_HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    base_url = f"https://{urlparse(series_url).netloc}"
    download_dir = prefs.get("download_dir", "downloads")
    anime_title = series_url.rstrip("/").split("/")[-1].replace("-", " ").title()

    # Description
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

    # Discover season numbers from links on the series page
    season_nums: set[int] = set()
    for a in soup.find_all("a", href=True):
        m = re.search(r"/staffel-(\d+)", str(a["href"]))
        if m:
            season_nums.add(int(m.group(1)))

    has_movies = any("/filme" in str(a.get("href", "")) for a in soup.find_all("a", href=True))

    episodes: dict[str, list] = {}
    movies: list[dict] = []
    available_languages: set[str] = set()

    netloc_lower = urlparse(series_url).netloc.lower()
    is_aniworld = "aniworld" in netloc_lower
    is_sto = "s.to" in netloc_lower

    for season_num in sorted(season_nums):
        season_url = series_url.rstrip("/") + f"/staffel-{season_num}"
        try:
            s_resp = requests.get(season_url, headers=_HEADERS, timeout=15)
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
            ep_links[ep_num] = href if href.startswith("http") else base_url + href

        if is_aniworld:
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
        elif is_sto:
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
        else:
            for a in s_soup.find_all("a", href=True):
                href = str(a["href"])
                m = pattern.search(href)
                if not m:
                    continue
                ep_num = int(m.group(1))
                if ep_num in ep_titles:
                    continue
                td = a.find_parent("td")
                if td:
                    strong = td.find("strong")
                    if strong:
                        ep_titles[ep_num] = strong.get_text(strip=True)

        eps = []
        for ep_num in sorted(ep_links):
            local_path = (
                _find_local_file(download_dir, anime_title, season_num, ep_num)
                if folder_path else None
            )
            eps.append({
                "season": season_num,
                "episode": ep_num,
                "url": ep_links[ep_num],
                "title": ep_titles.get(ep_num, f"Episode {ep_num}"),
                "local_path": local_path,
            })
        if eps:
            episodes[str(season_num)] = eps

    # Movies section (aniworld.to /filme/film-N)
    if has_movies:
        movie_url = series_url.rstrip("/") + "/filme"
        try:
            m_resp = requests.get(movie_url, headers=_HEADERS, timeout=15)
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
                movie_links[mn] = href if href.startswith("http") else base_url + href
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


def _scrape_filmpalast_episode(movie_url: str) -> dict:
    """filmpalast.to pages are single movies — return a one-entry movies list."""
    title = ""
    description = ""

    try:
        resp = requests.get(movie_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)

        desc_el = (soup.select_one("span[itemprop='description']")
                   or soup.select_one("meta[name='description']")
                   or soup.select_one(".beschreibung"))
        if desc_el:
            description = desc_el.get("content", "") if desc_el.name == "meta" else desc_el.get_text(strip=True)
    except Exception:
        pass

    return {
        "episodes": {},
        "movies": [{"movie": 1, "url": movie_url, "title": title or "Movie", "local_path": None}],
        "description": description,
        "available_languages": ["German Dub"],
    }


def _scrape_movie4k_episode(movie_url: str) -> dict:
    """movie4k.sx pages are single movies — return a one-entry movies list."""
    title = ""
    description = ""
    languages = ["Deutsch", "English"]

    try:
        resp = requests.get(movie_url, headers=_HEADERS, timeout=15)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        h1 = soup.find("h1")
        if h1:
            title = h1.get_text(strip=True)

        desc_el = (soup.select_one("#storyline span")
                   or soup.select_one("meta[name='description']")
                   or soup.select_one(".description"))
        if desc_el:
            description = desc_el.get("content", "") if desc_el.name == "meta" else desc_el.get_text(strip=True)

        # Try the langList API
        mid_m = re.search(r"/watch/[^/]+/([a-f0-9]{24})", movie_url)
        if mid_m:
            lang_resp = requests.get(
                f"https://movie4k.sx/data/langList/?_id={mid_m.group(1)}",
                headers=_HEADERS, timeout=8,
            )
            lang_data = lang_resp.json()
            _label = {"de": "Deutsch", "en": "English", "de-sub": "German Sub"}
            if isinstance(lang_data, list):
                languages = [_label.get(l, l) for l in lang_data if l in _label]
    except Exception:
        pass

    return {
        "episodes": {},
        "movies": [{"movie": 1, "url": movie_url, "title": title or "Movie", "local_path": None}],
        "description": description,
        "available_languages": languages or ["Deutsch", "English"],
    }


@app.route("/api/episodes", methods=["POST"])
def api_episodes():
    body = request.get_json(force=True, silent=True) or {}
    series_url = body.get("series_url", "").strip()
    folder_path = body.get("folder_path")
    if not series_url:
        return jsonify({"success": False, "error": "No URL provided"})

    prefs = _load_prefs()
    netloc = urlparse(series_url).netloc.lower()

    try:
        if "movie4k" in netloc:
            data = _scrape_movie4k_episode(series_url)
        elif "filmpalast" in netloc:
            data = _scrape_filmpalast_episode(series_url)
        else:
            data = _scrape_series_episodes(series_url, folder_path, prefs)
        return jsonify({"success": True, **data})
    except Exception as exc:
        return jsonify({"success": False, "error": str(exc)})


# ── API: download ─────────────────────────────────────────────────────────────

@app.route("/api/download", methods=["POST"])
def api_download():
    body = request.get_json(force=True, silent=True) or {}
    episodes = body.get("episodes") or []
    # Backward compat: old clients sent a flat episode_urls list
    if not episodes:
        episodes = [{"url": u} for u in body.get("episode_urls", [])]
    anime_title = body.get("anime_title", "Unknown")
    language_label = body.get("language") or ""
    if not episodes:
        return jsonify({"success": False, "error": "No episode URLs provided"})

    # Convert frontend display label → internal language code
    language = _LANG_LABEL_TO_CODE.get(language_label, language_label) or None

    prefs = _load_prefs()
    ids = download_manager.enqueue(episodes, anime_title, language, prefs)
    return jsonify({"success": True, "ids": ids})


# ── API: queue ────────────────────────────────────────────────────────────────

@app.route("/api/queue-status")
def api_queue_status():
    status = download_manager.get_queue_status()
    return jsonify({"success": True, "queue": status})


@app.route("/api/queue/cancel/<download_id>", methods=["POST"])
def api_queue_cancel(download_id):
    ok = download_manager.cancel(download_id)
    return jsonify({"success": ok})


@app.route("/api/queue/restart/<download_id>", methods=["POST"])
def api_queue_restart(download_id):
    prefs = _load_prefs()
    ok = download_manager.restart(download_id, prefs)
    return jsonify({"success": ok})


# ── API: download-path ────────────────────────────────────────────────────────

@app.route("/api/download-path")
def api_download_path():
    prefs = _load_prefs()
    return jsonify({"path": prefs.get("download_dir", "downloads")})


# ── API: browse-folder ────────────────────────────────────────────────────────

@app.route("/api/browse-folder", methods=["POST"])
def api_browse_folder():
    body = request.get_json(force=True, silent=True) or {}
    path_str = body.get("path", "")
    target = Path(path_str) if path_str else None

    if not target or not target.is_dir():
        target = Path(__file__).parent

    try:
        entries = list(target.iterdir())
    except PermissionError:
        entries = []
    dirs = sorted(
        [{"name": d.name, "path": str(d)} for d in entries
         if d.is_dir() and not d.name.startswith(".")],
        key=lambda x: x["name"].lower(),
    )
    return jsonify({
        "success": True,
        "dirs": dirs,
        "current": str(target),
        "parent": str(target.parent),
    })


# ── API: files ────────────────────────────────────────────────────────────────

def _video_count(directory: Path) -> int:
    return sum(1 for f in directory.rglob("*") if f.is_file() and f.suffix.lower() in _VIDEO_EXTS)


def _find_cover(series_dir: Path) -> str | None:
    for stem in ("cover", "poster", "folder", "thumb"):
        for ext in (".jpg", ".jpeg", ".png", ".webp"):
            p = series_dir / f"{stem}{ext}"
            if p.exists():
                from urllib.parse import quote
                return f"/api/files/stream/{quote(str(p), safe='')}"
    return None


@app.route("/api/files")
def api_files():
    prefs = _load_prefs()
    download_dir = Path(prefs.get("download_dir", "downloads"))
    path_param = request.args.get("path")

    if path_param:
        # List video files inside a specific folder
        target = Path(path_param)
        if not target.is_dir():
            return jsonify({"success": False, "error": "Directory not found"})
        files = []
        for f in sorted(target.rglob("*"), key=lambda x: x.name):
            if f.is_file() and f.suffix.lower() in _VIDEO_EXTS:
                files.append({"name": f.name, "path": str(f), "size": f.stat().st_size})
        return jsonify({"success": True, "folders": [], "files": files})

    if not download_dir.is_dir():
        return jsonify({"success": True, "series": [], "movies": [], "files": []})

    def _tmdb_cache(title: str, dest: Path, media_type: str) -> None:
        download_cover(title, dest, media_type=media_type)

    def _folder_entry(d: Path, media_type: str = "series") -> dict:
        local_cover = _find_cover(d)
        remote_cover: str | None = None
        if not local_cover:
            remote_cover = get_cover_url(d.name, media_type=media_type)
            if remote_cover:
                threading.Thread(
                    target=_tmdb_cache,
                    args=(d.name, d / "cover.jpg", media_type),
                    daemon=True,
                ).start()
        return {
            "name": d.name,
            "path": str(d),
            "cover": remote_cover,
            "local_cover": local_cover,
            "video_count": _video_count(d),
        }

    def _movie_entry(f: Path) -> dict:
        from urllib.parse import quote
        sidecar = f.with_suffix(".jpg")
        if sidecar.exists():
            local_cover = f"/api/files/stream/{quote(str(sidecar), safe='')}"
            remote_cover = None
        else:
            local_cover = None
            remote_cover = get_cover_url(f.stem, media_type="movie")
            if remote_cover:
                threading.Thread(
                    target=_tmdb_cache,
                    args=(f.stem, sidecar, "movie"),
                    daemon=True,
                ).start()
        return {
            "name": f.name,
            "path": str(f),
            "size": f.stat().st_size,
            "cover": remote_cover,
            "local_cover": local_cover,
        }

    series_dir = download_dir / "Series"
    movies_dir = download_dir / "Movies"

    series = [
        _folder_entry(d, media_type="series")
        for d in sorted(series_dir.iterdir(), key=lambda x: x.name.lower())
        if d.is_dir()
    ] if series_dir.is_dir() else []

    movies = [
        _movie_entry(f)
        for f in sorted(movies_dir.iterdir(), key=lambda x: x.name.lower())
        if f.is_file() and f.suffix.lower() in _VIDEO_EXTS
    ] if movies_dir.is_dir() else []

    # Loose files at download_dir root (legacy / unsorted)
    loose_files = [
        {"name": f.name, "path": str(f), "size": f.stat().st_size}
        for f in sorted(download_dir.iterdir(), key=lambda x: x.name.lower())
        if f.is_file() and f.suffix.lower() in _VIDEO_EXTS
    ]

    return jsonify({"success": True, "series": series, "movies": movies, "files": loose_files})


@app.route("/api/files/delete", methods=["POST"])
def api_files_delete():
    body = request.get_json(force=True, silent=True) or {}
    path_str = body.get("path", "")
    if not path_str:
        return jsonify({"success": False, "error": "No path provided"})

    target = Path(path_str)
    prefs = _load_prefs()
    download_dir = Path(prefs.get("download_dir", "downloads")).resolve()

    try:
        target.resolve().relative_to(download_dir)
    except ValueError:
        return jsonify({"success": False, "error": "Path is outside the download directory"})

    if not target.exists():
        return jsonify({"success": False, "error": "File not found"})
    if not target.is_file():
        return jsonify({"success": False, "error": "Path is not a file"})

    target.unlink()
    return jsonify({"success": True})


@app.route("/api/files/stream/<path:file_path>")
def api_files_stream(file_path):
    target = Path(file_path)
    if not target.exists() or not target.is_file():
        abort(404)
    return send_file(str(target.resolve()), conditional=True)


# ── API: watch progress ───────────────────────────────────────────────────────

@app.route("/api/watch-progress", methods=["GET", "POST"])
def api_watch_progress():
    if request.method == "GET":
        with _progress_lock:
            progress = _load_progress()
        return jsonify({"success": True, "progress": progress})

    body = request.get_json(force=True, silent=True) or {}
    file_path = body.get("file", "")
    current_time = float(body.get("current_time", 0))
    duration = float(body.get("duration", 0))
    percentage = round(current_time / duration * 100, 2) if duration > 0 else 0

    with _progress_lock:
        progress = _load_progress()
        progress[file_path] = {
            "current_time": current_time,
            "duration": duration,
            "percentage": percentage,
        }
        _save_progress(progress)
    return jsonify({"success": True})


# ── API: popular & new (homepage grids) ───────────────────────────────────────

_popular_cache: dict = {}
_cache_lock = threading.Lock()
_CACHE_TTL = 3600  # seconds


def _cached(key: str, fetcher, force: bool) -> dict:
    with _cache_lock:
        entry = _popular_cache.get(key)
        if entry and not force and (time.time() - entry["ts"]) < _CACHE_TTL:
            return entry["data"]
    try:
        data = fetcher()
    except Exception as exc:
        logger.warning("popular fetch failed [%s]: %s", key, exc)
        return {"popular": [], "new": []}
    # Only cache non-empty results so a selector failure doesn't stick for an hour
    if data.get("popular") or data.get("new"):
        with _cache_lock:
            _popular_cache[key] = {"data": data, "ts": time.time()}
    else:
        logger.warning("popular fetch returned empty [%s]", key)
    return data


def _img_cover(item, base_url: str) -> str | None:
    """
    Extract the real cover URL from a coverListItem.
    Prefers data-src (lazy-load real URL), falls back to noscript img src,
    then the src attribute itself (ignoring base64 placeholders).
    """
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


def _fetch_aniworld_popular() -> dict:
    resp = requests.get("https://aniworld.to", headers=_HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    popular: list = []
    new: list = []

    # Each section is a div.carousel containing an h2 and a div.previews.
    # div.previews holds multiple div.preview pages — select ALL coverListItems
    # across every page, not just the active one.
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
            cover = _img_cover(item, "https://aniworld.to")
            href = str(a["href"])
            url = "https://aniworld.to" + href if href.startswith("/") else href
            if name:
                target.append({"title": name, "cover": cover, "url": url, "site": "aniworld.to"})

    return {"popular": popular, "new": new}


def _fetch_sto_popular() -> dict:
    resp = requests.get("https://s.to", headers=_HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    def _abs(href: str) -> str:
        return "https://s.to" + href if href.startswith("/") else href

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
            popular.append({"title": name, "cover": cover, "url": _abs(href), "site": "s.to"})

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
            new.append({"title": name, "cover": cover, "url": _abs(href), "site": "s.to"})

    return {"popular": popular, "new": new}


def _movie4k_slug(title: str) -> str:
    slug = title.lower()
    slug = re.sub(r"[äÄ]", "a", slug)
    slug = re.sub(r"[öÖ]", "o", slug)
    slug = re.sub(r"[üÜ]", "u", slug)
    slug = re.sub(r"ß", "ss", slug)
    slug = re.sub(r"[^a-z0-9\s-]", "", slug)
    slug = re.sub(r"[\s-]+", "-", slug)
    return slug.strip("-")


def _fetch_movie4k_popular() -> dict:
    headers = {
        "User-Agent": _HEADERS["User-Agent"],
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip, deflate",
        "Referer": "https://movie4k.sx/browse?c=movie&m=filter&order_by=Trending&lang=&type=movies",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }
    api_url = ("https://movie4k.sx/data/browse/?lang=2&keyword=&year=&rating=&votes=&genre=&country=&cast=&directors=&type=movies&order_by=trending&page=1&limit=20"
    )

    resp = requests.get(api_url, headers=headers, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    popular: list[dict] = []
    for m in data.get("movies", []):
        title = m.get("title", "")
        if not title:
            continue
        movie_id = m.get("_id", "")
        poster_path = m.get("poster_path", "")
        cover = f"https://image.tmdb.org/t/p/w92{poster_path}" if poster_path else None
        slug = _movie4k_slug(title)
        popular.append({
            "title": title,
            "cover": cover,
            "url": f"https://movie4k.sx/watch/{slug}/{movie_id}",
            "site": "movie4k.sx",
        })

    return {"popular": popular, "new": []}


@app.route("/api/popular-new")
def api_popular_new():
    force = request.args.get("force") == "true"
    data = _cached("aniworld", _fetch_aniworld_popular, force)
    return jsonify({"success": True, **data})


@app.route("/api/popular-new-sto")
def api_popular_new_sto():
    force = request.args.get("force") == "true"
    data = _cached("sto", _fetch_sto_popular, force)
    return jsonify({"success": True, **data})


@app.route("/api/popular-new-movie4k")
def api_popular_new_movie4k():
    force = request.args.get("force") == "true"
    data = _cached("movie4k", _fetch_movie4k_popular, force)
    return jsonify({"success": True, **data})


def _fetch_filmpalast_popular() -> dict:
    resp = requests.get("https://filmpalast.to", headers=_HEADERS, timeout=15)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    def _parse_slider(slider_id: str) -> list[dict]:
        ul = soup.find("ul", id=slider_id)
        if not ul:
            return []
        items: list[dict] = []
        for li in ul.select("li.slider-li"):
            title_tag = li.select_one("div.slidermoviedetails span.title")
            name = title_tag.get_text(strip=True) if title_tag else ""
            if not name:
                continue
            # second anchor (without .moviSliderPlay) holds the cover img and URL
            a_cover = li.select_one("a:not(.moviSliderPlay)")
            img = a_cover.find("img") if a_cover else None
            cover = None
            if img:
                src = str(img.get("src", ""))
                if src.startswith("/"):
                    cover = "https://filmpalast.to" + src
                elif src.startswith("http"):
                    cover = src
            href = str(a_cover.get("href", "")) if a_cover else ""
            if href.startswith("//"):
                href = "https:" + href
            elif href.startswith("/"):
                href = "https://filmpalast.to" + href
            if name and href:
                items.append({"title": name, "cover": cover, "url": href, "site": "filmpalast.to"})
        return items

    return {
        "popular": _parse_slider("sliderTop"),
        "new": _parse_slider("sliderDla"),
    }


@app.route("/api/popular-new-filmpalast")
def api_popular_new_filmpalast():
    force = request.args.get("force") == "true"
    data = _cached("filmpalast", _fetch_filmpalast_popular, force)
    return jsonify({"success": True, **data})


# ── API: media stats ──────────────────────────────────────────────────────────

def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n //= 1024
    return f"{n:.1f} PB"


@app.route("/api/media-stats")
def api_media_stats():
    prefs = _load_prefs()
    download_dir = Path(prefs.get("download_dir", "downloads"))
    if not download_dir.is_dir():
        return jsonify({"success": True, "series": 0, "seasons": 0, "episodes": 0, "size": "0 B"})

    series_count = season_count = episode_count = total_size = 0

    for series_dir in download_dir.iterdir():
        if not series_dir.is_dir():
            continue
        series_count += 1
        # Count seasons: subdirectories that contain video files
        for sub in series_dir.iterdir():
            if sub.is_dir():
                vids = [f for f in sub.iterdir() if f.is_file() and f.suffix.lower() in _VIDEO_EXTS]
                if vids:
                    season_count += 1
                    episode_count += len(vids)
                    total_size += sum(f.stat().st_size for f in vids)
            elif sub.is_file() and sub.suffix.lower() in _VIDEO_EXTS:
                # Flat layout (movies / single season)
                episode_count += 1
                total_size += sub.stat().st_size

    return jsonify({
        "success": True,
        "series": series_count,
        "seasons": season_count,
        "episodes": episode_count,
        "size": _human_size(total_size),
    })


# ── API: admin reload ─────────────────────────────────────────────────────────

@app.route("/api/admin/reload", methods=["POST"])
def api_admin_reload():
    reload_modules()
    return jsonify({"success": True})


@app.route("/api/debug/links", methods=["POST"])
def api_debug_links():
    """Return raw get_links() output + page HTML snippet for a given episode URL."""
    body = request.get_json(force=True, silent=True) or {}
    url = body.get("url", "").strip()
    if not url:
        return jsonify({"success": False, "error": "No URL provided"})

    mod = get_site_module_for_url(url)
    if not mod:
        return jsonify({"success": False, "error": f"No site module for {url}"})

    # Fetch the raw page so we can see what the scraper actually sees
    _HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    try:
        resp = requests.get(url, headers=_HEADERS, timeout=15)
        page_html = resp.text
        status_code = resp.status_code
    except Exception as exc:
        page_html = f"[fetch error: {exc}]"
        status_code = 0

    from bs4 import BeautifulSoup
    soup = BeautifulSoup(page_html, "html.parser")
    lang_uls = soup.select("ul[data-lang-key]")
    lang_ul_count = len(lang_uls)
    lang_ul_html = [str(ul)[:500] for ul in lang_uls[:5]]

    links = mod.get_links(url)

    return jsonify({
        "success": True,
        "url": url,
        "site_module": mod.NAME,
        "http_status": status_code,
        "lang_ul_count": lang_ul_count,
        "lang_ul_html": lang_ul_html,
        "links_found": len(links),
        "links": links,
        "page_length": len(page_html),
        "page_snippet": page_html[:2000],
    })


# ── API: subscriptions stubs ──────────────────────────────────────────────────
# Minimal stubs so the UI doesn't error. Full implementation is in Polish scope.

@app.route("/api/subscriptions", methods=["GET", "POST"])
def api_subscriptions():
    if request.method == "POST":
        return jsonify({"success": True, "subscription": {}})
    return jsonify({"success": True, "subscriptions": []})


@app.route("/api/subscriptions/check-url", methods=["GET", "POST"])
def api_subscriptions_check_url():
    return jsonify({"success": True, "subscription": None})


@app.route("/api/subscriptions/check", methods=["POST"])
def api_subscriptions_check():
    return jsonify({"success": True})


@app.route("/api/subscriptions/notifications")
def api_subscriptions_notifications():
    return jsonify({"success": True, "notifications": []})


@app.route("/api/subscriptions/<sub_id>", methods=["GET", "PUT", "DELETE"])
def api_subscription_item(sub_id):
    if request.method == "DELETE":
        return jsonify({"success": True})
    return jsonify({"success": True, "subscription": {}})


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True, threaded=True)
