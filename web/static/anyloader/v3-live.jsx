/* v3-live.jsx — wraps the V3 screen components with live API data.
 *
 * Strategy: each Live* wrapper fetches what its screen needs, normalises the
 * payload to match the screen's mock-data shape, mutates the global mock
 * objects in place, and bumps a `key` to force re-render. This keeps the
 * screens themselves untouched and lets them fall back to mock data if the
 * backend isn't reachable.
 *
 * Globals exposed:
 *   LiveV3HomePage, LiveV3SearchResults, LiveV3FileBrowser,
 *   LiveV3Subscriptions, LiveV3Preferences, LiveV3MobileSearch,
 *   LiveV3Queue — all accept a mobile={bool} prop to pick the right screen.
 *
 * Backend endpoints used: see api.jsx.
 */

/* ── normalisers: API → screen shape ─────────────────────────────── */

// Format an epoch-seconds timestamp as a short "in Xh Ym" / "in Xm" countdown,
// or "now" / "—" for past / missing values.
function _fmtCountdown(epochSeconds) {
  if (!epochSeconds) return "—";
  const diff = Math.round(epochSeconds - Date.now() / 1000);
  if (diff <= 0) return "now";
  const mins = Math.round(diff / 60);
  if (mins < 60) return `${mins}m`;
  const hrs = Math.floor(mins / 60);
  const rem = mins % 60;
  return rem ? `${hrs}h ${rem}m` : `${hrs}h`;
}

// pick a stable colour hue from a string so each title looks different
function _hueFromTitle(t) {
  let h = 0;
  const s = t || "";
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h % 360;
}

function _toItem(raw, kind) {
  if (!raw) return null;
  let cover = raw.cover || "";
  // Upgrade low-res TMDB thumbnails (w92) to a display-quality size (w500)
  if (cover && cover.includes("image.tmdb.org")) {
    cover = cover.replace(/\/w\d+\//, "/w500/");
  }
  return {
    id:      raw.url || raw.id || raw.title,
    title:   raw.title || "Untitled",
    url:     raw.url || raw.series_url || "",
    site:    raw.site || "",
    year:    raw.year || "",
    cover,
    meta:    raw.year ? `${kind === "movie" ? "Film" : "TV"} · ${raw.year}` : (kind === "movie" ? "Film" : "TV"),
    hue:     _hueFromTitle(raw.title),
    kind,
    langs:   raw.langs || raw.languages || ["de-dub", "en-sub", "de-sub"],
    hosters: raw.hosters || [],
    match:   raw.match ?? 1,
    sources: raw.sources || [],
  };
}

// Last minute of an episode/movie counts as the credits — treat it as fully
// watched so it drops out of "Continue watching" instead of lingering at ~99%.
function _isInCredits(p) {
  return !!(p.duration && (p.duration - p.current_time) <= 60);
}

function _isInProgress(p) {
  return !!p && p.percentage > 1 && !_isInCredits(p);
}

// Group key for "one entry per series": the folder name right after
// ".../Series/" in the stored path. Anything else (movies, loose files)
// gets its own entry keyed by its file path.
function _continueWatchingGroup(file) {
  const parts = file.split(/[\\/]/);
  const idx = parts.findIndex(p => p.toLowerCase() === "series");
  if (idx >= 0 && idx + 1 < parts.length) {
    return { key: `series:${parts[idx + 1]}`, title: parts[idx + 1], kind: "series" };
  }
  return { key: `file:${file}`, title: null, kind: "movie" };
}

function _toContinueWatching(progressMap) {
  // progressMap: { "/abs/path/file.mp4": { current_time, duration, percentage, last_watched } }
  if (!progressMap) return null;

  // Keep only the most recently watched entry per series (movies are their own group).
  const groups = new Map();
  for (const [file, p] of Object.entries(progressMap)) {
    if (!_isInProgress(p)) continue;
    const { key, title, kind } = _continueWatchingGroup(file);
    const existing = groups.get(key);
    if (!existing || (p.last_watched || 0) > (existing.p.last_watched || 0)) {
      groups.set(key, { file, p, title, kind });
    }
  }

  return [...groups.values()]
    .sort((a, b) => (b.p.last_watched || 0) - (a.p.last_watched || 0))
    .slice(0, 4)
    .map(({ file, p, title, kind }) => {
      const name = file.split(/[\\/]/).pop().replace(/\.[a-z0-9]+$/i, "");
      // Try to extract SxxExx
      const m = name.match(/S(\d+)E(\d+)/i);
      const left = Math.max(0, Math.round((p.duration - p.current_time) / 60));
      const sub = m ? `S${+m[1]} · E${+m[2]} · ${left} min left` : `${left} min left`;
      const displayTitle = title || name.replace(/[._]/g, " ").trim();
      return {
        id: file,
        title: displayTitle,
        sub,
        epLabel: m ? `S${String(+m[1]).padStart(2, "0")}E${String(+m[2]).padStart(2, "0")}` : "",
        progress: p.percentage / 100,
        kind,
        hue: _hueFromTitle(displayTitle),
        file_path: file,
      };
    });
}

/* ── shared loader hook ──────────────────────────────────────────── */

function useLiveData(fetcher, applyToGlobals, deps = []) {
  const [tick, setTick] = React.useState(0);
  const [status, setStatus] = React.useState({ loading: true, error: null });

  React.useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await fetcher();
        if (cancelled) return;
        applyToGlobals(data);
        setStatus({ loading: false, error: null });
        setTick(t => t + 1);
      } catch (err) {
        if (cancelled) return;
        console.warn("[live]", err.message);
        setStatus({ loading: false, error: err.message });
      }
    })();
    return () => { cancelled = true; };
  }, deps); // eslint-disable-line

  return { tick, ...status };
}

