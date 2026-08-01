/* v3-queue.jsx — Download queue modal + Movie download modal.
 *
 * Both modals match the V3 (editorial) aesthetic from v3-editorial-hero.jsx:
 *   - dark surfaces (v3.bgRaised), soft borders, Geist / Geist Mono
 *   - moss-green accent (v3.active) ONLY for the "downloading right now" state
 *   - no decorative iconography; placeholder cover art via <MediaCover>
 *
 * Exposed globals:
 *   V3QueueModal     ({ onClose })            — desktop queue panel
 *   V3MovieModal     ({ series, onClose })    — desktop one-shot movie modal
 *   V3MobileQueueSheet ({ onClose })          — mobile bottom-sheet queue
 *   V3MobileMovieSheet ({ series, onClose })  — mobile bottom-sheet movie modal
 */

/* ---------------------------------------------------------------- */
/* Shared bits                                                      */
/* ---------------------------------------------------------------- */

// Preferred source site per content kind. Used to initialise the site
// picker and to sort all_urls before sending to the backend.
const SITE_PREFS = {
  movie:  "kinoger.com",
  series: "s.to",
  anime:  "aniworld.to",
};

function _preferredSite(kind) {
  return SITE_PREFS[kind] || SITE_PREFS[kind === "tv" ? "series" : null] || null;
}

// Reorder a sources/all_urls array so the preferred site comes first.
function _sortSourcesByPref(sources, kind) {
  if (!sources || sources.length <= 1) return sources;
  const pref = _preferredSite(kind);
  if (!pref) return sources;
  const match = sources.find(s => s.site === pref || (s.url || "").includes(pref));
  if (!match) return sources;
  return [match, ...sources.filter(s => s !== match)];
}

// Like _sortSourcesByPref, but honours a user-picked site (from the modal's
// Site picker) before falling back to the global per-kind preference.
function _sortSourcesByOverride(sources, override, kind) {
  if (!sources || sources.length <= 1) return sources;
  if (override) {
    const match = sources.find(s => s.site === override);
    if (match) return [match, ...sources.filter(s => s !== match)];
  }
  return _sortSourcesByPref(sources, kind);
}

function _qHueFor(title) {
  let h = 0;
  for (let i = 0; i < (title || "").length; i++) h = (h * 31 + title.charCodeAt(i)) >>> 0;
  return h % 360;
}

/* tiny single-row progress strip used in the queue list */
function QueueProgressBar({ pct, active }) {
  return (
    <div style={{
      height: 3, width: "100%", borderRadius: 2,
      background: "rgba(255,255,255,0.06)", overflow: "hidden",
    }}>
      <div style={{
        height: "100%", width: `${Math.max(0, Math.min(100, pct))}%`,
        background: active ? v3.active : v3.textDim,
        transition: "width .35s ease",
      }} />
    </div>
  );
}

