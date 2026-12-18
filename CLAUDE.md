# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AnyLoader is a self-hosted download manager and streaming aggregator for anime, series, and movies. This repository contains the **full application** — a Flask (Python) backend and a server-rendered (Jinja2) frontend, served as a single process via `app.py`.

There is no build system, package manager, or compilation step. The frontend's V3 React UI is plain JSX, transpiled in-browser at load time via Babel standalone (loaded from a CDN in `anyloader.html`) — files are served directly, no `npm`/webpack/etc.

## Architecture

```
app.py                 # Flask entry point — logging, CLI (set-password), --serv flag, HTTPS
cli.py                  # CLI for testing site modules/extractors without starting the server

core/
├── paths.py            # APP_ROOT/DATA_DIR (ANYLOADER_DATA_DIR override), Windows subprocess-window patch
├── routes.py           # All routes — pages, REST API, auth + admin (server mode)
├── module_loader.py    # Auto-discovers sites/*.py and extractors/*.py at runtime
├── search_manager.py   # Parallel multi-provider search, merge/dedup (TMDB identity)
├── download_manager.py # Download queue, workers, progress, staged direct downloads
├── cover_downloader.py # Enriches search results with cover art (TMDB)
├── push.py             # Web Push (VAPID) notification delivery
├── updater.py          # Local-mode update checker (GitHub VERSION compare) + update trigger file
├── virtual_display.py  # Starts a private Xvfb display for Camoufox on headless servers
└── log_levels.py        # Custom log levels (TMDB, COVER, SEARCH, EXTRACT)

install.sh              # Interactive Linux installer (anyloader@local + optional Jellyfin/Emby/Plex) — see installer/
installer/              # lib.sh, anyloader.sh, permissions.sh, media/{jellyfin,emby,plex}.sh, media_setup.py (API auto-config), templates/*.compose.yml

sites/                  # One module per content provider: search() + get_links(), optional get_episodes()/get_popular()
extractors/             # One module per hoster: extract(url) -> direct media URL

web/
├── static/
│   ├── css/style.css        # Legacy UI styles — theming, layouts, animations
│   ├── js/app.js             # Legacy UI logic — API calls, UI state
│   ├── js/sw.js              # PWA service worker (app-shell cache)
│   ├── manifest.json          # PWA manifest
│   └── anyloader/             # V3 React SPA modules (JSX, transpiled in-browser via Babel)
│       ├── api.jsx                # Fetch wrapper around the Flask API
│       ├── shared.jsx             # Shared components and utilities
│       ├── changelog.jsx          # Shared CHANGELOG data (desktop + mobile About sections)
│       ├── v3-editorial-hero.jsx  # Hero / editorial content component
│       ├── v3-screens.jsx         # Main screen views
│       ├── v3-screens-2.jsx       # Additional screens — Preferences, About
│       ├── v3-live.jsx            # Polling wrapper for queue + notifications
│       ├── v3-queue.jsx           # Download queue panel
│       ├── v3-notifications.jsx   # Notification center
│       ├── v-mobile.jsx           # Mobile layout shell
│       └── v3-mobile-screens.jsx  # Mobile-specific screens
└── templates/
    ├── anyloader.html      # V3 SPA entry point — served at / and /v3 (primary UI)
    ├── legacy.html         # Legacy vanilla-JS UI — served at /legacy (single-user mode only)
    ├── login.html          # Server-mode login page
    ├── offline.html        # PWA offline fallback page
    └── preferences_modal.html

data/                   # Created at runtime
    preferences.json        # User preferences (DEFAULT_PREFS in core/routes.py)
    watch_progress.json     # Per-file watch positions
    subscriptions.json      # Active series subscriptions
    notifications.json      # Notification center entries
    users.json               # Server-mode accounts (--serv)
    vapid_keys.json          # Web Push VAPID keypair
    push_subscriptions.json  # Registered push subscriptions
    unknown_providers.json  # Hosters encountered but not yet extracted
    helper_releases/        # Helper installer/update artifacts + manifest.json, served via /api/helper/*
    users/<username>/       # Server mode: per-user watch_progress.json, downloads.json, helper.log, stats.json
                            #   (stats.json: first/last login, watch time, devices keyed by al_device cookie, Helper check-ins)

tests/                  # pytest test suite

windows/                # Windows installer: launcher.py (window+tray), anyloader.spec (PyInstaller), installer.iss (Inno Setup), build.ps1
                        # CI: .github/workflows/windows-release.yml builds AnyLoader-Setup-<VERSION>.exe on tag v*

helper/                 # Optional Go module: AnyLoader Helper companion service (see docs/HELPER_CONCEPT.md)
                        # Separate toolchain (go.mod scoped to helper/) — does not affect the no-build-step Python/JSX app.
```