/* ── Live wrappers ───────────────────────────────────────────────── */

function LiveV3HomePage({ mobile = false, ...props }) {
  const live = useLiveData(
    () => Promise.all([
      api.popularAniworld().catch(() => ({ popular: [], new: [] })),
      api.popularSto().catch(() => ({ popular: [], new: [] })),
      api.popularMovie4k().catch(() => ({ popular: [], new: [] })),
      api.mediaStats().catch(() => null),
      api.watchProgress().catch(() => ({})),
      api.subscriptions().catch(() => ({ subscriptions: [] })),
    ]),
    ([aw, sto, m4k, stats, wp, subsData]) => {
      if (aw.popular?.length)  window.SAMPLE_TITLES.anime  = aw.popular.slice(0, 30).map(x => _toItem(x, "anime"));
      if (sto.popular?.length) window.SAMPLE_TITLES.series = sto.popular.slice(0, 30).map(x => _toItem(x, "series"));
      if (m4k.popular?.length) window.SAMPLE_TITLES.movies = m4k.popular.slice(0, 30).map(x => _toItem(x, "movie"));
      if (stats) {
        window.STATS.series   = stats.series   ?? window.STATS.series;
        window.STATS.episodes = stats.episodes ?? window.STATS.episodes;
        window.STATS.size     = stats.size     ?? window.STATS.size;
      }
      window.STATS.subscriptions = (subsData?.subscriptions || []).length;
      const cw = _toContinueWatching(wp);
      if (cw && cw.length) window.SAMPLE_TITLES.continueWatching = cw;
    }
  );
  const Screen = mobile ? V3MobileHomePage : V3HomePage;
  return (
    <React.Fragment>
      <Screen key={live.tick} {...props} />
      {live.loading && <LiveBadge label="Loading library…" />}
      {live.error   && <LiveBadge label="Mock data (backend offline)" tone="warn" />}
    </React.Fragment>
  );
}

/* ── Search result deduplication ────────────────────────────────── */

