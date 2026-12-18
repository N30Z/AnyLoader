// Shared changelog data, rendered as an accordion in Preferences → About
// (desktop: v3-screens-2.jsx, mobile: v3-mobile-screens.jsx).
const CHANGELOG = [
  {
    version: "1.20.0",
    label: "current",
    entries: [
      "New Windows installer: a single AnyLoader-Setup-x.y.z.exe installs everything (Python runtime, ffmpeg, WebView2 if missing) per user without admin rights, and AnyLoader opens in its own window instead of the browser",
      "Closing the window keeps AnyLoader running in the tray (downloads and subscriptions continue); \"Beenden\" in the tray menu quits. Optional autostart at Windows login",
      "Windows update check now follows GitHub releases, and \"Update now\" downloads the new setup, verifies its SHA-256 and installs it silently, then restarts AnyLoader. Your data in %APPDATA%\\AnyLoader is kept",
      "Data directory is configurable via ANYLOADER_DATA_DIR (core/paths.py); child processes (ffmpeg, yt-dlp) no longer flash console windows on Windows",
    ],
  },
  {
    version: "1.19.2",
    entries: [
      "Fixed anyloader@.service passing the whole ANYLOADER_ARGS string as a single argument (systemd does not word-split ${VAR}), which made the service exit with \"invalid choice: '--port 5000'\" \u2014 it now uses $ANYLOADER_ARGS",
    ],
  },
  {
    version: "1.19.1",
    entries: [
      "Installer: media servers (Plex, Jellyfin, Emby) now get read and write access to the download folder, so watched items can be deleted from within the media server (Docker mounts are no longer read-only; group permissions, setgid and a default ACL where the filesystem supports it)",
      "Installer no longer takes ownership of an existing library: the recursive chown on the download folder is gone, existing files keep their owner and are only opened up for the shared media group",
      "Installer detects an already installed Plex/Jellyfin/Emby user and offers to add it to the media group",
    ],
  },
  {
    version: "1.19.0",
    entries: [
      "Update checker (local mode): AnyLoader now checks in the background whether a newer version is available and shows a banner when you open the page",
      "One-click \"Update now\" from the banner for installs made with install.sh (a root helper pulls the latest code, re-runs the installer and restarts the service; the page reloads when done). Other setups get a hint to update manually",
      "Can be switched off with the update_check_enabled preference; not active in server mode (--serv)",
      "anyloader-manage update no longer forgets the installed media server",
    ],
  },
  {
    version: "1.18.0",
    entries: [
      "New interactive installer (install.sh) for Linux: installs AnyLoader as the systemd service anyloader@local \u2014 dedicated user, virtualenv, requirements, Camoufox, port and download folder \u2014 in one go",
      "Optionally installs and pre-configures a media server (Jellyfin, Emby or Plex; Docker if available, otherwise native packages) with Series and Movies libraries pointing at the AnyLoader download folder",
      "Folder permissions are set up automatically (shared media group, setgid download folder, group-readable new files, read-only mounts, path-access check with optional ACL fix)",
    ],
  },
  {
    version: "1.17.0",
    entries: [
      "Search results now stream in per-site instead of waiting for every provider to finish — a thin progress bar shows which sites are still searching while matches already found appear below it",
      "Searching the same or an overlapping title shortly after is now faster (TMDB identity/cover lookups are cached for a few minutes instead of re-querying every time)",
      "The episode cache for subscriptions/favourites no longer re-reads the whole cache file from disk on every request — much faster subscriptions/favourites list with many entries — and stale, unreferenced entries are now pruned instead of growing the cache file forever",
      "The \"checking for new episodes\" indicator in the series modal is now an actual visible label instead of a barely-noticeable spinner",
      "Fixed the queue bubble/pill only updating while the queue panel was open — it now keeps refreshing live in the background",
    ],
  },
  {
    version: "1.16.0",
    entries: [
      "aniworld.to rewritten end-to-end after its backend moved onto s.to's platform — search, episodes, and hoster links all work again",
      "kinoger.com and moflix-stream.xyz search now bypasses the Cloudflare challenges their search endpoints picked up, via a headless-browser fallback (same Camoufox approach already used for s.to)",
      "megakino4.org fixed after its domain moved to megakino32.com (and started gating pages behind a cookie challenge); movie links now resolve too, not just series",
      "movie4k.sx search fixed — it now calls the same JSON API the homepage grid already used instead of scraping an empty client-rendered page",
      "hdfilme.win updated for its new hd-filme.stream domain and redesigned site — search and episode listing work again",
      "Removed aether.mom — the domain no longer resolves",
      "Fixed a hoster-domain truncation bug (affecting megakino, aniworld, kinoger, hdfilme, moflix, movie4k, filmpalast, einschalten, and the doodstream extractor) that could mangle a hoster's domain into an unrecognized one",
    ],
  },
  {
    version: "1.15.0",
    entries: [
      "Downloaded files now get their audio/subtitle language stamped in the container metadata (de-dub/en-sub/de-sub) instead of showing up as \"und\" (undefined) in Plex/Jellyfin/mpv/VLC",
      "Fixed auto-download sometimes fetching the wrong language — it now uses the language configured on the subscription itself instead of the global default language preference",
      "Fixed auto-download downloading a series' entire back-catalogue the moment it was turned on — it now only downloads episodes that appear from activation onward",
      "Turning on auto-download for a subscription now shows a language picker so you can confirm which language to auto-download for that series",
    ],
  },
  {
    version: "1.14.3",
    entries: [
      "s.to search now filters to series only (appends &tab=shows) and follows pagination to collect results across all result pages instead of just the first",
    ],
  },
  {
    version: "1.14.2",
    entries: [
      "s.to resolving now recovers when Playwright's Firefox driver process crashes mid-resolve (an uncaught internal Playwright error can kill it outright) — the cached browser is now detected as dead and relaunched on the next attempt instead of every subsequent download failing",
    ],
  },
  {
    version: "1.14.1",
    entries: [
      "Fixed the desktop search bar only working on the Home tab — it now also starts a search from Library, Subscriptions, and Preferences",
    ],
  },
  {
    version: "1.14.0",
    entries: [
      "Series/anime download modal now offers a Site picker (like movies already did) when a title was merged from multiple providers, plus a Hoster picker (VOE, Doodstream, ...) for both series and movie downloads",
      "Fixed the desktop topbar showing a stale hardcoded version number instead of the running server's actual version",
    ],
  },
  {
    version: "1.13.5",
    entries: [
      "Moved the Push notifications switch into the notification center itself, next to the new test-notification bell — works for any user in any mode, and in server mode only reaches your own devices, never other users'; push delivers even when AnyLoader isn't open (that's the whole point of it)",
    ],
  },
  {
    version: "1.13.4",
    entries: [
      "Fixed failed API requests (including push notification setup) showing a generic \"HTTP 500\" instead of the server's actual error message — the frontend now reads the error detail from the response body instead of discarding it, and push subscribe/vapid-key failures are now logged server-side too",
    ],
  },
  {
    version: "1.13.3",
    entries: [
      "Fixed the Push notifications toggle in Preferences silently doing nothing (with no explanation) when notifications are blocked, unsupported, or the app isn't served over HTTPS — it now shows the reason underneath the switch, on both desktop and mobile",
    ],
  },
  {
    version: "1.13.2",
    entries: [
      "s.to now automatically fails over to its mirror domains (serienstream.to, serienstream.cx, and a raw IP) when the primary domain is blocked or unreachable",
    ],
  },
  {
    version: "1.13.1",
    entries: [
      "Fixed the in-app video player and movie/series modal closing when rotating a phone to landscape for fullscreen playback — mobile detection now uses the screen's smaller dimension instead of the viewport width, which used to flip past the breakpoint on rotation",
    ],
  },
  {
    version: "1.13.0",
    entries: [
      "Episode lists in the download modal now show a \"watched\" indicator per episode, scoped to your own account",
      "Watch progress now syncs with the AnyLoader Helper for fully offline playback: positions recorded while the server is unreachable are reconciled back once it's reachable again, and the offline page itself shows \"Watched\"/\"Resume\" badges",
    ],
  },
  {
    version: "1.12.1",
    entries: [
      "Added a personal stats card to Preferences showing your minutes watched, medias downloaded, and top 3 series/animes",
    ],
  },
  {
    version: "1.12.0",
    entries: [
      "The offline (PWA) page now shows your downloaded library instead of just a \"can't reach AnyLoader\" notice — in server mode it talks directly to a paired Helper over loopback, in local mode it reads the local downloads folder, both independent of the AnyLoader server's reachability; falls back to the old notice (with a hint about installing the Helper) if neither is available",
      "Fixed the offline page not showing when a reverse proxy (e.g. Cloudflare) returns its own 502/521/523 error page for a downed origin — the service worker now treats any 5xx navigation response the same as a network failure",
    ],
  },
  {
    version: "1.11.0",
    entries: [
      "Episode trees are now cached globally (shared across subscriptions, favourites, downloaded series, and all server-mode users) for 30 days, served instantly while a background refresh runs — fixes the download modal always showing \"Loading episodes…\" for previously-seen series",
      "Push notifications are now wired up end-to-end: a Push notifications toggle in Preferences → Subscriptions (desktop & mobile) registers your browser, so new-episode and auto-download alerts for subscribed series reach your phone/tablet/laptop",
      "The Watch/Play button is now available in local (single-user) mode as well as server mode",
    ],
  },
  {
    version: "1.10.1",
    entries: [
      "Fixed Camoufox (s.to / playmogo.com Turnstile bypass) failing to launch on headless servers with no X server — a private Xvfb virtual display now starts automatically",
    ],
  },
  {
    version: "1.10.0",
    entries: [
      "AniSkip integration: the in-app video player now shows a \"Skip Intro\" and \"Skip Credits\" button at the right moment for anime, powered by AniList (MAL-ID lookup) and api.aniskip.com",
    ],
  },
  {
    version: "1.9.0",
    entries: [
      "AnyLoader Helper now periodically relays its local helper.log to the AnyLoader server via a new GET /api/v1/log endpoint, stored under the user's data directory for support/debugging",
    ],
  },
  {
    version: "1.8.1",
    entries: [
      "HLS segments fetched through stream-proxy/helper stream-proxy are now relayed byte-for-byte (no Range-emulation/byte-splicing), and ffmpeg's HLS input is hardened against TLS/connection hiccups (-seekable 0 with reconnect flags) — fixes corrupted/aborted HLS downloads (\"tls: bad record MAC\", \"Packet corrupt\", AAC ADTS frame errors)",
    ],
  },
  {
    version: "1.8.0",
    entries: [
      "AnyLoader Helper HLS downloads now stage the stream server-side (segments concatenated into one file) and remux it locally, avoiding intermittent connection/TLS corruption with some CDNs",
    ],
  },
  {
    version: "1.7.7",
    entries: [
      "Fixed Continue Watching opening online-stream entries via the local file browser (404) instead of resolving the stream",
      "Continue Watching now shows the proper series/movie title, episode, and cover art for online streams, and resumes playback position",
    ],
  },
  {
    version: "1.7.6",
    entries: [
      "Fixed AnyLoader Helper HLS downloads sometimes saving a ~4KB stub file when the server-side remux fallback failed",
      "Merged the desktop and mobile in-app changelogs into a single shared source",
    ],
  },
  {
    version: "1.7.5",
    entries: [
      "Fixed duplicate subscription notifications when a manual check overlapped with the background checker",
    ],
  },
  {
    version: "1.7.4",
    entries: [
      "Fixed Continue Watching for server mode: per-user progress, one card per series, and resumable from the homepage",
      "Last minute of an episode/movie now counts as credits and is treated as fully watched",
    ],
  },
  {
    version: "1.7.3",
    entries: [
      "Added a server-side ffmpeg remux fallback for Helper HLS downloads when CDNs reject proxied variant playlists",
    ],
  },
  {
    version: "1.7.2",
    entries: [
      "Fixed Helper self-update on Windows/macOS (was installing the release zip in place of the executable, breaking the app)",
    ],
  },
  {
    version: "1.7.1",
    entries: [
      "Helper HLS downloads now fall back to a server-side proxy when a CDN rejects the direct request (fixes 403 errors on some hosters)",
    ],
  },
  {
    version: "1.7.0",
    entries: [
      "Library now highlights already-downloaded episodes/movies and plays them locally instead of streaming, for both local downloads and Helper library matches",
    ],
  },
  {
    version: "1.6.0",
    entries: [
      "Opening a series/movie that isn't cached yet now falls back to live search to find its source",
      "Mobile search results now have the same type, provider, and sort filters as desktop",
      "Fixed disabled providers in Preferences still being queried during search",
      "aether.mom is now disabled by default for new searches",
      "Subscriptions, favourites, and downloaded series are now proactively cached in the background",
      "Stale or failed episode caches are detected and refreshed automatically",
      "New \"Re-cache library\" button to manually refresh cached episode lists",
    ],
  },
  {
    version: "1.5.0",
    entries: [
      "AnyLoader Helper (optional companion app): pair a local device to build a real, structured library with resumable downloads, even in Server Mode",
      "New Helper status badge, pairing flow, and library banner in the Library tab",
      "\"In Library herunterladen (Helper)\" button in the episode/movie detail view when paired",
      "Library tab is now available in Server Mode, showing your paired Helper's local library",
      "Download queue now shows live progress for transfers running on the Helper",
      "Fixed a stray console window flashing during Helper HLS downloads on Windows",
    ],
  },
  {
    version: "1.4.0",
    entries: [
      "Episode lists are now cached for downloaded and subscribed series — the download modal opens instantly and refreshes in the background",
      "Favourites also cache their episode list once viewed",
      "Favourites now sync to the server, so they survive restarts and follow you across devices",
    ],
  },
  {
    version: "1.3.1",
    entries: [
      "Downloads now save the search-result cover alongside the media so the library always has art",
    ],
  },
  {
    version: "1.3.0",
    entries: [
      "Server-mode direct downloads are now staged on the server (download + convert) and shown in the queue",
      "Once ready, fetch the finished MP4 to your device from the queue's download button",
      "Up to 10 staged downloads per user; unfetched files auto-expire after 30 minutes",
    ],
  },
  {
    version: "1.2.4",
    entries: [
      "Server-mode HLS direct downloads now show remux progress in the download queue",
    ],
  },
  {
    version: "1.2.3",
    entries: [
      "Server-mode HLS direct downloads are now fully remuxed to MP4 before sending, fixing truncated downloads",
    ],
  },
  {
    version: "1.2.2",
    entries: [
      "Fixed s.to streaming/downloads failing with a Playwright asyncio error",
      "In-app HLS playback now proxies playlists and segments through the server, fixing CORS/403 failures on some CDNs",
      "Fixed server-mode direct download producing only a few seconds of video",
      "Hardened HLS-to-MP4 remux against timestamp/muxing errors",
    ],
  },
  {
    version: "1.2.0",
    entries: [
      "Notification center: bell now shows a dot only with unread items, opens automatically on unread, and the modal lets you check off, delete, or jump straight into the matching download with the episode pre-selected",
      "New notification types for new episodes, newly added preferred languages, and auto-downloaded episodes",
      "Subscriptions now show an accurate next-check countdown driven by the configured check interval",
    ],
  },
  {
    version: "1.1.2",
    entries: [
      "hdfilme: meinecloud.click mirror pages now unwrapped to their real hosters",
      "Fixed protocol-relative URL handling in hdfilme link parsing",
      "VidHide extractor now covers dr0pstream.com and supervideo.cc",
      "Fixed MixDrop packer regex for an additional obfuscation variant",
    ],
  },
  {
    version: "1.1.1",
    entries: [
      "DoodStream extractor: browser-based Turnstile fallback for playmogo.com",
    ],
  },
  {
    version: "1.1.0",
    entries: [
      "New site: einschalten.in (German movies)",
      "New site: hdfilme.win (German movies & series)",
    ],
  },
  {
    version: "1.0.5",
    entries: [
      "New extractor: MixDrop (mixdrop.co + 10 mirror domains)",
      "New extractor: StreamRuby, incl. moflix-stream.fans mirror",
      "VidHide extractor generalized to cover filelions, dhtpre and more",
    ],
  },
  {
    version: "1.0.4",
    entries: [
      "Mobile server-mode: Library tab hidden, downloads go to user device",
      "Multi-source fallback for download-direct and stream-play",
      "Preferred site per kind: kinoger (movie), s.to (series), aniworld (anime)",
      "Site picker in movie modal for merged multi-provider results",
      "Watch button uses preferred site URL for streaming",
    ],
  },
  {
    version: "1.0.3",
    entries: [
      "Search-result filters are now functional",
      "Pre-select preferred language in download modals",
      "Preferred site defaults per content kind",
      "Site picker in movie modal when multiple providers are merged",
    ],
  },
  {
    version: "1.0.2",
    entries: [
      "Push notifications (VAPID) for subscription events",
      "Per-episode language detection and filtering",
      "Quick-select language buttons in download modal",
      "Cross-site search deduplication via TMDB identity",
      "Queue refactor — unified Live wrappers, display fixes",
      "Mobile subscription interactions and cover fixes",
      "Configurable episode stagger delay",
    ],
  },
  {
    version: "1.0.1",
    entries: [
      "s.to Cloudflare DDoS-Guard workaround via Camoufox",
      "Turnstile CAPTCHA handling improvements",
      "Play/Stream button fixes",
      "Kinoger, Megakino, Moflix extractor improvements",
      "Cross-site duplicate merge by TMDB identity",
    ],
  },
  {
    version: "1.0.0",
    label: "initial public release",
    entries: [
      "Server mode (--serv) with multi-user authentication",
      "Per-user data isolation",
      "Direct proxy downloads for server mode",
      "HLS stream proxy support",
    ],
  },
];