The frontend has two UI generations that share the same backend API:

- **V3** (`web/static/anyloader/*.jsx` + `anyloader.html`) — the primary, actively developed UI. React 18 + Babel standalone (no build step), responsive for both desktop and mobile, served at `/` and `/v3`.
- **Legacy** (`web/static/css/style.css` + `web/static/js/app.js` + `legacy.html`) — the original vanilla-JS desktop UI, kept at `/legacy`. Only reachable in single-user mode; server mode (`--serv`) redirects `/legacy` and `/preferences` to `/`.

## Backend Patterns

**Site modules** (`sites/*.py`) implement `NAME`, `BASE_URL`, `search(query)`, and `get_links(url)`. Optionally `get_episodes(content_url)` (season/episode tree, backs `POST /api/episodes`) and `get_popular()` (homepage grid, backs `GET /api/popular-new-<site>`). `core/module_loader.py` auto-discovers these on startup and after `POST /api/admin/reload`. See `sites/template.md` for the full contract and return shapes.

**Extractor modules** (`extractors/*.py`) implement `DOMAINS` (list of hoster domains) and `extract(url) -> str | None`, returning a direct `mp4`/`m3u8` URL. `core/module_loader.get_extractor_for_url` dispatches by domain. Unknown hosters are logged to `data/unknown_providers.json` — check that file after real searches to find which extractors to add next. See `extractors/template.md`.

**Cloudflare/Turnstile bypass:** `sites/sto_resolve.py` (s.to redirect resolution) and `extractors/playmogo_resolve.py` (playmogo.com) use Camoufox (a patched, fingerprint-resistant Firefox) via `camoufox.sync_api` for pages protected by DDoS-Guard/Turnstile. Camoufox browser binaries must be fetched once via `camoufox fetch`. Both launch with `headless=False` so the Turnstile checkbox renders; on headless servers `core/virtual_display.py` starts a private Xvfb display (requires `Xvfb` on `PATH`) so the launch doesn't fail for lack of a real X server.

**Download manager** (`core/download_manager.py`) runs queued downloads as background workers (chunked HTTP range requests or HLS via yt-dlp/ffmpeg), tracks progress/ETA for `GET /api/queue-status`, and supports cancel/restart. In server mode it also handles **staged direct downloads**: `GET /api/download-direct` resolves a hoster link, downloads + remuxes to MP4 server-side (progress shown in the queue), and `GET /api/download-direct/fetch/<id>` streams the finished file to the client and deletes it. Staged entries are capped per user (`DIRECT_DOWNLOAD_LIMIT`) and auto-expire ~30 minutes after becoming ready if unfetched.

**Helper companion service:** `docs/HELPER_CONCEPT.md` describes a separate, optional Go binary (`anyloader-helper` repo) that ports the path-building/sanitization (`_sanitize_path_component`/`_make_dest_path`) and chunked/resumable download logic (`_download_parallel`/`_download_simple`/`cleanup_orphaned_temp_files`) from `core/download_manager.py`. Whenever those parts of `core/download_manager.py` change, check `docs/HELPER_CONCEPT.md` for whether the Helper's ported logic needs a matching update.

## Frontend Patterns

**No framework dependencies for the V3 UI beyond React/Babel/hls.js loaded from a CDN** — all in `anyloader.html`. JSX files use `React.useState`/`useEffect` etc. directly (globals from the UMD builds), no JSX precompile.

