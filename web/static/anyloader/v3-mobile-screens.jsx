/* V3 mobile screens — Library / Subscriptions / Preferences / Search / Modal.
   All 390 × 844. Designed for one-thumb use; full-screen sheets instead of dialogs.
*/

/* Shared mobile chrome --------------------------------------------- */
function MobileBottomNav({ active = "home", onNavigate = () => {} }) {
  const tabs = [
    { i: "library",  l: "Home",    k: "home"  },
    { i: "tv",       l: "Library", k: "files" },
    { i: "star",     l: "Subs",    k: "subs"  },
    { i: "settings", l: "Prefs",   k: "prefs" },
  ];
  return (
    <div style={{
      position: "absolute", left: 0, right: 0, bottom: 0,
      background: v3.bg,
    }}>
      <div style={{ display: "flex", padding: "12px 0 0" }}>
        {tabs.map(t => {
          const a = t.k === active;
          return (
            <button key={t.k} onClick={() => onNavigate(t.k)} style={{
              flex: 1, background: "none", border: "none", padding: 0, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center", gap: 4,
              color: a ? v3.text : v3.textMute,
            }}>
              <Icon name={t.i} size={17} />
              <span style={{ fontFamily: "Geist, sans-serif", fontSize: 10, fontWeight: a ? 600 : 400 }}>{t.l}</span>
            </button>
          );
        })}
      </div>
      <div style={{ height: "env(safe-area-inset-bottom, 12px)" }} />
    </div>
  );
}

function MobileHeader({ title, subtitle, onBack, right }) {
  return (
    <div style={{
      padding: "4px 20px 14px", flexShrink: 0,
      display: "flex", alignItems: "center", gap: 12,
    }}>
      {onBack && (
        <button onClick={onBack} style={{
          background: "transparent", border: "none", color: v3.textDim, padding: 4, marginLeft: -4,
          cursor: "pointer", display: "flex", alignItems: "center",
        }}>
          <Icon name="chevron-right" size={18} style={{ transform: "rotate(180deg)" }} />
        </button>
      )}
      <div style={{ flex: 1, minWidth: 0 }}>
        <h1 style={{
          fontFamily: "Geist, sans-serif", fontSize: 22, fontWeight: 700,
          letterSpacing: "-0.025em", margin: 0, color: v3.text,
        }}>
          {title}
        </h1>
        {subtitle && (
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 2, letterSpacing: "0.04em" }}>
            {subtitle}
          </div>
        )}
      </div>
      {right}
    </div>
  );
}

function MobileQueuePill({ onClick }) {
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
      position: "absolute", left: 16, right: 16, bottom: "calc(env(safe-area-inset-bottom, 12px) + 62px)",
      background: v3.bgRaised, border: `1px solid ${v3.border}`,
      borderRadius: 999, padding: "12px 16px",
      display: "flex", alignItems: "center", gap: 10,
      boxShadow: "0 10px 30px rgba(0,0,0,0.45)",
      backdropFilter: "blur(20px)", cursor: "pointer",
    }}>
      <Icon name="download" size={14} style={{ color: v3.textDim }} />
      <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.textDim }}>Open queue</span>
      <Icon name="chevron-up" size={14} style={{ color: v3.textMute }} />
    </div>
  );

  return (
    <div onClick={onClick} style={{
      position: "absolute", left: 16, right: 16, bottom: "calc(env(safe-area-inset-bottom, 12px) + 62px)",
      background: v3.bgRaised, border: `1px solid ${v3.border}`,
      borderRadius: 999, padding: "10px 12px",
      display: "flex", alignItems: "center", gap: 10,
      boxShadow: "0 10px 30px rgba(0,0,0,0.45)",
      backdropFilter: "blur(20px)", cursor: "pointer",
    }}>
      <div style={{ position: "relative", width: 22, height: 22, flexShrink: 0 }}>
        <svg width="22" height="22" viewBox="0 0 22 22">
          <circle cx="11" cy="11" r="9" fill="none" stroke={v3.borderSoft} strokeWidth="2" />
          <circle cx="11" cy="11" r="9" fill="none" stroke={v3.active} strokeWidth="2"
            strokeDasharray={`${(totalPct/100) * 56.5} 56.5`} strokeLinecap="round"
            transform="rotate(-90 11 11)" />
        </svg>
        <div style={{
          position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
          fontFamily: "'Geist Mono', monospace", fontSize: 8, fontWeight: 600, color: v3.text,
        }}>{totalPct}</div>
      </div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: v3.text }}>
          {active.length > 0 ? `Downloading ${active.length}` : `${queued.length} queued`}{queued.length > 0 && active.length > 0 ? ` · ${queued.length} queued` : ""}
        </div>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim, marginTop: 1 }}>
          {totalSpeed > 0 ? `${totalSpeed.toFixed(1)} MB/s` : "idle"}
        </div>
      </div>
      <Icon name="chevron-up" size={14} style={{ color: v3.textDim }} />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile Library                                                   */
/* ---------------------------------------------------------------- */
function V3MobileLibrary({ onNavigate = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const [tab, setTab] = React.useState("series");

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <StatusBar color={v3.text} />
      <MobileHeader title="Library" subtitle={`${LIBRARY.series.length} series · ${LIBRARY.movies.length} films · ${STATS.size}`} />

      {/* Tabs */}
      <div style={{
        padding: "0 20px", display: "flex", gap: 4, flexShrink: 0,
        borderBottom: `1px solid ${v3.borderSoft}`,
      }}>
        {[
          { l: "Series",   k: "series",   n: LIBRARY.series.length, icon: "tv"     },
          { l: "Films",    k: "movies",   n: LIBRARY.movies.length, icon: "film"   },
          { l: "Unsorted", k: "unsorted", n: 3,                     icon: "folder" },
        ].map(t => {
          const a = tab === t.k;
          return (
            <button key={t.k} onClick={() => setTab(t.k)} style={{
              background: "transparent", border: "none", padding: "10px 4px",
              fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: a ? 600 : 400,
              color: a ? v3.text : v3.textDim, cursor: "pointer",
              borderBottom: a ? `2px solid ${v3.text}` : "2px solid transparent",
              marginBottom: -1, display: "flex", alignItems: "center", gap: 6,
            }}>
              <Icon name={t.icon} size={12} />
              {t.l}
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, fontWeight: 400 }}>
                {t.n}
              </span>
            </button>
          );
        })}
      </div>

      {/* Series list */}
      <div style={{ flex: 1, overflow: "auto", padding: "12px 20px 180px" }}>
        {(tab === "series" ? LIBRARY.series : tab === "movies" ? LIBRARY.movies : []).map(sr => (
          <button key={sr.id} onClick={() => onOpenSeries({ ...sr, langs: ["de-dub","en-sub"] })} style={{
            display: "flex", gap: 12, padding: "10px 0", width: "100%",
            background: "transparent", border: "none", cursor: "pointer", textAlign: "left",
            borderBottom: `1px solid ${v3.borderSoft}`, alignItems: "center",
          }}>
            <MediaCover title={sr.title} cover={sr.cover} hue={sr.hue} kind={sr.kind || "movie"} width={48} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 600, color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {sr.title}
              </div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 3 }}>
                {sr.episodes ? `${sr.episodes} ep · ${sr.size}` : `${sr.duration} · ${sr.size}`}
              </div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, marginTop: 2 }}>
                {sr.modified}
              </div>
            </div>
            <Icon name="chevron-right" size={14} style={{ color: v3.textMute }} />
          </button>
        ))}
        {tab === "unsorted" && (
          <div style={{ padding: "40px 0", textAlign: "center", color: v3.textMute, fontFamily: "Geist, sans-serif", fontSize: 13 }}>
            <Icon name="folder" size={24} style={{ color: v3.textMute, marginBottom: 10 }} />
            <div>3 files in unsorted</div>
            <div style={{ fontSize: 11, marginTop: 4, color: v3.textMute }}>Use the desktop view to sort</div>
          </div>
        )}
      </div>

      <MobileQueuePill onClick={onOpenQueue} />
      <MobileBottomNav active="files" onNavigate={onNavigate} />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile Subscriptions                                             */
