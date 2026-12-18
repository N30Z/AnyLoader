# AnyLoader

A self-hosted download manager and streaming aggregator for anime, series, and movies. Search across multiple providers, pick episodes, and download them directly to your machine — all from a local web UI.

**[⬇ Download for Windows (latest release)](https://github.com/N30Z/AnyLoader/releases/latest)** — single `AnyLoader-Setup-x.y.z.exe`, no admin rights, opens in its own window. Linux: see [Installation](#installation).

---

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Running](#running)
- [Project Structure](#project-structure)
- [API Reference](#api-reference)
- [CLI](#cli)
- [Adding a Site Module](#adding-a-site-module)
- [Adding an Extractor](#adding-an-extractor)
- [Configuration](#configuration)
- [Logging](#logging)
- [AnyLoader Helper](docs/HELPER.md)

---

## Features

- **Multi-provider search** — AniWorld.to, S.to, Movie4k.sx, Filmpalast.to, KinoGer.com, MegaKino4.org, Moflix-Stream.xyz, Einschalten.in, HDFilme.win
- **Episode tree** — browse series → season → episode with bulk-select
- **Per-episode alternate sources** — expand any episode to see all available providers/hosters/languages; pick a different mirror if the default link is broken or language unavailable
- **Parallel downloads** — chunked HTTP and HLS (via yt-dlp / ffmpeg fallback)
- **Download queue** — real-time progress, speed, ETA polling; cancel or restart entries
- **Watch progress** — resume from where you left off, in-browser playback (HLS via hls.js)
- **File browser** — browse and delete downloaded files from the UI
- **Homepage grids** — popular and new content from each provider on load
- **Subscriptions** — per-series auto-download with configurable check interval
- **Notification center** — new-episode, language-added, and auto-download alerts with mark read/unread and jump-to-download
- **Push notifications** — Web Push (VAPID) for subscription events
- **PWA** — installable app with offline fallback page and service-worker app-shell caching
- **Dark / light theme** — accent color presets plus custom hex
- **V3 UI** — React + Babel SPA served at `/` (responsive, desktop and mobile)
- **Legacy layout** — original vanilla-JS desktop UI at `/legacy` (single-user mode only)
- **Server mode** — `--serv` flag enables multi-user login, per-user libraries, admin user management, server-side staged direct downloads, and proxied in-browser streaming
- **AnyLoader Helper** — optional companion app (Windows/macOS) that pairs with your browser to build a real, structured library with resumable downloads on your own device, even in Server Mode (see [docs/HELPER.md](docs/HELPER.md))

---

## Requirements

- Python 3.11+
- `ffmpeg` on `PATH` for HLS streams (optional but recommended)
- All Python dependencies (including `yt-dlp`, `playwright`, `camoufox`) are installed via `requirements.txt`
- Camoufox (patched Firefox) browser binaries — required for the s.to Cloudflare/DDoS-Guard workaround and the playmogo.com Turnstile fallback; fetched via `camoufox fetch` (see Installation)
- On headless Linux servers (no X server): `Xvfb` on `PATH` (e.g. `apt install xvfb`) — Camoufox runs with `headless=False` to render the Turnstile checkbox, so `core/virtual_display.py` starts a private virtual display automatically when no `DISPLAY` is set

---

## Installation

### Windows (single installer)

Download `AnyLoader-Setup-<version>.exe` from the **[latest release](https://github.com/N30Z/AnyLoader/releases/latest)** and run it (Windows 10/11, x64). Windows SmartScreen may warn that the publisher is unknown, because the setup is not code-signed yet: choose *More info → Run anyway*. No admin rights needed; everything (Python runtime, ffmpeg, WebView2 if missing) is included.

- AnyLoader opens in its own window; closing it keeps it running in the system tray (**Beenden** quits).
- Data lives in `%APPDATA%\AnyLoader\data`, logs in `%APPDATA%\AnyLoader\data\anyloader.log`. The Camoufox browser (s.to / playmogo) is fetched in the background on first start.
- The update check stays active; **Update now** in the banner downloads the new setup, verifies its SHA-256 and installs it silently.
- Build it yourself: `pip install -r windows/requirements-windows.txt` then `./windows/build.ps1` (needs Inno Setup 6). Releases are built by `.github/workflows/windows-release.yml` on every `v*` tag.
- Not included: server mode (`--serv`) and media servers.

### Quick install (Linux, interactive)

```bash
git clone https://github.com/N30Z/AnyLoader
cd AnyLoader
sudo ./install.sh
```

The installer sets up AnyLoader as the systemd service `anyloader@local` (dedicated user, virtualenv, `requirements.txt`, Camoufox, port, download folder) and can optionally install a media server — **Jellyfin**, **Emby** or **Plex** (Docker if available, otherwise native packages). It creates the `Series`/`Movies` libraries pointing at the AnyLoader download folder and sets up folder permissions: a shared `media` group with read **and write** access (so watched items can be deleted from Plex/Jellyfin/Emby), setgid folders and a default ACL where the filesystem supports it. Existing files are never chown'ed. An already installed Plex/Jellyfin/Emby user is offered to join the group (filesystems without Unix permissions such as exFAT/NTFS need `uid=/gid=/umask=` mount options instead).

```bash
./install.sh --dry-run --yes                        # preview, changes nothing
sudo ./install.sh --yes --media-server jellyfin     # unattended
./install.sh --help                                 # all options
```

Notes: AnyLoader listens on port **80** by default (the installer grants the service `CAP_NET_BIND_SERVICE`; if port 80 is taken it proposes the next free port, or pass `--port`). The interactive media-server prompt recommends **Plex**; with `--yes` no media server is installed unless `--media-server` is given. Jellyfin/Emby get an admin user (password generated and printed at the end). Plex needs a claim token from <https://plex.tv/claim> for fully automatic library setup; otherwise the installer prints the folders to add manually. Manage the service with `anyloader-manage status|logs|restart|update`.

**Updates (local mode):** AnyLoader checks GitHub in the background and shows a banner when a newer version exists. For installs made with `install.sh` from a git clone, the banner's *Update now* button runs `git pull` + the installer through a root systemd path unit (`anyloader-update.path`) and reloads the page when finished; otherwise update with `anyloader-manage update` or `git pull`. Disable the check with `update_check_enabled: false` in `data/preferences.json`.

### Manual install

```bash
git clone https://github.com/N30Z/AnyLoader
cd AnyLoader
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt

# One-time: download the Camoufox browser binaries (Cloudflare/Turnstile bypass)
camoufox fetch
```

---

## Running

```bash
# Standard single-user mode
python app.py

# Server mode — multi-user login, per-user libraries, proxy downloads
python app.py --serv

# HTTPS (required for PWA install on Android) — pass a cert/key or set SSL_CERT / SSL_KEY
python app.py --cert cert.pem --key key.pem
```

Then open [http://localhost:5000](http://localhost:5000) in your browser.

| URL | Interface |
|-----|-----------|
| `http://localhost:5000/` | V3 React UI (default) |
| `http://localhost:5000/v3` | V3 React UI (alias) |
| `http://localhost:5000/legacy` | Original desktop UI (single-user mode only) |
| `http://localhost:5000/login` | Login page (server mode only) |
| `http://localhost:5000/offline` | PWA offline fallback page |

### Server mode accounts

No account is auto-seeded. Bootstrap (or reset) an admin account from the CLI:

```bash
python app.py set-password admin --admin
# or, non-interactively:
python app.py set-password admin -p "yourpassword" --admin
```

Additional users can then be managed from the admin panel in the UI (`/api/admin/users`).

---

## Project Structure

```
app.py                   # Flask entry point — logging, CLI (set-password), --serv flag
cli.py                   # Command-line tool for testing site modules and extractors
requirements.txt

core/
├── routes.py            # All API and page route handlers (incl. auth + server mode)
├── module_loader.py     # Auto-discovers site + extractor modules
├── search_manager.py    # Parallel search across all site modules
├── download_manager.py  # Queue, workers, progress tracking, staged direct downloads
├── cover_downloader.py  # Enriches search results with cover art
├── push.py              # Web Push (VAPID) notification delivery
└── log_levels.py        # Custom logging levels (TMDB, COVER, SEARCH, EXTRACT)

sites/                   # One file per supported site
    aniworld.py          # aniworld.to       (anime; shares s.to's backend)
    s_to.py              # s.to              (series)
    sto_resolve.py       # s.to + aniworld.to redirect resolver (Camoufox/DDoS-Guard bypass)
    movie4k.py           # movie4k.sx        (movies)
    filmpalast.py        # filmpalast.to     (movies / series)
    kinoger.py           # kinoger.com       (German streaming)
    kinoger_resolve.py   # kinoger.com search Cloudflare Turnstile fallback (Camoufox-based)
    megakino.py          # megakino4.org     (German streaming)
    moflix.py            # moflix-stream.xyz (JSON API)
    moflix_resolve.py    # moflix-stream.xyz search Cloudflare fallback (Camoufox-based)
    einschalten.py       # einschalten.in    (German movies)
    hdfilme.py           # hdfilme.win       (German movies & series, now on hd-filme.stream)

extractors/              # One file per hoster
    voe.py               # voe.sx
    doodstream.py        # doodstream.com
    streamtape.py        # streamtape.com / .net / .to / .xyz
    vidoza.py            # vidoza.net / .org / videzz.net
    filemoon.py          # filemoon.to / .sx / .in
    vidmoly.py           # vidmoly.to / .com
    vidara.py            # vidara.to / .so
    veev.py              # veev.to
    luluvdo.py           # luluvdo.com
    loadx.py             # loadx.ws / .net / .to
    speedfiles.py        # speedfiles.net / .cc
    fsst.py              # fsst.online + moflix CDN mirrors
    mixdrop.py           # mixdrop.co + mirror domains
    streamruby.py        # streamruby.com + stmruby/rubystm/rubyvid/moflix-stream.fans
    vidhide.py           # vidhide family (filelions, dhtpre, supervideo, dr0pstream, ...)
    playmogo_resolve.py  # playmogo.com Turnstile fallback (Camoufox-based)
    devideosrc.py        # devideosrc.co (hdfilme.win's embed backend)

web/
├── static/
│   ├── css/style.css              # Legacy UI styles — theming, layouts, animations
│   ├── js/app.js                  # Legacy UI logic — API calls, UI state
│   ├── js/sw.js                   # PWA service worker (app-shell caching)
│   ├── manifest.json              # PWA manifest
│   └── anyloader/                 # V3 React SPA modules (JSX, loaded via Babel)
│       ├── api.jsx                # Fetch wrapper around Flask API
│       ├── shared.jsx             # Shared components and utilities
│       ├── v3-editorial-hero.jsx  # Hero / editorial content component
│       ├── v3-screens.jsx         # Main screen views
│       ├── v3-screens-2.jsx       # Additional screen views (incl. Preferences, Changelog)
│       ├── v3-live.jsx            # Live/real-time update wrapper (queue + notifications)
│       ├── v3-queue.jsx           # Download queue panel
│       ├── v3-notifications.jsx   # Notification center
│       ├── v-mobile.jsx           # Mobile layout components
│       └── v3-mobile-screens.jsx  # Mobile-specific screens
└── templates/
    ├── anyloader.html         # V3 React SPA entry point (served at /, /v3)
    ├── legacy.html            # Legacy desktop interface (served at /legacy)
    ├── login.html             # Server-mode login page
    ├── offline.html           # PWA offline fallback page
    └── preferences_modal.html # Preferences as embeddable modal

data/                    # Created at runtime
    preferences.json        # User preferences
    watch_progress.json     # Per-file watch positions
    subscriptions.json      # Active series subscriptions
    notifications.json      # Notification center entries
    users.json               # Server-mode accounts (--serv)
    vapid_keys.json          # Web Push VAPID keypair
    push_subscriptions.json  # Registered push subscriptions
    unknown_providers.json  # Hosters encountered but not yet extracted

tests/                   # pytest test suite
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
| GET | `/api/files/stream?path=<path>` | Stream a local file (Range supported) |
| GET/POST | `/api/watch-progress` | Load / save watch positions |
| GET | `/api/popular-new` | AniWorld.to homepage grid |
| GET | `/api/popular-new-sto` | S.to homepage grid |
| GET | `/api/popular-new-movie4k` | Movie4k.sx homepage grid |
| GET | `/api/popular-new-filmpalast` | Filmpalast.to homepage grid |
| GET | `/api/media-stats` | Library stats (series, episodes, size) |
| POST | `/api/hosters` | List hosters for an episode + full source details (site/hoster/language/url) for per-episode provider picker |
| GET/POST | `/api/stream-play` | Resolve hoster links and return a proxied stream URL (supports optional `hoster` param to target specific provider) |
| GET/POST | `/api/subscriptions` | List / create subscriptions |
| GET/PUT/DELETE | `/api/subscriptions/<id>` | Get, update, or delete a subscription |
| GET/POST | `/api/subscriptions/check-url` | Validate a series URL for subscription |
| POST | `/api/subscriptions/check` | Trigger manual new-episode check |
| GET | `/api/notifications` | List notifications (new episodes, language added, auto-downloads) |
| POST | `/api/notifications/read-all` | Mark all notifications as read |
| PUT/DELETE | `/api/notifications/<id>` | Mark a notification read/unread, or delete it |
| POST | `/api/admin/reload` | Hot-reload site + extractor modules |
| POST | `/api/debug/links` | Debug: extract raw hoster links for a URL |
| GET | `/api/push/vapid-key` | Public VAPID key for Web Push subscriptions |
| POST | `/api/push/subscribe` | Register a browser push subscription |
| POST | `/api/push/unsubscribe` | Remove a browser push subscription |

Popular/new endpoints accept `?force=true` to bypass the cache.

---

## Server Mode API

These endpoints are only available when the server is started with `--serv`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/auth/login` | Log in with username/password, starts a session |
| POST | `/api/auth/logout` | Clear the current session |
| GET | `/api/auth/status` | Current login state, username, admin flag |
| GET | `/api/admin/users` | List accounts with stats summary (admin only) |
| POST | `/api/admin/users` | Create an account (admin only) |
| DELETE | `/api/admin/users/<username>` | Delete an account (admin only) |
| PUT | `/api/admin/users/<username>/password` | Change a password (self or admin) |
| GET | `/api/admin/users/<username>/stats` | Full stats for a user: logins, watch time, top series, devices (admin only) |
| POST | `/api/helper/checkin` | Lightweight Helper presence ping (marks the current device's Helper as installed) |
| GET | `/api/user/downloads` | Current user's download history |
| GET | `/api/download-direct` | Resolve + stage a server-side direct download (queued, converted to MP4) |
| GET | `/api/download-direct/fetch/<id>` | Download the finished staged file, then delete it |
| GET | `/api/stream-proxy` | Proxy a CDN media URL (HLS playlists rewritten, Range supported) |

Staged direct downloads are capped per user (`DIRECT_DOWNLOAD_LIMIT`) and auto-expire ~30 minutes after becoming ready if not fetched.

---

## CLI

`cli.py` is a command-line testing tool for site modules and extractors — useful during development without starting the Flask server.

```bash
# Search across all site modules
python cli.py search "avatar"

# Search a specific site
python cli.py search "attack on titan" --site filmpalast.to

# Get hoster links from a content page
python cli.py links "https://filmpalast.to/stream/avatar-fire-and-ash"

# Resolve a hoster URL to a direct media URL
python cli.py extract "https://voe.sx/xk1zpje8qrnc"

# Full pipeline: links → extract (no download)
python cli.py pipe "https://filmpalast.to/stream/avatar-fire-and-ash"

# Full pipeline + download with progress
python cli.py download "https://filmpalast.to/stream/avatar-fire-and-ash" --lang de-dub --dir ~/Downloads

# Test search + hoster extraction for one or all sites
python cli.py test-site "avatar" --site filmpalast
python cli.py test-site "attack on titan"
```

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
A starter template is at `sites/template.md`.

Optionally implement `get_episodes(content_url)` (full season/episode tree for `POST /api/episodes`) and `get_popular()` (homepage grid for `GET /api/popular-new-<site>`) — see `sites/template.md` for return formats.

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
A starter template is at `extractors/template.md`.

---

## Configuration

All settings are stored in `data/preferences.json` and editable via the UI.

| Key | Default | Description |
|-----|---------|-------------|
| `download_dir` | `~/Downloads/AnyLoader` | Where files are saved |
| `default_language` | `""` | Pre-selected language in download modal |
| `preferred_hoster` | `""` | Hoster domain substring to try first |
| `chunks` | `10` | Parallel download chunks (HTTP range requests) |
| `stagger_delay` | `1` | Seconds to wait between queuing consecutive episode downloads |
| `check_interval` | `6` | Hours between automatic subscription new-episode checks |
| `theme` | `"dark"` | `"dark"` or `"light"` |
| `accent_color` | `"purple"` | One of: purple, blue, green, orange, red, pink, cyan, custom |
| `custom_accent_hex` | `""` | Hex color used when `accent_color` is `"custom"` (e.g. `#ff6a00`) |
| `animations_enabled` | `true` | Background particle animations |
| `plex_enabled` | `false` | Show Plex watchlist UI (legacy UI; backend integration not yet implemented) |
| `plex_token` | `""` | Plex auth token, reserved for future Plex watchlist integration |

---

## Logging

Set the `LOG_LEVEL` environment variable to control verbosity:

```bash
LOG_LEVEL=INFO python app.py
```

`LOG_LEVEL` takes priority; if unset, the level falls back to `data/log_levels.json` (`{"level": "..."}`), then defaults to `DEBUG`.

Available levels beyond the standard ones: `TMDB`, `COVER`, `SEARCH`, `EXTRACT`, `HELPER` (AnyLoader Helper companion API — `/api/helper/resolve` etc.).