**API contract:** `web/static/anyloader/api.jsx` (V3) and `web/static/js/app.js` (legacy) call the same Flask endpoints. See `README.md` → API Reference / Server Mode API for the full list. Key ones:
- `GET /api/info` — version + server-mode/auth context
- `GET/POST /api/preferences` — load/save user preferences
- `POST /api/search`, `POST /api/episodes`, `POST /api/download`, `GET /api/queue-status`
- `GET /api/providers` — loaded site module names
- `GET/POST /api/subscriptions`, `GET /api/notifications`
- `GET /api/push/vapid-key` + `POST /api/push/subscribe` — Web Push registration
- Server mode only: `/api/auth/*`, `/api/admin/users*`, `/api/download-direct*`, `/api/stream-play`, `/api/stream-proxy`

**Modal system:** UI uses overlay modals extensively. Modals are shown/hidden by toggling CSS classes and `display` properties directly — there's no modal framework, in either UI generation.

**Preferences persistence:** User preferences (theme, accent color, download settings, language defaults) are stored in both `localStorage` (for immediate UI) and synced to the backend via `/api/preferences` (`data/preferences.json`, defaults in `DEFAULT_PREFS` in `core/routes.py`). `anyloader.html` also hydrates initial preferences and server-mode context server-side via inline `<script type="application/json">` blocks read on boot.

**PWA:** `web/static/manifest.json` + `web/static/js/sw.js` provide an installable app with app-shell caching and an `/offline` fallback page. HTTPS (`--cert`/`--key` or `SSL_CERT`/`SSL_KEY`) is required to install the PWA on Android.

## CSS Theming System

**Legacy UI** (`web/static/css/style.css`): all colors are CSS custom properties on `:root`. Theme switching (dark/light) swaps these values. Key variables:

- `--accent-primary`, `--accent-secondary` — gradient accent colors (7 presets + custom)
- `--bg-primary`, `--bg-secondary`, `--bg-tertiary` — layered backgrounds
- `--text-primary`, `--text-secondary`, `--text-tertiary` — text hierarchy
- `--border-color`, `--card-bg` — component chrome

Accent presets: `purple`, `blue`, `green`, `orange`, `red`, `pink`, `cyan`. Custom accent is stored as a hex value in localStorage. The animated background (clouds + floating particles) can be disabled via the `animations_enabled` preference.

**V3 UI** (`anyloader.html` + `v3-screens-2.jsx`): a separate, simpler theming system using `oklch()` colors. `applyAppearance({ theme, density, accent })` in `v3-screens-2.jsx` sets `data-theme`/`data-density` attributes and the `--accent` custom property on `<html>`; accent presets are defined in the `ACCENT_TOKENS` map (`moss`, `amber`, `sky`, `rose`). Light/dark theme toggles `document.body` background/color directly rather than via CSS variables.

## Server Mode

`python app.py --serv` enables multi-user mode:

- Login required for all routes except `/login` and `/offline` (`@login_required` in `core/routes.py`).
- Per-user data lives under a per-user directory (see `_user_dir` in `core/routes.py`); accounts are stored in `data/users.json` (`werkzeug.security` password hashes).
- No account is auto-seeded — bootstrap/reset via `python app.py set-password <username> --admin`.
- Admins manage users via `/api/admin/users*`; users can change their own password via `/api/admin/users/<username>/password`.
- `/legacy` and `/preferences` redirect to `/` in server mode — users are confined to the V3 SPA.
- Direct downloads are staged server-side and proxied streaming avoids CORS/Range issues with hoster CDNs (`/api/stream-proxy` rewrites HLS playlists so segments/keys also route through the proxy).

## Key Features Reference

- **Episode tree selection** — hierarchical: series → season → episode, with bulk-select support
- **Download queue** — real-time polling with progress bars; cancel/restart entries
- **Subscription system** — per-series auto-download with a configurable check interval
- **Notification center** — new-episode, language-added, and auto-download notifications; mark read/unread, delete, or jump to the matching download
- **Push notifications** — Web Push (VAPID) for subscription events
- **Watch progress** — tracks viewed episodes; resumes from last watched; in-browser HLS playback via hls.js
- **File browser** — browses the backend filesystem for managing downloaded files
- **Multi-language** — German Dub, English Sub, German Sub per-download/per-episode selection
- **PWA** — installable, offline fallback page, service-worker app-shell caching
- **Server mode** — `--serv` flag enables multi-user auth, per-user data, admin user management, and server-side staged/proxied downloads

Note: `plex_enabled`/`plex_token` preferences and Plex-watchlist UI exist in the legacy frontend, but the backend `/api/plex/*` integration is not implemented (see `TODO.md`). Chromecast is not implemented.