/* one queue row */
function QueueRow({ item, onCancel, onRestart, onPlay, onFetchFile }) {
  const isActive = item.status === "downloading";
  const isDone   = item.status === "complete";
  const isError  = item.status === "error";
  const isConverting = item.stage === "converting";
  const hue = item.hue ?? _qHueFor(item.title);

  let statusLabel = "Queued";
  let statusColor = v3.textMute;
  if (isActive) {
    statusLabel = isConverting
      ? `Converting · ${item.pct}%`
      : `${item.pct}% · ${item.speed} · ETA ${item.eta}`;
    statusColor = v3.active;
  }
  else if (isDone) {
    if (item.is_direct) { statusLabel = item.ready ? "Ready to save" : "Done"; statusColor = item.ready ? v3.active : v3.textDim; }
    else                 { statusLabel = `Done · ${item.size}`;       statusColor = v3.textDim; }
  }
  else if (isError)  { statusLabel = item.error || "Failed";        statusColor = "oklch(0.72 0.16 28)"; }
  else               { statusLabel = `Queued · ${item.size || "—"}`; }

  return (
    <div style={{
      display: "grid", gridTemplateColumns: "44px 1fr auto", gap: 14, alignItems: "center",
      padding: "14px 32px", borderTop: `1px solid ${v3.borderSoft}40`,
      opacity: isDone ? 0.7 : 1,
    }}>
      <MediaCover title={item.title} hue={hue} kind={item.kind || (item.ep === "—" ? "movie" : "series")} width={44} />

      <div style={{ minWidth: 0 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginBottom: 4 }}>
          <span style={{
            fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 600, color: v3.text,
            overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: 360,
          }}>
            {item.title}
          </span>
          {item.ep && item.ep !== "—" && (
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, letterSpacing: "0.04em" }}>
              {item.ep}
            </span>
          )}
          {item.helper && (
            <span style={{
              fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.active,
              border: `1px solid ${v3.active}60`, borderRadius: 4, padding: "1px 5px",
              letterSpacing: "0.04em", textTransform: "uppercase",
            }}>
              Helper
            </span>
          )}
          <div style={{ flex: 1 }} />
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: statusColor, letterSpacing: "0.02em" }}>
            {statusLabel}
          </span>
        </div>

        <QueueProgressBar pct={isDone ? 100 : item.pct} active={isActive} />
      </div>

      <div style={{ display: "flex", gap: 4 }}>
        {isDone && item.file_path && onPlay && (
          <button onClick={onPlay} title="Watch" style={{ ...iconBtn(), color: v3.active, borderColor: v3.active + "60" }}>
            <Icon name="play" size={12} />
          </button>
        )}
        {(isError || isDone) && (
          item.is_direct
            ? (item.ready && onFetchFile && (
                <button onClick={onFetchFile} title="Save to device" style={{ ...iconBtn(), color: v3.active, borderColor: v3.active + "60" }}>
                  <Icon name="download" size={12} />
                </button>
              ))
            : (!item.helper && (
                <button onClick={onRestart} title="Restart" style={iconBtn()}>
                  <Icon name="download" size={12} />
                </button>
              ))
        )}
        <button onClick={onCancel} title={isDone ? "Remove" : "Cancel"} style={iconBtn()}>
          <Icon name="close" size={12} />
        </button>
      </div>
    </div>
  );
}

function iconBtn() {
  return {
    background: "transparent", border: `1px solid ${v3.borderSoft}`,
    color: v3.textDim, width: 28, height: 28, borderRadius: 5,
    display: "flex", alignItems: "center", justifyContent: "center",
    cursor: "pointer",
  };
}

/* V3VideoPlayer is defined in shared.jsx (loads before this file).  */

