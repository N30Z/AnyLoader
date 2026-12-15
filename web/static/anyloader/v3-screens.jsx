/* V3 screens (part 1): shared nav shell + search results + download modal.
   Uses the v3 token object from v3-editorial-hero.jsx (classic-script scope).
*/

/* Sample data ---------------------------------------------------- */
const SEARCH_RESULTS = [];

const SAMPLE_SEASONS = [];

/* ---------------------------------------------------------------- */
/* Shared nav shell — used on every page                            */
/* ---------------------------------------------------------------- */
function V3Nav({ active = "home", query = "", onNavigate = () => {}, onSearch = () => {} }) {
  const isServerMode = !!window.SERVER_MODE;
  const currentUser  = window.CURRENT_USER || null;
  const [version, setVersion] = React.useState(null);
  React.useEffect(() => {
    window.api?.info?.().then(d => { if (d?.version) setVersion(d.version); }).catch(() => {});
  }, []);

  const handleLogout = async () => {
    try { await window.api?.logout(); } catch (_) {}
    window.location.href = "/login";
  };

  const navItems = [
    { l: "Home",          k: "home" },
    { l: "Library",       k: "files" },
    { l: "Subscriptions", k: "subs" },
  ];

  return (
    <div style={{
      display: "flex", alignItems: "center", padding: "18px 56px", gap: 32, flexShrink: 0,
    }}>
      <button onClick={() => onNavigate("home")} style={{
        background: "none", border: "none", padding: 0, cursor: "pointer", color: v3.text,
        display: "flex", alignItems: "baseline", gap: 10,
      }}>
        <span style={{ fontFamily: "Geist, sans-serif", fontWeight: 700, fontSize: 18, letterSpacing: "-0.025em" }}>
          AnyLoader
        </span>
        {isServerMode
          ? <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute, letterSpacing: "0.06em", background: "oklch(0.22 0.01 270)", border: "1px solid oklch(0.28 0.01 270)", padding: "1px 5px", borderRadius: 4 }}>SERVER</span>
          : <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, letterSpacing: "0.04em" }}>{version ? `v${version}` : ""}</span>
        }
      </button>

      <div style={{ display: "flex", gap: 22 }}>
        {navItems.map(n => {
          const isActive = n.k === active;
          return (
            <button key={n.l} onClick={() => onNavigate(n.k)} style={{
              background: "none", border: "none", padding: "6px 0",
              fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: isActive ? 600 : 400,
              color: isActive ? v3.text : v3.textDim,
              borderBottom: isActive ? `1px solid ${v3.text}` : "1px solid transparent",
              cursor: "pointer",
            }}>{n.l}</button>
          );
        })}
      </div>

      <div style={{ flex: 1 }}></div>

      <div style={{
        display: "flex", alignItems: "center", gap: 10, width: 360,
        background: v3.bgRaised, border: `1px solid ${v3.border}`, borderRadius: 999, padding: "8px 16px",
      }}>
        <Icon name="search" size={13} style={{ color: v3.textMute }} />
        <input
          defaultValue={query}
          placeholder="Search or paste a URL…"
          onKeyDown={e => { if (e.key === "Enter") onSearch(e.target.value); }}
          style={{ flex: 1, background: "transparent", border: "none", outline: "none", color: v3.text, fontFamily: "Geist, sans-serif", fontSize: 12.5 }}
        />
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute }}>⌘K</span>
      </div>

      <HelperStatusBadge />
      <NotificationBellButton size={15} />
      <a href="https://discord.gg/5FvATPsPSa" target="_blank" rel="noopener noreferrer" title="Report a bug on Discord" style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6, display: "flex", alignItems: "center", textDecoration: "none" }}>
        <Icon name="bug" size={15} />
      </a>
      <button onClick={() => onNavigate("prefs")} style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6 }}>
        <Icon name="settings" size={15} />
      </button>

      {isServerMode && currentUser && (
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginLeft: 4 }}>
          <div style={{
            fontFamily: "'Geist Mono', monospace", fontSize: 11,
            color: v3.textDim,
            background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`,
            borderRadius: 6, padding: "5px 10px",
          }}>{currentUser}</div>
          <button onClick={handleLogout} title="Sign out" style={{
            background: "transparent", border: `1px solid ${v3.borderSoft}`,
            borderRadius: 6, padding: "5px 8px", cursor: "pointer", color: v3.textDim,
            display: "flex", alignItems: "center",
          }}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
              <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
              <polyline points="16 17 21 12 16 7" />
              <line x1="21" y1="12" x2="9" y2="12" />
            </svg>
          </button>
        </div>
      )}
    </div>
  );
}

/* Subtle reusable bottom queue pill — polls SAMPLE_QUEUE for live counts */
function V3QueuePillFloating({ onClick }) {
  const [queue, setQueue] = React.useState(window.SAMPLE_QUEUE || []);
  React.useEffect(() => {
    const id = setInterval(() => setQueue([...(window.SAMPLE_QUEUE || [])]), 1500);
    return () => clearInterval(id);
  }, []);

  const active = queue.filter(q => q.status === "downloading");
  const queued = queue.filter(q => q.status === "queued");
  const totalPct = active.length ? Math.round(active.reduce((a, q) => a + (q.pct || 0), 0) / active.length) : 0;
  const totalSpeed = active.reduce((a, q) => {
    const m = String(q.speed || "").match(/([\d.]+)/);
    return a + (m ? parseFloat(m[1]) : 0);
  }, 0);

  if (queue.length === 0) return (
    <div onClick={onClick} style={{
      position: "absolute", left: "50%", bottom: 28, transform: "translateX(-50%)",
      background: v3.bgRaised, border: `1px solid ${v3.border}`,
      borderRadius: 999, padding: "10px 18px",
      display: "flex", alignItems: "center", gap: 10,
      boxShadow: "0 12px 40px rgba(0,0,0,0.4)",
      backdropFilter: "blur(20px)", zIndex: 10, cursor: "pointer",
    }}>
      <Icon name="download" size={13} style={{ color: v3.textDim }} />
      <span style={{ fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textDim }}>Open queue</span>
      <Icon name="chevron-up" size={11} style={{ color: v3.textMute }} />
    </div>
  );

  return (
    <div onClick={onClick} style={{
      position: "absolute", left: "50%", bottom: 28, transform: "translateX(-50%)",
      background: v3.bgRaised, border: `1px solid ${v3.border}`,
      borderRadius: 999, padding: "10px 8px 10px 18px",
      display: "flex", alignItems: "center", gap: 14,
      boxShadow: "0 12px 40px rgba(0,0,0,0.4)",
      backdropFilter: "blur(20px)",
      minWidth: 460, zIndex: 10, cursor: "pointer",
    }}>
      <div style={{ position: "relative", width: 22, height: 22 }}>
        <svg width="22" height="22" viewBox="0 0 22 22">
          <circle cx="11" cy="11" r="9" fill="none" stroke={v3.borderSoft} strokeWidth="2" />
          <circle cx="11" cy="11" r="9" fill="none" stroke={v3.active} strokeWidth="2"
            strokeDasharray={`${(totalPct/100) * 56.5} 56.5`} strokeLinecap="round"
            transform="rotate(-90 11 11)" />
        </svg>
        <div style={{
          position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
          fontFamily: "'Geist Mono', monospace", fontSize: 8, color: v3.text, fontWeight: 600,
        }}>{totalPct}</div>
      </div>
      <div style={{ display: "flex", alignItems: "baseline", gap: 8, flex: 1 }}>
        <span style={{ fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600, color: v3.text }}>
          {active.length > 0 ? `Downloading ${active.length} episode${active.length !== 1 ? "s" : ""}` : `${queued.length} queued`}
        </span>
        {active.length > 0 && (
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textDim }}>
            · {queued.length} queued{totalSpeed > 0 ? ` · ${totalSpeed.toFixed(1)} MB/s` : ""}
          </span>
        )}
      </div>
      <div style={{ display: "flex", gap: 4 }}>
        <button style={{ background: v3.text, color: v3.bg, border: "none", padding: "0 14px", height: 30, borderRadius: 999, cursor: "pointer", fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 600, display: "flex", alignItems: "center", gap: 5 }}>
          Open queue <Icon name="chevron-up" size={11} />
        </button>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Search results screen                                            */
/* ---------------------------------------------------------------- */
function V3SearchResultCard({ item, onOpen }) {
  return (
    <div onClick={() => onOpen && onOpen(item)} style={{ cursor: "pointer", minWidth: 0 }}>
      <div style={{ position: "relative" }}>
        <MediaCover title={item.title} cover={item.cover} hue={item.hue} kind={item.kind} />
        {/* match-strength bar */}
        <div style={{
          position: "absolute", left: 6, right: 6, bottom: 6, height: 2,
          background: "rgba(0,0,0,0.4)", borderRadius: 1, overflow: "hidden",
        }}>
          <div style={{ width: `${item.match * 100}%`, height: "100%", background: v3.text }}></div>
        </div>
      </div>
      <div style={{ marginTop: 8 }}>
        <div style={{ fontFamily: "Geist, sans-serif", fontWeight: 500, fontSize: 12.5, color: v3.text, lineHeight: 1.25, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
          {item.title}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6, marginTop: 4, fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, letterSpacing: "0.04em" }}>
          <span>{item.site}</span>
          <span style={{ width: 2, height: 2, borderRadius: "50%", background: v3.textMute }}></span>
          <span>{item.year}</span>
          <span style={{ width: 2, height: 2, borderRadius: "50%", background: v3.textMute }}></span>
          <span>{item.langs.join(" · ")}</span>
        </div>
      </div>
    </div>
  );
}

const SORT_OPTIONS = ["Relevance", "A–Z", "Z–A", "Year ↓", "Year ↑"];

function V3SearchResults({ query = "", searchProgress = null, onNavigate = () => {}, onSearch = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const allResults = (typeof window !== "undefined" && Array.isArray(window.SEARCH_RESULTS))
    ? window.SEARCH_RESULTS : [];

  const [activeType, setActiveType]   = React.useState("All");
  const [hiddenSites, setHiddenSites] = React.useState(new Set());
  const [sort, setSort]               = React.useState("Relevance");
  const [sortOpen, setSortOpen]       = React.useState(false);
  const [hoveredSort, setHoveredSort] = React.useState(null);

  // Derive unique provider list from real results
  const availableSites = React.useMemo(() => {
    const seen = new Set();
    allResults.forEach(r => {
      if (r.sources && r.sources.length) r.sources.forEach(s => s.site && seen.add(s.site));
      else if (r.site) r.site.split(",").forEach(s => seen.add(s.trim()));
    });
    return [...seen];
  }, [allResults.length]);

  // Anything sourced from aniworld.to is anime, regardless of its kind field
  const isAnime = r => {
    if (r.kind === "anime") return true;
    if (r.sources && r.sources.some(s => s.site === "aniworld.to")) return true;
    if (typeof r.site === "string" && r.site.split(",").map(s => s.trim()).includes("aniworld.to")) return true;
    return false;
  };

  // Count by type
  const typeCounts = React.useMemo(() => {
    const c = { All: allResults.length, Anime: 0, Series: 0, Movies: 0 };
    allResults.forEach(r => {
      if (isAnime(r))          c.Anime++;
      else if (r.kind === "movie") c.Movies++;
      else c.Series++;
    });
    return c;
  }, [allResults.length]);

  // Provider result counts
  const siteCount = React.useCallback(site => allResults.filter(r => {
    const sites = r.sources ? r.sources.map(s => s.site) : (r.site || "").split(",").map(s => s.trim());
    return sites.includes(site);
  }).length, [allResults.length]);

  // Apply type + provider + sort filters
  const visibleResults = React.useMemo(() => {
    let out = allResults;
    if (activeType === "Anime")       out = out.filter(r => isAnime(r));
    else if (activeType === "Series") out = out.filter(r => !isAnime(r) && r.kind !== "movie");
    else if (activeType === "Movies") out = out.filter(r => r.kind === "movie");
    if (hiddenSites.size > 0) {
      out = out.filter(r => {
        const sites = r.sources ? r.sources.map(s => s.site) : (r.site || "").split(",").map(s => s.trim());
        return sites.some(s => !hiddenSites.has(s));
      });
    }
    if (sort === "A–Z")    out = [...out].sort((a, b) => (a.title || "").localeCompare(b.title || ""));
    if (sort === "Z–A")    out = [...out].sort((a, b) => (b.title || "").localeCompare(a.title || ""));
    if (sort === "Year ↓") out = [...out].sort((a, b) => (parseInt(b.year) || 0) - (parseInt(a.year) || 0));
    if (sort === "Year ↑") out = [...out].sort((a, b) => (parseInt(a.year) || 0) - (parseInt(b.year) || 0));
    return out;
  }, [allResults.length, activeType, hiddenSites, sort]);

  const toggleSite = site => setHiddenSites(prev => {
    const next = new Set(prev);
    if (next.has(site)) next.delete(site); else next.add(site);
    return next;
  });

  const providerCount = availableSites.length;

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <V3Nav active="home" query={query} onNavigate={onNavigate} onSearch={onSearch} />

      {searchProgress && (
        <_SearchProgressStrip
          searched={searchProgress.searched}
          total={searchProgress.total}
          sites={searchProgress.sites}
          done={searchProgress.done}
        />
      )}

      <div style={{ padding: "8px 56px 0", display: "flex", alignItems: "baseline", gap: 14, flexShrink: 0 }}>
        <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
          Results for "{query}"
        </h1>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.04em" }}>
          {allResults.length} match{allResults.length !== 1 ? "es" : ""} across {providerCount} provider{providerCount !== 1 ? "s" : ""}
        </span>
      </div>

      {/* Filters */}
      <div style={{
        display: "flex", alignItems: "center", gap: 24, padding: "20px 56px 16px",
        borderBottom: `1px solid ${v3.borderSoft}`, marginTop: 18, flexShrink: 0,
      }}>
        {/* Type chips */}
        <div style={{ display: "flex", gap: 4 }}>
          {["All", "Anime", "Series", "Movies"].map(type => {
            const active = activeType === type;
            return (
              <button key={type} onClick={() => setActiveType(type)} style={{
                background: active ? v3.text : "transparent",
                color: active ? v3.bg : v3.text,
                border: "none",
                padding: "6px 12px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 500,
                display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
                transition: "background 0.15s, color 0.15s",
              }}>
                {type}
                {typeCounts[type] > 0 && (
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, opacity: 0.7 }}>{typeCounts[type]}</span>
                )}
              </button>
            );
          })}
        </div>

        {availableSites.length > 0 && <div style={{ width: 1, height: 18, background: v3.borderSoft }} />}

        {/* Provider chips */}
        <div style={{ display: "flex", gap: 6 }}>
          {availableSites.map(site => {
            const active = !hiddenSites.has(site);
            return (
              <button key={site} onClick={() => toggleSite(site)} style={{
                background: active ? "oklch(0.78 0.16 142 / 0.12)" : "transparent",
                border: `1px solid ${active ? "oklch(0.78 0.16 142 / 0.55)" : v3.borderSoft}`,
                padding: "5px 11px", borderRadius: 999,
                fontFamily: "'Geist Mono', monospace", fontSize: 11,
                color: active ? v3.text : v3.textMute,
                cursor: "pointer", letterSpacing: "0.02em",
                transition: "background 0.15s, border-color 0.15s, color 0.15s",
                display: "flex", alignItems: "center", gap: 5,
              }}>
                {site}
                <span style={{ opacity: 0.55, fontSize: 10 }}>{siteCount(site)}</span>
              </button>
            );
          })}
        </div>

        <div style={{ flex: 1 }} />

        {/* Sort dropdown — opens on hover */}
        <div
          style={{ position: "relative" }}
          onMouseEnter={() => setSortOpen(true)}
          onMouseLeave={() => setSortOpen(false)}
        >
          <button style={{
            background: "none", border: "none", color: v3.textDim, cursor: "default",
            display: "flex", alignItems: "center", gap: 4,
            fontFamily: "Geist, sans-serif", fontSize: 12, padding: "4px 0",
          }}>
            Sort: <span style={{ color: v3.text }}>{sort}</span>
            <Icon name="chevron-down" size={10} style={{ transition: "transform 0.15s", transform: sortOpen ? "rotate(180deg)" : "none" }} />
          </button>

          {sortOpen && (
            <div style={{
              position: "absolute", right: 0, top: "100%",
              background: v3.bgCard || "oklch(0.18 0.005 270)",
              border: `1px solid ${v3.border}`,
              borderRadius: 8, overflow: "hidden",
              minWidth: 130, zIndex: 50,
              boxShadow: "0 8px 24px rgba(0,0,0,0.4)",
            }}>
              {SORT_OPTIONS.map(opt => {
                const isActive  = opt === sort;
                const isHovered = opt === hoveredSort;
                return (
                  <button key={opt}
                    onClick={() => { setSort(opt); setSortOpen(false); }}
                    onMouseEnter={() => setHoveredSort(opt)}
                    onMouseLeave={() => setHoveredSort(null)}
                    style={{
                      display: "flex", alignItems: "center", justifyContent: "space-between",
                      width: "100%", textAlign: "left",
                      background: isHovered ? "oklch(0.22 0.006 270)" : "transparent",
                      color: isActive ? "oklch(0.78 0.16 142)" : v3.textDim,
                      fontWeight: isActive ? 500 : 400,
                      border: "none", padding: "9px 14px",
                      fontFamily: "Geist, sans-serif", fontSize: 12.5, cursor: "pointer",
                    }}>
                    {opt}
                    {isActive && <Icon name="check" size={11} />}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Grid */}
      <div style={{ flex: 1, overflow: "auto", padding: "24px 56px 96px" }}>
        {visibleResults.length > 0 ? (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(6, minmax(0, 1fr))", gap: "24px 18px" }}>
            {visibleResults.map(it => (
              <V3SearchResultCard key={it.id} item={it} onOpen={onOpenSeries} />
            ))}
          </div>
        ) : (
          <div style={{
            display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
            height: "60%", gap: 12, color: v3.textMute,
          }}>
            <Icon name="search" size={28} />
            <span style={{ fontFamily: "Geist, sans-serif", fontSize: 14 }}>No results match the active filters</span>
          </div>
        )}
      </div>

      <V3QueuePillFloating onClick={onOpenQueue} />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Download / Episode modal                                         */
/* ---------------------------------------------------------------- */
function V3DownloadModal({ series, onClose = () => {} }) {
  const s = series || SEARCH_RESULTS[0] || {};
  // Defensive defaults — items from home rows / subscriptions don't always
  // carry every field the modal expects.
  const langs   = _sortLangsPreferred(s.langs && s.langs.length ? s.langs : ["de-dub", "en-sub", "de-sub"]);
  const hosters = s.hosters && s.hosters.length ? s.hosters : ["VOE", "Vidoza"];
  const site    = s.site || "—";
  const year    = s.year || "—";
  const kind    = s.kind || "series";
  const match   = s.match ?? 1;
  const sources = s.sources && s.sources.length > 1 ? s.sources : null;
  const defaultSite = sources
    ? (sources.find(so => so.site === _preferredSite(kind))?.site ?? sources[0].site)
    : null;

  const [availLangs, setAvailLangs] = React.useState(langs);
  const [lang, setLang]           = React.useState(_matchLang(PREFS.downloads.defaultLang, langs));
  const [selectedSite, setSelectedSite] = React.useState(defaultSite);
  const [sel, setSel]             = React.useState(() => {
    if (s.preselect && s.preselect.length) {
      return Object.fromEntries(s.preselect.map(p => [`${p.season}-${p.episode}`, true]));
    }
    return {};
  });
  const [openSeasons, setOpenSeasons] = React.useState(() => {
    const open = { 1: true };
    if (s.preselect && s.preselect.length) {
      s.preselect.forEach(p => { open[p.season] = true; });
    }
    return open;
  });
  const [downloading, setDl]      = React.useState(false);
  const [helperDl, setHelperDl]   = React.useState(false);
  const helper = useHelper();
  const [playItem, setPlayItem]   = React.useState(null);
  const [subscribed, setSubscribed]   = React.useState(s.isSubscribed ?? false);
  const [subscribing, setSubscribing] = React.useState(false);
  const [auto, setAuto]   = React.useState(s.auto   ?? false);
  const [notify, setNotify] = React.useState(s.notify ?? true);
  const [isFav, setIsFav] = React.useState(() => window.favourites?.has(s.title) ?? false);
  const [openEpSources, setOpenEpSources] = React.useState({});
  const [epSourcesCache, setEpSourcesCache] = React.useState({});
  const total = Object.values(sel).filter(Boolean).length;

  React.useEffect(() => {
    const handler = () => setIsFav(window.favourites?.has(s.title) ?? false);
    window.addEventListener("al:favourites-changed", handler);
    return () => window.removeEventListener("al:favourites-changed", handler);
  }, [s.title]);

  const toggleFav = () => {
    if (isFav) window.favourites?.remove(s.title);
    else window.favourites?.add(s);
  };

  const onPatchSub = async (patch) => {
    const id = s.subId || s.id;
    if (!id || !window.api?.updateSubscription) return;
    try { await window.api.updateSubscription(id, patch); }
    catch (err) { console.warn("[modal] updateSubscription:", err.message); }
  };

  const toggleEpSources = async (sea, ep, e) => {
    e?.stopPropagation?.();
    const key = `${sea.n}-${ep.n}`;
    const isOpen = openEpSources[key];
    setOpenEpSources(o => ({ ...o, [key]: !o[key] }));

    // Fetch sources if not cached yet
    if (!isOpen && !epSourcesCache[key]) {
      setEpSourcesCache(c => ({ ...c, [key]: { loading: true, error: null, list: [] } }));
      try {
        const result = await window.api.hosters(ep.url, ep.allUrls, lang);
        const sources = result.sources || [];
        setEpSourcesCache(c => ({ ...c, [key]: { loading: false, error: null, list: sources } }));
      } catch (err) {
        console.warn("[modal] toggleEpSources:", err.message);
        setEpSourcesCache(c => ({ ...c, [key]: { loading: false, error: err.message, list: [] } }));
      }
    }
  };

  const onPlaySource = (sea, ep, source) => {
    const epKey = `S${String(sea.n).padStart(2,"0")}E${String(ep.n).padStart(2,"0")}`;
    setPlayItem({
      title: s.title,
      ep: epKey,
      episode_url: source.url,
      lang: source.language || lang,
      all_urls: ep.allUrls,
      hoster: source.hoster,
    });
  };

  const onDownloadSource = async (sea, ep, source) => {
    const isServerMode = !!window.SERVER_MODE;
    const sourceEpisode = ep.movie
      ? { url: source.url, title: ep.title, movie: true, all_urls: ep.allUrls }
      : { episode: ep.n, season: sea.n, url: source.url, title: ep.title, all_urls: ep.allUrls };

    if (isServerMode) {
      const seriesUrl = s.url || s.series_url || "";
      const params = new URLSearchParams({ url: source.url, lang: source.language || lang, title: s.title, series_url: seriesUrl });
      if (!ep.movie) {
        params.set("season", ep.n);
        params.set("episode", ep.n);
      }
      if (ep.allUrls && ep.allUrls.length > 1) {
        params.set("all_urls", JSON.stringify(ep.allUrls));
      }
      params.set("hoster", source.hoster || "");
      try {
        const res = await fetch(`/api/download-direct?${params}`);
        const data = await res.json().catch(() => ({}));
        if (!data.success) {
          alert(data.error || "Could not start download.");
        }
      } catch (err) {
        console.warn("[modal] download-direct:", err.message);
      }
    } else {
      try {
        await window.liveActions.startDownload(
          [sourceEpisode], s.title, source.language || lang,
          s.url || s.series_url || "", s.site || "", s.cover || "", source.hoster || ""
        );
      } catch (err) {
        console.warn("[modal] download source:", err.message);
      }
    }
  };

  const onSubscribe = async () => {
    if (subscribed || subscribing) return;
    setSubscribing(true);
    try {
      if (window.liveActions?.subscribe) {
        await window.liveActions.subscribe(s.url || s.series_url || "", s.title, {
          language: lang, cover: s.cover || "", site: s.site || "",
        });
      } else if (window.api?.addSubscription) {
        await window.api.addSubscription({
          series_url: s.url || s.series_url || "", title: s.title,
          notify: true, auto_download: false,
          language: lang, cover: s.cover || "", site: s.site || "",
        });
      }
      setSubscribed(true);
    } catch (err) {
      console.warn("[modal] subscribe:", err.message);
    } finally {
      setSubscribing(false);
    }
  };

  const isServerMode = !!window.SERVER_MODE;

  const onStartDownload = async () => {
    const eps = [];
    seasons.forEach(sea => sea.episodes.forEach(ep => {
      if (!sel[`${sea.n}-${ep.n}`]) return;
      // Sort all_urls so the preferred site for this kind comes first.
      const sortedUrls = _sortSourcesByOverride(ep.allUrls, selectedSite, ep.movie ? "movie" : kind);
      const primaryUrl = sortedUrls && sortedUrls.length ? sortedUrls[0].url : ep.url;
      // Movies carry no season/episode — the backend keys off their absence to
      // file them under Movies/ rather than Series/.
      if (ep.movie) eps.push({ url: primaryUrl, title: ep.title, movie: true, all_urls: sortedUrls });
      else eps.push({ episode: ep.n, season: sea.n, url: primaryUrl, title: ep.title, all_urls: sortedUrls });
    }));
    if (!eps.length) return;
    setDl(true);

    if (isServerMode) {
      const seriesUrl = s.url || s.series_url || "";
      const reqs = eps.map(ep => {
        const params = new URLSearchParams({ url: ep.url, lang, title: s.title, series_url: seriesUrl });
        if (!ep.movie) {
          params.set("season", ep.season ?? ep.n);
          params.set("episode", ep.episode ?? ep.n);
        }
        if (ep.all_urls && ep.all_urls.length > 1) {
          params.set("all_urls", JSON.stringify(ep.all_urls));
        }
        if (selectedHoster) params.set("hoster", selectedHoster);
        return params;
      });
      // Stage each download server-side — they show up in the queue with
      // progress, then become downloadable to the device once ready.
      (async () => {
        for (const params of reqs) {
          try {
            const res = await fetch(`/api/download-direct?${params}`);
            const data = await res.json().catch(() => ({}));
            if (!data.success) {
              alert(data.error || "Could not start download.");
              break;
            }
          } catch (err) {
            console.warn("[modal] download-direct:", err.message);
            break;
          }
        }
      })();
      setDl(false);
      onClose();
      return;
    }

    try {
      await window.liveActions.startDownload(eps, s.title, lang, s.url || s.series_url || "", s.site || "", s.cover || "", selectedHoster || "");
      onClose();
    } catch (err) {
      console.warn("[modal] download:", err.message);
      setDl(false);
    }
  };

  // Helper companion: resolve each selected episode to direct media URLs via
  // /api/helper/resolve, then hand them to the local Helper for a structured,
  // resumable library download (see docs/HELPER_CONCEPT.md §8).
  const onHelperDownload = async () => {
    const eps = [];
    seasons.forEach(sea => sea.episodes.forEach(ep => {
      if (!sel[`${sea.n}-${ep.n}`]) return;
      const sortedUrls = _sortSourcesByOverride(ep.allUrls, selectedSite, ep.movie ? "movie" : kind);
      const primaryUrl = sortedUrls && sortedUrls.length ? sortedUrls[0].url : ep.url;
      if (ep.movie) eps.push({ url: primaryUrl, title: ep.title, movie: true, all_urls: sortedUrls });
      else eps.push({ episode: ep.n, season: sea.n, url: primaryUrl, title: ep.title, all_urls: sortedUrls });
    }));
    if (!eps.length) return;
    setHelperDl(true);
    try {
      for (const ep of eps) {
        let data;
        try {
          const res = await fetch("/api/helper/resolve", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ url: ep.url, lang, all_urls: ep.all_urls, hoster: selectedHoster || "" }),
          });
          data = await res.json();
        } catch (err) {
          console.warn("[helper] resolve:", ep.title, err.message);
          continue;
        }
        if (!data || !data.success || !data.candidates || !data.candidates.length) {
          console.warn("[helper] resolve failed for", ep.title, data && data.error);
          continue;
        }
        await helper.client.enqueueDownload({
          title: s.title,
          ...(ep.movie ? { kind: "movie" } : { kind: "series", season: ep.season, episode: ep.episode }),
          candidates: data.candidates,
          cover: s.cover || "",
          series_url: s.url || s.series_url || "",
          site: s.site || "",
          chunks: PREFS.downloads.chunks,
        });
      }
      onClose();
    } catch (err) {
      console.warn("[modal] helper download:", err.message);
    } finally {
      setHelperDl(false);
    }
  };

  // Live episode fetch — populates from /api/episodes when the modal has a URL.
  // If a cached episode list (global, server-side) is available, the backend
  // serves it immediately (marked `cached: true`); we render it right away
  // and silently kick a force-refresh request, showing a small spinner while
  // that refresh is in flight.
  const [liveSeasons, setLiveSeasons] = React.useState(() => {
    const cached = _parseEpisodeData(s.cachedEpisodes, s.title);
    return cached ? cached.seasons : null;
  });
  const [epStatus, setEpStatus] = React.useState(() => {
    const hasCached = !!(_parseEpisodeData(s.cachedEpisodes, s.title)?.seasons?.length);
    return { loading: !hasCached, refreshing: hasCached, error: null };
  });
  const url = s.url || s.series_url;
  React.useEffect(() => {
    const cached = _parseEpisodeData(s.cachedEpisodes, s.title);
    if (cached?.availLangs) {
      setAvailLangs(cached.availLangs);
      setLang(() => _matchLang(PREFS.downloads.defaultLang, cached.availLangs));
    }
    if (!url || !window.api?.episodes) return;
    let cancelled = false;
    const hasCached = !!(cached?.seasons?.length);
    setEpStatus({ loading: !hasCached, refreshing: hasCached, error: null });
    const sources = s.sources && s.sources.length > 1 ? s.sources : null;
    const applyData = (data, refreshing) => {
      if (cancelled) return;
      const parsed = _parseEpisodeData(data, s.title);
      if (parsed?.availLangs) {
        setAvailLangs(parsed.availLangs);
        setLang(() => _matchLang(PREFS.downloads.defaultLang, parsed.availLangs));
      }
      setLiveSeasons(parsed ? parsed.seasons : []);
      setEpStatus({ loading: false, refreshing, error: null });
    };
    window.api.episodes(url, sources)
      .then(data => {
        if (cancelled) return;
        if (data?.cached) {
          // Server returned a cached tree instantly — show it, then quietly
          // refresh in the background so the spinner reflects real work.
          applyData(data, true);
          window.api.episodes(url, sources, { forceRefresh: true })
            .then(fresh => applyData(fresh, false))
            .catch(err => {
              if (cancelled) return;
              console.warn("[modal] episodes refresh:", err.message);
              setEpStatus(prev => ({ ...prev, refreshing: false }));
            });
        } else {
          applyData(data, false);
        }
      })
      .catch(err => {
        if (cancelled) return;
        console.warn("[modal] episodes:", err.message);
        setEpStatus({ loading: false, refreshing: false, error: err.message });
      });
    return () => { cancelled = true; };
  }, [url]);

  const seasons = (liveSeasons && liveSeasons.length)
    ? liveSeasons
    : (SAMPLE_SEASONS && SAMPLE_SEASONS.length ? SAMPLE_SEASONS : []);

  // Hoster picker — anchored to the first selected episode/movie (or the
  // first episode overall if nothing is selected yet), so the list stays
  // relevant to what's actually about to be downloaded.
  const firstEpForHosters = React.useMemo(() => {
    for (const sea of seasons) {
      for (const ep of sea.episodes) {
        if (sel[`${sea.n}-${ep.n}`]) return ep;
      }
    }
    return seasons[0]?.episodes?.[0] || null;
  }, [seasons, sel]);
  const hosterAnchorUrls = firstEpForHosters
    ? _sortSourcesByOverride(firstEpForHosters.allUrls, selectedSite, firstEpForHosters.movie ? "movie" : kind)
    : null;
  const hosterAnchorUrl = hosterAnchorUrls && hosterAnchorUrls.length ? hosterAnchorUrls[0].url : (firstEpForHosters?.url || null);
  const { hosters: liveHosters, selectedHoster, setSelectedHoster } = useHosterPicker(hosterAnchorUrl, hosterAnchorUrls, lang);

  // Helper library "already downloaded" detection (PLAN_local_playback.md Part B).
  const [helperMatch, setHelperMatch] = React.useState({ episodeFiles: new Map(), moviePath: null });
  React.useEffect(() => {
    if (!helper.paired) { setHelperMatch({ episodeFiles: new Map(), moviePath: null }); return; }
    let cancelled = false;
    _loadHelperMatch(helper.client, url, s.title).then(m => { if (!cancelled) setHelperMatch(m); });
    return () => { cancelled = true; };
  }, [helper.paired, url, s.title]);

  // Per-user watch progress — drives the "watched" badge below. `ep.watched`
  // already covers server-known keys (local_path/url/mirrors); this also
  // covers Helper-library files, which only the client can resolve.
  const [progressMap, setProgressMap] = React.useState({});
  React.useEffect(() => {
    let cancelled = false;
    window.api?.watchProgress?.().then(p => { if (!cancelled) setProgressMap(p || {}); }).catch(() => {});
    return () => { cancelled = true; };
  }, []);

  return (
    <div style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(8px)",
    }}>
      <div style={{
        width: 880, maxHeight: 760, background: v3.bgRaised,
        border: `1px solid ${v3.border}`, borderRadius: 12,
        display: "flex", flexDirection: "column", overflow: "hidden",
        boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
      }}>
        {/* Header */}
        <div style={{
          padding: "28px 32px 22px", borderBottom: `1px solid ${v3.borderSoft}`,
          display: "flex", gap: 24, alignItems: "flex-start",
        }}>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8, fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 10 }}>
              {kind} · {site} · {year}
              {(epStatus.loading || epStatus.refreshing) && seasons.length > 0 && (
                <span style={{ display: "inline-flex", alignItems: "center", gap: 5, color: v3.textDim }}>
                  <V3MiniSpinner color={v3.textDim} />
                  Checking for new episodes…
                </span>
              )}
            </div>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", lineHeight: 1.1, marginBottom: 16 }}>
              {s.title}
            </div>

            {/* Language toggle — only available tracks */}
            <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 14, flexWrap: "wrap" }}>
              {availLangs.map(l => {
                const active = lang === l;
                return (
                  <button key={l} onClick={() => setLang(l)} style={{
                    background: active ? v3.text : "transparent",
                    color: active ? v3.bg : v3.text,
                    border: `1px solid ${active ? v3.text : v3.borderSoft}`,
                    padding: "6px 14px", borderRadius: 5,
                    fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                    letterSpacing: "0.06em", textTransform: "uppercase", cursor: "pointer",
                  }}>{l}</button>
                );
              })}
            </div>

            {/* Site — clickable when merged from multiple providers */}
            {sources ? (
              <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap", marginBottom: 10 }}>
                {sources.map((so, i) => {
                  const on = selectedSite === so.site;
                  return (
                    <button key={so.site} onClick={() => setSelectedSite(so.site)} style={{
                      background: on ? v3.text : "transparent",
                      color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "3px 8px", borderRadius: 4,
                      fontFamily: "'Geist Mono', monospace", fontSize: 10, fontWeight: 600,
                      letterSpacing: "0.06em", textTransform: "uppercase", cursor: "pointer",
                      display: "flex", alignItems: "center", gap: 5,
                    }}>
                      {so.site}
                      {i > 0 && !on && <span style={{ fontSize: 8.5, opacity: 0.5, textTransform: "uppercase" }}>fallback</span>}
                    </button>
                  );
                })}
              </div>
            ) : site !== "—" && (
              <div style={{ marginBottom: 10 }}>
                <span style={{
                  fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute,
                  padding: "3px 8px", border: `1px solid ${v3.borderSoft}`, borderRadius: 4,
                  textTransform: "uppercase", letterSpacing: "0.06em",
                }}>{site}</span>
              </div>
            )}

            {/* Hosters — clickable when more than one is available for the current pick */}
            <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
              {liveHosters.length > 1 ? liveHosters.map(h => {
                const on = selectedHoster === h;
                return (
                  <button key={h} onClick={() => setSelectedHoster(h)} style={{
                    background: on ? v3.text : "transparent",
                    color: on ? v3.bg : v3.textDim,
                    border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                    padding: "3px 8px", borderRadius: 4,
                    fontFamily: "'Geist Mono', monospace", fontSize: 10, fontWeight: 600, cursor: "pointer",
                  }}>{h}</button>
                );
              }) : hosters.map(h => (
                <span key={h} style={{
                  fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim,
                  padding: "3px 8px", border: `1px solid ${v3.borderSoft}`, borderRadius: 4,
                }}>{h}</span>
              ))}
            </div>
          </div>

          {/* Cover */}
          <MediaCover title={s.title} cover={s.cover} hue={s.hue} kind={kind} width={120} />

          {/* Close */}
          <button onClick={onClose} style={{
            background: "transparent", border: "none", color: v3.textDim, cursor: "pointer",
            padding: 6, marginRight: -4, marginTop: -4,
          }}>
            <Icon name="close" size={18} />
          </button>
        </div>

        {/* Quick select */}
        {seasons.length > 0 && (() => {
          const qsActions = [
            { label: "All", fn: () => setSel(Object.fromEntries(seasons.flatMap(s2 => s2.episodes.map(e => [`${s2.n}-${e.n}`, true])))) },
            { label: "Not in Library", fn: () => setSel(Object.fromEntries(seasons.flatMap(s2 => s2.episodes.filter(e => !e.dl).map(e => [`${s2.n}-${e.n}`, true])))) },
            ...seasons.map(s2 => ({
              label: `S${s2.n}`,
              fn: () => setSel(Object.fromEntries(s2.episodes.filter(e => !e.dl).map(e => [`${s2.n}-${e.n}`, true]))),
            })),
            { label: "First 3", fn: () => {
              const picks = {}; let count = 0;
              for (const s2 of seasons) {
                for (const e of [...s2.episodes].sort((a, b) => a.n - b.n)) {
                  if (count >= 3) break;
                  if (!e.dl) { picks[`${s2.n}-${e.n}`] = true; count++; }
                }
                if (count >= 3) break;
              }
              setSel(picks);
            }},
            { label: "Clear", fn: () => setSel({}) },
          ];
          return (
            <div style={{
              padding: "10px 32px", display: "flex", alignItems: "center", gap: 8,
              borderBottom: `1px solid ${v3.borderSoft}`, overflowX: "auto",
            }}>
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.1em", flexShrink: 0 }}>
                Select
              </span>
              {qsActions.map(({ label, fn }) => (
                <button key={label} onClick={fn} style={{
                  flexShrink: 0,
                  background: "transparent", border: `1px solid ${v3.borderSoft}`,
                  padding: "4px 10px", borderRadius: 999, fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim,
                  cursor: "pointer",
                }}>{label}</button>
              ))}
            </div>
          );
        })()}

        {/* Episode tree */}
        <div style={{ flex: 1, overflow: "auto", padding: "12px 0" }}>
          {seasons.length === 0 ? (
            <div style={{ padding: "48px 32px", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute, lineHeight: 1.6 }}>
              {epStatus.loading
                ? "Fetching episode list…"
                : epStatus.error
                  ? `Couldn't load episodes (${epStatus.error}).`
                  : url
                    ? "No episodes found for this series."
                    : "Episode list will appear once the series is resolved."}
              {url && (
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, marginTop: 8, color: v3.textMute }}>
                  {url}
                </div>
              )}
            </div>
          ) : seasons.map(season => (
            <div key={season.n} style={{ marginBottom: 4 }}>
              <button onClick={() => setOpenSeasons(o => ({ ...o, [season.n]: !o[season.n] }))} style={{
                width: "100%", display: "flex", alignItems: "center", gap: 10,
                padding: "10px 32px", background: "transparent", border: "none", cursor: "pointer",
                color: v3.text, fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 600,
                textAlign: "left",
              }}>
                <Icon name={openSeasons[season.n] ? "chevron-down" : "chevron-right"} size={12} style={{ color: v3.textDim }} />
                {season.isMovie ? "Film" : `Season ${season.n}`}
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, fontWeight: 400 }}>
                  {season.isMovie
                    ? (season.year || "movie")
                    : `${season.episodes.length} eps · ${season.year}`}
                </span>
                <div style={{ flex: 1 }}></div>
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim, fontWeight: 400 }}>
                  {season.episodes.filter(e => sel[`${season.n}-${e.n}`]).length} selected
                </span>
              </button>

              {openSeasons[season.n] && (
                <div>
                  {season.episodes.map(ep => {
                    const key = `${season.n}-${ep.n}`;
                    const checked = !!sel[key];
                    const epKey = `S${String(season.n).padStart(2,"0")}E${String(ep.n).padStart(2,"0")}`;
                    const helperPath = ep.movie ? helperMatch.moviePath : helperMatch.episodeFiles.get(epKey);
                    const watched = ep.watched || (helperPath && _isFinishedProgress(progressMap["helper:" + helperPath]));
                    const isSourcesOpen = openEpSources[key];
                    const sourceCache = epSourcesCache[key];
                    return (
                      <div key={key}>
                        <label style={{
                          display: "flex", alignItems: "center", gap: 14, padding: "8px 32px 8px 56px",
                          cursor: "pointer", borderTop: `1px solid ${v3.borderSoft}30`,
                          background: checked ? `${v3.text}05` : "transparent",
                        }} onClick={(e) => {
                          // controlled via state
                          e.preventDefault();
                          setSel(s => ({ ...s, [key]: !s[key] }));
                        }}>
                          <div style={{
                            width: 16, height: 16, borderRadius: 3,
                            border: `1.5px solid ${checked ? v3.text : v3.borderSoft}`,
                            background: checked ? v3.text : "transparent",
                            display: "flex", alignItems: "center", justifyContent: "center",
                            flexShrink: 0,
                          }}>
                            {checked && <Icon name="check" size={11} style={{ color: v3.bg }} />}
                          </div>
                          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, width: 32 }}>
                            E{String(ep.n).padStart(2, "0")}
                          </span>
                          <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.text }}>
                            {ep.title}
                          </span>
                          {ep.langs && ep.langs.length > 0 && ep.langs.length !== availLangs.length && (
                            <div style={{ display: "flex", gap: 2, flexShrink: 0 }}>
                              {availLangs.map(l => {
                                const has = ep.langs.includes(l);
                                const abbr = l === "German Dub" ? "GD" : l === "German Sub" ? "GS" : l === "English Sub" ? "ES" : l === "English Dub" ? "ED" : l.slice(0,2).toUpperCase();
                                return (
                                  <span key={l} title={has ? l : `Missing: ${l}`} style={{
                                    fontFamily: "'Geist Mono', monospace", fontSize: 8, fontWeight: 700,
                                    padding: "1px 3px", borderRadius: 2,
                                    background: has ? "rgba(34,197,94,0.15)" : "rgba(239,68,68,0.15)",
                                    color: has ? "#22c55e" : "#ef4444",
                                    letterSpacing: "0.04em",
                                  }}>{abbr}</span>
                                );
                              })}
                            </div>
                          )}
                          {(ep.dl || ep.dlByUser || helperPath) && (
                            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.active, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                              {ep.dlByUser && !ep.dl && !helperPath ? "DOWNLOADED" : "ON DISK"}
                            </span>
                          )}
                          {watched && (
                            <span title="Already watched" style={{ display: "flex", alignItems: "center", gap: 3, fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                              <Icon name="check" size={10} /> WATCHED
                            </span>
                          )}
                          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute }}>
                            {ep.runtime}
                          </span>

                          {/* Expand sources button */}
                          <button
                            title="Show all sources"
                            onClick={(e) => toggleEpSources(season, ep, e)}
                            style={{
                              background: "transparent", border: `1px solid ${v3.borderSoft}`,
                              color: v3.textDim, width: 24, height: 24, borderRadius: 4,
                              display: "flex", alignItems: "center", justifyContent: "center",
                              cursor: "pointer", flexShrink: 0, transition: "transform 0.15s",
                              transform: isSourcesOpen ? "rotate(180deg)" : "none",
                            }}
                          >
                            <Icon name="chevron-down" size={10} />
                          </button>

                          {(ep.localPath || helperPath || ep.url) && (
                            <button
                              title="Watch now"
                              onClick={(e) => {
                                e.preventDefault(); e.stopPropagation();
                                if (ep.localPath) {
                                  setPlayItem({ title: s.title, ep: epKey, file_path: ep.localPath });
                                } else if (helperPath) {
                                  setPlayItem({ title: s.title, ep: epKey, helper_path: helperPath });
                                } else {
                                  const _su = _sortSourcesByOverride(ep.allUrls, selectedSite, kind);
                                  setPlayItem({ title: s.title, ep: epKey, episode_url: _su && _su.length ? _su[0].url : ep.url, lang, all_urls: _su });
                                }
                              }}
                              style={{
                                background: "transparent", border: `1px solid ${v3.borderSoft}`,
                                color: v3.textDim, width: 24, height: 24, borderRadius: 4,
                                display: "flex", alignItems: "center", justifyContent: "center",
                                cursor: "pointer", flexShrink: 0,
                              }}
                            >
                              <Icon name="play" size={10} />
                            </button>
                          )}
                        </label>

                        {/* Sources expand panel */}
                        {isSourcesOpen && (
                          <div style={{
                            padding: "12px 32px 12px 80px", background: `${v3.bg}cc`,
                            borderTop: `1px solid ${v3.borderSoft}30`, display: "flex", flexDirection: "column", gap: 8,
                          }}>
                            {sourceCache?.loading && (
                              <div style={{ display: "flex", alignItems: "center", gap: 8, fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.textMute }}>
                                <V3MiniSpinner color={v3.textMute} />
                                Loading sources…
                              </div>
                            )}
                            {sourceCache?.error && (
                              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: "#ef4444" }}>
                                Failed to load sources: {sourceCache.error}
                              </div>
                            )}
                            {!sourceCache?.loading && !sourceCache?.error && (!sourceCache?.list || sourceCache.list.length === 0) && (
                              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.textMute }}>
                                No additional sources found
                              </div>
                            )}
                            {sourceCache?.list && sourceCache.list.map((source, idx) => (
                              <div key={idx} style={{
                                display: "flex", alignItems: "center", gap: 10,
                                padding: "8px 10px", borderRadius: 6, background: v3.bgCard || `${v3.bg}80`,
                                border: `1px solid ${v3.borderSoft}`,
                              }}>
                                <span style={{
                                  flex: 1, fontFamily: "'Geist Mono', monospace", fontSize: 11,
                                  color: v3.text,
                                }}>
                                  {source.site} · {source.hoster}
                                </span>
                                {source.language && (
                                  <span style={{
                                    fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute,
                                    background: v3.borderSoft, padding: "2px 6px", borderRadius: 3,
                                    textTransform: "uppercase", letterSpacing: "0.04em",
                                  }}>
                                    {source.language}
                                  </span>
                                )}
                                <button
                                  title="Play this source"
                                  onClick={(e) => { e.preventDefault(); e.stopPropagation(); onPlaySource(season, ep, source); }}
                                  style={{
                                    background: "transparent", border: `1px solid ${v3.borderSoft}`,
                                    color: v3.textDim, width: 24, height: 24, borderRadius: 4,
                                    display: "flex", alignItems: "center", justifyContent: "center",
                                    cursor: "pointer", flexShrink: 0,
                                  }}
                                >
                                  <Icon name="play" size={10} />
                                </button>
                                <button
                                  title="Download this source"
                                  onClick={(e) => { e.preventDefault(); e.stopPropagation(); onDownloadSource(season, ep, source); }}
                                  style={{
                                    background: "transparent", border: `1px solid ${v3.borderSoft}`,
                                    color: v3.textDim, width: 24, height: 24, borderRadius: 4,
                                    display: "flex", alignItems: "center", justifyContent: "center",
                                    cursor: "pointer", flexShrink: 0,
                                  }}
                                >
                                  <Icon name="download" size={10} />
                                </button>
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ))}
        </div>

        {/* Footer */}
        <div style={{
          padding: "16px 32px", borderTop: `1px solid ${v3.borderSoft}`,
          display: "flex", alignItems: "center", gap: 12,
        }}>
          <div>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600, color: v3.text }}>
              {total} episode{total !== 1 ? "s" : ""} selected
            </div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, marginTop: 2 }}>
              {epStatus.loading ? "Loading episodes…" : epStatus.error ? "Could not load episodes"
                : isServerMode
                  ? `${total} episode${total !== 1 ? "s" : ""} will be sent to your device`
                  : `≈ ${(total * 0.45).toFixed(1)} GB · ~${Math.max(1, Math.round(total * 1.8))} min`
              }
            </div>
          </div>
          <div style={{ flex: 1 }}></div>
          {subscribed ? (
            <div style={{ display: "flex", gap: 8 }}>
              {!isServerMode && (
                <button onClick={() => { const v = !auto; setAuto(v); onPatchSub({ auto_download: v }); }} style={{
                  background: auto ? v3.active : "transparent",
                  border: `1px solid ${auto ? v3.active : v3.borderSoft}`,
                  color: auto ? "#fff" : v3.textDim,
                  padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
                  cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
                }}>
                  <Icon name="download" size={12} /> Auto-download
                </button>
              )}
              <button onClick={() => { const v = !notify; setNotify(v); onPatchSub({ notify: v }); }} style={{
                background: notify ? v3.text : "transparent",
                border: `1px solid ${notify ? v3.text : v3.borderSoft}`,
                color: notify ? v3.bg : v3.textDim,
                padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
                cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
              }}>
                <Icon name="bell" size={12} /> Notify
              </button>
            </div>
          ) : (
            <button onClick={onSubscribe} disabled={subscribing} style={{
              background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
              padding: "8px 16px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
              cursor: subscribing ? "default" : "pointer",
              display: "flex", alignItems: "center", gap: 6, opacity: subscribing ? 0.6 : 1,
            }}>
              <Icon name="star" size={13} /> {subscribing ? "Subscribing…" : "Subscribe"}
            </button>
          )}
          <button onClick={toggleFav} style={{
            background: isFav ? v3.text : "transparent",
            border: `1px solid ${isFav ? v3.text : v3.borderSoft}`,
            color: isFav ? v3.bg : v3.textDim,
            padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
            cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
          }}>
            <Icon name={isFav ? "bookmark-fill" : "bookmark"} size={13} />
            {isFav ? "Favourited" : "Add to Favourites"}
          </button>
          <button onClick={onClose} style={{
            background: "transparent", border: "none", color: v3.textDim,
            padding: "8px 14px", fontFamily: "Geist, sans-serif", fontSize: 12.5, cursor: "pointer",
          }}>
            Cancel
          </button>
          {helper.paired && (
            <button onClick={onHelperDownload} disabled={helperDl || total === 0} title="Lädt in die Helper-Library auf diesem Gerät" style={{
              background: "transparent", color: v3.active, border: `1px solid oklch(0.30 0.05 142)`,
              padding: "8px 16px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
              cursor: helperDl || total === 0 ? "not-allowed" : "pointer",
              opacity: total === 0 ? 0.5 : 1,
              display: "flex", alignItems: "center", gap: 6,
            }}>
              <Icon name="folder" size={13} /> {helperDl ? "Wird gestartet…" : "In Library herunterladen (Helper)"}
            </button>
          )}
          <button onClick={onStartDownload} disabled={downloading || total === 0} style={{
            background: v3.text, color: v3.bg, border: "none",
            padding: "8px 22px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            cursor: downloading || total === 0 ? "not-allowed" : "pointer",
            opacity: total === 0 ? 0.5 : 1,
            display: "flex", alignItems: "center", gap: 6,
          }}>
            <Icon name="download" size={13} /> {downloading ? "Preparing…" : "Download"}
          </button>
        </div>
      </div>
      {playItem && <V3VideoPlayer item={playItem} onClose={() => setPlayItem(null)} />}
    </div>
  );
}

/* Convenience: search results screen WITH the modal opened on top */
function V3SearchPlusModal() {
  return (
    <div style={{ position: "relative", width: 1440, height: 900 }}>
      <V3SearchResults query="frieren" />
      <V3DownloadModal series={SEARCH_RESULTS[0]} />
    </div>
  );
}

Object.assign(window, {
  V3Nav, V3QueuePillFloating, V3SearchResults, V3DownloadModal, V3SearchPlusModal,
  SEARCH_RESULTS, SAMPLE_SEASONS,
});