/* ---------------------------------------------------------------- */
function V3MobileSubs({ onNavigate = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const [checking, setChecking] = React.useState(false);
  const [checkDone, setCheckDone] = React.useState(false);
  const [recaching, setRecaching] = React.useState(false);
  const [recacheDone, setRecacheDone] = React.useState(false);

  const onCheckNow = async () => {
    if (checking) return;
    setChecking(true);
    setCheckDone(false);
    try {
      await window.api.triggerSubscriptionCheck();
      setCheckDone(true);
      setTimeout(() => setCheckDone(false), 3000);
    } catch (err) {
      console.warn("[subs] check:", err.message);
    } finally {
      setChecking(false);
    }
  };

  // Re-fetch the cached episode tree for every subscribed/favourite/downloaded
  // title — fixes entries whose cache is empty, missing, or stale.
  const onRecache = async () => {
    if (recaching) return;
    setRecaching(true);
    setRecacheDone(false);
    try {
      await window.api.recacheLibrary();
      setRecacheDone(true);
      setTimeout(() => setRecacheDone(false), 3000);
    } catch (err) {
      console.warn("[subs] recache:", err.message);
    } finally {
      setRecaching(false);
    }
  };

  const interval = PREFS.subscriptions?.checkInterval ?? 6;
  const [nextCheck, setNextCheck] = React.useState(() => _fmtCountdown(window.NEXT_CHECK_AT));

  React.useEffect(() => {
    const id = setInterval(() => setNextCheck(_fmtCountdown(window.NEXT_CHECK_AT)), 30000);
    return () => clearInterval(id);
  }, []);

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <StatusBar color={v3.text} />
      <MobileHeader
        title="Subscriptions"
        subtitle={`${SUBSCRIPTIONS.length} active · every ${interval}h · next in ${nextCheck}`}
        right={
          <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <button onClick={onRecache} disabled={recaching} title="Re-cache library" style={{
              background: recacheDone ? v3.active : "transparent",
              border: `1px solid ${recacheDone ? v3.active : v3.borderSoft}`,
              color: recacheDone ? "#fff" : v3.textDim,
              width: 28, height: 28, borderRadius: 999, display: "flex",
              alignItems: "center", justifyContent: "center",
              cursor: recaching ? "default" : "pointer",
              opacity: recaching ? 0.6 : 1,
            }}>
              <Icon name="refresh-cw" size={12} />
            </button>
            <button onClick={onCheckNow} disabled={checking} style={{
              background: checkDone ? v3.active : "transparent",
              border: `1px solid ${checkDone ? v3.active : v3.borderSoft}`,
              color: checkDone ? "#fff" : v3.textDim,
              padding: "6px 10px", borderRadius: 999, fontFamily: "Geist, sans-serif", fontSize: 11,
              cursor: checking ? "default" : "pointer", display: "flex", alignItems: "center", gap: 5,
              opacity: checking ? 0.6 : 1,
            }}>
              <Icon name="bell" size={11} /> {checkDone ? "Done!" : checking ? "Checking…" : "Check"}
            </button>
          </div>
        }
      />

      <div style={{ flex: 1, overflow: "auto", padding: "0 20px 180px" }}>
        {/* Stats strip */}
        <div style={{
          display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, marginBottom: 16,
        }}>
          {[
            { l: "Active", v: SUBSCRIPTIONS.length },
            { l: "Auto-DL", v: SUBSCRIPTIONS.filter(s => s.auto).length, accent: true },
            { l: "Missed", v: SUBSCRIPTIONS.reduce((a, s) => a + s.missed, 0) },
          ].map(s => (
            <div key={s.l} style={{
              padding: "12px 14px",
              background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`, borderRadius: 8,
            }}>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.1em" }}>
                {s.l}
              </div>
              <div style={{
                fontFamily: "Geist, sans-serif", fontSize: 22, fontWeight: 600,
                letterSpacing: "-0.025em", marginTop: 4,
                color: s.accent ? v3.active : v3.text,
              }}>{s.v}</div>
            </div>
          ))}
        </div>

        {/* Sub list */}
        {SUBSCRIPTIONS.map(s => (
          <div key={s.id} onClick={() => onOpenSeries({
            id: s.id, title: s.title, kind: s.kind || "series", site: s.site,
            hue: s.hue, year: s.year || "", langs: s.langs || ["de-dub", "en-sub", "de-sub"],
            hosters: s.hosters || ["VOE", "Vidoza"], match: 1,
            url: s.series_url || s.url || "",
            isSubscribed: true, subId: s.id, auto: s.auto, notify: s.notify,
            cachedEpisodes: s.cachedEpisodes || null,
          })} style={{
            padding: "14px 0", borderBottom: `1px solid ${v3.borderSoft}`,
            display: "flex", alignItems: "center", gap: 12, cursor: "pointer",
          }}>
            <MediaCover title={s.title} cover={s.cover} hue={s.hue} kind={s.kind} width={44} />
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600, color: v3.text }}>
                {s.title}
              </div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 2 }}>
                {s.site} · last checked {s.lastChecked}
              </div>
              <div style={{ display: "flex", gap: 12, marginTop: 6, fontFamily: "Geist, sans-serif", fontSize: 10.5 }}>
                <span style={{ display: "flex", alignItems: "center", gap: 4, color: s.auto ? v3.active : v3.textMute }}>
                  <span style={{ width: 6, height: 6, borderRadius: "50%", background: s.auto ? v3.active : v3.borderSoft }}></span>
                  Auto
                </span>
                <span style={{ display: "flex", alignItems: "center", gap: 4, color: s.notify ? v3.text : v3.textMute }}>
                  <span style={{ width: 6, height: 6, borderRadius: "50%", background: s.notify ? v3.text : v3.borderSoft }}></span>
                  Notify
                </span>
              </div>
            </div>
            <Icon name="chevron-right" size={14} style={{ color: v3.textMute }} />
          </div>
        ))}
      </div>

      <MobileQueuePill onClick={onOpenQueue} />
      <MobileBottomNav active="subs" onNavigate={onNavigate} />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile Preferences                                               */
/* ---------------------------------------------------------------- */
function V3MobilePrefs({ onNavigate = () => {}, onOpenQueue = () => {}, liveProviders = null }) {
  const isServerMode = !!window.SERVER_MODE;
  const [showBrowser, setShowBrowser] = React.useState(false);
  const [downloadPath, setDownloadPath] = React.useState(PREFS.general.downloadPath);
  const [chunks, setChunks]               = React.useState(PREFS.downloads.chunks);
  const [hoster, setHoster]               = React.useState(PREFS.downloads.preferredHoster);
  const [retries, setRetries]             = React.useState(PREFS.downloads.retries);
  const [lang, setLang]                   = React.useState(PREFS.downloads.defaultLang);
  const [staggerDelay, setStaggerDelay]   = React.useState(PREFS.downloads.staggerDelay ?? 1);
  const [theme, setTheme]     = React.useState(PREFS.appearance.theme);
  const [density, setDensity] = React.useState(PREFS.appearance.density);
  const [accent, setAccent]   = React.useState(PREFS.appearance.accent);
  const [providers, setProviders] = React.useState(() => {
    const list = (liveProviders && liveProviders.length)
      ? liveProviders.map(p => {
          const k = typeof p === "string" ? p : (p.key || p.name || p.label || "");
          const l = typeof p === "string" ? p : (p.label || p.name || p.key || p);
          return { k, l, on: typeof p === "string" ? _providerEnabled(p) : (p.enabled !== false) };
        })
      : [
          { k: "aniworld",   l: "aniworld.to",   on: _providerEnabled("aniworld") },
          { k: "sto",        l: "s.to",          on: _providerEnabled("sto") },
          { k: "movie4k",    l: "movie4k.sx",    on: _providerEnabled("movie4k") },
          { k: "filmpalast", l: "filmpalast.to", on: _providerEnabled("filmpalast") },
        ];
    return list;
  });
  const [general, setGeneral] = React.useState({
    autoStart: PREFS.general.autoStart ?? true,
    animations: PREFS.general.animations ?? false,
    autoMobile: PREFS.general.autoRedirectMobile ?? true,
  });
  const [checkInterval, setCheckInterval] = React.useState(PREFS.subscriptions?.checkInterval ?? 6);
  const [appVersion, setAppVersion] = React.useState(null);
  const [clExpanded, setClExpanded] = React.useState(null);

  React.useEffect(() => {
    window.api?.info?.().then(d => { if (d?.version) setAppVersion(d.version); }).catch(() => {});
  }, []);

  React.useEffect(() => {
    if (!liveProviders) return;
    setProviders(liveProviders.map(p => {
      const k = typeof p === "string" ? p : (p.key || p.name || p.label || "");
      const l = typeof p === "string" ? p : (p.label || p.name || p.key || p);
      return { k, l, on: typeof p === "string" ? _providerEnabled(p) : (p.enabled !== false) };
    }));
  }, [liveProviders]);

  // Apply appearance on mount + on any change
  React.useEffect(() => {
    if (typeof window.applyAppearance === "function") {
      window.applyAppearance({ theme, density, accent });
    }
  }, [theme, density, accent]);

  const save = (updates) => {
    if (window.api?.savePreferences) {
      window.api.savePreferences(updates).catch(err => console.warn("[prefs] save:", err.message));
    }
  };

  const onBrowse = () => setShowBrowser(true);

  const onDirSelect = (selected) => {
    if (selected) { setDownloadPath(selected); PREFS.general.downloadPath = selected; save({ download_dir: selected }); }
  };

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      {showBrowser && (
        <DirBrowserModal
          initialPath={downloadPath}
          onSelect={onDirSelect}
          onClose={() => setShowBrowser(false)}
        />
      )}
      <StatusBar color={v3.text} />
      <MobileHeader title="Preferences" />

      <div style={{ flex: 1, overflow: "auto", padding: "0 20px 180px" }}>
        {/* Downloads group */}
        <MobilePrefGroup label="Downloads">
          {!isServerMode && (
            <MobilePrefRow label="Download directory" value={downloadPath} mono action onClick={onBrowse} />
          )}
          <MobilePrefRow label="Parallel chunks" value={String(chunks)} action
            onClick={() => {
              const v = +window.prompt("Parallel chunks (1–32)", String(chunks));
              if (v >= 1 && v <= 32) { setChunks(v); PREFS.downloads.chunks = v; save({ chunks: v }); }
            }} />
          <MobilePrefRow label="Preferred hoster" value={hoster} action
            onClick={() => {
              const opts = ["VOE", "Vidoza", "Doodstream", "Streamtape", "Filemoon", "Vidmoly"];
              const v = window.prompt(`Preferred hoster (${opts.join(", ")})`, hoster);
              if (v && opts.includes(v)) { setHoster(v); PREFS.downloads.preferredHoster = v; save({ preferred_hoster: v }); }
            }} />
          <MobilePrefRow label="Retry on failure" value={String(retries)} action
            onClick={() => {
              const v = +window.prompt("Retries", String(retries));
              if (v >= 0 && v <= 10) { setRetries(v); PREFS.downloads.retries = v; save({ retries: v }); }
            }} />
          <MobilePrefRow label="Episode stagger (s)" value={String(staggerDelay)} action
            onClick={() => {
              const v = +window.prompt("Seconds between download starts (0–30)", String(staggerDelay));
              if (!isNaN(v) && v >= 0 && v <= 30) { setStaggerDelay(v); PREFS.downloads.staggerDelay = v; save({ stagger_delay: v }); }
            }} />
        </MobilePrefGroup>

        <MobilePrefGroup label="Default language">
          <div style={{ display: "flex", gap: 6, padding: "12px 14px", borderTop: `1px solid ${v3.borderSoft}`, background: v3.bgRaised, borderRadius: "0 0 10px 10px" }}>
            {["de-dub", "en-sub", "de-sub"].map(l => {
              const on = l === lang;
              return (
                <button key={l} onClick={() => { setLang(l); PREFS.downloads.defaultLang = l; save({ default_language: l }); }} style={{
                  flex: 1,
                  background: on ? v3.text : "transparent",
                  color: on ? v3.bg : v3.text,
                  border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                  padding: "8px 0", borderRadius: 5,
                  fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                  letterSpacing: "0.06em", textTransform: "uppercase", cursor: "pointer",
                }}>{l}</button>
              );
            })}
          </div>
        </MobilePrefGroup>

        <MobilePrefGroup label="Appearance">
          <MobilePrefRowSegmented label="Theme" value={theme} options={[
            { k: "light", l: "Light" }, { k: "dark", l: "Dark" }, { k: "auto", l: "Auto" }
          ]} onChange={k => { setTheme(k); PREFS.appearance.theme = k; save({ theme: k }); }} />
          <MobilePrefRowSegmented label="Density" value={density} options={[
            { k: "comfortable", l: "Comfort." }, { k: "compact", l: "Compact" }
          ]} onChange={k => { setDensity(k); PREFS.appearance.density = k; save({ density: k }); }} />
          <MobilePrefRowSwatches label="Accent" value={accent} onChange={k => { setAccent(k); PREFS.appearance.accent = k; save({ accent: k }); }} />
        </MobilePrefGroup>

        <MobilePrefGroup label="General">
          <MobilePrefRowToggle label="Auto-start downloads" on={general.autoStart}
            onChange={v => { setGeneral(g => ({ ...g, autoStart: v })); save({ auto_start: v }); }} />
          <MobilePrefRowToggle label="Background animations" on={general.animations}
            onChange={v => { setGeneral(g => ({ ...g, animations: v })); save({ animations_enabled: v }); }} />
          <MobilePrefRowToggle label="Auto-redirect mobile" on={general.autoMobile}
            onChange={v => {
              setGeneral(g => ({ ...g, autoMobile: v }));
              PREFS.general.autoRedirectMobile = v;
              save({ auto_redirect_mobile: v });
              window.dispatchEvent(new Event("al:mobile-pref-changed"));
            }} />
        </MobilePrefGroup>

        <MobilePrefGroup label="Subscriptions">
          <MobilePrefRowSegmented label="Check interval" value={String(checkInterval)} options={[
            { k: "3",  l: "3h"  },
            { k: "6",  l: "6h"  },
            { k: "12", l: "12h" },
            { k: "24", l: "24h" },
          ]} onChange={k => {
            const v = Number(k);
            setCheckInterval(v);
            PREFS.subscriptions = { ...PREFS.subscriptions, checkInterval: v };
            save({ check_interval: v });
          }} />
        </MobilePrefGroup>

        <MobilePrefGroup label={liveProviders ? `Providers · ${providers.length} loaded` : "Providers"}>
          {providers.length === 0 && (
            <div style={{ padding: "16px 14px", fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.textMute, borderTop: `1px solid ${v3.borderSoft}` }}>
              No provider modules detected.
            </div>
          )}
          {providers.map(p => (
            <MobilePrefRowToggle key={p.k} label={p.l} on={p.on} onChange={v => {
              const next = providers.map(x => x.k === p.k ? { ...x, on: v } : x);
              setProviders(next);
              const obj = {};
              next.forEach(x => obj[x.k] = x.on);
              PREFS.providers = { ...PREFS.providers, ...obj };
              save({ providers: obj });
            }} />
          ))}
        </MobilePrefGroup>

        <MobilePrefGroup label="About">
          <MobilePrefRow label="Version" value={appVersion ? `v${appVersion}` : "v1.0.3"} mono />
          <MobilePrefRow label="Modules" value={`${providers.length} sites · ${liveProviders ? "live" : "—"}`} mono />
          <div style={{ borderTop: `1px solid ${v3.borderSoft}`, padding: "13px 14px" }}>
            <a href="https://discord.gg/5FvATPsPSa" target="_blank" rel="noopener noreferrer"
              style={{ display: "flex", alignItems: "center", justifyContent: "space-between", textDecoration: "none" }}>
              <span style={{ fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text }}>Bug reports</span>
              <span style={{ display: "flex", alignItems: "center", gap: 5, fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textDim }}>
                <Icon name="bug" size={11} />
                discord.gg/5FvATPsPSa ↗
              </span>
            </a>
          </div>
        </MobilePrefGroup>

        <MobilePrefGroup label="Changelog">
          {CHANGELOG.map(({ version: v, label, entries }) => {
            const isOpen = clExpanded === v;
            return (
              <div key={v} style={{ borderTop: `1px solid ${v3.borderSoft}` }}>
                <div
                  onClick={() => setClExpanded(isOpen ? null : v)}
                  style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "13px 14px", cursor: "pointer" }}
                >
                  <span style={{ display: "flex", alignItems: "center", gap: 7 }}>
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text }}>v{v}</span>
                    {label && (
                      <span style={{
                        fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.active,
                        textTransform: "uppercase", letterSpacing: "0.08em",
                        border: `1px solid ${v3.active}60`, borderRadius: 3, padding: "1px 4px",
                      }}>{label}</span>
                    )}
                  </span>
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute }}>{isOpen ? "▲" : "▼"}</span>
                </div>
                {isOpen && (
                  <ul style={{ margin: 0, padding: "0 14px 12px", listStyle: "none" }}>
                    {entries.map((e, i) => (
                      <li key={i} style={{ display: "flex", gap: 7, padding: "3px 0", fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.textDim }}>
                        <span style={{ color: v3.textMute, flexShrink: 0 }}>—</span>{e}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </MobilePrefGroup>
      </div>

      <MobileQueuePill onClick={onOpenQueue} />
      <MobileBottomNav active="prefs" onNavigate={onNavigate} />
    </div>
  );
}

function MobilePrefGroup({ label, children }) {
  return (
    <div style={{ marginBottom: 22 }}>
      <div style={{
        fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute,
        textTransform: "uppercase", letterSpacing: "0.1em",
        padding: "16px 4px 8px",
      }}>
        {label}
      </div>
      <div style={{
        background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`,
        borderRadius: 10, overflow: "hidden",
      }}>
        {children}
      </div>
    </div>
  );
}

function MobilePrefRow({ label, value, mono, action, onClick }) {
  return (
    <div onClick={onClick} style={{
      display: "flex", alignItems: "center", padding: "13px 14px",
      borderTop: `1px solid ${v3.borderSoft}`, cursor: onClick ? "pointer" : "default",
    }}>
      <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text }}>
        {label}
      </span>
      <span style={{
        fontFamily: mono ? "'Geist Mono', monospace" : "Geist, sans-serif",
        fontSize: mono ? 11 : 12.5, color: v3.textDim,
        marginRight: action ? 6 : 0,
        maxWidth: 180, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
      }}>
        {value}
      </span>
      {action && <Icon name="chevron-right" size={12} style={{ color: v3.textMute }} />}
    </div>
  );
}

function MobilePrefRowToggle({ label, on, onChange }) {
  return (
    <div style={{
      display: "flex", alignItems: "center", padding: "13px 14px",
      borderTop: `1px solid ${v3.borderSoft}`,
    }}>
      <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text }}>
        {label}
      </span>
      <div onClick={() => onChange && onChange(!on)} style={{
        width: 38, height: 22, borderRadius: 14, background: on ? v3.active : v3.borderSoft,
        position: "relative", cursor: "pointer",
      }}>
        <div style={{
          position: "absolute", top: 2, left: on ? 18 : 2, width: 18, height: 18,
          borderRadius: "50%", background: "#fff", transition: "left 0.15s",
          boxShadow: "0 1px 3px rgba(0,0,0,0.3)",
        }}></div>
      </div>
    </div>
  );
}

