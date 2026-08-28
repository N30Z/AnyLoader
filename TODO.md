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
- [X] `sites/s_to.py` — s.to (series, + `sites/sto_resolve.py` Camoufox-based redirect resolver)
- [X] `sites/movie4k.py` — movie4k.sx (movies)
- [X] `sites/filmpalast.py` — filmpalast.to
- [X] `sites/einschalten.py` — einschalten.in (German movies)
- [X] `sites/hdfilme.py` — hdfilme.win (German movies & series)
- [X] `sites/aether.py` — aether.mom
- [X] `sites/kinoger.py` — kinoger.com
- [X] `sites/megakino.py` — megakino4.org
- [X] `sites/moflix.py` — moflix-stream.xyz

## Extractor modules

- [X] `extractors/voe.py` — voe.sx
- [X] `extractors/doodstream.py` — doodstream.com
- [X] `extractors/streamtape.py` — streamtape.com
- [X] `extractors/vidoza.py` — vidoza.net
- [X] `extractors/vidhide.py` — VidHide family (filelions, dhtpre, vidhideplus, moflix-stream.click, …)
- [X] `extractors/mixdrop.py` — mixdrop.co + 10 mirror domains
- [X] `extractors/streamruby.py` — streamruby.com + stmruby/rubystm/rubyvid/moflix-stream.fans
- [X] `extractors/filemoon.py` — filemoon.sx
- [X] `extractors/fsst.py` — fsst hoster family
- [X] `extractors/loadx.py` — loadx.ws
- [X] `extractors/luluvdo.py` — luluvdo.com
- [X] `extractors/playmogo_resolve.py` — playmogo.com (camoufox-based Turnstile fallback)
- [X] `extractors/speedfiles.py` — speedfiles.net
- [X] `extractors/tik_aether.py` — aether.mom direct links
- [X] `extractors/veev.py` — veev hoster
- [X] `extractors/vidara.py` — vidara.so
- [X] `extractors/vidmoly.py` — vidmoly.to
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

All bugs tracked in earlier audit passes (memory leaks/crashes, response validation,
poll/race conditions, JSON parsing, timeouts) have been fixed. See git history for
details — this section is intentionally kept empty until new bugs are found.


## Idea

User can "open" single episodes/results, for the case, that a link is broken or a language mismatch is happening.
within the semi-dropdown is a list of all providers, found for that episode/movie with a play and download button.
The current structure shouldnt change, just extend it with a small triangular button, to extend the card/list-entry, to display the short list of providers.