## Versioning

The version string lives in one place: `core/routes.py` at the top-level constant `VERSION`. It is served to the frontend via `GET /api/info` as `data.version`.

**To bump the version:**
1. Edit `core/routes.py`: change `VERSION = "x.y.z"` to the new semver string.
2. Add a new entry to the `CHANGELOG` constant in `web/static/anyloader/changelog.jsx` — shared by both the desktop and mobile About sections.

Versioning convention:
- **patch** (x.y.**z**) — bug fixes, minor tweaks, extractor updates
- **minor** (x.**y**.0) — new features, new providers, UI additions
- **major** (**x**.0.0) — breaking changes or major rewrites

## Changelog

The in-app changelog lives in a single shared file: `web/static/anyloader/changelog.jsx` — the `CHANGELOG` constant (array of `{ version, label?, entries[] }` objects), loaded early in `anyloader.html` so both `v3-screens-2.jsx` (desktop `V3PrefAbout`) and `v3-mobile-screens.jsx` (`V3MobilePrefs`) can render it as an accordion in Preferences → About.

**Adding a new version entry:**
```js
{
  version: "1.0.4",
  label: "current",   // only on the latest entry; remove from the previous latest
  entries: [
    "Short description of change",
    "Another change",
  ],
},
```
Remove the `label: "current"` from the previously-latest entry when adding a new one.

**`discord_releases.md`** (repo root) mirrors the same changelog for posting to Discord, in the format:
```md
### Version

- Changes

- Changes
```
Whenever a new entry is added to the `CHANGELOG` constant, prepend the matching `### <version>` section (one `- ` bullet per entry, blank line between bullets) to the top of `discord_releases.md`.

Current version is **1.20.0**. Recent history (see the `CHANGELOG` constant for the full list back to v1.0.0):
- **v1.20.0** — Windows installer (`windows/`: PyInstaller launcher + Inno Setup single-file `AnyLoader-Setup-x.y.z.exe`, pywebview window + tray, release-based self-update in `core/updater.py`, `core/paths.py`)
- **v1.19.2** — systemd unit fix: `$ANYLOADER_ARGS` (not `${...}`) so multiple arguments are split
- **v1.19.1** — installer: media servers get read+write on the download folder (group + setgid + default ACL), no recursive chown of existing libraries
- **v1.19.0** — local-mode update checker (`core/updater.py`, `GET /api/update/status`, banner `v3-update.jsx`) + one-click update via root systemd path unit `anyloader-update.path` → `anyloader-manage update-run`
- **v1.18.0** — interactive `install.sh` (anyloader@local + optional Jellyfin/Emby/Plex with auto-configured libraries and folder permissions)
- **v1.12.0** — the `/offline` PWA page now shows the downloaded library (via Helper in server mode, via the local downloads folder in local mode) instead of just a connectivity notice
- **v1.11.0** — global 30-day episode-tree caching (instant render + background refresh), end-to-end Web Push notifications, Watch/Play button in local mode
- **v1.10.x** — AniSkip intro/credits skip integration, Camoufox headless-server (Xvfb) launch fix
- **v1.9.0** — AnyLoader Helper relays its local log to the server for support/debugging
- **v1.8.x** — Helper HLS downloads staged + remuxed server-side, hardened against TLS/connection corruption
- **v1.7.x** — Continue Watching fixes (online streams, per-user server-mode progress), Helper self-update fix, HLS proxy fallback for 403s
- **v1.3.0** — server-mode direct downloads staged server-side (download + convert), fetched from the queue
- **v1.2.4** — server-mode HLS direct downloads show remux progress in the queue
- **v1.2.3** — server-mode HLS direct downloads fully remuxed to MP4 before sending
- **v1.2.2** — s.to asyncio fix, in-app HLS playback proxied (CORS/403 fixes), hardened remux
- **v1.2.0** — notification center overhaul, subscription next-check countdown
- **v1.1.x** — new sites (einschalten.in, hdfilme.win), extractor fixes
- **v1.0.5** — new extractors: MixDrop, StreamRuby; generalized VidHide
- **v1.0.0–v1.0.4** — initial public release, `--serv` server mode, push notifications, search filters, site-picker for merged providers