function MobilePrefRowSegmented({ label, value, options, onChange }) {
  return (
    <div style={{
      display: "flex", alignItems: "center", padding: "10px 14px",
      borderTop: `1px solid ${v3.borderSoft}`, gap: 12,
    }}>
      <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text }}>
        {label}
      </span>
      <div style={{ display: "flex", gap: 4, padding: 2, background: v3.bgInset, borderRadius: 6 }}>
        {options.map(o => {
          const on = o.k === value;
          return (
            <button key={o.k} onClick={() => onChange && onChange(o.k)} style={{
              background: on ? v3.text : "transparent",
              color: on ? v3.bg : v3.text,
              border: "none", padding: "5px 10px", borderRadius: 4,
              fontFamily: "Geist, sans-serif", fontSize: 11, fontWeight: 500, cursor: "pointer",
            }}>{o.l || o.k}</button>
          );
        })}
      </div>
    </div>
  );
}

function MobilePrefRowSwatches({ label, value, onChange }) {
  const colors = [
    { k: "moss",  c: "oklch(0.78 0.16 142)" },
    { k: "amber", c: "oklch(0.78 0.16 70)"  },
    { k: "sky",   c: "oklch(0.78 0.16 235)" },
    { k: "rose",  c: "oklch(0.78 0.16 18)"  },
  ];
  return (
    <div style={{
      display: "flex", alignItems: "center", padding: "13px 14px",
      borderTop: `1px solid ${v3.borderSoft}`,
    }}>
      <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text }}>
        {label}
      </span>
      <div style={{ display: "flex", gap: 6 }}>
        {colors.map(c => {
          const active = c.k === value;
          return (
            <div key={c.k} onClick={() => onChange && onChange(c.k)} style={{
              width: 22, height: 22, borderRadius: "50%", background: c.c,
              border: active ? `2px solid ${v3.text}` : "2px solid transparent",
              outline: active ? `1px solid ${v3.text}` : "none",
              outlineOffset: 2, cursor: "pointer",
            }} />
          );
        })}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile Search                                                    */