/* ---------------------------------------------------------------- */
/* V3QueueModal — desktop                                           */
/* ---------------------------------------------------------------- */
function V3QueueModal({ onClose = () => {}, items = null }) {
  // Allow caller to inject items (Live wrapper does); else mock data.
  const [queue, setQueue] = React.useState(items || SAMPLE_QUEUE);
  const [tab, setTab]     = React.useState("active");
  const [playing, setPlaying] = React.useState(null);

  // ids the user just cancelled/removed or restarted, applied optimistically
  // and re-applied on every poll until the server confirms the change —
  // otherwise the next 2s poll's stale snapshot overwrites the local edit
  // and the row "comes back" for a beat.
  const pendingRemovalsRef = React.useRef(new Set());
  const pendingRestartsRef = React.useRef(new Set());

  // If the host passes new items prop, keep state in sync (while reconciling
  // any in-flight optimistic edits against the freshly polled snapshot).
  React.useEffect(() => {
    if (!items) return;
    const stillPresent = new Set(items.map(q => q.id));
    for (const id of pendingRemovalsRef.current) {
      if (!stillPresent.has(id)) pendingRemovalsRef.current.delete(id);
    }
    let next = items.filter(q => !pendingRemovalsRef.current.has(q.id));
    next = next.map(q => {
      if (!pendingRestartsRef.current.has(q.id)) return q;
      if (q.status === "error" || q.status === "complete") {
        return { ...q, status: "queued", pct: 0 };
      }
      pendingRestartsRef.current.delete(q.id);
      return q;
    });
    setQueue(next);
  }, [items]);

  const active    = queue.filter(q => q.status === "downloading");
  const queued    = queue.filter(q => q.status === "queued");
  const complete  = queue.filter(q => q.status === "complete");
  const errored   = queue.filter(q => q.status === "error");

  const groups = {
    active:   active,
    queued:   queued,
    complete: complete,
  };
  const tabCounts = {
    active:   active.length,
    queued:   queued.length,
    complete: complete.length,
  };

  // aggregate stats
  const totalPct = active.length
    ? Math.round(active.reduce((a, q) => a + q.pct, 0) / active.length)
    : 0;
  const totalSpeed = active.reduce((a, q) => {
    const m = String(q.speed || "").match(/([\d.]+)/);
    return a + (m ? parseFloat(m[1]) : 0);
  }, 0).toFixed(1);

  // local action helpers — also call API hooks if exposed
  const cancelOne = (id) => {
    const item = queue.find(q => q.id === id);
    pendingRemovalsRef.current.add(id);
    setQueue(qs => qs.filter(q => q.id !== id));
    if (item?.helper) {
      window.helperClient?.cancelDownload(item.helperId).catch(() => {});
    } else if (window.liveActions?.cancelDownload) {
      window.liveActions.cancelDownload(id);
    }
  };
  const restartOne = (id) => {
    pendingRestartsRef.current.add(id);
    setQueue(qs => qs.map(q => q.id === id ? { ...q, status: "queued", pct: 0 } : q));
    if (window.liveActions?.restartDownload) window.liveActions.restartDownload(id);
  };
  const fetchFileOne = (id) => {
    const a = document.createElement("a");
    a.href = `/api/download-direct/fetch/${id}`;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    // The server deletes the temp file once it's been streamed — drop the row
    // from the list shortly after so it doesn't linger as "Ready to save".
    pendingRemovalsRef.current.add(id);
    setTimeout(() => setQueue(qs => qs.filter(q => q.id !== id)), 1500);
  };

  return (
    <div onClick={onClose} style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(8px)",
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        width: 720, maxHeight: 760, background: v3.bgRaised,
        border: `1px solid ${v3.border}`, borderRadius: 12,
        display: "flex", flexDirection: "column", overflow: "hidden",
        boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
      }}>
        {/* Header */}
        <div style={{
          padding: "24px 32px 18px", borderBottom: `1px solid ${v3.borderSoft}`,
          display: "flex", gap: 20, alignItems: "flex-start",
        }}>
          <div style={{ flex: 1 }}>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Transfers
            </div>
            <div style={{ display: "flex", alignItems: "baseline", gap: 14 }}>
              <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: 24, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
                Download queue
              </h2>
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textDim }}>
                {active.length} active · {queued.length} queued · {totalSpeed} MB/s · {totalPct}%
              </span>
            </div>
          </div>

          {/* Aggregate ring */}
          <div style={{ position: "relative", width: 44, height: 44 }}>
            <svg width="44" height="44" viewBox="0 0 44 44">
              <circle cx="22" cy="22" r="18" fill="none" stroke={v3.borderSoft} strokeWidth="3" />
              <circle cx="22" cy="22" r="18" fill="none" stroke={v3.active} strokeWidth="3"
                strokeDasharray={`${(totalPct/100) * 113.1} 113.1`} strokeLinecap="round"
                transform="rotate(-90 22 22)" />
            </svg>
            <div style={{
              position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
              fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.text, fontWeight: 600,
            }}>{totalPct}</div>
          </div>

          <button onClick={onClose} style={{
            background: "transparent", border: "none", color: v3.textDim, cursor: "pointer",
            padding: 6, marginRight: -4, marginTop: -4,
          }}>
            <Icon name="close" size={18} />
          </button>
        </div>

        {/* Tabs */}
        <div style={{
          display: "flex", gap: 4, padding: "10px 28px",
          borderBottom: `1px solid ${v3.borderSoft}`,
        }}>
          {[
            { k: "active",   l: "Active",    n: tabCounts.active },
            { k: "queued",   l: "Queued",    n: tabCounts.queued },
            { k: "complete", l: "Completed", n: tabCounts.complete },
          ].map(t => {
            const on = tab === t.k;
            return (
              <button key={t.k} onClick={() => setTab(t.k)} style={{
                background: on ? v3.text : "transparent",
                color: on ? v3.bg : v3.text,
                border: "none", padding: "6px 12px", borderRadius: 5,
                fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 500,
                display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
              }}>
                {t.l}
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, opacity: 0.7 }}>{t.n}</span>
              </button>
            );
          })}
          <div style={{ flex: 1 }} />
          {errored.length > 0 && (
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: "oklch(0.72 0.16 28)", letterSpacing: "0.04em", alignSelf: "center" }}>
              {errored.length} failed
            </span>
          )}
        </div>

        {/* Rows */}
        <div style={{ flex: 1, overflow: "auto", padding: "4px 0 8px" }}>
          {(groups[tab] || []).length === 0 ? (
            <div style={{
              padding: "60px 32px", textAlign: "center",
              fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute,
            }}>
              {tab === "active"   && "Nothing downloading right now."}
              {tab === "queued"   && "Queue is empty."}
              {tab === "complete" && "No recently completed downloads."}
            </div>
          ) : (
            groups[tab].map(q => (
              <QueueRow
                key={q.id}
                item={q}
                onCancel={() => cancelOne(q.id)}
                onRestart={()=> restartOne(q.id)}
                onPlay={q.file_path ? () => setPlaying(q) : null}
                onFetchFile={() => fetchFileOne(q.id)}
              />
            ))
          )}
        </div>

        {/* Errored — always pinned at bottom if any */}
        {errored.length > 0 && tab !== "complete" && (
          <div style={{ borderTop: `1px solid ${v3.borderSoft}`, padding: "4px 0" }}>
            {errored.map(q => (
              <QueueRow
                key={q.id}
                item={q}
                onCancel={() => cancelOne(q.id)}
                onRestart={() => restartOne(q.id)}
                onFetchFile={() => fetchFileOne(q.id)}
              />
            ))}
          </div>
        )}

        {/* Footer */}
        <div style={{
          padding: "12px 32px", borderTop: `1px solid ${v3.borderSoft}`,
          display: "flex", alignItems: "center", gap: 12,
          fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, letterSpacing: "0.04em",
        }}>
          <span>Bandwidth · unlimited</span>
          <span>·</span>
          <span>Concurrency · 3</span>
          <span>·</span>
          <span>~/Downloads/AnyLoader</span>
          <div style={{ flex: 1 }} />
          {complete.length > 0 && (
            <button onClick={() => complete.forEach(q => cancelOne(q.id))} style={{
              background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
              padding: "5px 10px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 11.5, cursor: "pointer",
            }}>
              Clear completed
            </button>
          )}
          <button onClick={onClose} style={{
            background: v3.text, color: v3.bg, border: "none",
            padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 600, cursor: "pointer",
          }}>
            Done
          </button>
        </div>
      </div>
      {playing && <V3VideoPlayer item={playing} onClose={() => setPlaying(null)} />}
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* V3MovieModal — desktop one-shot movie download                   */
/* ---------------------------------------------------------------- */
function V3MovieModal({ series, onClose = () => {} }) {
  const m = series || {};
  const langs = _sortLangsPreferred(m.langs && m.langs.length ? m.langs : ["de-dub", "en-sub"]);
  const hosters = m.hosters && m.hosters.length ? m.hosters : ["VOE"];
  const sources = m.sources && m.sources.length > 1 ? m.sources : null;
  const defaultSite = sources
    ? (sources.find(s => s.site === _preferredSite("movie"))?.site ?? sources[0].site)
    : null;

  const [lang, setLang]               = React.useState(_matchLang(PREFS.downloads.defaultLang, langs));
  const [selectedSite, setSelectedSite] = React.useState(defaultSite);
  const [downloading, setDl]          = React.useState(false);
  const [isFav, setIsFav]             = React.useState(() => window.favourites?.has(m.title) ?? false);
  const [playing, setPlaying]         = React.useState(null);
  const isServerMode = !!window.SERVER_MODE;

  // Build ordered sources: user-selected site first, rest as fallback.
  const orderedSources = React.useMemo(() => {
    if (!sources) return m.sources || [];
    return [
      ...sources.filter(s => s.site === selectedSite),
      ...sources.filter(s => s.site !== selectedSite),
    ];
  }, [sources, selectedSite, m.sources]);

  const primaryUrl = orderedSources.length ? orderedSources[0].url : (m.url || "");
  const { hosters: liveHosters, selectedHoster, setSelectedHoster } = useHosterPicker(primaryUrl, orderedSources, lang);

  React.useEffect(() => {
    const handler = () => setIsFav(window.favourites?.has(m.title) ?? false);
    window.addEventListener("al:favourites-changed", handler);
    return () => window.removeEventListener("al:favourites-changed", handler);
  }, [m.title]);

  const toggleFav = () => {
    if (isFav) window.favourites?.remove(m.title);
    else window.favourites?.add(m);
  };

  const onStartDownload = async () => {
    setDl(true);
    if (isServerMode) {
      const params = new URLSearchParams({ url: primaryUrl, lang, title: m.title });
      if (orderedSources.length > 1) params.set("all_urls", JSON.stringify(orderedSources));
      if (selectedHoster) params.set("hoster", selectedHoster);
      try {
        const res = await fetch(`/api/download-direct?${params}`);
        const data = await res.json().catch(() => ({}));
        if (!data.success) alert(data.error || "Could not start download.");
      } catch (err) {
        console.warn("[movie modal] download-direct:", err.message);
        alert("Could not start download.");
      }
      setDl(false);
      onClose();
      return;
    }
    try {
      const ep = { url: primaryUrl, title: m.title, kind: "movie" };
      if (orderedSources.length > 1) ep.all_urls = orderedSources;
      await window.liveActions.startDownload([ep], m.title, lang, "", "", m.cover || "", selectedHoster || "");
      onClose();
    } catch (err) {
      console.warn("[movie modal] download:", err.message);
      setDl(false);
    }
  };

  return (
    <div onClick={onClose} style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(8px)",
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        width: 600, background: v3.bgRaised,
        border: `1px solid ${v3.border}`, borderRadius: 12,
        display: "flex", flexDirection: "column", overflow: "hidden",
        boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
      }}>
        {/* Header */}
        <div style={{
          padding: "26px 28px 22px", borderBottom: `1px solid ${v3.borderSoft}`,
          display: "flex", gap: 22, alignItems: "flex-start",
        }}>
          <MediaCover title={m.title || "Untitled"} cover={m.cover} hue={m.hue ?? _qHueFor(m.title)} kind="movie" width={112} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 10 }}>
              Film · {m.site || "—"} · {m.year || "—"}
            </div>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 24, fontWeight: 600, letterSpacing: "-0.025em", lineHeight: 1.15, marginBottom: 8 }}>
              {m.title || "Untitled"}
            </div>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.textDim, lineHeight: 1.55 }}>
              {hosters.length} hoster{hosters.length === 1 ? "" : "s"} · {langs.length} language track{langs.length === 1 ? "" : "s"}
              {m.match != null && <> · relevance {Math.round(m.match * 100)}%</>}
            </div>
          </div>

          <button onClick={onClose} style={{
            background: "transparent", border: "none", color: v3.textDim, cursor: "pointer",
            padding: 6, marginRight: -4, marginTop: -4,
          }}>
            <Icon name="close" size={18} />
          </button>
        </div>

        {/* Body — pickers */}
        <div style={{ padding: "20px 28px 6px", display: "flex", flexDirection: "column", gap: 18 }}>

          {/* Site — only when merged from multiple providers */}
          {sources && (
            <div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
                Site
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {sources.map((s, i) => {
                  const on = selectedSite === s.site;
                  return (
                    <button key={s.site} onClick={() => setSelectedSite(s.site)} style={{
                      background: on ? v3.text : "transparent",
                      color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "6px 12px", borderRadius: 5,
                      fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                      letterSpacing: "0.04em", cursor: "pointer",
                      display: "flex", alignItems: "center", gap: 6,
                    }}>
                      {s.site}
                      {i > 0 && !on && <span style={{ fontSize: 9, opacity: 0.5, textTransform: "uppercase" }}>fallback</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Language */}
          <div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Language track
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {["de-dub", "en-sub", "de-sub", "en-dub"].map(l => {
                const enabled = langs.includes(l);
                const on = lang === l;
                return (
                  <button key={l} disabled={!enabled} onClick={() => enabled && setLang(l)} style={{
                    background: on ? v3.text : "transparent",
                    color: on ? v3.bg : (enabled ? v3.text : v3.textMute),
                    border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                    padding: "6px 14px", borderRadius: 5,
                    fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                    letterSpacing: "0.06em", textTransform: "uppercase",
                    opacity: enabled ? 1 : 0.35,
                    cursor: enabled ? "pointer" : "not-allowed",
                  }}>{l}</button>
                );
              })}
            </div>
          </div>

          {/* Hoster — only when more than one is available for this link */}
          {liveHosters.length > 1 && (
            <div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
                Hoster
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {liveHosters.map(h => {
                  const on = selectedHoster === h;
                  return (
                    <button key={h} onClick={() => setSelectedHoster(h)} style={{
                      background: on ? v3.text : "transparent",
                      color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "6px 12px", borderRadius: 5,
                      fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                      letterSpacing: "0.04em", cursor: "pointer",
                    }}>{h}</button>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div style={{
          padding: "18px 28px", borderTop: `1px solid ${v3.borderSoft}`, marginTop: 12,
          display: "flex", alignItems: "center", gap: 12,
        }}>
          <div>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600, color: v3.text }}>
              One file
            </div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, marginTop: 2 }}>
              {lang} · {selectedSite || m.site || "—"} · via {selectedHoster || hosters[0]}
            </div>
          </div>
          <div style={{ flex: 1 }} />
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
          {primaryUrl && (
            <button onClick={() => setPlaying({ title: m.title, ep: "—", episode_url: primaryUrl, lang, all_urls: orderedSources })} style={{
              background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.text,
              padding: "8px 18px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
              cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
            }}>
              <Icon name="play" size={13} /> Watch
            </button>
          )}
          <button onClick={onStartDownload} disabled={downloading} style={{
            background: v3.text, color: v3.bg, border: "none",
            padding: "8px 22px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            cursor: downloading ? "not-allowed" : "pointer",
            display: "flex", alignItems: "center", gap: 6,
          }}>
            <Icon name="download" size={13} /> {downloading ? "Queuing…" : "Start download"}
          </button>
        </div>
      </div>
      {playing && <V3VideoPlayer item={playing} onClose={() => setPlaying(null)} />}
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile bottom-sheets                                             */
/* ---------------------------------------------------------------- */
function V3MobileQueueSheet({ onClose = () => {}, items = null }) {
  const [queue, setQueue] = React.useState(items || SAMPLE_QUEUE);
  const [playing, setPlaying] = React.useState(null);
  const pendingRemovalsRef = React.useRef(new Set());
  const pendingRestartsRef = React.useRef(new Set());

  React.useEffect(() => {
    if (!items) return;
    const stillPresent = new Set(items.map(q => q.id));
    for (const id of pendingRemovalsRef.current) {
      if (!stillPresent.has(id)) pendingRemovalsRef.current.delete(id);
    }
    let next = items.filter(q => !pendingRemovalsRef.current.has(q.id));
    next = next.map(q => {
      if (!pendingRestartsRef.current.has(q.id)) return q;
      if (q.status === "error" || q.status === "complete") {
        return { ...q, status: "queued", pct: 0 };
      }
      pendingRestartsRef.current.delete(q.id);
      return q;
    });
    setQueue(next);
  }, [items]);
  const active   = queue.filter(q => q.status === "downloading");
  const queued   = queue.filter(q => q.status === "queued");
  const complete = queue.filter(q => q.status === "complete");

  const fetchFileOne = (id) => {
    const a = document.createElement("a");
    a.href = `/api/download-direct/fetch/${id}`;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    pendingRemovalsRef.current.add(id);
    setTimeout(() => setQueue(qs => qs.filter(q => q.id !== id)), 1500);
  };

  return (
    <div onClick={onClose} style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "flex-end", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(6px)",
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        width: "100%", maxHeight: "85%", background: v3.bgRaised,
        borderTopLeftRadius: 18, borderTopRightRadius: 18,
        borderTop: `1px solid ${v3.border}`,
        display: "flex", flexDirection: "column", overflow: "hidden",
      }}>
        <div style={{ padding: "10px 0", display: "flex", justifyContent: "center" }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: v3.border }} />
        </div>
        <div style={{ padding: "0 20px 14px", borderBottom: `1px solid ${v3.borderSoft}` }}>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 4 }}>
            Transfers
          </div>
          <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
            <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: 20, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
              Download queue
            </h2>
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textDim }}>
              {active.length} active · {queued.length} queued
            </span>
          </div>
        </div>

        <div style={{ flex: 1, overflow: "auto" }}>
          {[...active, ...queued, ...complete].length === 0 && (
            <div style={{ padding: "60px 20px", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute }}>
              Nothing downloading.
            </div>
          )}
          {[...active, ...queued, ...complete].map(q => (
            <QueueRow
              key={q.id} item={q}
              onCancel={() => {
                pendingRemovalsRef.current.add(q.id);
                setQueue(qs => qs.filter(x => x.id !== q.id));
                if (q.helper) {
                  window.helperClient?.cancelDownload(q.helperId).catch(() => {});
                } else if (window.liveActions?.cancelDownload) {
                  window.liveActions.cancelDownload(q.id);
                }
              }}
              onRestart={() => {
                pendingRestartsRef.current.add(q.id);
                setQueue(qs => qs.map(x => x.id === q.id ? { ...x, status: "queued", pct: 0 } : x));
                if (window.liveActions?.restartDownload) window.liveActions.restartDownload(q.id);
              }}
              onPlay={q.file_path ? () => setPlaying(q) : null}
              onFetchFile={() => fetchFileOne(q.id)}
            />
          ))}
        </div>
      {playing && <V3VideoPlayer item={playing} onClose={() => setPlaying(null)} />}

        <div style={{ padding: "14px 20px", borderTop: `1px solid ${v3.borderSoft}` }}>
          <button onClick={onClose} style={{
            width: "100%", background: v3.text, color: v3.bg, border: "none",
            padding: "12px 22px", borderRadius: 8, fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600, cursor: "pointer",
          }}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
}

function V3MobileMovieSheet({ series, onClose = () => {} }) {
  const m = series || {};
  const langs = _sortLangsPreferred(m.langs && m.langs.length ? m.langs : ["de-dub", "en-sub"]);
  const hosters = m.hosters && m.hosters.length ? m.hosters : ["VOE"];
  const sources = m.sources && m.sources.length > 1 ? m.sources : null;
  const defaultSite = sources
    ? (sources.find(s => s.site === _preferredSite("movie"))?.site ?? sources[0].site)
    : null;

  const [lang, setLang]               = React.useState(_matchLang(PREFS.downloads.defaultLang, langs));
  const [selectedSite, setSelectedSite] = React.useState(defaultSite);
  const [downloading, setDl]          = React.useState(false);
  const [playing, setPlaying]         = React.useState(null);
  const isServerMode = !!window.SERVER_MODE;

  const orderedSources = React.useMemo(() => {
    if (!sources) return m.sources || [];
    return [
      ...sources.filter(s => s.site === selectedSite),
      ...sources.filter(s => s.site !== selectedSite),
    ];
  }, [sources, selectedSite, m.sources]);

  const primaryUrl = orderedSources.length ? orderedSources[0].url : (m.url || "");
  const { hosters: liveHosters, selectedHoster, setSelectedHoster } = useHosterPicker(primaryUrl, orderedSources, lang);

  const onStartDownload = async () => {
    setDl(true);
    if (isServerMode) {
      const params = new URLSearchParams({ url: primaryUrl, lang, title: m.title });
      if (orderedSources.length > 1) params.set("all_urls", JSON.stringify(orderedSources));
      if (selectedHoster) params.set("hoster", selectedHoster);
      try {
        const res = await fetch(`/api/download-direct?${params}`);
        const data = await res.json().catch(() => ({}));
        if (!data.success) alert(data.error || "Could not start download.");
      } catch (err) {
        console.warn("[mobile movie sheet] download-direct:", err.message);
        alert("Could not start download.");
      }
      setDl(false);
      onClose();
      return;
    }
    try {
      const ep = { url: primaryUrl, title: m.title, kind: "movie" };
      if (orderedSources.length > 1) ep.all_urls = orderedSources;
      await window.liveActions.startDownload([ep], m.title, lang, "", "", m.cover || "", selectedHoster || "");
      onClose();
    } catch (err) {
      console.warn("[mobile movie sheet] download:", err.message);
      setDl(false);
    }
  };

  return (
    <div onClick={onClose} style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "flex-end", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(6px)",
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        width: "100%", background: v3.bgRaised,
        borderTopLeftRadius: 18, borderTopRightRadius: 18,
        borderTop: `1px solid ${v3.border}`,
        display: "flex", flexDirection: "column", overflow: "hidden", maxHeight: "92%",
      }}>
        <div style={{ padding: "10px 0", display: "flex", justifyContent: "center" }}>
          <div style={{ width: 36, height: 4, borderRadius: 2, background: v3.border }} />
        </div>

        <div style={{ padding: "8px 20px 16px", display: "flex", gap: 14, borderBottom: `1px solid ${v3.borderSoft}` }}>
          <MediaCover title={m.title || "Untitled"} cover={m.cover} hue={m.hue ?? _qHueFor(m.title)} kind="movie" width={70} />
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, letterSpacing: "0.12em", textTransform: "uppercase", color: v3.textMute, marginBottom: 6 }}>
              Film · {m.site || "—"} · {m.year || "—"}
            </div>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 17, fontWeight: 600, letterSpacing: "-0.02em", lineHeight: 1.2 }}>
              {m.title || "Untitled"}
            </div>
          </div>
        </div>

        <div style={{ padding: "16px 20px", display: "flex", flexDirection: "column", gap: 16, flex: 1, overflow: "auto" }}>

          {/* Site — only when merged from multiple providers */}
          {sources && (
            <div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
                Site
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {sources.map((s, i) => {
                  const on = selectedSite === s.site;
                  return (
                    <button key={s.site} onClick={() => setSelectedSite(s.site)} style={{
                      background: on ? v3.text : "transparent", color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "8px 12px", borderRadius: 5,
                      fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                      cursor: "pointer", display: "flex", alignItems: "center", gap: 5,
                    }}>
                      {s.site}
                      {i > 0 && !on && <span style={{ fontSize: 9, opacity: 0.5, textTransform: "uppercase" }}>fallback</span>}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          <div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Language
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {["de-dub", "en-sub", "de-sub"].map(l => {
                const enabled = langs.includes(l); const on = lang === l;
                return (
                  <button key={l} disabled={!enabled} onClick={() => enabled && setLang(l)} style={{
                    background: on ? v3.text : "transparent", color: on ? v3.bg : (enabled ? v3.text : v3.textMute),
                    border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                    padding: "8px 14px", borderRadius: 5,
                    fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                    letterSpacing: "0.06em", textTransform: "uppercase",
                    opacity: enabled ? 1 : 0.35, cursor: enabled ? "pointer" : "not-allowed",
                  }}>{l}</button>
                );
              })}
            </div>
          </div>

          {/* Hoster — only when more than one is available for this link */}
          {liveHosters.length > 1 && (
            <div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
                Hoster
              </div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {liveHosters.map(h => {
                  const on = selectedHoster === h;
                  return (
                    <button key={h} onClick={() => setSelectedHoster(h)} style={{
                      background: on ? v3.text : "transparent", color: on ? v3.bg : v3.text,
                      border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                      padding: "8px 12px", borderRadius: 5,
                      fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                      cursor: "pointer",
                    }}>{h}</button>
                  );
                })}
              </div>
            </div>
          )}

        </div>

        <div style={{ padding: "14px 20px", paddingBottom: "max(14px, env(safe-area-inset-bottom))", borderTop: `1px solid ${v3.borderSoft}`, display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, textAlign: "center" }}>
            {lang} · {selectedSite || m.site || "—"} · via {selectedHoster || hosters[0]}
          </div>
          {primaryUrl && (
            <button onClick={() => setPlaying({ title: m.title, ep: "—", episode_url: primaryUrl, lang, all_urls: orderedSources })} style={{
              width: "100%", background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.text,
              padding: "14px 22px", borderRadius: 10, fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600,
              cursor: "pointer", display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
              marginBottom: 8,
            }}>
              <Icon name="play" size={14} /> Watch
            </button>
          )}
          <button onClick={onStartDownload} disabled={downloading} style={{
            width: "100%", background: v3.text, color: v3.bg, border: "none",
            padding: "14px 22px", borderRadius: 10, fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600,
            cursor: downloading ? "not-allowed" : "pointer",
            display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
          }}>
            <Icon name="download" size={14} /> {downloading ? "Queuing…" : "Start download"}
          </button>
        </div>
      </div>
      {playing && <V3VideoPlayer item={playing} onClose={() => setPlaying(null)} />}
    </div>
  );
}

Object.assign(window, {
  V3QueueModal, V3MovieModal,
  V3MobileQueueSheet, V3MobileMovieSheet,
});
