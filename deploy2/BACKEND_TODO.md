# Backend TODO — V3 Frontend Integration

This document lists every change needed in the **Python backend** to ship the
V3 redesigned frontend. The frontend itself lives in
`web/templates/anyloader.html` + `web/static/anyloader/*.jsx` and is fully
working — once the route below is added, opening the page just works.

Most of the existing `/api/*` endpoints already return what the frontend
needs. The mismatches and gaps below are listed in priority order.

---

## 1 · Required · Add the route (5 min)

The new frontend is a single Jinja2 template, just like `index.html`. Add one
route to `core/routes.py`:

```python
@app.route("/v3")
def v3():
    return render_template("anyloader.html", preferences=_load_prefs())
```

To make V3 the default landing page, swap `/` instead:

```python
@app.route("/")
def index():
    return render_template("anyloader.html", preferences=_load_prefs())
```

…and keep the old UI at `/legacy` for fallback if you want.

That's the **minimum viable integration**. The frontend will load real data
from the existing endpoints and fall back to mock data when something's
missing.

---

## 2 · Highly recommended · Search response shape

The frontend expects each search result to optionally carry these fields so
covers and language badges render without an extra round-trip:

```jsonc
{
  "title":   "Frieren · Beyond Journey's End",
  "url":     "https://aniworld.to/anime/stream/frieren-...",
  "type":    "anime" | "series" | "movie",
  "site":    "aniworld.to",
  "cover":   "https://image.tmdb.org/...",      // optional
  "year":    2024,                              // optional
  "languages": ["de-dub", "en-sub", "de-sub"],  // optional, used for badges
  "hosters":   ["VOE", "Vidoza"],               // optional, used for badges
  "sources":   [ {"site": "...", "url": "..."} ] // optional, used for merge counts
}
```

`languages` and `hosters` are currently **not** included by `search_manager`
— the frontend falls back to a sensible default when missing, but adding
them would make the cards more informative.

### Where to add
- `sites/aniworld.py` etc — already gather hosters during episode fetch;
  surface a subset during search.
- `core/search_manager.py` — when merging duplicates across providers, attach
  a `sources` list with `{site, url}` per source so the frontend can show
  "available from N hosters" badges.

---

## 3 · Recommended · Watch-progress includes title/cover

The frontend's "Continue watching" row reads `GET /api/watch-progress` and
currently has to extract a title from the file path with a regex. The
response shape is fine, but enriching each entry with a parsed title +
optional cover URL would let the frontend skip the regex parsing:

```jsonc
{
  "/abs/path/Severance.S02E03.mkv": {
    "current_time": 1230.4,
    "duration":     2580,
    "percentage":   47.7,
    // new:
    "title":   "Severance",     // parsed from filename or sidecar metadata
    "season":  2,
    "episode": 3,
    "cover":   "/api/files/stream/..."   // existing folder/poster.jpg if any
  }
}
```

Trivial change — done once in `_load_progress()` or as a post-process step
in the route handler.

---

## 4 · Recommended · `/api/files` cover URLs

`GET /api/files` already returns cover URLs where available (`local_cover` +
TMDB-cached `cover`). The frontend currently shows placeholder cover art
based on title hash because it can't tell cover availability from the
current shape. Two options:

- Just include `cover` (string URL) at the top level of each series/movie
  entry — the frontend already looks for that.
- Or expose a separate `GET /api/files/<name>/cover` shortcut.

---

## 5 · Optional · Unified `/api/home` endpoint

The home page currently makes **4 simultaneous requests**:

```
GET /api/popular-new
GET /api/popular-new-sto
GET /api/popular-new-movie4k
GET /api/popular-new-filmpalast
GET /api/media-stats
GET /api/watch-progress
```

A single `GET /api/home` that returns all of them in one payload would
eliminate the request fan-out and let the frontend show the home page in one
paint instead of five staggered updates.

```jsonc
{
  "success": true,
  "stats":   { "series": 48, "episodes": 612, "movies": 27, "size": "2.4 TB" },
  "rails": {
    "anime":     [ /* …items… */ ],
    "series":    [ ],
    "movies":    [ ]
  },
  "continueWatching": [ /* …enriched watch progress… */ ],
  "featured": { /* one editor's-pick item — uses logic of your choice */ }
}
```

Until this exists the frontend just does the multi-fetch; no breakage.

---

## 6 · Optional · Subscriptions: `next_check` ISO timestamp

The subscription cards on the home/Subscriptions screen show a "next check"
date. Currently the backend stores `last_checked` and a hardcoded 1-hour
interval; the frontend has no way to compute the next firing time without
duplicating that knowledge.

Add a computed `next_check` ISO timestamp to each subscription in the
`GET /api/subscriptions` response. Same logic as the existing subscription
checker loop in `core/routes.py:start_subscription_checker()`.

---

## 7 · Optional · Direct-paste URL: dedicated endpoint

The search input accepts a pasted URL (legacy behaviour). Currently the
frontend calls `/api/search` with the URL, which works but returns the URL
verbatim. Routing pastes through `/api/direct` (already exists) would let
the frontend skip the search step entirely and jump straight to the
download modal.

The frontend can do this client-side too — detect URLs in the search input
and call `/api/direct` instead of `/api/search`. Either side works.

---

## 8 · Future — Write-actions in the frontend

The V3 frontend currently **reads** from all endpoints but doesn't yet wire
up some write actions. These are TODOs on the **frontend** side, not the
backend, but listed here for completeness:

- "Start download" button in the modal — needs to fetch `/api/episodes` for
  the selected series, map selected episode rows to `{ url, season, episode }`
  objects, then `POST /api/download`. The API client (`api.jsx`) already
  exposes `api.download()` — just need to wire the modal.
- "Subscribe" button — `api.addSubscription()` is already exposed; wire
  the modal button + the Subscriptions screen toggles.
- Preferences toggles — `api.savePreferences()` is exposed; wire the
  `<Toggle>` and `<select>` controls in `v3-screens-2.jsx`.
- Queue polling — call `api.queueStatus()` every 1–2s when downloads
  are active, drive the queue pill + dock from that state.

These can be added incrementally without backend changes — see the
"Phase 2" section of MIGRATION.md.

---

## 9 · Cleanup once V3 is the default

Once `/v3` (or `/`) is the live frontend and you're happy:

- Delete `web/templates/index.html`, `web/templates/mobile.html`,
  `web/templates/mobile_v2.html`, `web/templates/preferences_modal.html`.
- Delete `web/static/css/style.css` (~119 KB).
- Delete `web/static/js/app.js` (~176 KB).
- Remove the smartphone-redirect `<script>` block (V3 detects mobile itself).
- Remove the unused legacy routes (`/mobile`, `/mobile_v2`, `/preferences`)
  from `core/routes.py`.
- ~340 KB of frontend assets and ~150 lines of routing go away.

Don't do this until V3 has been driving real downloads in production for at
least a week — the legacy UI is your fallback.

---

_Generated by the V3 redesign. Questions about the frontend structure: see
`MIGRATION.md`._