/* ---------------------------------------------------------------- */
function V3MobileSearch({ query = "", liveResults = null, searchProgress = null, onNavigate = () => {}, onOpenSeries = () => {}, onSearch = () => {} }) {
  const [inputVal, setInputVal] = React.useState(query);
  const doSearch = () => { if (inputVal.trim()) onSearch(inputVal.trim()); };
  const allResults = liveResults || SEARCH_RESULTS;

  const [activeType, setActiveType]   = React.useState("All");
  const [hiddenSites, setHiddenSites] = React.useState(new Set());
  const [sort, setSort]               = React.useState("Relevance");
  const [sortOpen, setSortOpen]       = React.useState(false);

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
  const results = React.useMemo(() => {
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
      <StatusBar color={v3.text} />

      {/* Search header */}
      <div style={{ padding: "4px 12px 12px", flexShrink: 0, display: "flex", alignItems: "center", gap: 8 }}>
        <button onClick={() => onNavigate("home")} style={{
          background: "transparent", border: "none", color: v3.textDim, padding: 6, cursor: "pointer",
        }}>
          <Icon name="chevron-right" size={18} style={{ transform: "rotate(180deg)" }} />
        </button>
        <div style={{
          flex: 1, display: "flex", alignItems: "center", gap: 9,
          background: v3.bgRaised, border: `1px solid ${v3.border}`, borderRadius: 10, padding: "9px 12px",
        }}>
          <Icon name="search" size={14} style={{ color: v3.textMute }} />
          <input
            value={inputVal}
            autoFocus
            placeholder="Search or paste URL…"
            onChange={e => setInputVal(e.target.value)}
            onKeyDown={e => { if (e.key === "Enter") doSearch(); }}
            style={{ flex: 1, background: "transparent", border: "none", outline: "none", color: v3.text, fontFamily: "Geist, sans-serif", fontSize: 14 }}
          />
          {inputVal.trim() && (
            <button onClick={doSearch} style={{ background: "none", border: "none", color: v3.textDim, padding: 0, cursor: "pointer", display: "flex" }}>
              <Icon name="chevron-right" size={16} />
            </button>
          )}
        </div>
      </div>

      {searchProgress && (
        <_SearchProgressStrip
          searched={searchProgress.searched}
          total={searchProgress.total}
          sites={searchProgress.sites}
          done={searchProgress.done}
          padding="0 16px 10px"
          fontSize={9.5}
        />
      )}

      {/* Type filter chips */}
      <div style={{ padding: "0 16px 8px", display: "flex", gap: 6, overflowX: "auto", flexShrink: 0 }}>
        {["All", "Anime", "Series", "Movies"].map(type => {
          const active = activeType === type;
          return (
            <button key={type} onClick={() => setActiveType(type)} style={{
              flexShrink: 0,
              background: active ? v3.text : "transparent",
              color: active ? v3.bg : v3.text,
              border: `1px solid ${active ? v3.text : v3.borderSoft}`,
              padding: "5px 12px", borderRadius: 999, fontFamily: "Geist, sans-serif", fontSize: 11.5, fontWeight: 500,
              display: "flex", alignItems: "center", gap: 5, cursor: "pointer",
            }}>
              {type}
              {typeCounts[type] > 0 && (
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, opacity: 0.7 }}>{typeCounts[type]}</span>
              )}
            </button>
          );
        })}
      </div>

      {/* Provider filter chips */}
      {availableSites.length > 0 && (
        <div style={{ padding: "0 16px 10px", display: "flex", gap: 6, overflowX: "auto", flexShrink: 0 }}>
          {availableSites.map(site => {
            const active = !hiddenSites.has(site);
            return (
              <button key={site} onClick={() => toggleSite(site)} style={{
                flexShrink: 0,
                background: active ? "oklch(0.78 0.16 142 / 0.12)" : "transparent",
                border: `1px solid ${active ? "oklch(0.78 0.16 142 / 0.55)" : v3.borderSoft}`,
                padding: "5px 11px", borderRadius: 999,
                fontFamily: "'Geist Mono', monospace", fontSize: 10.5,
                color: active ? v3.text : v3.textMute,
                cursor: "pointer", letterSpacing: "0.02em",
                display: "flex", alignItems: "center", gap: 5,
              }}>
                {site}
                <span style={{ opacity: 0.55, fontSize: 9.5 }}>{siteCount(site)}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* Result count + sort */}
      <div style={{ padding: "0 20px 10px", display: "flex", alignItems: "center", justifyContent: "space-between", flexShrink: 0 }}>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.1em" }}>
          {results.length} match{results.length !== 1 ? "es" : ""} · {providerCount} provider{providerCount !== 1 ? "s" : ""}
        </span>
        <div style={{ position: "relative" }}>
          <button onClick={() => setSortOpen(o => !o)} style={{
            background: "none", border: "none", color: v3.textDim, cursor: "pointer",
            display: "flex", alignItems: "center", gap: 4,
            fontFamily: "Geist, sans-serif", fontSize: 11, padding: 0,
          }}>
            Sort: <span style={{ color: v3.text }}>{sort}</span>
            <Icon name="chevron-down" size={10} style={{ transition: "transform 0.15s", transform: sortOpen ? "rotate(180deg)" : "none" }} />
          </button>
          {sortOpen && (
            <div style={{
              position: "absolute", right: 0, top: "100%", marginTop: 4,
              background: v3.bgCard || "oklch(0.18 0.005 270)",
              border: `1px solid ${v3.border}`,
              borderRadius: 8, overflow: "hidden",
              minWidth: 120, zIndex: 50,
              boxShadow: "0 8px 24px rgba(0,0,0,0.4)",
            }}>
              {SORT_OPTIONS.map(opt => {
                const isActive = opt === sort;
                return (
                  <button key={opt}
                    onClick={() => { setSort(opt); setSortOpen(false); }}
                    style={{
                      display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12,
                      width: "100%", textAlign: "left",
                      background: "transparent",
                      color: isActive ? "oklch(0.78 0.16 142)" : v3.textDim,
                      fontWeight: isActive ? 500 : 400,
                      border: "none", padding: "8px 12px",
                      fontFamily: "Geist, sans-serif", fontSize: 12, cursor: "pointer",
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

      {/* Grid — 3 × 100 px cards, same density as homepage carousels */}
      <div style={{ flex: 1, overflow: "auto", padding: "0 20px 130px" }}>
        {results.length > 0 ? (
          <div style={{ display: "flex", flexWrap: "wrap", gap: "14px 10px" }}>
            {results.map(it => (
              <div key={it.id} onClick={() => onOpenSeries(it)} style={{ cursor: "pointer", width: 100, flexShrink: 0 }}>
                <div style={{ position: "relative" }}>
                  <MediaCover title={it.title} cover={it.cover} hue={it.hue} kind={it.kind} width="100%" aspect="2/3" />
                  <div style={{
                    position: "absolute", left: 4, right: 4, bottom: 4, height: 2,
                    background: "rgba(0,0,0,0.4)", borderRadius: 1, overflow: "hidden",
                  }}>
                    <div style={{ width: `${it.match * 100}%`, height: "100%", background: v3.text }}></div>
                  </div>
                </div>
                <div style={{
                  fontFamily: "Geist, sans-serif", fontWeight: 500, fontSize: 11, color: v3.text,
                  marginTop: 6, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                }}>{it.title}</div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute, marginTop: 1 }}>
                  {it.site}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div style={{
            display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
            height: "60%", gap: 12, color: v3.textMute,
          }}>
            <Icon name="search" size={28} />
            <span style={{ fontFamily: "Geist, sans-serif", fontSize: 13 }}>No results match the active filters</span>
          </div>
        )}
      </div>

      <MobileBottomNav active="home" onNavigate={onNavigate} />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile Download Sheet (full-screen, not a centered dialog)      */
/* ---------------------------------------------------------------- */
function V3MobileDownloadSheet({ series, onClose = () => {} }) {
  const s = series || SEARCH_RESULTS[0] || {};
  const langs = _sortLangsPreferred(s.langs && s.langs.length ? s.langs : ["de-dub", "en-sub", "de-sub"]);
  const hosters = s.hosters && s.hosters.length ? s.hosters : ["VOE", "Vidoza"];
  const sources = s.sources && s.sources.length > 1 ? s.sources : null;
  const defaultSite = sources
    ? (sources.find(so => so.site === _preferredSite(s.kind || "series"))?.site ?? sources[0].site)
    : null;
  const [availLangs, setAvailLangs] = React.useState(langs);
  const [lang, setLang]           = React.useState(_matchLang(PREFS.downloads.defaultLang, langs));
  const [selectedSite, setSelectedSite] = React.useState(defaultSite);
  const [openEpSources, setOpenEpSources] = React.useState({});
  const [epSourcesCache, setEpSourcesCache] = React.useState({});
  const [sel, setSel]             = React.useState(() => {
    if (s.preselect && s.preselect.length) {
      return Object.fromEntries(s.preselect.map(p => [`${p.season}-${p.episode}`, true]));
    }
    return {};
  });
  const [openSeasons, setOpenSeasons] = React.useState(() => {
    const open = {};
    if (s.preselect && s.preselect.length) {
      s.preselect.forEach(p => { open[p.season] = true; });
    }
    return open;
  });
  const [downloading, setDl]      = React.useState(false);
  const [playItem, setPlayItem]   = React.useState(null);
  const helper = useHelper();
  const [subscribed, setSubscribed]   = React.useState(s.isSubscribed ?? false);
  const [subscribing, setSubscribing] = React.useState(false);
  const [auto, setAuto]   = React.useState(s.auto   ?? false);
  const [notify, setNotify] = React.useState(s.notify ?? true);
  const total = Object.values(sel).filter(Boolean).length;
  const isServerMode = !!window.SERVER_MODE;

  const onPatchSub = async (patch) => {
    const id = s.subId || s.id;
    if (!id || !window.api?.updateSubscription) return;
    try { await window.api.updateSubscription(id, patch); }
    catch (err) { console.warn("[mobile sheet] updateSubscription:", err.message); }
  };

  const onStartDownload = async () => {
    const skind = s.kind || "series";
    const eps = [];
    seasons.forEach(sea => sea.episodes.forEach(ep => {
      if (!sel[`${sea.n}-${ep.n}`]) return;
      const sortedUrls = _sortSourcesByOverride(ep.allUrls, selectedSite, ep.movie ? "movie" : skind);
      const primaryUrl = sortedUrls && sortedUrls.length ? sortedUrls[0].url : ep.url;
      // Movies carry no season/episode so the backend files them under Movies/.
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
            console.warn("[mobile sheet] download-direct:", err.message);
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
      console.warn("[mobile sheet] download:", err.message);
      setDl(false);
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
      console.warn("[mobile sheet] subscribe:", err.message);
    } finally {
      setSubscribing(false);
    }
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
        console.warn("[mobile-sheet] toggleEpSources:", err.message);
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
        console.warn("[mobile-sheet] download-direct:", err.message);
      }
    } else {
      try {
        await window.liveActions.startDownload(
          [sourceEpisode], s.title, source.language || lang,
          s.url || s.series_url || "", s.site || "", s.cover || "", source.hoster || ""
        );
      } catch (err) {
        console.warn("[mobile-sheet] download source:", err.message);
      }
    }
  };

  // Live episode fetch — same pattern as V3DownloadModal (desktop). If a
  // cached episode list is available (global, server-side), it's served
  // immediately (marked `cached: true`); we render it right away and
  // silently kick a force-refresh request, showing a spinner meanwhile.
  const [liveSeasons, setLiveSeasons] = React.useState(() => {
    const cached = _parseEpisodeData(s.cachedEpisodes, s.title);
    if (cached?.seasons?.length) setOpenSeasons({ [cached.seasons[0].n]: true });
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
      const seasons = parsed ? parsed.seasons : [];
      if (seasons.length) setOpenSeasons({ [seasons[0].n]: true });
      setLiveSeasons(seasons);
      setEpStatus({ loading: false, refreshing, error: null });
    };
    window.api.episodes(url, sources)
      .then(data => {
        if (cancelled) return;
        if (data?.cached) {
          applyData(data, true);
          window.api.episodes(url, sources, { forceRefresh: true })
            .then(fresh => applyData(fresh, false))
            .catch(err => {
              if (cancelled) return;
              console.warn("[mobile-sheet] episodes refresh:", err.message);
              setEpStatus(prev => ({ ...prev, refreshing: false }));
            });
        } else {
          applyData(data, false);
        }
      })
      .catch(err => {
        if (cancelled) return;
        console.warn("[mobile-sheet] episodes:", err.message);
        setEpStatus({ loading: false, refreshing: false, error: err.message });
      });
    return () => { cancelled = true; };
  }, [url]);

  const seasons = (liveSeasons && liveSeasons.length)
    ? liveSeasons
    : (SAMPLE_SEASONS && SAMPLE_SEASONS.length ? SAMPLE_SEASONS : []);

  // Hoster picker — anchored to the first selected episode/movie (or the
  // first episode overall if nothing is selected yet).
  const firstEpForHosters = React.useMemo(() => {
    for (const sea of seasons) {
      for (const ep of sea.episodes) {
        if (sel[`${sea.n}-${ep.n}`]) return ep;
      }
    }
    return seasons[0]?.episodes?.[0] || null;
  }, [seasons, sel]);
  const hosterAnchorUrls = firstEpForHosters
    ? _sortSourcesByOverride(firstEpForHosters.allUrls, selectedSite, firstEpForHosters.movie ? "movie" : (s.kind || "series"))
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
      position: "absolute", inset: 0, background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", zIndex: 50,
    }}>
      <StatusBar color={v3.text} />

      {/* Header */}
      <div style={{
        padding: "4px 20px 16px", flexShrink: 0, display: "flex", gap: 12, alignItems: "flex-start",
        borderBottom: `1px solid ${v3.borderSoft}`,
      }}>
        <MediaCover title={s.title} cover={s.cover} hue={s.hue} kind={s.kind} width={80} />
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 6, fontFamily: "'Geist Mono', monospace", fontSize: 9, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 6 }}>
            {s.kind} · {s.site || "aniworld.to"} · {s.year || "2024"}
          </div>
          <div style={{ fontFamily: "Geist, sans-serif", fontSize: 18, fontWeight: 600, letterSpacing: "-0.02em", lineHeight: 1.15, marginBottom: 10 }}>
            {s.title}
          </div>
          {(epStatus.loading || epStatus.refreshing) && seasons.length > 0 ? (
            <div style={{ display: "flex", alignItems: "center", gap: 6, fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim }}>
              <V3MiniSpinner size={10} color={v3.textDim} />
              Checking for new episodes…
            </div>
          ) : (
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim }}>
              {(s.hosters || ["VOE","Vidoza"]).length} hosters · {langs.length} languages
            </div>
          )}
        </div>
        <button onClick={onClose} style={{
          background: "transparent", border: "none", color: v3.textDim, padding: 4, marginTop: -4, marginRight: -4, cursor: "pointer",
        }}>
          <Icon name="close" size={20} />
        </button>
      </div>

      {/* Language toggle — only available tracks */}
      <div style={{ padding: "12px 20px", display: "flex", gap: 6, flexShrink: 0, borderBottom: `1px solid ${v3.borderSoft}` }}>
        {availLangs.map(l => {
          const active = lang === l;
          return (
            <button key={l} onClick={() => setLang(l)} style={{
              flex: 1,
              background: active ? v3.text : "transparent",
              color: active ? v3.bg : v3.text,
              border: `1px solid ${active ? v3.text : v3.borderSoft}`,
              padding: "8px 0", borderRadius: 5,
              fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
              letterSpacing: "0.06em", textTransform: "uppercase", cursor: "pointer",
            }}>{l}</button>
          );
        })}
      </div>

      {/* Site + Hoster pickers */}
      {(sources || liveHosters.length > 1) && (
        <div style={{ padding: "12px 20px", display: "flex", flexDirection: "column", gap: 10, flexShrink: 0, borderBottom: `1px solid ${v3.borderSoft}` }}>
          {sources && (
            <div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 6 }}>
                Site
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {sources.map((so, i) => {
                  const on = selectedSite === so.site;
                  return (
                    <button key={so.site} onClick={() => setSelectedSite(so.site)} style={{
                      background: on ? v3.text : "transparent", color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "6px 10px", borderRadius: 5,
                      fontFamily: "'Geist Mono', monospace", fontSize: 10.5, fontWeight: 600,
                      cursor: "pointer", display: "flex", alignItems: "center", gap: 5,
                    }}>
                      {so.site}
                      {i > 0 && !on && <span style={{ fontSize: 8.5, opacity: 0.5, textTransform: "uppercase" }}>fallback</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          {liveHosters.length > 1 && (
            <div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 6 }}>
                Hoster
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {liveHosters.map(h => {
                  const on = selectedHoster === h;
                  return (
                    <button key={h} onClick={() => setSelectedHoster(h)} style={{
                      background: on ? v3.text : "transparent", color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "6px 10px", borderRadius: 5,
                      fontFamily: "'Geist Mono', monospace", fontSize: 10.5, fontWeight: 600,
                      cursor: "pointer",
                    }}>{h}</button>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}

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
            padding: "10px 20px", display: "flex", gap: 6, overflowX: "auto", flexShrink: 0,
            borderBottom: `1px solid ${v3.borderSoft}`,
          }}>
            {qsActions.map(({ label, fn }) => (
              <button key={label} onClick={fn} style={{
                flexShrink: 0,
                background: "transparent", border: `1px solid ${v3.borderSoft}`,
                padding: "5px 12px", borderRadius: 999, fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim,
                cursor: "pointer",
              }}>{label}</button>
            ))}
          </div>
        );
      })()}

      {/* Episode tree */}
      <div style={{ flex: 1, overflow: "auto", padding: "8px 0 110px" }}>
        {epStatus.loading && (
          <div style={{ padding: "48px 20px", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute }}>
            Fetching episodes…
          </div>
        )}
        {!epStatus.loading && seasons.length === 0 && (
          <div style={{ padding: "48px 20px", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute, lineHeight: 1.6 }}>
            {epStatus.error
              ? `Couldn't load episodes: ${epStatus.error}`
              : url
                ? "No episodes found for this title."
                : "No URL — select from search results to load episodes."}
          </div>
        )}
        {!epStatus.loading && seasons.map(season => (
          <div key={season.n}>
            <button onClick={() => setOpenSeasons(o => ({ ...o, [season.n]: !o[season.n] }))} style={{
              width: "100%", display: "flex", alignItems: "center", gap: 10,
              padding: "12px 20px", background: "transparent", border: "none", cursor: "pointer",
              color: v3.text, fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600,
              textAlign: "left",
            }}>
              <Icon name={openSeasons[season.n] ? "chevron-down" : "chevron-right"} size={12} style={{ color: v3.textDim }} />
              {season.isMovie ? "Film" : `Season ${season.n}`}
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, fontWeight: 400 }}>
                {season.isMovie ? (season.year || "movie") : `${season.episodes.length} eps`}
              </span>
              <div style={{ flex: 1 }}></div>
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim, fontWeight: 400 }}>
                {season.episodes.filter(e => sel[`${season.n}-${e.n}`]).length} sel
              </span>
            </button>

            {openSeasons[season.n] && season.episodes.map(ep => {
              const key = `${season.n}-${ep.n}`;
              const checked = !!sel[key];
              const epKey = `S${String(season.n).padStart(2,"0")}E${String(ep.n).padStart(2,"0")}`;
              const helperPath = ep.movie ? helperMatch.moviePath : helperMatch.episodeFiles.get(epKey);
              const watched = ep.watched || (helperPath && _isFinishedProgress(progressMap["helper:" + helperPath]));
              const isSourcesOpen = openEpSources[key];
              const sourceCache = epSourcesCache[key];
              return (
                <div key={key}>
                <label onClick={(e) => {
                  e.preventDefault();
                  setSel(s => ({ ...s, [key]: !s[key] }));
                }} style={{
                  display: "flex", alignItems: "center", gap: 12, padding: "10px 20px 10px 42px",
                  cursor: "pointer",
                  background: checked ? `${v3.text}05` : "transparent",
                }}>
                  <div style={{
                    width: 18, height: 18, borderRadius: 4,
                    border: `1.5px solid ${checked ? v3.text : v3.borderSoft}`,
                    background: checked ? v3.text : "transparent",
                    display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
                  }}>
                    {checked && <Icon name="check" size={12} style={{ color: v3.bg }} />}
                  </div>
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, width: 28 }}>
                    E{String(ep.n).padStart(2, "0")}
                  </span>
                  <span style={{ flex: 1, fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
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
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.active, letterSpacing: "0.08em" }}>
                      ✓
                    </span>
                  )}
                  {watched && (
                    <span title="Already watched" style={{ display: "flex", alignItems: "center", color: v3.textMute, flexShrink: 0 }}>
                      <Icon name="check" size={11} />
                    </span>
                  )}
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
                          const _su = _sortSourcesByOverride(ep.allUrls, selectedSite, ep.movie ? "movie" : (s.kind || "series"));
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
                </label>

                {isSourcesOpen && (
                  <div style={{
                    padding: "10px 20px 10px 42px", background: `${v3.bg}cc`,
                    display: "flex", flexDirection: "column", gap: 8,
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
                          color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                        }}>
                          {source.site} · {source.hoster}
                        </span>
                        {source.language && (
                          <span style={{
                            fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute,
                            background: v3.borderSoft, padding: "2px 6px", borderRadius: 3,
                            textTransform: "uppercase", letterSpacing: "0.04em", flexShrink: 0,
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
        ))}
      </div>

      {/* Bottom action bar */}
      <div style={{
        position: "absolute", left: 0, right: 0, bottom: 0,
        background: v3.bgRaised, borderTop: `1px solid ${v3.border}`,
        padding: "12px 20px",
        paddingBottom: "max(12px, env(safe-area-inset-bottom))",
      }}>
        <div style={{ display: "flex", alignItems: "center", marginBottom: 10 }}>
          <div style={{ flex: 1 }}>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600, color: v3.text }}>
              {total} episodes
            </div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 1 }}>
              ≈ {(total * 0.45).toFixed(1)} GB · ~{Math.max(1, Math.round(total * 1.8))} min
            </div>
          </div>
          {subscribed ? (
            <div style={{ display: "flex", gap: 6 }}>
              <button onClick={() => { const v = !auto; setAuto(v); onPatchSub({ auto_download: v }); }} style={{
                background: auto ? v3.active : "transparent",
                border: `1px solid ${auto ? v3.active : v3.borderSoft}`,
                color: auto ? "#fff" : v3.textDim,
                padding: "7px 10px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 11,
                cursor: "pointer", display: "flex", alignItems: "center", gap: 4,
              }}>
                <Icon name="download" size={10} /> Auto
              </button>
              <button onClick={() => { const v = !notify; setNotify(v); onPatchSub({ notify: v }); }} style={{
                background: notify ? v3.text : "transparent",
                border: `1px solid ${notify ? v3.text : v3.borderSoft}`,
                color: notify ? v3.bg : v3.textDim,
                padding: "7px 10px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 11,
                cursor: "pointer", display: "flex", alignItems: "center", gap: 4,
              }}>
                <Icon name="bell" size={10} /> Notify
              </button>
            </div>
          ) : (
            <button onClick={onSubscribe} disabled={subscribing} style={{
              background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
              padding: "8px 12px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12,
              cursor: subscribing ? "default" : "pointer",
              display: "flex", alignItems: "center", gap: 5, opacity: subscribing ? 0.6 : 1,
            }}>
              <Icon name="star" size={11} /> {subscribing ? "Subscribing…" : "Subscribe"}
            </button>
          )}
        </div>
        <button onClick={onStartDownload} disabled={downloading || total === 0} style={{
          width: "100%", background: v3.text, color: v3.bg, border: "none",
          padding: "13px 0", borderRadius: 6, fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 600,
          cursor: downloading || total === 0 ? "not-allowed" : "pointer",
          opacity: total === 0 ? 0.5 : 1,
          display: "flex", alignItems: "center", justifyContent: "center", gap: 6,
        }}>
          <Icon name="download" size={13} /> {downloading ? "Queuing…" : `Start download · ${total}`}
        </button>
      </div>
      {playItem && <V3VideoPlayer item={playItem} onClose={() => setPlayItem(null)} />}
    </div>
  );
}

Object.assign(window, {
  V3MobileLibrary, V3MobileSubs, V3MobilePrefs, V3MobileSearch, V3MobileDownloadSheet,
  MobileBottomNav, MobileHeader, MobileQueuePill,
});