function _normTitle(title) {
  let t = (title || "").toLowerCase();
  t = t.replace(/\s*[\[(]\d{4}[\])]\s*/g, " ");           // remove (2013) / [2013]
  t = t.replace(/\b(film|serie|series|staffel|tv)\b/g, ""); // media-type suffixes
  t = t.replace(/[^a-z0-9\s]/g, "");                       // strip punctuation & umlauts
  t = t.replace(/\s+/g, " ").trim();
  return t;
}

function _dedupeResults(items) {
  const seen = new Map();
  for (const item of items) {
    const key = _normTitle(item.title);
    if (!key) continue;
    if (!seen.has(key)) {
      seen.set(key, { ...item, _sites: item.site ? [item.site] : [] });
    } else {
      const ex = seen.get(key);
      if (item.site && !ex._sites.includes(item.site)) {
        ex._sites.push(item.site);
        ex.site = ex._sites.join(", ");
      }
      // Merge sources lists so all_urls covers every provider found client-side too
      if (item.sources && item.sources.length) {
        const existingUrls = new Set((ex.sources || []).map(s => s.url));
        for (const s of item.sources) {
          if (!existingUrls.has(s.url)) {
            ex.sources = [...(ex.sources || []), s];
            existingUrls.add(s.url);
          }
        }
      }
      if (!ex.cover && item.cover) ex.cover = item.cover;
      if (!ex.year  && item.year)  ex.year  = item.year;
    }
  }
  return [...seen.values()].map(({ _sites, ...item }) => item);
}

let _cachedProviders = null;
async function _getProviders() {
  if (_cachedProviders) return _cachedProviders;
  try {
    const p = await api.providers();
    _cachedProviders = p && p.length ? p : ["aniworld.to", "s.to", "movie4k.sx"];
  } catch {
    _cachedProviders = ["aniworld.to", "s.to", "movie4k.sx"];
  }
  return _cachedProviders;
}

