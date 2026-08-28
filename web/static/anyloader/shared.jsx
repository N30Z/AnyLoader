/* Shared bits across all three home-page variations:
   - MediaCover: placeholder cover art with title baked in (no fake hand-drawn SVG)
   - Sample data (titles, durations, providers)
   - Tiny inline icons
*/

const SAMPLE_TITLES = { continueWatching: [], anime: [], series: [], movies: [] };

const SAMPLE_QUEUE = [];

const SAMPLE_SUBS = [];

const STATS = { series: 0, episodes: 0, movies: 0, size: "—", subscriptions: 0 };

/* ------------------------------------------------------------------ */
/* MediaCover — shows real cover art when available, gradient placeholder otherwise.
   Pass `cover` (URL string) to render the actual image; gradient shows on load/error. */
function MediaCover({ title, cover, hue = 220, kind = "series", width = "100%", aspect = "2 / 3", style = {} }) {
  const bg1 = `oklch(0.32 0.06 ${hue})`;
  const bg2 = `oklch(0.18 0.04 ${hue})`;
  const accent = `oklch(0.78 0.12 ${hue})`;
  return (
    <div style={{
      width, aspectRatio: aspect, borderRadius: 6, overflow: "hidden",
      position: "relative", background: `linear-gradient(135deg, ${bg1} 0%, ${bg2} 100%)`,
      ...style,
    }}>
      {/* subtle stripe field — visible when no cover or while image loads */}
      <div style={{
        position: "absolute", inset: 0,
        backgroundImage: `repeating-linear-gradient(135deg, transparent 0, transparent 14px, ${accent}10 14px, ${accent}10 15px)`,
        opacity: 0.6,
      }} />
      {/* Real cover image — overlays gradient; hides itself on error */}
      {cover && (
        <img src={cover} alt={title} style={{
          position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover",
        }} onError={e => { e.target.style.display = "none"; }} />
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Tiny inline icons (replaces Font Awesome). Stroke-based, 16px default. */
const Icon = ({ name, size = 16, style = {} }) => {
  const s = { width: size, height: size, ...style };
  const props = {
    width: size, height: size, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round",
    style: s,
  };
  switch (name) {
    case "search":    return <svg {...props}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>;
    case "download":  return <svg {...props}><path d="M12 4v12" /><path d="m6 12 6 6 6-6" /><path d="M4 20h16" /></svg>;
    case "play":      return <svg {...props}><path d="M6 4v16l14-8z" fill="currentColor" stroke="none" /></svg>;
    case "pause":     return <svg {...props}><rect x="7" y="5" width="3" height="14" fill="currentColor" stroke="none" /><rect x="14" y="5" width="3" height="14" fill="currentColor" stroke="none" /></svg>;
    case "folder":    return <svg {...props}><path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></svg>;
    case "star":      return <svg {...props}><path d="m12 3 2.6 5.6L21 9.4l-4.6 4.3 1.1 6.3L12 17l-5.5 3 1.1-6.3L3 9.4l6.4-.8z" /></svg>;
    case "settings":  return <svg {...props}><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8v0a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></svg>;
    case "filter":    return <svg {...props}><path d="M3 5h18" /><path d="M6 12h12" /><path d="M10 19h4" /></svg>;
    case "chevron-down":  return <svg {...props}><path d="m6 9 6 6 6-6" /></svg>;
    case "chevron-right": return <svg {...props}><path d="m9 6 6 6-6 6" /></svg>;
    case "chevron-up":    return <svg {...props}><path d="m18 15-6-6-6 6" /></svg>;
    case "close":     return <svg {...props}><path d="m6 6 12 12" /><path d="m18 6-12 12" /></svg>;
    case "plus":      return <svg {...props}><path d="M12 5v14" /><path d="M5 12h14" /></svg>;
    case "more":      return <svg {...props}><circle cx="5" cy="12" r="1.2" fill="currentColor" /><circle cx="12" cy="12" r="1.2" fill="currentColor" /><circle cx="19" cy="12" r="1.2" fill="currentColor" /></svg>;
    case "tv":        return <svg {...props}><rect x="3" y="6" width="18" height="12" rx="2" /><path d="M8 21h8" /></svg>;
    case "film":      return <svg {...props}><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4" /></svg>;
    case "sparkle":   return <svg {...props}><path d="M12 3v6M12 15v6M3 12h6M15 12h6" /></svg>;
    case "library":   return <svg {...props}><path d="M4 5v14M9 5v14M14 5l5 14" /></svg>;
    case "bell":          return <svg {...props}><path d="M6 8a6 6 0 1 1 12 0c0 7 3 7 3 9H3c0-2 3-2 3-9z" /><path d="M10 21h4" /></svg>;
    case "check":         return <svg {...props}><path d="m4 12 5 5 11-11" /></svg>;
    case "bookmark":      return <svg {...props}><path d="M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-3.5L5 21z" /></svg>;
    case "bookmark-fill": return <svg {...props}><path d="M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-3.5L5 21z" fill="currentColor" stroke="none" /></svg>;
    case "trash":         return <svg {...props}><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" /></svg>;
    case "bug":           return <svg {...props}><path d="M8 2l1.5 2M16 2l-1.5 2M9 8a3 3 0 0 1 6 0v6a3 3 0 0 1-6 0V8z" /><path d="M12 8V2M6 10H3M21 10h-3M6 14H3M21 14h-3M8 19l-2 2M16 19l2 2" /></svg>;
    case "refresh-cw":    return <svg {...props}><path d="M21 12a9 9 0 0 0-15-6.7L3 8" /><path d="M3 4v4h4" /><path d="M3 12a9 9 0 0 0 15 6.7l3-3.7" /><path d="M21 16v4h-4" /></svg>;
    case "monitor":       return <svg {...props}><rect x="2" y="4" width="20" height="13" rx="2" /><path d="M8 21h8M12 17v4" /></svg>;
    case "clock":         return <svg {...props}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3.5 2" /></svg>;
    case "chart-bar":     return <svg {...props}><path d="M4 20V10M12 20V4M20 20v-7" /></svg>;
    default: return null;
  }
};

/* ------------------------------------------------------------------ */
/* V3MiniSpinner — tiny inline spinner for "refreshing in background"  */
/* indicators (e.g. episode list updating behind cached data).         */
function V3MiniSpinner({ size = 11, color = "currentColor", style = {}, title = "" }) {
  return (
    <React.Fragment>
      <style>{`@keyframes v3spin { to { transform: rotate(360deg); } }`}</style>
      <span title={title} style={{
        display: "inline-block", width: size, height: size,
        border: `1.5px solid ${color}33`, borderTopColor: color,
        borderRadius: "50%", animation: "v3spin 0.8s linear infinite",
        flexShrink: 0, ...style,
      }} />
    </React.Fragment>
  );
}

/* ------------------------------------------------------------------ */
/* Favourites manager — persists to localStorage, syncs to API when   */
/* available, and emits "al:favourites-changed" on every mutation.    */
const _FAV_KEY = "al_favourites";

const favourites = {
  _picks: [],

  async init() {
    // Try localStorage first (instant, no flicker)
    let localPicks = null;
    try {
      const s = localStorage.getItem(_FAV_KEY);
      if (s) { localPicks = JSON.parse(s); this._picks = localPicks; this._emit(); }
    } catch (e) {}
    // Sync with the backend, which is the source of truth (survives restarts/devices)
    try {
      if (window.api?.getFavourites) {
        const picks = await window.api.getFavourites();
        if (Array.isArray(picks) && picks.length) {
          this._picks = picks;
          try { localStorage.setItem(_FAV_KEY, JSON.stringify(this._picks)); } catch (e) {}
          this._emit();
          return;
        }
        if (Array.isArray(picks) && localPicks?.length) {
          // Backend has no favourites yet but we have local ones — push them up.
          this._save();
          return;
        }
      }
    } catch (e) {}
    if (this._picks.length) return;
    // Fall back to the static defaults bundled with the app
    try {
      const r = await fetch("/static/anyloader/data/favourites.json");
      const d = await r.json();
      if (d.picks?.length) { this._picks = d.picks; this._emit(); }
    } catch (e) {}
  },

  _emit() { window.dispatchEvent(new Event("al:favourites-changed")); },

  _save() {
    try { localStorage.setItem(_FAV_KEY, JSON.stringify(this._picks)); } catch (e) {}
    if (window.api?.saveFavourites) window.api.saveFavourites(this._picks).catch(() => {});
  },

  getAll() { return [...this._picks]; },
  has(title) { return this._picks.some(p => p.title === title); },

  add(item) {
    if (this.has(item.title)) return;
    const kindLabel = item.kind === "movie" ? "Film" : item.kind === "anime" ? "Anime" : "Series";
    this._picks = [...this._picks, {
      title:       item.title,
      badge:       `Favourites · ${kindLabel}`,
      description: "",
      meta:        [item.site, item.hosters?.length ? `${item.hosters.length} hoster${item.hosters.length !== 1 ? "s" : ""}` : ""].filter(Boolean).join(" · "),
      hue:         item.hue || 220,
      kind:        item.kind || "series",
      url:         item.url || item.series_url || "",
      site:        item.site || "",
      cover:       item.cover || "",
      cachedEpisodes: item.cachedEpisodes || null,
    }];
    this._save(); this._emit();
  },

  remove(title) {
    this._picks = this._picks.filter(p => p.title !== title);
    this._save(); this._emit();
  },

  // Persist a freshly-resolved episode list onto a favourite so reopening
  // its download modal can render instantly from cache.
  setCachedEpisodes(title, cachedEpisodes) {
    const idx = this._picks.findIndex(p => p.title === title);
    if (idx === -1) return;
    this._picks = this._picks.map((p, i) => i === idx ? { ...p, cachedEpisodes } : p);
    this._save(); this._emit();
  },

  set(picks) { this._picks = picks; this._save(); this._emit(); },
};

favourites.init();

/* ------------------------------------------------------------------ */
/* Notifications store — backed by /api/notifications. Caches the list */
/* in memory, emits "al:notifications-changed" on every mutation, and  */
/* "al:open-notifications" when a bell button is clicked (the App      */
/* shell listens for this to open the notification modal).             */
/* ------------------------------------------------------------------ */
const notificationsStore = {
  _items: [],
  _loaded: false,

  async refresh() {
    try {
      const notifs = await window.api.notifications();
      this._items = notifs || [];
    } catch (e) {
      this._items = [];
    }
    this._loaded = true;
    this._emit();
  },

  _emit() { window.dispatchEvent(new Event("al:notifications-changed")); },

  loaded() { return this._loaded; },
  getAll() { return [...this._items]; },
  unreadCount() { return this._items.filter(n => !n.read).length; },

  async setRead(id, read) {
    this._items = this._items.map(n => n.id === id ? { ...n, read } : n);
    this._emit();
    try { await window.api.setNotificationRead(id, read); } catch (e) { console.warn("[notifications] setRead:", e.message); }
  },

  async markAllRead() {
    this._items = this._items.map(n => ({ ...n, read: true }));
    this._emit();
    try { await window.api.markAllNotificationsRead(); } catch (e) { console.warn("[notifications] markAllRead:", e.message); }
  },

  async remove(id) {
    this._items = this._items.filter(n => n.id !== id);
    this._emit();
    try { await window.api.deleteNotification(id); } catch (e) { console.warn("[notifications] remove:", e.message); }
  },

  open() { window.dispatchEvent(new Event("al:open-notifications")); },
};

/* ------------------------------------------------------------------ */
/* Language normalization — maps between short ("de-dub") and long     */
/* ("German Dub") forms so preferred-language matching works across    */
/* sites that use different naming conventions.                        */
/* ------------------------------------------------------------------ */
const _LANG_SHORT_TO_LONG = { "de-dub": "German Dub", "en-sub": "English Sub", "de-sub": "German Sub", "en-dub": "English Dub" };
const _LANG_LONG_TO_SHORT = Object.fromEntries(Object.entries(_LANG_SHORT_TO_LONG).map(([k, v]) => [v, k]));

function _matchLang(pref, list) {
  if (!pref || !list || !list.length) return list ? list[0] : pref;
  if (list.includes(pref)) return pref;
  const longForm = _LANG_SHORT_TO_LONG[pref];
  if (longForm && list.includes(longForm)) return longForm;
  const shortForm = _LANG_LONG_TO_SHORT[pref];
  if (shortForm && list.includes(shortForm)) return shortForm;
  return list[0];
}

/* ------------------------------------------------------------------ */
/* Provider enable/disable — PREFS.providers is keyed by the provider's */
/* NAME (e.g. "aniworld.to", "aether.mom"). Providers default to        */
/* enabled, except those listed in _PROVIDER_DEFAULT_DISABLED.          */
/* ------------------------------------------------------------------ */
const _PROVIDER_DEFAULT_DISABLED = ["aether.mom"];

function _providerEnabled(key) {
  const prefs = (window.PREFS || PREFS)?.providers || {};
  if (key in prefs) return !!prefs[key];
  return !_PROVIDER_DEFAULT_DISABLED.includes(key);
}

function _sortLangsPreferred(list) {
  if (!list || !list.length) return list;
  const pref = (window.PREFS || PREFS)?.downloads?.defaultLang || "de-dub";
  const matched = _matchLang(pref, list);
  if (!matched || matched === list[0]) return list;
  return [matched, ...list.filter(l => l !== matched)];
}

/* ------------------------------------------------------------------ */
/* useHosterPicker — fetches the hoster domains available for a given     */
/* url (+ mirror all_urls), so download modals can offer a per-download   */
/* hoster preference (e.g. VOE, Doodstream). Defaults to the globally     */
/* preferred hoster (Preferences → Downloads) when it's among the options. */
function useHosterPicker(url, allUrls, lang) {
  const [hosters, setHosters] = React.useState([]);
  const [selectedHoster, setSelectedHoster] = React.useState(null);

  React.useEffect(() => {
    if (!url || !window.api?.hosters) { setHosters([]); return; }
    let cancelled = false;
    window.api.hosters(url, allUrls, lang)
      .then(result => {
        if (cancelled) return;
        const list = result.hosters || result || [];
        setHosters(list);
        const pref = (window.PREFS || PREFS)?.downloads?.preferredHoster;
        setSelectedHoster(prev => {
          if (prev && list.includes(prev)) return prev;
          const match = list.find(h => pref && h.toLowerCase().includes(pref.toLowerCase()));
          return match || null;
        });
      })
      .catch(() => { if (!cancelled) setHosters([]); });
    return () => { cancelled = true; };
  }, [url, lang]);

  return { hosters, selectedHoster, setSelectedHoster };
}

/* ------------------------------------------------------------------ */
/* _parseEpisodeData — normalises an /api/episodes-shaped payload (or a   */
/* cached series.json/subscription snapshot of the same shape) into       */
/* [{n, year, episodes:[{n,title,runtime,…}]}] plus the available langs.  */
function _parseEpisodeData(data, fallbackTitle) {
  if (!data) return null;
  let availLangs = null;
  if (data.available_languages?.length) {
    availLangs = _sortLangsPreferred(data.available_languages);
  }
  let seasons = [];
  const _mapEp = ep => ({
    n: ep.episode || ep.n || ep.number || 0,
    title: ep.title || ep.name || "—",
    runtime: ep.runtime || ep.duration || "",
    dl: !!(ep.downloaded || ep.on_disk || ep.local),
    dlByUser: !!(ep.downloaded_by_user),
    watched: !!ep.watched,
    url: ep.url || ep.link || "",
    season: ep.season || 1,
    langs: ep.languages || [],
    movie: !!ep.movie,
    allUrls: ep.all_urls || [],
    localPath: ep.local_path || null,
  });
  if (Array.isArray(data.seasons)) {
    seasons = data.seasons.map(sea => ({
      n: sea.n || sea.season || 1,
      year: sea.year || "",
      episodes: (sea.episodes || []).map(_mapEp),
    }));
  } else if (data.episodes && !Array.isArray(data.episodes) && typeof data.episodes === "object") {
    // Shape: { "1": [{episode, season, title, …}], "2": […] }
    seasons = Object.entries(data.episodes)
      .map(([sKey, eps]) => ({
        n: parseInt(sKey, 10),
        year: "",
        episodes: (eps || []).map(_mapEp),
      }))
      .sort((a, b) => a.n - b.n);
  } else if (Array.isArray(data.episodes)) {
    const by = {};
    data.episodes.forEach(ep => {
      const sn = ep.season || ep.s || 1;
      (by[sn] = by[sn] || { n: sn, year: ep.year || "", episodes: [] }).episodes.push(_mapEp(ep));
    });
    seasons = Object.values(by);
  }
  // Movies have no episode tree — surface them as a one-row "Film" group
  // so they're selectable for download / streaming just like episodes.
  if (data.movies?.length) {
    const sn = seasons.length ? Math.max(...seasons.map(p => p.n)) + 1 : 1;
    seasons.push({
      n: sn, year: data.movies[0]?.year || "", isMovie: true,
      episodes: data.movies.map((m, i) => _mapEp({
        episode: i + 1, season: sn, title: m.title || fallbackTitle || "Film",
        url: m.url, local: m.local, local_path: m.local_path, all_urls: m.all_urls, movie: true,
      })),
    });
  }
  return { seasons, availLangs };
}

/* ------------------------------------------------------------------ */
/* Helper library matching — finds already-downloaded episodes/movies in   */
/* the paired Helper's library (see docs/HELPER_CONCEPT.md and             */
/* docs/PLAN_local_playback.md Part B).                                     */
function _normalizeTitle(t) {
  return String(t || "").replace(/[\s.\-_]+/g, "").toLowerCase();
}

function _titlesMatch(a, b) {
  if (!a || !b) return false;
  return a.includes(b) || b.includes(a);
}

/** Resolve already-downloaded files for a series/movie in the paired
 *  Helper's library. Returns { episodeFiles: Map<"SxxExx", path>, moviePath }. */
async function _loadHelperMatch(client, seriesUrl, title) {
  const empty = { episodeFiles: new Map(), moviePath: null };
  try {
    const browse = await client.browseLibrary();
    const norm = _normalizeTitle(title);

    const series = (browse.series || []).find(e =>
      (seriesUrl && e.series_url === seriesUrl) || _titlesMatch(_normalizeTitle(e.name), norm)
    );
    if (series) {
      const { files } = await client.listSeriesFiles(series.path);
      const episodeFiles = new Map();
      (files || []).forEach(f => {
        const m = f.name.match(/[Ss](\d+)[Ee](\d+)/);
        if (m) episodeFiles.set(`S${m[1].padStart(2, "0")}E${m[2].padStart(2, "0")}`, f.path);
      });
      return { episodeFiles, moviePath: null };
    }

    const movie = (browse.movies || []).find(e => _titlesMatch(_normalizeTitle(e.name), norm));
    if (movie) return { episodeFiles: new Map(), moviePath: movie.path };

    return empty;
  } catch (_) {
    return empty;
  }
}

/* ------------------------------------------------------------------ */
/* V3VideoPlayer — fullscreen in-app video player.                    */
/* item can have:                                                      */
/*   { file_path, title, ep }          — local downloaded file        */
/*   { episode_url, lang, title, ep }  — online stream via proxy      */
/* ------------------------------------------------------------------ */
// The last minute of an episode/movie is treated as credits — don't resume
// into that window, just start from the beginning again.
function _shouldResumeProgress(p) {
  return !!p && p.percentage > 1 && !(p.duration && (p.duration - p.current_time) <= 60);
}
// Inverse of _shouldResumeProgress — true once playback reached the credits
// window, i.e. the episode/movie counts as fully watched.
function _isFinishedProgress(p) {
  return !!p && p.percentage > 1 && !!(p.duration && (p.duration - p.current_time) <= 60);
}
function _fmtCastTime(s) {
  if (!s || s < 0) return "0:00";
  const m = Math.floor(s / 60), sec = Math.floor(s % 60);
  return m + ":" + String(sec).padStart(2, "0");
}
function _castCtrlBtn() {
  return { background: "rgba(255,255,255,0.1)", border: "1px solid rgba(255,255,255,0.15)", color: "rgba(255,255,255,0.9)", width: 36, height: 36, borderRadius: 6, cursor: "pointer", fontSize: 14, display: "flex", alignItems: "center", justifyContent: "center" };
}
function V3VideoPlayer({ item, onClose }) {
  const videoRef     = React.useRef(null);
  const hlsRef       = React.useRef(null);
  const skipTimesRef = React.useRef(null); // { op: {start,end}|null, ed: {start,end}|null }
  const label        = item.title + (item.ep && item.ep !== "—" ? " · " + item.ep : "");
  const progressKey  = item.file_path || (item.helper_path ? "helper:" + item.helper_path : item.episode_url) || "";

  // "op" | "ed" | null — drives the skip-intro/credits button overlay
  const [skipVisible, setSkipVisible] = React.useState(null);

  const [resolving, setResolving] = React.useState(!!item.episode_url && !item.file_path && !item.helper_path);
  const [resolveError, setResolveError] = React.useState(null);

  const [castOpen, setCastOpen]       = React.useState(false);
  const [castDevices, setCastDevices] = React.useState(null);
  const [castScanning, setCastScanning] = React.useState(false);
  const [castDevice, setCastDevice]   = React.useState(null);
  const [casting, setCasting]         = React.useState(false);
  const [castStatus, setCastStatus]   = React.useState(null);
  const castPollRef = React.useRef(null);

  const scanCast = () => {
    setCastScanning(true);
    setCastDevices(null);
    fetch("/api/chromecast/discover")
      .then(r => r.json())
      .then(d => { setCastDevices(d.success ? d.devices : []); })
      .catch(() => setCastDevices([]))
      .finally(() => setCastScanning(false));
  };

  const startCast = (device) => {
    setCastDevice(device);
    setCasting(true);
    const v = videoRef.current;
    const startTime = v && v.currentTime > 1 ? v.currentTime : 0;
    if (v) v.pause();
    fetch("/api/chromecast/cast", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device_uuid: device.uuid, file_path: item.file_path }),
    })
      .then(r => r.json())
      .then(d => {
        if (d.success) {
          if (startTime > 0) {
            setTimeout(() => {
              fetch("/api/chromecast/control", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ device_uuid: device.uuid, action: "seek", value: startTime }),
              }).catch(() => {});
            }, 2000);
          }
          castPollRef.current = setInterval(() => {
            fetch(`/api/chromecast/status?device_uuid=${device.uuid}`)
              .then(r => r.json())
              .then(s => { if (s.success) setCastStatus(s.status); })
              .catch(() => {});
          }, 1000);
        } else {
          setCasting(false);
        }
      })
      .catch(() => setCasting(false));
  };

  const castControl = (action, value) => {
    if (!castDevice) return;
    const body = { device_uuid: castDevice.uuid, action };
    if (value != null) body.value = value;
    fetch("/api/chromecast/control", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).catch(() => {});
  };

  const stopCast = () => {
    castControl("stop");
    if (castPollRef.current) { clearInterval(castPollRef.current); castPollRef.current = null; }
    setCasting(false);
    setCastStatus(null);
  };

  React.useEffect(() => {
    return () => { if (castPollRef.current) clearInterval(castPollRef.current); };
  }, []);

  const saveProgress = React.useCallback(() => {
    const v = videoRef.current;
    if (!v || !v.duration || v.currentTime < 1) return;
    fetch("/api/watch-progress", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file: progressKey, current_time: v.currentTime, duration: v.duration }),
    }).catch(() => {});
    // Helper-library playback streams straight from 127.0.0.1, so it works
    // fully offline — mirror the position into the Helper's own local store
    // too, in case the AnyLoader server fetch above just failed for the same
    // reason. useHelper()'s periodic reconciliation later syncs this back to
    // the server once it's reachable again.
    if (item.helper_path && window.helperClient && window.helperClient.token) {
      window.helperClient.setProgress(progressKey, {
        current_time: v.currentTime,
        duration: v.duration,
        percentage: Math.round((v.currentTime / v.duration) * 10000) / 100,
        last_watched: Date.now() / 1000,
      }).catch(() => {});
    }
  }, [progressKey, item.helper_path]);

  React.useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") { saveProgress(); onClose(); } };
    window.addEventListener("keydown", onKey);
    const interval = setInterval(saveProgress, 5000);

    if (item.file_path) {
      const url = "/api/files/stream?path=" + encodeURIComponent(item.file_path);
      fetch("/api/watch-progress")
        .then(r => r.json())
        .then(data => {
          const p = data.progress && data.progress[item.file_path];
          const v = videoRef.current;
          if (!v) return;
          v.src = url;
          if (_shouldResumeProgress(p)) {
            v.addEventListener("loadedmetadata", () => { v.currentTime = p.current_time; }, { once: true });
          }
          v.play().catch(() => {});
        }).catch(() => {
          const v = videoRef.current;
          if (v) { v.src = url; v.play().catch(() => {}); }
        });
    } else if (item.helper_path) {
      const url = window.helperClient.streamURL(item.helper_path);
      const resumeFromHelper = () => {
        const v = videoRef.current;
        if (!v) return;
        v.src = url;
        window.helperClient.getProgress()
          .then(progress => {
            const p = progress && progress[progressKey];
            if (_shouldResumeProgress(p)) {
              v.addEventListener("loadedmetadata", () => { v.currentTime = p.current_time; }, { once: true });
            }
            v.play().catch(() => {});
          })
          .catch(() => { v.play().catch(() => {}); });
      };
      // The AnyLoader server may be unreachable even though the Helper
      // (127.0.0.1) is — fall back to the Helper's own local progress store
      // so resume still works fully offline.
      fetch("/api/watch-progress")
        .then(r => r.json())
        .then(data => {
          const p = data.progress && data.progress[progressKey];
          const v = videoRef.current;
          if (!v) return;
          v.src = url;
          if (_shouldResumeProgress(p)) {
            v.addEventListener("loadedmetadata", () => { v.currentTime = p.current_time; }, { once: true });
          }
          v.play().catch(() => {});
        }).catch(resumeFromHelper);
    } else if (item.episode_url) {
      const body = { url: item.episode_url, lang: item.lang || "" };
      if (item.all_urls && item.all_urls.length > 1) body.all_urls = item.all_urls;
      if (item.hoster) body.hoster = item.hoster;
      Promise.all([
        fetch("/api/stream-play", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }).then(r => r.json()),
        fetch("/api/watch-progress").then(r => r.json()).catch(() => ({})),
      ])
        .then(([data, progressData]) => {
          if (!data.success) { setResolveError(data.error || "Failed to resolve stream"); setResolving(false); return; }
          setResolving(false);
          const v = videoRef.current;
          if (!v) return;
          const p = progressData.progress && progressData.progress[progressKey];
          const resume = () => { if (_shouldResumeProgress(p)) v.currentTime = p.current_time; };
          if (data.is_hls && window.Hls && window.Hls.isSupported()) {
            const hls = new window.Hls();
            hlsRef.current = hls;
            hls.loadSource(data.url);
            hls.attachMedia(v);
            hls.on(window.Hls.Events.MANIFEST_PARSED, () => { resume(); v.play().catch(() => {}); });
          } else {
            v.src = data.url;
            v.addEventListener("loadedmetadata", resume, { once: true });
            v.play().catch(() => {});
          }
        })
        .catch(err => { setResolveError(err.message); setResolving(false); });
    }

    // Fetch AniSkip timestamps (fire-and-forget; gracefully absent for non-anime).
    // Episode number is parsed from item.ep ("S01E02" → 2).
    const epMatch = item.ep ? item.ep.match(/E(\d+)/i) : null;
    const epNum   = epMatch ? parseInt(epMatch[1], 10) : null;
    if (epNum && item.title) {
      window.api && window.api.aniskip(item.title, epNum)
        .then(data => {
          if (data && (data.op || data.ed))
            skipTimesRef.current = { op: data.op || null, ed: data.ed || null };
        })
        .catch(() => {});
    }

    // Poll every 500 ms to show/hide the skip button at the right moment.
    const skipInterval = setInterval(() => {
      const v     = videoRef.current;
      const times = skipTimesRef.current;
      if (!v || !times || v.paused) { setSkipVisible(null); return; }
      const t = v.currentTime;
      if (times.op && t >= times.op.start && t < times.op.end)       setSkipVisible("op");
      else if (times.ed && t >= times.ed.start && t < times.ed.end)  setSkipVisible("ed");
      else                                                             setSkipVisible(null);
    }, 500);

    return () => {
      clearInterval(interval);
      clearInterval(skipInterval);
      window.removeEventListener("keydown", onKey);
      saveProgress();
      if (hlsRef.current) { hlsRef.current.destroy(); hlsRef.current = null; }
    };
  }, []); // eslint-disable-line

  const handleClose = () => { saveProgress(); onClose(); };

  return (
    <div style={{
      position: "fixed", inset: 0, background: "#000",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 300,
    }}>
      <div style={{
        position: "absolute", top: 0, left: 0, right: 0, zIndex: 1,
        padding: "14px 18px", pointerEvents: "none",
        background: "linear-gradient(to bottom, rgba(0,0,0,0.85), transparent)",
        display: "flex", alignItems: "center", gap: 12,
      }}>
        <button onClick={handleClose} style={{
          background: "rgba(255,255,255,0.1)", border: "1px solid rgba(255,255,255,0.15)",
          color: "rgba(255,255,255,0.9)", cursor: "pointer", pointerEvents: "auto",
          width: 32, height: 32, borderRadius: 6,
          display: "flex", alignItems: "center", justifyContent: "center",
        }}>
          <Icon name="chevron-right" size={16} style={{ transform: "rotate(180deg)" }} />
        </button>
        <span style={{
          fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600,
          color: "rgba(255,255,255,0.9)", letterSpacing: "-0.01em",
          overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", flex: 1,
        }}>{label}</span>
        {item.file_path && (
          <button onClick={() => { setCastOpen(true); if (!castDevices && !castScanning) scanCast(); }} style={{
            background: casting ? "rgba(255,255,255,0.25)" : "rgba(255,255,255,0.1)",
            border: "1px solid rgba(255,255,255,0.15)",
            color: "rgba(255,255,255,0.9)", cursor: "pointer", pointerEvents: "auto",
            width: 32, height: 32, borderRadius: 6,
            display: "flex", alignItems: "center", justifyContent: "center",
          }} title="Cast to device">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M2 16.1A5 5 0 0 1 5.9 20M2 12.05A9 9 0 0 1 9.95 20M2 8V6a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-6M2 20h.01"/>
            </svg>
          </button>
        )}
      </div>

      {/* Cast overlay */}
      {castOpen && (
        <div style={{
          position: "absolute", top: 0, right: 0, bottom: 0, width: 320, zIndex: 10,
          background: "rgba(0,0,0,0.92)", borderLeft: "1px solid rgba(255,255,255,0.1)",
          display: "flex", flexDirection: "column", padding: 20, gap: 16, overflowY: "auto",
        }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600, color: "rgba(255,255,255,0.9)" }}>
              Cast
            </span>
            <button onClick={() => setCastOpen(false)} style={{
              background: "transparent", border: "none", color: "rgba(255,255,255,0.6)", cursor: "pointer", fontSize: 18,
            }}>✕</button>
          </div>

          {casting && castStatus ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: "rgba(255,255,255,0.5)", textTransform: "uppercase", letterSpacing: "0.08em" }}>
                Casting to {castDevice.name}
              </div>
              <div style={{ height: 4, background: "rgba(255,255,255,0.1)", borderRadius: 2, overflow: "hidden" }}>
                <div style={{ height: "100%", background: "rgba(255,255,255,0.7)", borderRadius: 2, width: castStatus.duration ? `${(castStatus.current_time / castStatus.duration) * 100}%` : "0%" }} />
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: "'Geist Mono', monospace", fontSize: 10, color: "rgba(255,255,255,0.4)" }}>
                <span>{_fmtCastTime(castStatus.current_time)}</span>
                <span>{_fmtCastTime(castStatus.duration)}</span>
              </div>
              <div style={{ display: "flex", gap: 8, justifyContent: "center" }}>
                <button onClick={() => castControl("seek", Math.max(0, (castStatus.current_time || 0) - 10))} style={_castCtrlBtn()}>⏪</button>
                <button onClick={() => castControl(castStatus.is_playing ? "pause" : "play")} style={_castCtrlBtn()}>
                  {castStatus.is_playing ? "⏸" : "▶"}
                </button>
                <button onClick={() => castControl("seek", (castStatus.current_time || 0) + 30)} style={_castCtrlBtn()}>⏩</button>
                <button onClick={stopCast} style={{ ..._castCtrlBtn(), color: "rgba(255,100,100,0.9)" }}>⏹</button>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4 }}>
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: "rgba(255,255,255,0.4)" }}>VOL</span>
                <input type="range" min="0" max="100" value={castStatus.volume || 0}
                  onChange={(e) => castControl("volume", parseInt(e.target.value))}
                  style={{ flex: 1, accentColor: "white" }}
                />
              </div>
            </div>
          ) : casting ? (
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: "rgba(255,255,255,0.5)", textAlign: "center", padding: 20 }}>
              Connecting…
            </div>
          ) : (
            <>
              <button onClick={scanCast} disabled={castScanning} style={{
                background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.15)",
                color: "rgba(255,255,255,0.8)", padding: "8px 14px", borderRadius: 6,
                fontFamily: "Geist, sans-serif", fontSize: 12, cursor: castScanning ? "default" : "pointer",
              }}>
                {castScanning ? "Scanning…" : "Scan for devices"}
              </button>
              {castDevices && castDevices.length === 0 && (
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: "rgba(255,255,255,0.4)", textAlign: "center", padding: 12 }}>
                  No devices found
                </div>
              )}
              {castDevices && castDevices.map(d => (
                <button key={d.uuid} onClick={() => startCast(d)} style={{
                  background: "rgba(255,255,255,0.05)", border: "1px solid rgba(255,255,255,0.12)",
                  borderRadius: 8, padding: "12px 14px", cursor: "pointer",
                  display: "flex", alignItems: "center", gap: 10, width: "100%", textAlign: "left",
                }}>
                  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="rgba(255,255,255,0.7)" strokeWidth="1.5">
                    <rect x="2" y="7" width="20" height="15" rx="2" ry="2"/><polyline points="17 2 12 7 7 2"/>
                  </svg>
                  <div>
                    <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, color: "rgba(255,255,255,0.9)" }}>{d.name}</div>
                    <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: "rgba(255,255,255,0.4)" }}>{d.model}</div>
                  </div>
                </button>
              ))}
            </>
          )}
        </div>
      )}

      {(resolving || resolveError) && (
        <div style={{
          position: "absolute", inset: 0, zIndex: 2,
          display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", gap: 14,
        }}>
          {resolving && (
            <>
              <style>{`@keyframes vp-spin { to { transform: rotate(360deg); } }`}</style>
              <div style={{
                width: 32, height: 32, borderRadius: "50%",
                border: "3px solid rgba(255,255,255,0.15)",
                borderTop: "3px solid rgba(255,255,255,0.8)",
                animation: "vp-spin 0.8s linear infinite",
              }} />
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: "rgba(255,255,255,0.45)", letterSpacing: "0.08em", textTransform: "uppercase" }}>
                Resolving stream…
              </div>
            </>
          )}
          {resolveError && (
            <>
              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 14, color: "rgba(255,100,100,0.9)", maxWidth: 340, textAlign: "center" }}>
                {resolveError}
              </div>
              <button onClick={handleClose} style={{
                background: "rgba(255,255,255,0.1)", border: "1px solid rgba(255,255,255,0.2)",
                color: "rgba(255,255,255,0.8)", padding: "8px 18px", borderRadius: 6,
                fontFamily: "Geist, sans-serif", fontSize: 13, cursor: "pointer",
              }}>Close</button>
            </>
          )}
        </div>
      )}

      {/* AniSkip — Skip Intro / Skip Credits button */}
      {skipVisible && (
        <button
          onClick={() => {
            const v     = videoRef.current;
            const times = skipTimesRef.current;
            if (v && times && times[skipVisible]) v.currentTime = times[skipVisible].end;
            setSkipVisible(null);
          }}
          style={{
            position: "absolute", bottom: 76, right: 24, zIndex: 5,
            background: "rgba(0,0,0,0.72)", backdropFilter: "blur(6px)",
            border: "1.5px solid rgba(255,255,255,0.75)",
            color: "#fff", fontFamily: "Geist, sans-serif",
            fontSize: 14, fontWeight: 600, letterSpacing: "0.01em",
            padding: "9px 20px", borderRadius: 6, cursor: "pointer",
            transition: "background 0.15s",
          }}
          onMouseEnter={e => e.currentTarget.style.background = "rgba(255,255,255,0.18)"}
          onMouseLeave={e => e.currentTarget.style.background = "rgba(0,0,0,0.72)"}
        >
          {skipVisible === "op" ? "Skip Intro" : "Skip Credits"}
        </button>
      )}

      <video
        ref={videoRef}
        controls
        style={{ width: "100%", height: "100%", outline: "none", display: resolveError ? "none" : "block" }}
        onPause={saveProgress}
      />
    </div>
  );
}

Object.assign(window, { SAMPLE_TITLES, SAMPLE_QUEUE, SAMPLE_SUBS, STATS, MediaCover, Icon, favourites, notificationsStore, V3VideoPlayer });
