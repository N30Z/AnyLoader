# AnyLoader

A self-hosted download manager and streaming aggregator for anime, series, and movies. Search across multiple providers, pick episodes, and download them directly to your machine — all from a local web UI.

---

## Features

- **Multi-provider search** — AniWorld.to, S.to, Movie4k.sx, Filmpalast.to
- **Episode tree** — browse series → season → episode with bulk-select per season or whole series
- **Parallel downloads** — chunked HTTP and HLS (yt-dlp → ffmpeg → pure-Python fallback chain)
- **Download queue** — real-time progress, speed, ETA polling; cancel or restart entries
- **Watch progress** — resume from where you left off, in-browser playback with Range support
- **File browser** — browse and delete downloaded files from the UI
- **Homepage grids** — popular and new content from each provider on load (24 h cache)
- **Dark / light theme** — 7 accent color presets plus custom hex
- **Desktop layout** — full-featured UI served at `/`
- **Mobile layout** — native app-style Netflix redesign served at `/mobile_v2`; auto-redirects smartphones
- **Subscriptions** — per-series auto-download with new-episode notifications
- **Hot-reload** — add site or extractor modules without restarting the server

---

## Requirements

- Python 3.11+
- `ffmpeg` on `PATH` for HLS streams (optional but recommended; used as fallback after yt-dlp)

All Python dependencies — including `yt-dlp` — are installed automatically via `pip install -r requirements.txt`.

---

## Installation

```bash
git clone <repo-url>
cd AnyLoader
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

> **Note:** Install `ffmpeg` separately from your system package manager (`apt`, `brew`, `choco`, etc.) if you want HLS fallback support.

---

## Running

```bash
python app.py
```

Then open [http://localhost:5000](http://localhost:5000) in your browser.  
Mobile layout: [http://localhost:5000/mobile_v2](http://localhost:5000/mobile_v2)

---

## Project Structure

```
app.py                   # Flask entry point — logging, app creation
requirements.txt

core/
├── routes.py            # All API and page route handlers
├── module_loader.py     # Auto-discovers site + extractor modules
├── search_manager.py    # Parallel search across all site modules
├── download_manager.py  # Queue, workers, progress tracking
└── cover_downloader.py  # Enriches search results with cover art

sites/                   # One file per supported site
    aniworld.py          # aniworld.to  (anime)
    s_to.py              # s.to         (series)
    movie4k.py           # movie4k.sx   (movies)
    filmpalast.py        # filmpalast.to

extractors/              # One file per hoster
    voe.py               # voe.sx
    doodstream.py        # doodstream.com
    streamtape.py        # streamtape.com
    vidoza.py            # vidoza.net
    filemoon.py          # filemoon.sx
    vidmoly.py           # vidmoly.com
    vidara.py
    veev.py
    luluvdo.py
    loadx.py
    speedfiles.py

web/
├── static/
│   ├── css/style.css    # All styling — theming, layouts, animations
│   └── js/app.js        # All frontend logic — API calls, UI state
└── templates/
    ├── index.html               # Desktop interface
    ├── mobile.html              # Legacy mobile layout
    ├── mobile_v2.html           # Native app-style mobile redesign
    └── preferences_modal.html   # Preferences as embeddable modal

data/                    # Created at runtime
    preferences.json        # User preferences
    watch_progress.json     # Per-file watch positions
    subscriptions.json      # Active series subscriptions
    unknown_providers.json  # Hosters encountered but not yet extracted
```

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/info` | Version info |
| GET/POST | `/api/preferences` | Load / save preferences |
| GET | `/api/providers` | Loaded site module names |
| POST | `/api/search` | Search across providers |
| POST | `/api/direct` | Resolve a pasted URL |
| POST | `/api/episodes` | Episode tree for a series URL |
| POST | `/api/download` | Queue downloads |
| GET | `/api/queue-status` | Active + completed queue |
| POST | `/api/queue/cancel/<id>` | Cancel a download |
| POST | `/api/queue/restart/<id>` | Restart a failed or cancelled download |
| GET | `/api/download-path` | Configured download directory |
| POST | `/api/browse-folder` | Directory picker |
| GET | `/api/files` | List series folders or video files |
| POST | `/api/files/delete` | Delete a local file |
| GET | `/api/files/stream/<path>` | Stream a local file (Range supported) |
| GET/POST | `/api/watch-progress` | Load / save watch positions |
| GET | `/api/popular-new` | AniWorld.to homepage grid |
| GET | `/api/popular-new-sto` | S.to homepage grid |
| GET | `/api/popular-new-movie4k` | Movie4k.sx homepage grid |
| GET | `/api/popular-new-filmpalast` | Filmpalast.to homepage grid |
| GET | `/api/media-stats` | Library stats (series, episodes, size) |
| GET/POST | `/api/subscriptions` | List / create subscriptions |
| GET/PUT/DELETE | `/api/subscriptions/<id>` | Get, update, or delete a subscription |
| GET/POST | `/api/subscriptions/check-url` | Validate a series URL for subscription |
| POST | `/api/subscriptions/check` | Trigger manual new-episode check |
| GET | `/api/subscriptions/notifications` | Poll pending subscription notifications |
| POST | `/api/admin/reload` | Hot-reload site + extractor modules |
| POST | `/api/debug/links` | Debug: extract raw hoster links for a URL |

Popular/new endpoints accept `?force=true` to bypass the cache.

---

## Adding a Site Module

Create `sites/yoursite.py` with these three attributes and functions:

```python
NAME = "yoursite.com"
BASE_URL = "https://yoursite.com"

def search(query: str) -> list[dict]:
    # Return: [{ title, url, type, site, cover, year }, ...]
    ...

def get_links(url: str) -> list[dict]:
    # Return: [{ hoster, url, language }, ...]
    # language: "de-dub" | "en-sub" | "de-sub"
    ...
```

The module is picked up automatically on next start (or after `POST /api/admin/reload`).

---

## Adding an Extractor

Create `extractors/yourhoster.py`:

```python
DOMAINS = ["yourhoster.com"]

def extract(url: str) -> str | None:
    # Return the direct media URL (mp4, m3u8), or None on failure
    ...
```

Unknown hosters encountered during downloads are logged to `data/unknown_providers.json` — check that file after real searches to find which extractors to add next.

---

## Configuration

All settings are stored in `data/preferences.json` and editable via the UI preferences panel.

| Key | Default | Description |
|-----|---------|-------------|
| `download_dir` | `~/Downloads/AnyLoader` | Where files are saved |
| `default_language` | `""` | Pre-selected language in download modal |
| `preferred_hoster` | `""` | Hoster domain substring to try first |
| `chunks` | `10` | Parallel download chunks (HTTP range requests) |
| `theme` | `"dark"` | `"dark"` or `"light"` |
| `accent_color` | `"purple"` | One of: `purple`, `blue`, `green`, `orange`, `red`, `pink`, `cyan`, `custom` |
| `custom_accent_hex` | `""` | Hex color used when `accent_color` is `"custom"` |
| `animations_enabled` | `true` | Background particle animations |
| `plex_enabled` | `false` | Show Plex watchlist button |
| `plex_token` | `""` | Plex authentication token (set via OAuth flow in UI) |
