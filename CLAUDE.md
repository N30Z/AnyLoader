# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AnyLoader is a content download manager and streaming aggregator. This repository contains the **frontend/UI layer only** — the backend (Python/Flask with Jinja2) is a separate project. The frontend is served as static files rendered server-side via Jinja2 templates.

There is no build system, package manager, or compilation step. Files are served directly.

## Architecture

```
web/
├── static/
│   ├── css/style.css      # All styling (~44KB) — theming, layouts, animations
│   └── js/app.js          # All frontend logic (~43KB) — API calls, UI state
└── templates/
    ├── index.html          # Desktop interface
    ├── mobile.html         # Mobile-optimized layout (separate code path)
    ├── preferences.html    # Full preferences page
    └── preferences_modal.html  # Preferences as embeddable modal
```

The frontend is split into two distinct layout targets: **desktop** (`index.html`) and **mobile** (`mobile.html`). These share `app.js` and `style.css` but have separate HTML structure — mobile uses a bottom navigation bar and full-screen modals.

## Frontend Patterns

**No framework dependencies.** All UI is vanilla JS using the native Fetch API. No build step, no transpilation, no npm.

**API contract:** `app.js` calls backend endpoints. Key ones:
- `GET /api/info` — version/build info
- `GET/POST /api/preferences` — load/save user preferences
- `POST /api/search` — content search across providers
- `POST /api/download` — queue a download
- `GET /api/queue` — poll download queue status
- `GET /api/providers` — available content providers (AniWorld.to, S.to, Movie4k.sx)
- `POST /api/browse-folder` — directory picker for backend filesystem
- `POST /api/plex/auth/pin` + `GET /api/plex/auth/check/{pin_id}` — Plex OAuth flow
- `GET /api/logs` — debug log stream

**Modal system:** UI uses overlay modals extensively. Modals are shown/hidden by toggling CSS classes and `display` properties directly in JS — there's no modal framework.

**Preferences persistence:** User preferences (theme, accent color, download settings, Plex tokens) are stored in both `localStorage` (for immediate UI) and synced to the backend via `/api/preferences`.

## CSS Theming System

All colors are CSS custom properties defined on `:root`. Theme switching (dark/light) swaps these values. Key variables:

- `--accent-primary`, `--accent-secondary` — gradient accent colors (7 presets + custom)
- `--bg-primary`, `--bg-secondary`, `--bg-tertiary` — layered backgrounds
- `--text-primary`, `--text-secondary`, `--text-tertiary` — text hierarchy
- `--border-color`, `--card-bg` — component chrome

Accent presets: `purple`, `blue`, `green`, `orange`, `red`, `pink`, `cyan`. Custom accent is stored as a hex value in localStorage.

The animated background (clouds + floating particles) can be disabled via the `animationsEnabled` preference.

## Key Features Reference

- **Episode tree selection** — hierarchical: series → season → episode, with bulk-select support
- **Download queue** — real-time polling with progress bars
- **Subscription system** — per-series auto-download with notification options
- **Watch progress** — tracks viewed episodes; resumes from last watched
- **Chromecast** — device scan, volume control, playback via `/api/cast/*` endpoints
- **Plex watchlist** — OAuth PIN flow syncs watchlist to in-app queue
- **File browser** — browses backend filesystem for managing downloaded files
- **Multi-language** — German Dub, English Sub, German Sub per-download selection
- **Server mode** — `--serv` flag enables multi-user auth, per-user data, and proxy downloads

## Versioning

The version string lives in one place: `core/routes.py` at the top-level constant `VERSION`. It is served to the frontend via `GET /api/info` as `data.version`.

**To bump the version:**
1. Edit `core/routes.py`: change `VERSION = "x.y.z"` to the new semver string.
2. Add a new entry to the `CHANGELOG` constant in `web/static/anyloader/v3-screens-2.jsx` (desktop About section).
3. Add the same entry to the inline changelog array in `web/static/anyloader/v3-mobile-screens.jsx` (mobile About section) — keep entries short (~50 chars) to fit the narrow layout.

Versioning convention:
- **patch** (x.y.**z**) — bug fixes, minor tweaks, extractor updates
- **minor** (x.**y**.0) — new features, new providers, UI additions
- **major** (**x**.0.0) — breaking changes or major rewrites

## Changelog

The in-app changelog is maintained in two files:

**Desktop:** `web/static/anyloader/v3-screens-2.jsx` — the `CHANGELOG` constant (array of `{ version, label?, entries[] }` objects) just above `function V3PrefAbout()`. Rendered as an accordion in Preferences → About.

**Mobile:** `web/static/anyloader/v3-mobile-screens.jsx` — inline array inside `V3MobilePrefs`, inside the `MobilePrefGroup label="Changelog"` block. Same shape, but keep entry text shorter.

**Adding a new version entry** (do both files):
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

Current version history summary:
- **v1.0.3** — search filters, preferred language pre-select, site picker for merged providers
- **v1.0.2** — push notifications, per-episode language, TMDB dedup, queue refactor
- **v1.0.1** — s.to DDoS-Guard workaround, Turnstile fixes, extractor improvements
- **v1.0.0** — `--serv` server mode (initial public release)
