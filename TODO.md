# TODO

## Backend — Flask app

- [ ] Create `app.py` — Flask application entry point
- [ ] Wire `/api/search` → `search_manager.search(query, sites)`
- [ ] Wire `/api/download` → `download_manager.enqueue(episode_urls, anime_title, language, preferences)`
- [ ] Wire `/api/queue-status` → `download_manager.get_queue_status()`
- [ ] Wire `/api/queue/cancel/<id>` → `download_manager.cancel(id)`
- [ ] Implement `/api/episodes` — fetch season/episode tree for a series URL (uses site module)
- [ ] Implement `/api/providers` — return list of loaded site module NAMEs
- [ ] Implement `/api/preferences` GET/POST — load and save user preferences to disk
- [ ] Implement `/api/info` — return version/build info
- [ ] Implement `/api/files`, `/api/files/delete`, `/api/files/stream/<path>` — local file browser
- [ ] Implement `/api/watch-progress` GET/POST — persist watched episode positions
- [ ] Implement `/api/popular-new`, `/api/popular-new-sto`, `/api/popular-new-movie4k` — homepage grids
- [ ] Implement `/api/download-path` — return configured download directory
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

- [ ] Add `reload_modules()` call to a `/api/admin/reload` endpoint for hot-reloading modules without restart
- [ ] Persist queue to disk so in-progress downloads survive a server restart
- [ ] Add per-episode title to queue entries (currently shows `anime_title` for all episodes)
- [ ] Plex integration routes (`/api/plex/*`)
- [ ] Chromecast routes (`/api/chromecast/*`)
- [ ] Subscription system (`/api/subscriptions/*`)
