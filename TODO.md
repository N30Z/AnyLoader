# TODO

## Backend — Flask app

- [X] Create `app.py` — Flask application entry point
- [X] Wire `/api/search` → `search_manager.search(query, sites)`
- [X] Wire `/api/download` → `download_manager.enqueue(episode_urls, anime_title, language, preferences)`
- [X] Wire `/api/queue-status` → `download_manager.get_queue_status()`
- [X] Wire `/api/queue/cancel/<id>` → `download_manager.cancel(id)`
- [X] Implement `/api/episodes` — fetch season/episode tree for a series URL (uses site module)
- [X] Implement `/api/providers` — return list of loaded site module NAMEs
- [X] Implement `/api/preferences` GET/POST — load and save user preferences to disk
- [X] Implement `/api/info` — return version/build info
- [X] Implement `/api/files`, `/api/files/delete`, `/api/files/stream/<path>` — local file browser
- [X] Implement `/api/watch-progress` GET/POST — persist watched episode positions
- [X] Implement `/api/popular-new`, `/api/popular-new-sto`, `/api/popular-new-movie4k` — homepage grids
- [X] Implement `/api/download-path` — return configured download directory
- [X] Create `requirements.txt` (flask, requests, beautifulsoup4, lxml)

## Site modules

- [X] `sites/aniworld.py` — aniworld.to (anime)
- [X] `sites/sto.py` — s.to (series)
- [X] `sites/movie4k.py` — movie4k.sx (movies)
- [X] `sites/filmpalast.py` — filmpalast.to

## Extractor modules

- [X] `extractors/voe.py` — voe.sx
- [X] `extractors/doodstream.py` — doodstream.com
- [X] `extractors/streamtape.py` — streamtape.com
- [X] `extractors/vidoza.py` — vidoza.net
- [ ] Check `data/unknown_providers.json` after first real searches to find additional hosters

## Polish

- [X] Add `reload_modules()` call to a `/api/admin/reload` endpoint for hot-reloading modules without restart
- [ ] Persist queue to disk so in-progress downloads survive a server restart
- [ ] Add per-episode title to queue entries (currently shows `anime_title` for all episodes)
- [ ] Plex integration routes (`/api/plex/*`)
- [ ] Chromecast routes (`/api/chromecast/*`)
- [ ] Subscription system (`/api/subscriptions/*`)

## Suggestions

- **API Response Validation Layer**: Create a shared decorator/utility for validating API responses against a schema. Currently, each endpoint has ad-hoc response structure assumptions that break on malformed data.

- **Request Timeout Configuration**: Add explicit timeout defaults for all HTTP requests (currently many lack timeouts and can hang indefinitely). Suggest 15s for external site requests, 5s for internal API calls.

- **Error Boundary UI Components**: Implement React error boundaries in `anyloader/` JSX files to catch rendering crashes and display user-friendly error messages instead of silent failures.

- **Promise Chain Cleanup**: Replace `.then()` chains in `app.js` with `async/await` for better error handling and readability. Current nested `.then()` blocks make error propagation difficult.

- **Thread-Safe Queue Operations**: Add proper locking around concurrent `_queue` dictionary updates in `download_manager.py` to prevent race conditions during progress calculations.

- **Subscription & Watch Progress Sync**: Debounce `/api/watch-progress` and `/api/subscriptions` updates (currently fires on every event, could overwhelm backend).

- **Progress Poll Memory Management**: Implement cleanup pattern for `progressPollInterval` to prevent zombies. Current code clears interval from multiple async contexts without synchronization.

- **React Key Optimization**: Add stable keys to list renders in `v3-screens.jsx` and `v3-screens-2.jsx` to prevent re-mounting on filter/sort changes.

- **Cache Busting for Long Polls**: Add timestamp or version header to `/api/queue-status` and `/api/watch-progress` polls to detect stale responses and force refresh.

- **Offline Detection**: Implement navigator.onOnline check before API calls and show user-friendly offline banner instead of silent fetch failures.

## Bugs

### Critical (Memory Leaks & Crashes)

- **Race condition with `progressPollInterval`** (web/static/js/app.js ~1117, 2172) — Interval can be cleared from multiple async contexts simultaneously. If `hideDownloadModal()` fires while `refreshModalProgress()` executes, memory leak and undefined behavior occur. **Fix**: Use AbortController or ensure single clearance point.

- **Concurrent dictionary updates in queue stats** (core/download_manager.py ~L550) — `_update_stats()` writes to `_queue[download_id]` without full lock coverage. Under high concurrency, multiple threads corrupt progress data. **Fix**: Wrap entire progress update block in lock.

### High (Data Loss & Silent Failures)

- **Missing response.ok check before .json() parsing** (web/static/js/app.js ~476, 517) — If backend returns error status (500, 404, etc.), calling `.json()` on error response fails silently. **Fix**: Check `response.ok` and handle HTTP errors explicitly.

- **Unvalidated API response structures** (web/static/js/app.js ~992-1058) — Code assumes `progressData.success`, `data.subscription`, etc. exist without validation. Malformed responses from backend cause silent crashes. **Fix**: Add explicit schema validation or safe property access.

- **Bare except blocks swallow errors** (core/download_manager.py ~313, 358; core/routes.py ~50) — Critical extraction/import failures only debug-logged, never propagated to frontend. Users see "stuck" downloads with no error message. **Fix**: Re-raise or properly log critical exceptions; add error status to queue entry.

### Medium (Race Conditions & Timing)

- **Download modal fetch-to-close race** (web/static/js/app.js ~779-807) — `Promise.all()` continues executing even if user closes modal. `refreshModalProgress` interval keeps polling and updating ghost DOM. **Fix**: Add abort/cleanup in modal close handler.

- **Incomplete subscription response validation** (web/static/js/app.js ~915) — Code doesn't validate `d.subscription` structure before reading `.notify` and `.auto_download` fields. **Fix**: Add optional chaining or explicit null checks.

- **Null coalescing hides bugs** (web/static/js/app.js ~1260) — Coalescing missing properties to null obscures whether `episode.local_path` is undefined or simply missing from map. **Fix**: Use explicit existence checks instead of null coalescing for debugging.

### Low (Incomplete Features)

- **Missing JSON parsing error handling** (web/static/anyloader/api.jsx ~28) — `.json()` call can fail on invalid JSON, but error is silently caught. **Fix**: Add explicit error logging before returning false.

- **Unvalidated HTTP requests lack timeouts** (core/search_manager.py, sites/*.py) — Many `requests.get()` calls missing explicit timeout; could hang indefinitely if site is slow. **Fix**: Add `timeout=15` parameter to all external requests.

- **Missing null check on DOM element access** (web/static/js/app.js ~443) — `languageSelect.querySelector()` assumes element exists. **Fix**: Guard with null check: `languageSelect?.querySelector()`.