function LiveV3SearchResults({ query, ...props }) {
  // [{ site, done, count, error }]
  const [siteProgress, setSiteProgress] = React.useState([]);
  const [loading, setLoading] = React.useState(true);
  const [resultKey, setResultKey] = React.useState(0);

  React.useEffect(() => {
    if (!query) return;
    let cancelled = false;

    setLoading(true);
    setSiteProgress([]);
    window.SEARCH_RESULTS = [];

    _getProviders().then(allSites => {
      if (cancelled) return;
      const sites = allSites.filter(_providerEnabled);
      setSiteProgress(sites.map(s => ({ site: s, done: false, count: 0, error: false })));

      const allItems = [];
      const promises = sites.map(site =>
        api.search(query, [site])
          .then(rs => {
            if (cancelled) return;
            const items = (rs || []).map((r, i) => {
              const item = _toItem(r, r.type || "series");
              item.id = item.id || `live-${site}-${i}`;
              if (r.sources && r.sources.length) {
                item.site = r.sources.map(s => s.site).join(", ");
                item.sources = r.sources;
              }
              return item;
            });
            allItems.push(...items);
            setSiteProgress(prev =>
              prev.map(p => p.site === site ? { ...p, done: true, count: items.length } : p)
            );
          })
          .catch(() => {
            if (cancelled) return;
            setSiteProgress(prev =>
              prev.map(p => p.site === site ? { ...p, done: true, count: 0, error: true } : p)
            );
          })
      );

      Promise.all(promises).then(() => {
        if (cancelled) return;
        window.SEARCH_RESULTS = _dedupeResults(allItems);
        setLoading(false);
        setResultKey(k => k + 1);
      });
    });

    return () => { cancelled = true; };
  }, [query]);

  if (loading) {
    const searched = siteProgress.filter(p => p.done).length;
    const total = siteProgress.length;
    return (
      <div style={{
        width: "100%", height: "100%", background: v3.bg, color: v3.text,
        fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
        overflow: "hidden",
      }}>
        <V3Nav active="home" query={query} onNavigate={props.onNavigate} onSearch={props.onSearch} />
        <div style={{
          flex: 1, display: "flex", flexDirection: "column",
          alignItems: "center", justifyContent: "center", gap: 20,
        }}>
          <style>{`@keyframes v3spin { to { transform: rotate(360deg); } }`}</style>
          <div style={{
            width: 32, height: 32, borderRadius: "50%",
            border: `3px solid ${v3.border}`,
            borderTop: `3px solid ${v3.active}`,
            animation: "v3spin 0.8s linear infinite",
          }} />
          <div style={{
            fontFamily: "'Geist Mono', monospace", fontSize: 11,
            color: v3.textDim, letterSpacing: "0.05em", textTransform: "uppercase",
          }}>
            {total > 0 ? `Searched ${searched} / ${total} sites` : `Searching…`}
          </div>
          {siteProgress.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 220 }}>
              {siteProgress.map(p => (
                <div key={p.site} style={{
                  display: "flex", alignItems: "center", gap: 10,
                  fontFamily: "'Geist Mono', monospace", fontSize: 11,
                  color: p.done ? v3.textDim : v3.textMute,
                  transition: "color 0.2s",
                }}>
                  <span style={{
                    width: 5, height: 5, borderRadius: "50%", flexShrink: 0,
                    background: p.done ? (p.error ? "oklch(0.65 0.16 30)" : v3.active) : v3.border,
                    transition: "background 0.2s",
                  }} />
                  <span style={{ flex: 1 }}>{p.site}</span>
                  {p.done && !p.error && (
                    <span style={{ color: v3.textMute }}>{p.count} result{p.count !== 1 ? "s" : ""}</span>
                  )}
                  {p.done && p.error && (
                    <span style={{ color: "oklch(0.65 0.16 30)" }}>error</span>
                  )}
                  {!p.done && (
                    <span style={{ color: v3.border }}>—</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return <V3SearchResults key={`${query}-${resultKey}`} query={query} {...props} />;
}

function LiveV3FileBrowser({ mobile = false, ...props }) {
  const live = useLiveData(
    () => api.files(),
    data => {
      if (data.series?.length) {
        window.LIBRARY.series = data.series.map((s, i) => ({
          id: s.path || `live-s-${i}`,
          path: s.path,
          title: s.name,
          cover: s.local_cover || s.cover || "",
          episodes: s.video_count || 0,
          size: s.size ? `${(s.size / 1e9).toFixed(1)} GB` : "—",
          hue: _hueFromTitle(s.name),
          kind: "series",
          modified: s.modified || "—",
          series_url: s.series_url || "",
          url: s.series_url || "",
          site: s.site || "",
          cachedEpisodes: s.cached_episodes || null,
        }));
      }
      if (data.movies?.length) {
        window.LIBRARY.movies = data.movies.map((m, i) => ({
          id: m.path || `live-m-${i}`,
          title: m.name.replace(/\.[a-z0-9]+$/i, ""),
          cover: m.local_cover || m.cover || "",
          size: m.size ? `${(m.size / 1e9).toFixed(1)} GB` : "—",
          hue: _hueFromTitle(m.name),
          duration: m.duration || "—",
          modified: m.modified || "—",
        }));
      }
    }
  );
  const Screen = mobile ? V3MobileLibrary : V3FileBrowser;
  return (
    <React.Fragment>
      <Screen key={live.tick} {...props} />
      {live.loading && <LiveBadge label="Loading files…" />}
      {live.error   && <LiveBadge label="Mock data (backend offline)" tone="warn" />}
    </React.Fragment>
  );
}

function LiveV3Subscriptions({ mobile = false, ...props }) {
  const live = useLiveData(
    () => api.subscriptions(),
    data => {
      const subs = data.subscriptions || [];
      window.NEXT_CHECK_AT = data.next_check_at || null;
      if (data.check_interval) {
        PREFS.subscriptions = { ...PREFS.subscriptions, checkInterval: data.check_interval };
      }
      if (subs.length) {
        window.SUBSCRIPTIONS = subs.map(s => {
          let lastChecked = "Never";
          if (s.last_checked) {
            try {
              const d = new Date(typeof s.last_checked === "number" ? s.last_checked * 1000 : s.last_checked);
              lastChecked = d.toLocaleDateString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
            } catch (_) {}
          }
          return {
            id: s.id,
            title: s.title,
            site: s.site || "",
            cover: s.cover || "",
            hue: _hueFromTitle(s.title),
            kind: s.type || s.kind || "series",
            auto: !!s.auto_download,
            notify: !!s.notify,
            lastChecked,
            latest: `${s.last_episode_count || 0} eps tracked`,
            missed: 0,
            series_url: s.series_url || s.url || "",
            langs: s.langs || s.languages || ["de-dub", "en-sub", "de-sub"],
            hosters: s.hosters || [],
            year: s.year || "",
            cachedEpisodes: s.cached_episodes || null,
          };
        });
      }
    }
  );
  const Screen = mobile ? V3MobileSubs : V3Subscriptions;
  return (
    <React.Fragment>
      <Screen key={live.tick} {...props} />
      {live.loading && <LiveBadge label="Loading subscriptions…" />}
      {live.error   && <LiveBadge label="Mock data (backend offline)" tone="warn" />}
    </React.Fragment>
  );
}

function LiveV3Preferences({ mobile = false, ...props }) {
  const live = useLiveData(
    () => api.getPreferences(),
    p => {
      if (!p) return;
      window.PREFS.general.downloadPath = p.download_dir || window.PREFS.general.downloadPath;
      window.PREFS.general.animations   = !!p.animations_enabled;
      window.PREFS.downloads.chunks     = p.chunks ?? window.PREFS.downloads.chunks;
      window.PREFS.downloads.defaultLang = p.default_language || window.PREFS.downloads.defaultLang;
      window.PREFS.downloads.preferredHoster = p.preferred_hoster || window.PREFS.downloads.preferredHoster;
      window.PREFS.appearance.theme = p.theme || window.PREFS.appearance.theme;
      window.PREFS.appearance.density = p.density || window.PREFS.appearance.density;
      window.PREFS.appearance.accent  = p.accent  || window.PREFS.appearance.accent;
      if (p.check_interval) {
        window.PREFS.subscriptions = { ...window.PREFS.subscriptions, checkInterval: p.check_interval };
      }
      if (p.providers && typeof p.providers === "object") {
        window.PREFS.providers = { ...window.PREFS.providers, ...p.providers };
      }
    }
  );

  const [providers, setProviders] = React.useState(null);
  React.useEffect(() => {
    let cancelled = false;
    if (window.api?.providers) {
      window.api.providers()
        .then(list => { if (!cancelled) setProviders(list || []); })
        .catch(err => { if (!cancelled) { console.warn("[live] providers:", err.message); setProviders(null); } });
    }
    return () => { cancelled = true; };
  }, []);

  const Screen = mobile ? V3MobilePrefs : V3Preferences;
  return (
    <React.Fragment>
      <Screen key={live.tick} liveProviders={providers} {...props} />
      {live.loading && <LiveBadge label="Loading preferences…" />}
      {live.error   && <LiveBadge label="Mock data (backend offline)" tone="warn" />}
    </React.Fragment>
  );
}

/* Mobile search still has its own loading UI — kept separate */

function LiveV3MobileSearch({ query, ...props }) {
  const [siteProgress, setSiteProgress] = React.useState([]);
  const [loading, setLoading] = React.useState(false);
  const [liveResults, setLiveResults] = React.useState(null);

  React.useEffect(() => {
    if (!query || !query.trim()) return;
    let cancelled = false;

    setLoading(true);
    setSiteProgress([]);
    setLiveResults([]);

    _getProviders().then(allSites => {
      if (cancelled) return;
      const sites = allSites.filter(_providerEnabled);
      setSiteProgress(sites.map(s => ({ site: s, done: false, count: 0, error: false })));

      const allItems = [];
      const promises = sites.map(site =>
        api.search(query, [site])
          .then(rs => {
            if (cancelled) return;
            const items = (rs || []).map((r, i) => {
              const it = _toItem(r, r.type || "series");
              it.id = it.id || `live-${site}-${i}`;
              if (r.sources && r.sources.length) {
                it.site = r.sources.map(s => s.site).join(", ");
                it.sources = r.sources;
              }
              return it;
            });
            allItems.push(...items);
            setSiteProgress(prev =>
              prev.map(p => p.site === site ? { ...p, done: true, count: items.length } : p)
            );
          })
          .catch(() => {
            if (cancelled) return;
            setSiteProgress(prev =>
              prev.map(p => p.site === site ? { ...p, done: true, count: 0, error: true } : p)
            );
          })
      );

      Promise.all(promises).then(() => {
        if (cancelled) return;
        const deduped = _dedupeResults(allItems);
        if (deduped.length) window.SEARCH_RESULTS = deduped;
        setLiveResults(deduped.length ? deduped : null);
        setLoading(false);
      });
    });

    return () => { cancelled = true; };
  }, [query]);

  if (loading) {
    const searched = siteProgress.filter(p => p.done).length;
    const total = siteProgress.length;
    return (
      <div style={{
        width: "100%", height: "100%", background: v3.bg, color: v3.text,
        fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
        overflow: "hidden", position: "relative",
      }}>
        <StatusBar color={v3.text} />
        <div style={{ padding: "4px 12px 12px", flexShrink: 0, display: "flex", alignItems: "center", gap: 8 }}>
          <button onClick={() => props.onNavigate && props.onNavigate("home")} style={{
            background: "transparent", border: "none", color: v3.textDim, padding: 6, cursor: "pointer",
          }}>
            <Icon name="chevron-right" size={18} style={{ transform: "rotate(180deg)" }} />
          </button>
          <div style={{
            flex: 1, display: "flex", alignItems: "center", gap: 9,
            background: v3.bgRaised, border: `1px solid ${v3.border}`, borderRadius: 10, padding: "9px 12px",
          }}>
            <Icon name="search" size={14} style={{ color: v3.textMute }} />
            <span style={{ flex: 1, color: v3.textDim, fontFamily: "Geist, sans-serif", fontSize: 14 }}>{query}</span>
          </div>
        </div>
        <div style={{
          flex: 1, display: "flex", flexDirection: "column",
          alignItems: "center", justifyContent: "center", gap: 20,
        }}>
          <style>{`@keyframes v3spin { to { transform: rotate(360deg); } }`}</style>
          <div style={{
            width: 28, height: 28, borderRadius: "50%",
            border: `3px solid ${v3.border}`,
            borderTop: `3px solid ${v3.active}`,
            animation: "v3spin 0.8s linear infinite",
          }} />
          <div style={{
            fontFamily: "'Geist Mono', monospace", fontSize: 10,
            color: v3.textDim, letterSpacing: "0.05em", textTransform: "uppercase",
          }}>
            {total > 0 ? `Searched ${searched} / ${total} sites` : `Searching…`}
          </div>
          {siteProgress.length > 0 && (
            <div style={{ display: "flex", flexDirection: "column", gap: 8, minWidth: 200 }}>
              {siteProgress.map(p => (
                <div key={p.site} style={{
                  display: "flex", alignItems: "center", gap: 10,
                  fontFamily: "'Geist Mono', monospace", fontSize: 10,
                  color: p.done ? v3.textDim : v3.textMute,
                  transition: "color 0.2s",
                }}>
                  <span style={{
                    width: 5, height: 5, borderRadius: "50%", flexShrink: 0,
                    background: p.done ? (p.error ? "oklch(0.65 0.16 30)" : v3.active) : v3.border,
                    transition: "background 0.2s",
                  }} />
                  <span style={{ flex: 1 }}>{p.site}</span>
                  {p.done && !p.error && (
                    <span style={{ color: v3.textMute }}>{p.count} result{p.count !== 1 ? "s" : ""}</span>
                  )}
                  {p.done && p.error && (
                    <span style={{ color: "oklch(0.65 0.16 30)" }}>error</span>
                  )}
                  {!p.done && (
                    <span style={{ color: v3.border }}>—</span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return <V3MobileSearch query={query} liveResults={liveResults} {...props} />;
}


/* ── Live queue wrappers ─────────────────────────────────────────── */

const _PENDING_STATUSES = new Set(["pending", "fetching_links", "resolving", "extracting", "queued"]);

function _normalizeStatus(s) {
  if (_PENDING_STATUSES.has(s)) return "queued";
  if (s === "completed") return "complete";
  if (s === "cancelled") return "error";
  if (s === "converting") return "downloading";
  return s || "queued"; // "downloading" and "error" pass through
}

function _normalizeQueueItem(item) {
  return {
    id:        item.id || item.task_id || String(Date.now() + Math.random()),
    title:     item.title || item.anime_title || "Unknown",
    ep:        item.episode ? `S${String(item.season || 1).padStart(2,"0")}E${String(item.episode).padStart(2,"0")}` : "—",
    kind:      item.kind || (item.episode ? "series" : "movie"),
    status:    _normalizeStatus(item.status),
    stage:     item.status,
    pct:       item.progress || item.pct || 0,
    speed:     item.speed ? `${item.speed} MB/s` : "—",
    eta:       item.eta || "—",
    size:      item.size || "—",
    error:     item.error || "",
    hue:       _hueFromTitle(item.title || item.anime_title || ""),
    file_path: item.file_path || null,
    is_direct: !!item.is_direct,
    ready:     !!item.ready,
  };
}

function _startQueuePoll(setItems) {
  let cancelled = false;
  const poll = async () => {
    try {
      const data = await api.queueStatus();
      if (cancelled) return;
      // Backend returns { active: [...], completed: [...] } — combine both
      let raw = [];
      if (Array.isArray(data)) {
        raw = data;
      } else if (data && typeof data === "object") {
        raw = [...(data.active || []), ...(data.completed || [])];
      }
      const normalized = raw.map(_normalizeQueueItem);
      window.SAMPLE_QUEUE = normalized;
      setItems(normalized);
    } catch (err) {
      if (!cancelled) console.warn("[live] queue:", err.message);
    }
  };
  poll();
  const id = setInterval(poll, 2000);
  return () => { cancelled = true; clearInterval(id); };
}

/* ── Helper queue (downloads sent to the paired AnyLoader Helper) ────── */

function _formatHelperSpeed(bps) {
  if (!bps) return "—";
  return `${(bps / 1e6).toFixed(1)} MB/s`;
}

function _formatHelperEta(seconds) {
  if (seconds == null) return "—";
  if (seconds < 60) return `${seconds}s`;
  return `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

function _formatHelperSize(bytes) {
  if (!bytes) return "—";
  return `${(bytes / 1e9).toFixed(1)} GB`;
}

// Maps GET /api/v1/downloads active/completed entries (HELPER_CONCEPT.md §5)
// to the same row shape _normalizeQueueItem produces, prefixing the id so it
// never collides with a server-side queue id, and tagging the item so the
// queue UI can route cancel/restart to the Helper instead of the server.
function _normalizeHelperItem(item) {
  return {
    id:        `helper:${item.id}`,
    helperId:  item.id,
    helper:    true,
    title:     item.title || "Unknown",
    ep:        item.episode || "—",
    kind:      item.episode ? "series" : "movie",
    status:    _normalizeStatus(item.status),
    stage:     item.status,
    pct:       Math.round(item.progress || 0),
    speed:     _formatHelperSpeed(item.speed_bps),
    eta:       _formatHelperEta(item.eta_seconds),
    size:      _formatHelperSize(item.size_bytes),
    error:     item.error || "",
    hue:       _hueFromTitle(item.title || ""),
    file_path: null,
    is_direct: false,
    ready:     false,
  };
}

function _startHelperQueuePoll(setItems) {
  let cancelled = false;
  const poll = async () => {
    const client = window.helperClient;
    if (!client?.port || !client?.token) {
      if (!cancelled) setItems([]);
      return;
    }
    try {
      const data = await client.listDownloads();
      if (cancelled) return;
      const raw = [...(data?.active || []), ...(data?.completed || [])];
      setItems(raw.map(_normalizeHelperItem));
    } catch (err) {
      if (!cancelled) console.warn("[live] helper queue:", err.message);
    }
  };
  poll();
  const id = setInterval(poll, 2000);
  return () => { cancelled = true; clearInterval(id); };
}

function LiveV3Queue({ mobile = false, onClose = () => {} }) {
  const [items, setItems] = React.useState(window.SAMPLE_QUEUE || []);
  const [helperItems, setHelperItems] = React.useState([]);
  React.useEffect(() => _startQueuePoll(setItems), []);
  React.useEffect(() => _startHelperQueuePoll(setHelperItems), []);
  const combined = [...helperItems, ...items];
  return mobile
    ? <V3MobileQueueSheet onClose={onClose} items={combined} />
    : <V3QueueModal       onClose={onClose} items={combined} />;
}

/* ── Tiny corner badge that appears while loading or on error ────── */
function LiveBadge({ label, tone = "info" }) {
  const tones = {
    info: { bg: "rgba(20,20,20,0.7)",  fg: "rgba(255,255,255,0.7)", dot: "oklch(0.78 0.16 142)" },
    warn: { bg: "rgba(80,40,20,0.7)",  fg: "rgba(255,200,120,0.8)", dot: "oklch(0.72 0.16 60)" },
  };
  const t = tones[tone] || tones.info;
  return (
    <div style={{
      position: "absolute", bottom: 12, right: 12, zIndex: 200,
      background: t.bg, border: `1px solid rgba(255,255,255,0.08)`,
      borderRadius: 999, padding: "5px 12px 5px 10px",
      fontFamily: "'Geist Mono', monospace", fontSize: 10, color: t.fg,
      letterSpacing: "0.04em", textTransform: "uppercase",
      display: "flex", alignItems: "center", gap: 8,
      backdropFilter: "blur(10px)", pointerEvents: "none",
    }}>
      <span style={{
        width: 6, height: 6, borderRadius: "50%", background: t.dot,
        animation: tone === "info" ? "live-pulse 1.4s infinite" : "none",
      }} />
      {label}
      <style>{`@keyframes live-pulse { 0%,100%{opacity:1} 50%{opacity:.4} }`}</style>
    </div>
  );
}

/* ── Imperative action helpers (real API writes) ─────────────────── */

const liveActions = {
  /** Kick off downloads. Pass episode list + title + lang + optional series URL. Returns ids[] */
  async startDownload(episodes, animeTitle, language, seriesUrl, site, cover) {
    return await api.download(episodes, animeTitle, language, seriesUrl, site, cover);
  },
  /** Add a subscription. Returns the created sub or throws. */
  async subscribe(seriesUrl, title, opts = {}) {
    return await api.addSubscription({
      series_url: seriesUrl,
      title,
      notify: opts.notify ?? true,
      auto_download: opts.auto_download ?? false,
      language: opts.language || "German Sub",
      cover: opts.cover || "",
      site: opts.site || "",
    });
  },
  async savePref(key, value) {
    return await api.savePreferences({ [key]: value });
  },
  async cancelDownload(id)  { return await api.cancelDownload(id); },
  async restartDownload(id) { return await api.restartDownload(id); },
};

Object.assign(window, {
  LiveV3HomePage, LiveV3SearchResults, LiveV3FileBrowser, LiveV3Subscriptions, LiveV3Preferences,
  LiveV3MobileSearch,
  LiveV3Queue,
  LiveBadge, liveActions,
});
