# Plan: "Already downloaded" detection + local playback in the Library

Status: **planned, not yet implemented**

## Context

When a user opens a series/movie from the Library (subscriptions/favourites/search →
`V3DownloadModal` on desktop, `V3MobileDownloadSheet` on mobile), the episode tree
should show which episodes/movies are already downloaded and, when the user clicks
"Play"/"Watch now", play that local file instead of streaming from a hoster. This
should work both in Local Mode (server's own `download_dir`) and in Server Mode with
the Helper paired (file lives on the user's own device).

Current state:

- The backend (`/api/episodes` in `core/routes.py`) already detects files in the
  server's own `download_dir` via `_find_local_file`/`_find_local_movie` and sets
  `ep.local`/`ep.local_path` (and `movie.local`/`movie.local_path`). The episode tree
  already shows an "ON DISK"/"DOWNLOADED" badge driven by `ep.dl`.
- **Bug**: `_mapEp` in `web/static/anyloader/shared.jsx` drops `local_path`, and the
  "Watch now" button (`v3-screens.jsx` / `v3-mobile-screens.jsx`) *always* resolves via
  `/api/stream-play` (hoster), even when `ep.dl`/`ep.local` is true. The badge is shown
  but Play streams anyway.
- The Play button is gated behind `isServerMode`, so in pure Local Mode it never
  renders at all — even for a file that's already on disk.
- For **Server Mode + Helper**, there is **no detection** of already-downloaded files
  at all. The Helper's `GET /api/v1/library/browse` returns series/movie folders with
  `series_url`/`site`/`path`/`video_count` but no per-episode file list, and there is
  no endpoint to stream a video file from the Helper (only `/api/v1/library/cover` for
  images).

## Part A — Fix local playback for Local Mode / server's own `download_dir`

Files: `web/static/anyloader/shared.jsx`, `web/static/anyloader/v3-screens.jsx`,
`web/static/anyloader/v3-mobile-screens.jsx`

1. **shared.jsx `_mapEp`** (~line 286-298): add `localPath: ep.local_path || null`. In
   the movies pseudo-season mapping (~line 328-331), also pass through
   `local_path: m.local_path`.
2. **Desktop `V3DownloadModal`** (~line 878-903) and **mobile
   `V3MobileDownloadSheet`** (~line 1337-1354):
   - Change the Play/"Watch now" button visibility from `isServerMode && ep.url` to
     `ep.localPath || helperPath || (isServerMode && ep.url)` (`helperPath` added in
     Part B).
   - In the click handler, prefer local: if `ep.localPath`, call
     `setPlayItem({ title: s.title, ep: "SxxExx", file_path: ep.localPath })`; else if
     `helperPath` (Part B) use `helper_path`; else keep the existing
     `episode_url`/stream logic.
   - The existing `(ep.dl || ep.dlByUser)` badge condition already lights up for
     `ep.local` — no change needed beyond also covering `helperPath` (Part B).

No backend changes needed for Part A — `ep.local_path`/`movie.local_path` are already
returned by `/api/episodes`.

## Part B — Helper library "already downloaded" detection + playback

### Go: `helper/internal/library/browse.go`

- Add `FileEntry{Name, Path string; Size int64}` and
  `ListSeriesFiles(root, relPath string) ([]FileEntry, error)`: resolve
  `SafeJoin(root, relPath)`, recursively walk, filter by the existing
  `videoExtensions` map, return entries with `Path` relative to root
  (`filepath.ToSlash`). Mirrors the walk already used in `BrowseSeries`.

### Go: `helper/internal/server/handlers_library.go`

- `handleLibraryFiles`: `GET /api/v1/library/files?path=<series-relative-path>` →
  `library.ListSeriesFiles(root, path)` → `{"files": [...]}`. 400 if `path` is
  empty/invalid.
- `handleLibraryStream`: `GET /api/v1/library/stream?path=<file-relative-path>&token=...`
  → validate extension is in `videoExtensions` (reuse/extend the existing check
  pattern from `handleLibraryCover`, but for video), `SafeJoin`, `os.Stat` (404 if
  missing/dir), then `http.ServeFile` — Go's `net/http` `ServeFile`/`ServeContent`
  natively support Range requests, so seeking works like `/api/files/stream`.

### Go: `helper/internal/server/router.go`

- Register both inside the existing `libraryAuthMiddleware` group (~line 79-87):
  `r.Get("/library/files", s.handleLibraryFiles)` and
  `r.Get("/library/stream", s.handleLibraryStream)`. Token-via-query-param auth
  (`bearerToken`) already applies to this group, so `<video src>` with `?token=` works
  the same as `coverURL`.

### Go tests

- New `helper/internal/library/browse_test.go`: test `ListSeriesFiles` against a temp
  dir with mixed video/non-video files and a subdirectory.
- `helper/internal/server/server_test.go`: add minimal auth-gating coverage for
  `/library/files` and `/library/stream`, following the existing
  `TestLibraryAccessBeforePairing` pattern (unauthenticated before pairing if
  appropriate / token-required after pairing).

### Frontend: `web/static/anyloader/helper.jsx`

- `listSeriesFiles(path)` → `GET /api/v1/library/files?path=...`.
- `streamURL(path)` → mirrors `coverURL` (returns
  `${baseUrl}/api/v1/library/stream?path=...&token=...`), for use as `<video src>`.

### Frontend: `web/static/anyloader/shared.jsx` — `V3VideoPlayer`

- Support a third item shape `{ helper_path, title, ep }`: in the load effect, when
  `item.helper_path` is set, `v.src = helperClient.streamURL(item.helper_path)` and
  play (same pattern as the `file_path` branch). Use a distinct watch-progress key
  (`"helper:" + item.helper_path`) so it doesn't collide with server-local paths.
  Leave the cast button gated on `item.file_path` only (casting needs a
  server-accessible path).

### Frontend: `v3-screens.jsx` (`V3DownloadModal`) & `v3-mobile-screens.jsx`
(`V3MobileDownloadSheet`)

- Add `useHelper()` to `V3MobileDownloadSheet` (desktop already has it via
  `helper = useHelper()`).
- New effect, keyed on `[helper.paired, url, s.title]`: when `helper.paired`, call
  `helper.client.browseLibrary()`.
  - **Series match**: find entry where `entry.series_url === url`, falling back to a
    normalized-title match against `entry.name` (port of `_find_local_movie`'s
    normalize: strip `\s.\-_`, lowercase, substring containment either direction). If
    found, call `helper.client.listSeriesFiles(entry.path)`, and for each returned
    file, regex-match `/[Ss](\d+)[Ee](\d+)/`, building a
    `Map<"S{2-digit}E{2-digit}", filePath>` (zero-pad both numbers to 2 digits for the
    key so "S1E1" and "S01E01" filenames both match `S01E01`).
  - **Movie match**: same normalized-title match against `browseLibrary().movies[].name`;
    store the matched `path` if found.
  - Store result in state, e.g. `helperMatch = { episodeFiles: Map, moviePath: string|null }`.
- Per-episode, compute
  `helperPath = ep.movie ? helperMatch.moviePath : helperMatch.episodeFiles.get("S{pad}E{pad}")`.
- Extend the badge condition to `(ep.dl || ep.dlByUser || helperPath)` and the
  Play-button visibility/click logic from Part A to also consider `helperPath` →
  `setPlayItem({..., helper_path: helperPath})`.

## Part C — Versioning & changelog (per CLAUDE.md convention)

- Bump `VERSION` in `core/routes.py`: `1.6.0` → `1.7.0` (minor — new feature/UI
  addition).
- Add a new entry to the `CHANGELOG` constant in `web/static/anyloader/v3-screens-2.jsx`
  and the matching inline array in `web/static/anyloader/v3-mobile-screens.jsx`, moving
  `label: "current"` to the new entry. Entry describes: "Library now highlights
  already-downloaded episodes/movies and plays them locally instead of streaming, for
  both local downloads and Helper library matches."

## Part D — `docs/HELPER_CONCEPT.md`

- Document the two new endpoints (`GET /api/v1/library/files`,
  `GET /api/v1/library/stream`) alongside `/library/cover` in the endpoint table (§5),
  and briefly describe the new "already downloaded" detection/playback flow for Server
  Mode + Helper.

## Verification

- `cd helper && go build ./... && go test ./...`
- Local Mode: with a series that has at least one episode already downloaded to
  `download_dir`, open it in the Library — confirm "ON DISK" badge shows and clicking
  Play streams via `/api/files/stream` (not `/api/stream-play`), with working seek.
- Server Mode + Helper paired, with a matching series/movie folder in the Helper's
  library: confirm the badge appears for matching episodes and Play requests
  `http://127.0.0.1:<port>/api/v1/library/stream?path=...&token=...` with working seek.
- Confirm episodes/movies with no local/Helper match are unaffected (badge absent, Play
  either streams as before or is hidden as before).
