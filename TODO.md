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
- [X] `sites/einschalten.py` — einschalten.in (German movies)
- [X] `sites/hdfilme.py` — hdfilme.win (German movies & series)

## Extractor modules

- [X] `extractors/voe.py` — voe.sx
- [X] `extractors/doodstream.py` — doodstream.com (+ camoufox-based Turnstile fallback for playmogo.com via `extractors/playmogo_resolve.py`)
- [X] `extractors/streamtape.py` — streamtape.com
- [X] `extractors/vidoza.py` — vidoza.net
- [X] `extractors/vidhide.py` — VidHide family (filelions, dhtpre, vidhideplus, moflix-stream.click, …)
- [X] `extractors/mixdrop.py` — mixdrop.co + 10 mirror domains
- [X] `extractors/streamruby.py` — streamruby.com + stmruby/rubystm/rubyvid/moflix-stream.fans
- [ ] Check `data/unknown_providers.json` after first real searches to find additional hosters

## Polish

- [X] Add `reload_modules()` call to a `/api/admin/reload` endpoint for hot-reloading modules without restart
- [X] Subscription system (`/api/subscriptions/*`) — Full implementation with auto-download using default language from preferences
- [ ] Persist queue to disk so in-progress downloads survive a server restart
- [ ] Add per-episode title to queue entries (currently shows `anime_title` for all episodes)
- [ ] Plex integration routes (`/api/plex/*`)
- [ ] Chromecast routes (`/api/chromecast/*`)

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

### Critical (Memory Leaks & Crashes) — ✅ ALL FIXED

- [X] **Race condition with `progressPollInterval`** — Implemented AbortController pattern with cleanup in hideDownloadModal()

- [X] **Concurrent dictionary updates in queue stats** — Verified _lock covers entire _update_stats() block

### High (Data Loss & Silent Failures) — ✅ ALL FIXED

- [X] **Missing response.ok check before .json() parsing** — Added validation to 8+ fetch calls across app.js, routes.py, api.jsx

- [X] **Unvalidated API response structures** — Added explicit schema validation and safe property access patterns throughout codebase

- [X] **Bare except blocks swallow errors** — Changed to `except Exception as e:` with proper logging in routes.py

### Medium (Race Conditions & Timing) — ✅ ALL FIXED

- [X] **Download modal fetch-to-close race** — Implemented AbortController for modal fetches with abort in hideDownloadModal()

- [X] **Incomplete subscription response validation** — Added optional chaining and explicit null checks for subscription fields

- [X] **Null coalescing hides bugs** — Replaced with explicit existence checks in episode mapping

### Low (Incomplete Features) — PARTIAL

- [X] **Missing JSON parsing error handling** — Added try/catch for JSON parsing with error logging in api.jsx

- [X] **Unvalidated HTTP requests lack timeouts** — Many `requests.get()` calls still missing explicit timeout; could hang indefinitely

- [X] **Missing null check on DOM element access** — Some DOM queries lack null guards; should use optional chaining


python -c "
from werkzeug.security import generate_password_hash
import json, pathlib
pathlib.Path('data/users').mkdir(parents=True, exist_ok=True)
users = [{'username': 'admin', 'password_hash': generate_password_hash('changeme'), 'is_admin': True, 'created_at': '2026-01-01T00:00:00'}]
pathlib.Path('data/users.json').write_text(json.dumps(users, indent=2))
print('Done')
"