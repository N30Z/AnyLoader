/* V3 screens (part 2): file browser + subscriptions + preferences.
   Uses v3 tokens + V3Nav from earlier scripts (classic-script scope).
*/

/* Sample data ---------------------------------------------------- */
const LIBRARY = { series: [], movies: [], episodes: [] };

const SUBSCRIPTIONS = [];

const PREFS = {
  general:       { downloadPath: "~/Downloads/AnyLoader", autoStart: true, animations: false },
  downloads:     { chunks: 10, defaultLang: "de-dub", preferredHoster: "VOE", retries: 3, staggerDelay: 1 },
  subscriptions: { checkInterval: 6 },
  providers:     { aniworld: true, sto: true, movie4k: true, filmpalast: true },
  appearance:    { theme: "dark", density: "comfortable", accent: "moss" },
};

/* ---------------------------------------------------------------- */
/* Helper companion — status badge, pairing modal, library banner   */
/* (see docs/HELPER_CONCEPT.md — Frontend-Integration)               */
/* ---------------------------------------------------------------- */
function _helperPlatformKey() {
  const ua = navigator.userAgent || "";
  const plat = navigator.platform || "";
  if (/Mac/i.test(plat) || /Mac OS X/i.test(ua)) return "darwin-universal";
  return "windows-amd64";
}

function _truncatePath(path, max = 24) {
  if (!path) return "";
  if (path.length <= max) return path;
  return "…" + path.slice(-(max - 1));
}

function HelperPairingModal({ onClose = () => {}, onPaired = () => {} }) {
  const [status, setStatus] = React.useState("pairing"); // pairing | rejected | timeout | error | done
  const [error, setError]   = React.useState("");

  const startPairing = React.useCallback(async () => {
    setStatus("pairing");
    setError("");
    try {
      const clientName = `AnyLoader Web (${navigator.userAgent.split(" ").slice(-1)[0]})`;
      await window.helperClient.pair(window.location.origin, clientName);
      setStatus("done");
      onPaired();
      setTimeout(onClose, 900);
    } catch (err) {
      if (err.code === "pairing_rejected") setStatus("rejected");
      else if (err.code === "pairing_timeout" || err.status === 408) setStatus("timeout");
      else setStatus("error");
      setError(err.message || "Unknown error");
    }
  }, [onClose, onPaired]);

  React.useEffect(() => { startPairing(); }, [startPairing]);

  return (
    <div onClick={onClose} style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.6)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 200,
      backdropFilter: "blur(8px)",
    }}>
      <div onClick={e => e.stopPropagation()} style={{
        width: 420, background: v3.bgRaised, border: `1px solid ${v3.border}`,
        borderRadius: 12, padding: "28px 32px", display: "flex", flexDirection: "column", gap: 16,
        boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
      }}>
        <div>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
            AnyLoader Helper
          </div>
          <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: 20, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
            Koppeln
          </h2>
        </div>

        {status === "pairing" && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textDim }}>
            <V3MiniSpinner size={14} />
            Bitte im Tray-Icon des Helpers bestätigen…
          </div>
        )}
        {status === "done" && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.active }}>
            <Icon name="check" size={14} /> Gekoppelt!
          </div>
        )}
        {(status === "rejected" || status === "timeout" || status === "error") && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textDim }}>
              {status === "rejected" && "Anfrage abgelehnt."}
              {status === "timeout" && "Keine Reaktion — Tray-Icon prüfen und erneut versuchen."}
              {status === "error" && `Fehler: ${error}`}
            </div>
            <button onClick={startPairing} style={{
              alignSelf: "flex-start", background: v3.text, color: v3.bg, border: "none",
              padding: "8px 18px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600, cursor: "pointer",
            }}>
              Erneut versuchen
            </button>
          </div>
        )}

        <div style={{ display: "flex", justifyContent: "flex-end" }}>
          <button onClick={onClose} style={{
            background: "transparent", border: "none", color: v3.textDim,
            padding: "8px 14px", fontFamily: "Geist, sans-serif", fontSize: 12.5, cursor: "pointer",
          }}>
            Schließen
          </button>
        </div>
      </div>
    </div>
  );
}

/* Compact pill in V3Nav (top right): grey = not detected, amber = detected
   but unpaired (click → pairing modal), green = paired (shows library path). */
function HelperStatusBadge() {
  const helper = useHelper();
  const [showPairing, setShowPairing] = React.useState(false);

  const baseStyle = {
    fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.04em",
    padding: "4px 10px", borderRadius: 999, display: "flex", alignItems: "center", gap: 6,
    border: "1px solid transparent",
  };

  if (!helper.available) {
    return (
      <div title="AnyLoader Helper nicht erkannt" style={{
        ...baseStyle, color: v3.textMute, background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`,
      }}>
        <Icon name="folder" size={11} /> Helper
      </div>
    );
  }

  if (!helper.paired) {
    return (
      <React.Fragment>
        <button onClick={() => setShowPairing(true)} title="AnyLoader Helper koppeln" style={{
          ...baseStyle, cursor: "pointer",
          color: "oklch(0.82 0.14 90)", background: "oklch(0.26 0.05 90)", border: "1px solid oklch(0.34 0.07 90)",
        }}>
          <Icon name="folder" size={11} /> Helper · Koppeln
        </button>
        {showPairing && <HelperPairingModal onClose={() => setShowPairing(false)} onPaired={() => helper.refresh()} />}
      </React.Fragment>
    );
  }

  return (
    <div title={helper.libraryPath || "Helper gekoppelt"} style={{
      ...baseStyle, color: v3.active, background: "oklch(0.22 0.03 142)", border: "1px solid oklch(0.30 0.05 142)",
    }}>
      <Icon name="folder" size={11} /> Helper · {_truncatePath(helper.libraryPath) || "—"}
    </div>
  );
}

/* Banner above the Library tab row — additive to (not a replacement for)
   LiveV3FileBrowser, which browses the *server's* disk and stays hidden in
   server mode. The Helper library lives on the *user's* device. */
function HelperLibraryBanner() {
  const helper = useHelper();
  const [manifest, setManifest] = React.useState(null);
  const [showPairing, setShowPairing] = React.useState(false);
  const [picking, setPicking] = React.useState(false);

  React.useEffect(() => {
    if (helper.available) return;
    let cancelled = false;
    fetch("/api/helper/manifest")
      .then(r => r.ok ? r.json() : null)
      .then(data => { if (!cancelled) setManifest(data); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [helper.available]);

  const onChangeFolder = async () => {
    setPicking(true);
    try { await helper.pickLibraryFolder(); }
    catch (err) { console.warn("[helper] pickLibraryFolder:", err.message); }
    finally { setPicking(false); }
  };

  const bannerStyle = {
    margin: "14px 56px 0", padding: "12px 18px", borderRadius: 8,
    background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`,
    display: "flex", alignItems: "center", gap: 14,
    fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.textDim, flexShrink: 0,
  };

  if (helper.available && helper.paired) {
    return (
      <div style={bannerStyle}>
        <Icon name="folder" size={14} style={{ color: v3.active }} />
        <span>Helper-Library: <span style={{ color: v3.text, fontFamily: "'Geist Mono', monospace", fontSize: 11.5 }}>{helper.libraryPath || "—"}</span></span>
        <div style={{ flex: 1 }} />
        <button onClick={onChangeFolder} disabled={picking} style={{
          background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
          padding: "6px 12px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12,
          cursor: picking ? "default" : "pointer",
        }}>
          {picking ? "Öffne Dialog…" : "Ordner ändern"}
        </button>
      </div>
    );
  }

  if (helper.available && !helper.paired) {
    return (
      <div style={bannerStyle}>
        <Icon name="folder" size={14} />
        <span>Helper erkannt — zum Koppeln klicken, um diese Library mit deinem Gerät zu synchronisieren.</span>
        <div style={{ flex: 1 }} />
        <button onClick={() => setShowPairing(true)} style={{
          background: v3.text, color: v3.bg, border: "none",
          padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 600, cursor: "pointer",
        }}>
          Koppeln
        </button>
        {showPairing && <HelperPairingModal onClose={() => setShowPairing(false)} onPaired={() => helper.refresh()} />}
      </div>
    );
  }

  const platform = _helperPlatformKey();
  const asset = manifest && manifest.assets && manifest.assets[platform];
  return (
    <div style={bannerStyle}>
      <Icon name="folder" size={14} />
      <span>Helper herunterladen, um diese Library mit deinem Gerät zu synchronisieren.</span>
      <div style={{ flex: 1 }} />
      {asset ? (
        <a href={`/api/helper/releases/${asset.path}`} style={{
          background: v3.text, color: v3.bg, border: "none", textDecoration: "none",
          padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 600,
        }}>
          {platform.startsWith("windows") ? "Für Windows herunterladen" : "Für macOS herunterladen"}
        </a>
      ) : (
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute }}>Noch keine Releases verfügbar</span>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Helper library — "Library" tab in server mode                   */
/* The server's own disk (V3FileBrowser/LiveV3FileBrowser) stays    */
/* hidden in server mode (shared download_dir, not per-user). This  */
/* browses the *paired Helper's* local library instead, via         */
/* GET /api/v1/library/browse (HELPER_CONCEPT.md §5).               */
/* ---------------------------------------------------------------- */
function V3HelperLibrary({ mobile = false, onNavigate = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const helper = useHelper();
  const [tab, setTab] = React.useState("series");
  const [data, setData] = React.useState({ series: [], movies: [] });
  const [loading, setLoading] = React.useState(false);

  React.useEffect(() => {
    if (!helper.available || !helper.paired) { setData({ series: [], movies: [] }); return; }
    let cancelled = false;
    setLoading(true);
    helper.client.browseLibrary()
      .then(res => { if (!cancelled) setData({ series: res.series || [], movies: res.movies || [] }); })
      .catch(err => console.warn("[helper] browseLibrary:", err.message))
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [helper.available, helper.paired]);

  const items = (tab === "series" ? data.series : data.movies).map((e, i) => ({
    id: e.path || `${tab}-${i}`,
    title: (e.name || "").replace(/\.[a-z0-9]+$/i, ""),
    size: e.size ? `${(e.size / 1e9).toFixed(1)} GB` : "—",
    modified: e.modified || "—",
    videoCount: e.video_count || 0,
    seriesUrl: e.series_url || "",
    site: e.site || "",
    cover: helper.client.coverURL(e.cover),
    hue: _hueFromTitle(e.name || ""),
  }));

  const openItem = (it) => {
    if (!it.seriesUrl || !it.site) return;
    onOpenSeries({ id: it.seriesUrl, title: it.title, url: it.seriesUrl, site: it.site, cover: "", meta: "TV", hue: it.hue, kind: "series" });
  };

  const tabs = [
    { l: "Series", k: "series", n: data.series.length, icon: "tv" },
    { l: "Films",  k: "movies", n: data.movies.length, icon: "film" },
  ];

  const body = !helper.paired ? null : (
    <React.Fragment>
      <div style={{
        padding: mobile ? "0 20px" : "20px 56px 0", display: "flex", gap: 4, flexShrink: 0,
        borderBottom: `1px solid ${v3.borderSoft}`, marginTop: mobile ? 0 : 18,
      }}>
        {tabs.map(t => {
          const active = tab === t.k;
          return (
            <button key={t.k} onClick={() => setTab(t.k)} style={{
              background: "transparent", border: "none", padding: mobile ? "10px 4px" : "12px 4px",
              fontFamily: "Geist, sans-serif", fontSize: mobile ? 12.5 : 13, fontWeight: active ? 600 : 400,
              color: active ? v3.text : v3.textDim, cursor: "pointer",
              borderBottom: active ? `2px solid ${v3.text}` : "2px solid transparent",
              marginBottom: -1, display: "flex", alignItems: "center", gap: mobile ? 6 : 8,
            }}>
              <Icon name={t.icon} size={mobile ? 12 : 13} />
              {t.l}
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, fontWeight: 400 }}>
                {t.n}
              </span>
            </button>
          );
        })}
      </div>

      <div style={{ flex: 1, overflow: "auto", padding: mobile ? "12px 20px 180px" : "24px 56px 96px" }}>
        {items.length === 0 ? (
          <div style={{ padding: "60px 0", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: mobile ? 13 : 14, color: v3.textMute }}>
            {loading ? "Loading…" : (tab === "series" ? "No series in the Helper library yet." : "No films in the Helper library yet.")}
          </div>
        ) : mobile ? (
          items.map(it => (
            <button key={it.id} onClick={() => openItem(it)} style={{
              display: "flex", gap: 12, padding: "10px 0", width: "100%",
              background: "transparent", border: "none", cursor: it.seriesUrl ? "pointer" : "default", textAlign: "left",
              borderBottom: `1px solid ${v3.borderSoft}`, alignItems: "center",
            }}>
              <MediaCover title={it.title} cover={it.cover} hue={it.hue} kind={tab === "series" ? "series" : "movie"} width={48} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 600, color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {it.title}
                </div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 3 }}>
                  {tab === "series" ? `${it.videoCount} ep · ${it.size}` : it.size}
                </div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, marginTop: 2 }}>
                  {it.modified}
                </div>
              </div>
              {it.seriesUrl && <Icon name="chevron-right" size={14} style={{ color: v3.textMute }} />}
            </button>
          ))
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: "24px 18px" }}>
            {items.map(it => (
              <div key={it.id} onClick={() => openItem(it)} style={{ cursor: it.seriesUrl ? "pointer" : "default" }}>
                <MediaCover title={it.title} cover={it.cover} hue={it.hue} kind={tab === "series" ? "series" : "movie"} />
                <div style={{ marginTop: 8, fontFamily: "Geist, sans-serif", fontWeight: 500, fontSize: 12.5, color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {it.title}
                </div>
                <div style={{ marginTop: 2, fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute }}>
                  {tab === "series" ? `${it.videoCount} ep · ${it.size} · ${it.modified}` : `${it.size} · ${it.modified}`}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </React.Fragment>
  );

  if (mobile) {
    return (
      <div style={{
        width: "100%", height: "100%", background: v3.bg, color: v3.text,
        fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
        overflow: "hidden", position: "relative",
      }}>
        <StatusBar color={v3.text} />
        <MobileHeader title="Library" subtitle={helper.paired ? `${data.series.length} series · ${data.movies.length} films` : "AnyLoader Helper"} />
        <div style={{ padding: "0 20px 14px", flexShrink: 0 }}>
          <HelperLibraryBanner />
        </div>
        {body}
        <MobileQueuePill onClick={onOpenQueue} />
        <MobileBottomNav active="files" onNavigate={onNavigate} />
      </div>
    );
  }

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <V3Nav active="files" onNavigate={onNavigate} />

      <div style={{ padding: "8px 56px 0", flexShrink: 0, display: "flex", alignItems: "baseline", gap: 14 }}>
        <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
          Library
        </h1>
        {helper.paired && (
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.04em" }}>
            {data.series.length} series · {data.movies.length} films
          </span>
        )}
      </div>

      <HelperLibraryBanner />

      {body}
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Library helpers                                                  */
/* ---------------------------------------------------------------- */
function LibrarySeriesHeader({ series, episodes, onOpenSeries, onPlay: onPlayEp }) {
  const [subscribed, setSubscribed] = React.useState(false);
  const [subBusy, setSubBusy] = React.useState(false);

  React.useEffect(() => {
    setSubscribed(SUBSCRIPTIONS.some(s => s.title === series.title || (series.url && s.series_url === series.url)));
  }, [series.id]);

  const onSubscribe = async () => {
    if (subBusy) return;
    setSubBusy(true);
    try {
      if (subscribed) {
        const sub = SUBSCRIPTIONS.find(s => s.title === series.title || s.series_url === series.url);
        if (sub) {
          await window.api.deleteSubscription(sub.id);
          window.SUBSCRIPTIONS = window.SUBSCRIPTIONS.filter(s => s.id !== sub.id);
        }
        setSubscribed(false);
      } else {
        const newSub = await window.api.addSubscription({
          series_url: series.url || series.series_url || "",
          title: series.title, site: series.site || "", kind: series.kind || "series",
        });
        if (newSub) window.SUBSCRIPTIONS.push({ id: newSub.id, title: series.title, series_url: series.url || "" });
        setSubscribed(true);
      }
    } catch (err) { console.warn("[library] subscribe:", err.message); }
    finally { setSubBusy(false); }
  };

  const onPlay = () => {
    const first = episodes.find(e => !e.watched) || episodes[0];
    if (first?.path && onPlayEp) onPlayEp(first);
    else if (first?.path) window.open(window.api.streamUrl(first.path), "_blank");
  };

  return (
    <div style={{ display: "flex", gap: 20, marginBottom: 24 }}>
      <MediaCover title={series.title} cover={series.cover} hue={series.hue} kind={series.kind} width={120} />
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.14em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
          Series · {series.kind}
        </div>
        <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: 24, fontWeight: 600, letterSpacing: "-0.025em", margin: 0, marginBottom: 8 }}>
          {series.title}
        </h2>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textDim, marginBottom: 16 }}>
          {series.episodes} episodes · {series.size} · updated {series.modified}
        </div>
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={onPlay} disabled={episodes.length === 0} style={{
            background: v3.text, color: v3.bg, border: "none",
            padding: "8px 16px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            display: "flex", alignItems: "center", gap: 6,
            cursor: episodes.length === 0 ? "default" : "pointer", opacity: episodes.length === 0 ? 0.5 : 1,
          }}>
            <Icon name="play" size={12} /> Play
          </button>
          <button onClick={() => onOpenSeries({
            id: series.id, title: series.title, kind: series.kind || "series",
            cover: series.cover, hue: series.hue,
            langs: series.langs || ["de-dub", "en-sub", "de-sub"],
            hosters: series.hosters || ["VOE", "Vidoza"], match: 1,
            url: series.url || series.series_url || "",
            site: series.site || "", year: series.year || "",
            cachedEpisodes: series.cachedEpisodes || null,
          })} style={{
            background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
            padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
            display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
          }}>
            <Icon name="download" size={12} /> Find more episodes
          </button>
          <button onClick={onSubscribe} disabled={subBusy} style={{
            background: subscribed ? v3.bgInset : "transparent",
            border: `1px solid ${subscribed ? v3.text : v3.borderSoft}`,
            color: subscribed ? v3.text : v3.textDim,
            padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
            display: "flex", alignItems: "center", gap: 6, cursor: subBusy ? "default" : "pointer",
            opacity: subBusy ? 0.6 : 1,
          }}>
            <Icon name="star" size={12} /> {subscribed ? "Subscribed" : "Subscribe"}
          </button>
        </div>
      </div>
    </div>
  );
}

function EpisodeRow({ ep, onDelete, onPlay: onPlayEp }) {
  const [deleting, setDeleting] = React.useState(false);

  const onPlay = () => {
    if (ep.path && onPlayEp) onPlayEp(ep);
    else if (ep.path) window.open(window.api.streamUrl(ep.path), "_blank");
  };

  const onDeleteClick = async (e) => {
    e.stopPropagation();
    if (!ep.path || deleting) return;
    if (!window.confirm(`Delete "${ep.title}"?`)) return;
    setDeleting(true);
    try {
      await window.api.deleteFile(ep.path);
      onDelete(ep.path);
    } catch (err) {
      console.warn("[library] delete:", err.message);
      setDeleting(false);
    }
  };

  return (
    <div style={{
      display: "grid", gridTemplateColumns: "48px 1fr 90px 90px 130px 80px",
      alignItems: "center", padding: "10px 16px",
      borderBottom: `1px solid ${v3.borderSoft}40`,
      fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.text,
      opacity: deleting ? 0.4 : 1,
    }}>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute }}>
        E{String(ep.n).padStart(2, "0")}
      </span>
      <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
        {ep.title}
        {ep.watched && (
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.08em" }}>
            watched
          </span>
        )}
      </span>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textDim }}>{ep.runtime}</span>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textDim }}>{ep.size}</span>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute }}>{ep.modified}</span>
      <span style={{ display: "flex", justifyContent: "flex-end", gap: 4 }}>
        <button onClick={onPlay} title="Play" style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 4 }}>
          <Icon name="play" size={12} />
        </button>
        <button onClick={onDeleteClick} title="Delete" disabled={deleting} style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 4 }}>
          <Icon name="trash" size={12} />
        </button>
      </span>
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* File browser                                                     */
/* ---------------------------------------------------------------- */
function V3FileBrowser({ onNavigate = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const [tab, setTab]            = React.useState("series");
  const [activeSeries, setActive] = React.useState(null);
  const [episodes, setEpisodes]  = React.useState([]);
  const [playing, setPlaying]    = React.useState(null);
  const series = activeSeries 
    ? LIBRARY.series.find(s => s.id === activeSeries)
    : LIBRARY.series[0];

  // Set initial active series when LIBRARY.series is populated
  React.useEffect(() => {
    if (!activeSeries && LIBRARY.series.length > 0) {
      setActive(LIBRARY.series[0].id);
    }
  }, [LIBRARY.series.length]);

  // Fetch episodes for the selected series when it changes
  React.useEffect(() => {
    if (tab !== "series" || !series || !series.path) {
      setEpisodes([]);
      LIBRARY.episodes = [];
      return;
    }
    
    let cancelled = false;
    api.filesIn(series.path)
      .then(data => {
        if (cancelled) return;
        const files = data.files || [];
        // Convert file entries to episode objects
        const eps = files.map((f, i) => ({
          n: i + 1,
          title: f.name.replace(/\.[a-z0-9]+$/i, ""),
          runtime: "—",
          size: f.size ? `${(f.size / 1e9).toFixed(1)} GB` : "—",
          modified: f.modified || "—",
          watched: false,
          path: f.path,
        }));
        LIBRARY.episodes = eps;
        setEpisodes(eps);
      })
      .catch(err => console.warn("[library] episodes:", err.message));
    
    return () => { cancelled = true; };
  }, [tab, series]);

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <V3Nav active="files" onNavigate={onNavigate} />

      <div style={{ padding: "8px 56px 0", flexShrink: 0, display: "flex", alignItems: "baseline", gap: 14 }}>
        <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
          Library
        </h1>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.04em" }}>
          {LIBRARY.series.length} series · {LIBRARY.movies.length} films · {STATS.size} on disk
        </span>
        <div style={{ flex: 1 }}></div>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute }}>
          {PREFS.general.downloadPath}
        </span>
      </div>

      <HelperLibraryBanner />

      {/* Tabs */}
      <div style={{
        padding: "20px 56px 0", display: "flex", gap: 4, flexShrink: 0,
        borderBottom: `1px solid ${v3.borderSoft}`, marginTop: 18,
      }}>
        {[
          { l: "Series",  k: "series",   n: LIBRARY.series.length, icon: "tv"   },
          { l: "Films",   k: "movies",   n: LIBRARY.movies.length, icon: "film" },
          { l: "Unsorted", k: "unsorted", n: 3,                    icon: "folder" },
        ].map(t => {
          const active = tab === t.k;
          return (
            <button key={t.k} onClick={() => setTab(t.k)} style={{
              background: "transparent", border: "none", padding: "12px 4px",
              fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: active ? 600 : 400,
              color: active ? v3.text : v3.textDim, cursor: "pointer",
              borderBottom: active ? `2px solid ${v3.text}` : "2px solid transparent",
              marginBottom: -1, display: "flex", alignItems: "center", gap: 8,
            }}>
              <Icon name={t.icon} size={13} />
              {t.l}
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, fontWeight: 400 }}>
                {t.n}
              </span>
            </button>
          );
        })}
      </div>

      {/* Body — two-pane: series list / current series episodes; OR movies grid */}
      <div style={{ flex: 1, overflow: "hidden", display: "flex" }}>
        {tab === "movies" ? (
          <div style={{ flex: 1, overflow: "auto", padding: "24px 56px 96px" }}>
            {LIBRARY.movies.length === 0 ? (
              <div style={{ padding: "60px 0", textAlign: "center", fontFamily: "Geist, sans-serif", fontSize: 14, color: v3.textMute }}>
                No films on disk yet.
              </div>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: "24px 18px" }}>
                {LIBRARY.movies.map(mv => (
                  <div key={mv.id} onClick={() => onOpenSeries({
                    id: mv.id, title: mv.title, kind: "movie",
                    hue: mv.hue, year: mv.year || "",
                    langs: mv.langs || ["de-dub", "en-sub"],
                    hosters: mv.hosters || ["VOE"],
                    site: mv.site || "",
                    url: mv.url || "", match: 1,
                  })} style={{ cursor: "pointer" }}>
                    <MediaCover title={mv.title} cover={mv.cover} hue={mv.hue} kind="movie" />
                    <div style={{ marginTop: 8, fontFamily: "Geist, sans-serif", fontWeight: 500, fontSize: 12.5, color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                      {mv.title}
                    </div>
                    <div style={{ marginTop: 2, fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute }}>
                      {mv.duration || ""} · {mv.size} · {mv.modified}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : tab === "unsorted" ? (
          <div style={{ flex: 1, overflow: "auto", padding: "40px 56px", fontFamily: "Geist, sans-serif", fontSize: 14, color: v3.textMute, textAlign: "center" }}>
            Unsorted files appear here when a download lands without a matched series.
          </div>
        ) : (
          <React.Fragment>
            {/* Left rail — series list */}
            <div style={{
              width: 360, flexShrink: 0, borderRight: `1px solid ${v3.borderSoft}`,
              overflow: "auto", padding: "16px 0",
            }}>
          {LIBRARY.series.map(sr => {
            const sel = sr.id === activeSeries;
            return (
              <button key={sr.id} onClick={() => setActive(sr.id)} style={{
                width: "100%", display: "flex", gap: 12, padding: "10px 24px 10px 56px",
                background: sel ? v3.bgRaised : "transparent", border: "none", cursor: "pointer",
                textAlign: "left", borderLeft: sel ? `2px solid ${v3.text}` : "2px solid transparent",
                color: v3.text, alignItems: "center",
              }}>
                <MediaCover title={sr.title} cover={sr.cover} hue={sr.hue} kind={sr.kind} width={36} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{
                    fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 500,
                    overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                  }}>{sr.title}</div>
                  <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 2 }}>
                    {sr.episodes} ep · {sr.size}
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        {/* Right pane — episodes for current series */}
        <div style={{ flex: 1, overflow: "auto", padding: "20px 56px 96px" }}>
          {!series ? (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "100%", fontFamily: "Geist, sans-serif", fontSize: 14, color: v3.textMute }}>
              No series in library yet.
            </div>
          ) : null}
          {series && <LibrarySeriesHeader series={series} episodes={episodes} onOpenSeries={onOpenSeries} onPlay={ep => setPlaying({ file_path: ep.path, title: ep.title, ep: `E${String(ep.n).padStart(2,"0")}` })} />}

          {/* Episodes table */}
          <div style={{
            border: `1px solid ${v3.borderSoft}`, borderRadius: 8, overflow: "hidden",
          }}>
            <div style={{
              display: "grid", gridTemplateColumns: "48px 1fr 90px 90px 130px 80px",
              padding: "10px 16px", background: v3.bgInset,
              fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute,
              textTransform: "uppercase", letterSpacing: "0.08em",
              borderBottom: `1px solid ${v3.borderSoft}`,
            }}>
              <span>#</span>
              <span>Title</span>
              <span>Runtime</span>
              <span>Size</span>
              <span>Modified</span>
              <span style={{ textAlign: "right" }}>Actions</span>
            </div>
            {episodes.map(ep => (
              <EpisodeRow key={ep.n} ep={ep} onDelete={path => setEpisodes(prev => prev.filter(e => e.path !== path))} onPlay={ep => setPlaying({ file_path: ep.path, title: ep.title, ep: `E${String(ep.n).padStart(2,"0")}` })} />
            ))}
          </div>
        </div>
          </React.Fragment>
        )}
      </div>

      <V3QueuePillFloating onClick={onOpenQueue} />
      {playing && <V3VideoPlayer item={playing} onClose={() => setPlaying(null)} />}
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Subscriptions                                                    */
/* ---------------------------------------------------------------- */
function V3Subscriptions({ onNavigate = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const isServerMode = !!window.SERVER_MODE;
  const [subs, setSubs]       = React.useState([...SUBSCRIPTIONS]);
  const [checking, setChecking]   = React.useState(false);
  const [checkDone, setCheckDone] = React.useState(false);
  const [recaching, setRecaching]   = React.useState(false);
  const [recacheDone, setRecacheDone] = React.useState(false);

  // Re-sync when the LiveV3Subscriptions wrapper re-mounts us with fresh data.
  React.useEffect(() => { setSubs([...SUBSCRIPTIONS]); }, [SUBSCRIPTIONS.length]);

  const interval = PREFS.subscriptions?.checkInterval ?? 6;
  const [nextCheck, setNextCheck] = React.useState(() => _fmtCountdown(window.NEXT_CHECK_AT));

  React.useEffect(() => {
    const id = setInterval(() => setNextCheck(_fmtCountdown(window.NEXT_CHECK_AT)), 30000);
    return () => clearInterval(id);
  }, []);

  const onCheckNow = async () => {
    if (checking) return;
    setChecking(true); setCheckDone(false);
    try {
      await window.api.triggerSubscriptionCheck();
      setCheckDone(true);
      setTimeout(() => setCheckDone(false), 3000);
    } catch (err) { console.warn("[subs] check:", err.message); }
    finally { setChecking(false); }
  };

  // Re-fetch the cached episode tree for every subscribed/favourite/downloaded
  // title — fixes entries whose cache is empty, missing, or stale.
  const onRecache = async () => {
    if (recaching) return;
    setRecaching(true); setRecacheDone(false);
    try {
      await window.api.recacheLibrary();
      setRecacheDone(true);
      setTimeout(() => setRecacheDone(false), 3000);
    } catch (err) { console.warn("[subs] recache:", err.message); }
    finally { setRecaching(false); }
  };

  const patchSub = async (id, uiPatch) => {
    const apiPatch = {};
    if ('auto'   in uiPatch) apiPatch.auto_download = uiPatch.auto;
    if ('notify' in uiPatch) apiPatch.notify        = uiPatch.notify;
    setSubs(prev => prev.map(s => s.id === id ? { ...s, ...uiPatch } : s));
    try { await window.api.updateSubscription(id, apiPatch); }
    catch (err) { console.warn("[subs] patch:", err.message); }
  };

  const removeSub = async (id) => {
    setSubs(prev => prev.filter(s => s.id !== id));
    window.SUBSCRIPTIONS = (window.SUBSCRIPTIONS || []).filter(s => s.id !== id);
    try { await window.api.deleteSubscription(id); }
    catch (err) { console.warn("[subs] delete:", err.message); }
  };

  const openSub = (s) => onOpenSeries({
    id: s.id, title: s.title, kind: s.kind || "series", site: s.site,
    cover: s.cover, hue: s.hue, year: s.year || "",
    langs: s.langs || ["de-dub", "en-sub", "de-sub"],
    hosters: s.hosters || ["VOE", "Vidoza"], match: 1,
    url: s.series_url || s.url || "",
    isSubscribed: true, subId: s.id, auto: s.auto, notify: s.notify,
    cachedEpisodes: s.cachedEpisodes || null,
  });

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <V3Nav active="subs" onNavigate={onNavigate} />

      <div style={{ padding: "8px 56px 0", flexShrink: 0, display: "flex", alignItems: "baseline", gap: 14 }}>
        <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
          Subscriptions
        </h1>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.04em" }}>
          {subs.length} active · auto-checked every {interval} h · next check in {nextCheck}
        </span>
        <div style={{ flex: 1 }}></div>
        <button onClick={onRecache} disabled={recaching} title="Refresh the cached episode list for every subscribed, favourite, and downloaded title" style={{
          background: recacheDone ? v3.active : "transparent",
          border: `1px solid ${recacheDone ? v3.active : v3.borderSoft}`,
          color: recacheDone ? "#fff" : v3.textDim,
          padding: "7px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
          cursor: recaching ? "default" : "pointer", display: "flex", alignItems: "center", gap: 6,
          opacity: recaching ? 0.6 : 1,
        }}>
          <Icon name="refresh-cw" size={12} /> {recacheDone ? "Done!" : recaching ? "Re-caching…" : "Re-cache library"}
        </button>
        <button onClick={onCheckNow} disabled={checking} style={{
          background: checkDone ? v3.active : "transparent",
          border: `1px solid ${checkDone ? v3.active : v3.borderSoft}`,
          color: checkDone ? "#fff" : v3.textDim,
          padding: "7px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
          cursor: checking ? "default" : "pointer", display: "flex", alignItems: "center", gap: 6,
          opacity: checking ? 0.6 : 1,
        }}>
          <Icon name="bell" size={12} /> {checkDone ? "Done!" : checking ? "Checking…" : "Check now"}
        </button>
      </div>

      <div style={{
        padding: "0 56px", display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 10,
        marginTop: 28, flexShrink: 0,
      }}>
        {[
          { l: "Active",          v: subs.length },
          ...(!isServerMode ? [{ l: "Auto-downloading", v: subs.filter(s => s.auto).length, accent: true }] : []),
          { l: "Notify only",     v: subs.filter(s => s.notify && !s.auto).length },
          { l: "Missed checks",   v: subs.reduce((a, s) => a + (s.missed || 0), 0) },
        ].map((s, i) => (
          <div key={s.l} style={{
            padding: "16px 18px",
            background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`, borderRadius: 8,
          }}>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.1em" }}>
              {s.l}
            </div>
            <div style={{
              fontFamily: "Geist, sans-serif", fontSize: 30, fontWeight: 600,
              letterSpacing: "-0.025em", marginTop: 6,
              color: s.accent ? v3.active : v3.text,
            }}>{s.v}</div>
          </div>
        ))}
      </div>

      {/* Sub list */}
      <div style={{ flex: 1, overflow: "auto", padding: "28px 56px 96px" }}>
        <div style={{
          border: `1px solid ${v3.borderSoft}`, borderRadius: 8, overflow: "hidden",
          background: v3.bgRaised,
        }}>
          {subs.map((s, i) => (
            <div key={s.id} onClick={() => openSub(s)} style={{
              display: "flex", alignItems: "center", gap: 16,
              padding: "16px 20px", cursor: "pointer",
              borderTop: i > 0 ? `1px solid ${v3.borderSoft}` : "none",
              transition: "background 0.12s",
            }} onMouseEnter={e => e.currentTarget.style.background = v3.bgInset}
               onMouseLeave={e => e.currentTarget.style.background = "transparent"}>
              <MediaCover title={s.title} cover={s.cover} hue={s.hue} kind={s.kind} width={50} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600, color: v3.text }}>
                  {s.title}
                </div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, marginTop: 3, display: "flex", gap: 12 }}>
                  <span>{s.site}</span>
                  <span>Last: {s.latest}</span>
                </div>
              </div>

              {/* Options */}
              <div onClick={e => e.stopPropagation()} style={{ display: "flex", alignItems: "center", gap: 10, fontFamily: "Geist, sans-serif", fontSize: 11.5 }}>
                {!isServerMode && (
                <label onClick={() => patchSub(s.id, { auto: !s.auto })} style={{ display: "flex", alignItems: "center", gap: 6, color: s.auto ? v3.text : v3.textMute, cursor: "pointer" }}>
                  <div style={{
                    width: 26, height: 14, borderRadius: 10, background: s.auto ? v3.active : v3.borderSoft,
                    position: "relative", transition: "background 0.15s",
                  }}>
                    <div style={{
                      position: "absolute", top: 1, left: s.auto ? 13 : 1, width: 12, height: 12,
                      borderRadius: "50%", background: "#fff", transition: "left 0.15s",
                    }}></div>
                  </div>
                  Auto-download
                </label>
                )}
                <label onClick={() => patchSub(s.id, { notify: !s.notify })} style={{ display: "flex", alignItems: "center", gap: 6, color: s.notify ? v3.text : v3.textMute, cursor: "pointer" }}>
                  <div style={{
                    width: 26, height: 14, borderRadius: 10, background: s.notify ? v3.text : v3.borderSoft,
                    position: "relative", transition: "background 0.15s",
                  }}>
                    <div style={{
                      position: "absolute", top: 1, left: s.notify ? 13 : 1, width: 12, height: 12,
                      borderRadius: "50%", background: s.notify ? v3.bg : "#fff", transition: "left 0.15s",
                    }}></div>
                  </div>
                  Notify
                </label>
              </div>

              <div style={{ width: 110, textAlign: "right" }}>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                  Last check
                </div>
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.text, marginTop: 2 }}>
                  {s.lastChecked || "—"}
                </div>
              </div>

              <button onClick={e => { e.stopPropagation(); openSub(s); }} title="Open downloader" style={{
                background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
                padding: "6px 10px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 11.5,
                cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
              }}>
                <Icon name="download" size={11} /> Episodes
              </button>
              <button onClick={e => { e.stopPropagation(); removeSub(s.id); }} title="Remove subscription" style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6 }}>
                <Icon name="trash" size={14} />
              </button>
            </div>
          ))}
        </div>
      </div>

      <V3QueuePillFloating onClick={onOpenQueue} />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Preferences                                                      */
/* ---------------------------------------------------------------- */
function V3Preferences({ onNavigate = () => {}, onOpenQueue = () => {}, liveProviders = null }) {
  const [section, setSection] = React.useState("downloads");

  const isServerMode = !!window.SERVER_MODE;
  const isAdmin = !!window.IS_ADMIN;

  const sections = [
    { k: "general",       l: "General" },
    { k: "downloads",     l: "Downloads" },
    { k: "subscriptions", l: "Subscriptions" },
    { k: "providers",     l: "Providers" },
    { k: "appearance",    l: "Appearance" },
    ...(isServerMode ? [{ k: "mystats", l: "My Stats" }] : []),
    { k: "about",         l: "About" },
    ...(isServerMode && isAdmin ? [{ k: "admin", l: "Admin" }] : []),
  ];

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <V3Nav active="prefs" onNavigate={onNavigate} />

      <div style={{ padding: "8px 56px 0", flexShrink: 0 }}>
        <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
          Preferences
        </h1>
      </div>

      <div style={{ flex: 1, overflow: "hidden", display: "flex", marginTop: 28 }}>
        {/* Section nav */}
        <div style={{ width: 220, flexShrink: 0, padding: "0 0 0 56px" }}>
          {sections.map(s => {
            const active = s.k === section;
            return (
              <button key={s.k} onClick={() => setSection(s.k)} style={{
                display: "block", width: "100%", textAlign: "left",
                background: "transparent", border: "none", padding: "9px 14px",
                fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: active ? 600 : 400,
                color: active ? v3.text : v3.textDim,
                borderRadius: 5, cursor: "pointer",
                background: active ? v3.bgRaised : "transparent",
                marginBottom: 2,
              }}>
                {s.l}
              </button>
            );
          })}
        </div>

        {/* Content */}
        <div style={{ flex: 1, overflow: "auto", padding: "0 56px 96px 24px" }}>
          {section === "downloads"     && <V3PrefDownloads />}
          {section === "general"       && <V3PrefGeneral />}
          {section === "subscriptions" && <V3PrefSubscriptions />}
          {section === "providers"     && <V3PrefProviders providers={liveProviders} />}
          {section === "appearance"    && <V3PrefAppearance />}
          {section === "mystats"       && <V3PrefMyStats />}
          {section === "about"         && <V3PrefAbout />}
          {section === "admin"         && <V3PrefAdmin />}
        </div>
      </div>

      <V3QueuePillFloating onClick={onOpenQueue} />
    </div>
  );
}

function PrefRow({ label, sub, children }) {
  return (
    <div style={{
      display: "flex", alignItems: "center", padding: "18px 0",
      borderBottom: `1px solid ${v3.borderSoft}`,
    }}>
      <div style={{ flex: 1, paddingRight: 24 }}>
        <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 500, color: v3.text }}>
          {label}
        </div>
        {sub && (
          <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.textDim, marginTop: 4, lineHeight: 1.5, maxWidth: 480 }}>
            {sub}
          </div>
        )}
      </div>
      <div>{children}</div>
    </div>
  );
}

const inputStyle = {
  background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`,
  borderRadius: 5, padding: "8px 12px",
  fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.text,
  outline: "none",
};

function Toggle({ on, onClick }) {
  return (
    <div onClick={onClick} style={{
      width: 32, height: 18, borderRadius: 12, background: on ? v3.active : v3.borderSoft,
      position: "relative", cursor: "pointer",
    }}>
      <div style={{
        position: "absolute", top: 2, left: on ? 16 : 2, width: 14, height: 14,
        borderRadius: "50%", background: "#fff", transition: "left 0.15s",
      }}></div>
    </div>
  );
}

// urlBase64-encoded VAPID key → Uint8Array, as required by pushManager.subscribe.
function _urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - base64String.length % 4) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
  return outputArray;
}

function DirBrowserModal({ initialPath, onSelect, onClose }) {
  const [current, setCurrent]   = React.useState(null);
  const [parent,  setParent]    = React.useState(null);
  const [dirs,    setDirs]      = React.useState([]);
  const [loading, setLoading]   = React.useState(false);
  const [error,   setError]     = React.useState(null);

  const load = React.useCallback(async (p) => {
    setLoading(true); setError(null);
    try {
      const res = await window.api.browseFolder(p || "");
      if (!res?.success) throw new Error(res?.error || "Failed to load");
      setCurrent(res.current);
      setParent(res.parent);
      setDirs(res.dirs || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => { load(initialPath || ""); }, []);

  const overlay = {
    position: "absolute", inset: 0, zIndex: 9999,
    background: "rgba(0,0,0,0.72)",
    display: "flex", alignItems: "center", justifyContent: "center",
  };
  const modal = {
    background: v3.bgRaised, border: `1px solid ${v3.border}`,
    borderRadius: 10, width: 520, maxWidth: "90%",
    display: "flex", flexDirection: "column", overflow: "hidden",
    maxHeight: "70vh",
  };
  const header = {
    padding: "14px 18px", borderBottom: `1px solid ${v3.borderSoft}`,
    display: "flex", alignItems: "center", justifyContent: "space-between",
  };
  const pathBar = {
    padding: "8px 14px", background: v3.bgInset,
    borderBottom: `1px solid ${v3.borderSoft}`,
    fontFamily: "'Geist Mono', monospace", fontSize: 11.5,
    color: v3.textDim, wordBreak: "break-all",
  };
  const list = {
    flex: 1, overflowY: "auto",
  };
  const rowBase = {
    display: "flex", alignItems: "center", gap: 10,
    padding: "10px 16px", cursor: "pointer",
    borderBottom: `1px solid ${v3.borderSoft}`,
    fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text,
    transition: "background 0.1s",
  };
  const footer = {
    padding: "12px 16px", borderTop: `1px solid ${v3.borderSoft}`,
    display: "flex", gap: 8, justifyContent: "flex-end",
  };
  const btnPrimary = {
    ...inputStyle, cursor: "pointer", padding: "8px 18px",
    background: v3.active, color: v3.bg, fontWeight: 600, border: "none",
  };
  const btnSecondary = {
    ...inputStyle, cursor: "pointer", padding: "8px 18px",
  };

  return (
    <div style={overlay} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div style={modal}>
        <div style={header}>
          <span style={{ fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600, color: v3.text }}>
            Select Directory
          </span>
          <button onClick={onClose} style={{ background: "none", border: "none", color: v3.textDim, cursor: "pointer", fontSize: 18, lineHeight: 1 }}>×</button>
        </div>
        <div style={pathBar}>{loading ? "Loading…" : (current || "—")}</div>
        <div style={list}>
          {error && (
            <div style={{ padding: "16px", color: "oklch(0.65 0.18 25)", fontFamily: "Geist, sans-serif", fontSize: 13 }}>{error}</div>
          )}
          {!error && !loading && parent !== null && parent !== current && (
            <div style={rowBase} onClick={() => load(parent)}
              onMouseEnter={e => e.currentTarget.style.background = v3.bgInset}
              onMouseLeave={e => e.currentTarget.style.background = ""}>
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.textMute }}>↑</span>
              <span style={{ color: v3.textDim }}>..</span>
            </div>
          )}
          {!error && !loading && dirs.length === 0 && (
            <div style={{ padding: "16px", color: v3.textMute, fontFamily: "Geist, sans-serif", fontSize: 13 }}>No subdirectories</div>
          )}
          {!error && dirs.map(d => (
            <div key={d.path} style={rowBase} onClick={() => load(d.path)}
              onMouseEnter={e => e.currentTarget.style.background = v3.bgInset}
              onMouseLeave={e => e.currentTarget.style.background = ""}>
              <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.textMute }}>▸</span>
              <span>{d.name}</span>
            </div>
          ))}
        </div>
        <div style={footer}>
          <button style={btnSecondary} onClick={onClose}>Cancel</button>
          <button style={btnPrimary} onClick={() => { onSelect(current); onClose(); }}>
            Select This Folder
          </button>
        </div>
      </div>
    </div>
  );
}

function V3PrefDownloads() {
  const isServerMode = !!window.SERVER_MODE;
  const [path, setPath]               = React.useState(PREFS.general.downloadPath);
  const [chunks, setChunks]           = React.useState(PREFS.downloads.chunks);
  const [lang, setLang]               = React.useState(PREFS.downloads.defaultLang);
  const [hoster, setHoster]           = React.useState(PREFS.downloads.preferredHoster);
  const [retries, setRetries]         = React.useState(PREFS.downloads.retries);
  const [staggerDelay, setStaggerDelay] = React.useState(PREFS.downloads.staggerDelay ?? 1);
  const [showBrowser, setShowBrowser] = React.useState(false);

  const save = React.useCallback((updates) => {
    if (window.api?.savePreferences) {
      window.api.savePreferences(updates).catch(err => console.warn("[prefs] save:", err.message));
    }
  }, []);

  const onBrowse = () => setShowBrowser(true);

  const onDirSelect = (selected) => {
    if (selected) { setPath(selected); PREFS.general.downloadPath = selected; save({ download_dir: selected }); }
  };

  return (
    <>
    {showBrowser && (
      <DirBrowserModal
        initialPath={path}
        onSelect={onDirSelect}
        onClose={() => setShowBrowser(false)}
      />
    )}
    <div>
      <SectionHeader title="Downloads" subtitle={isServerMode ? "Language and hoster preferences for browser downloads." : "How files are pulled, chunked, and routed."} />
      {!isServerMode && (
        <PrefRow label="Download directory" sub="Where files land. Subfolders per series are created automatically.">
          <div style={{ display: "flex", gap: 6 }}>
            <input
              value={path}
              onChange={e => setPath(e.target.value)}
              onBlur={() => { PREFS.general.downloadPath = path; save({ download_dir: path }); }}
              style={{ ...inputStyle, width: 280 }}
            />
            <button onClick={onBrowse} style={{ ...inputStyle, cursor: "pointer", padding: "8px 14px" }}>
              Browse
            </button>
          </div>
        </PrefRow>
      )}
      {!isServerMode && (
        <PrefRow label="Parallel chunks" sub="Number of simultaneous HTTP range requests per file. Higher is faster but heavier on the host.">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <input type="range" min={1} max={32} value={chunks}
              onChange={e => setChunks(+e.target.value)}
              onMouseUp={() => { PREFS.downloads.chunks = chunks; save({ chunks }); }}
              style={{ width: 180, accentColor: v3.text }} />
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text, width: 28, textAlign: "right" }}>{chunks}</span>
          </div>
        </PrefRow>
      )}
      <PrefRow label="Default language" sub="Pre-selected in the download modal. You can always override.">
        <div style={{ display: "flex", gap: 6 }}>
          {["de-dub", "en-sub", "de-sub"].map(l => (
            <button key={l} onClick={() => { setLang(l); PREFS.downloads.defaultLang = l; save({ default_language: l }); }} style={{
              background: l === lang ? v3.text : "transparent",
              color: l === lang ? v3.bg : v3.text,
              border: `1px solid ${l === lang ? v3.text : v3.borderSoft}`,
              padding: "6px 12px", borderRadius: 5,
              fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
              letterSpacing: "0.06em", textTransform: "uppercase", cursor: "pointer",
            }}>{l}</button>
          ))}
        </div>
      </PrefRow>
      <PrefRow label="Preferred hoster" sub="Tried first when multiple are available.">
        <select value={hoster} onChange={e => { setHoster(e.target.value); PREFS.downloads.preferredHoster = e.target.value; save({ preferred_hoster: e.target.value }); }} style={{ ...inputStyle, width: 200 }}>
          {["VOE", "Vidoza", "Doodstream", "Streamtape", "Filemoon", "Vidmoly"].map(h => <option key={h}>{h}</option>)}
        </select>
      </PrefRow>
      {!isServerMode && (
        <PrefRow label="Retry on failure" sub="Retries per file before marking as failed.">
          <input type="number" value={retries} onChange={e => setRetries(+e.target.value)}
            onBlur={() => { PREFS.downloads.retries = retries; save({ retries }); }}
            style={{ ...inputStyle, width: 60, textAlign: "center" }} />
        </PrefRow>
      )}
      {!isServerMode && (
        <PrefRow label="Episode stagger delay" sub="Seconds between download starts when queuing multiple episodes. 0 = start simultaneously.">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <input type="range" min={0} max={30} value={staggerDelay}
              onChange={e => setStaggerDelay(+e.target.value)}
              onMouseUp={() => { PREFS.downloads.staggerDelay = staggerDelay; save({ stagger_delay: staggerDelay }); }}
              style={{ width: 140, accentColor: v3.text }} />
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text, width: 36, textAlign: "right" }}>{staggerDelay}s</span>
          </div>
        </PrefRow>
      )}
    </div>
    </>
  );
}

function V3PrefSubscriptions() {
  const isServerMode = !!window.SERVER_MODE;
  const [interval, setInterval] = React.useState(PREFS.subscriptions?.checkInterval ?? 6);
  const save = (updates) => {
    if (window.api?.savePreferences) {
      window.api.savePreferences(updates).catch(err => console.warn("[prefs] save:", err.message));
    }
  };

  const [testBusy, setTestBusy] = React.useState(false);
  const [testMsg, setTestMsg]   = React.useState(null);
  const sendTest = async () => {
    setTestBusy(true);
    setTestMsg(null);
    try {
      const res = await window.api.sendTestNotification("Test Notification", "This is a test notification from AnyLoader.");
      const push = res?.push || { sent: 0, total: 0 };
      setTestMsg({ text: `Sent — in-app notification added, push delivered to ${push.sent}/${push.total} subscription(s)`, ok: true });
    } catch (err) {
      setTestMsg({ text: err.message || "Failed to send test notification", ok: false });
    } finally {
      setTestBusy(false);
    }
  };

  // "checking" | "unsupported" | "denied" | "off" | "on"
  const [pushState, setPushState] = React.useState("checking");
  const [pushBusy, setPushBusy] = React.useState(false);
  const [pushError, setPushError] = React.useState(null);

  React.useEffect(() => {
    (async () => {
      if (!window.isSecureContext) { setPushState("unsupported"); setPushError("Requires HTTPS — ask your admin to enable it (see Settings → HTTPS)."); return; }
      if (!("serviceWorker" in navigator) || !("PushManager" in window)) { setPushState("unsupported"); return; }
      if (Notification.permission === "denied") { setPushState("denied"); return; }
      try {
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.getSubscription();
        setPushState(sub ? "on" : "off");
      } catch (err) {
        setPushState("off");
      }
    })();
  }, []);

  const togglePush = async () => {
    if (pushBusy || pushState === "unsupported" || pushState === "denied" || pushState === "checking") return;
    setPushBusy(true);
    setPushError(null);
    try {
      const reg = await navigator.serviceWorker.ready;
      if (pushState === "on") {
        const sub = await reg.pushManager.getSubscription();
        if (sub) {
          await window.api.pushUnsubscribe(sub.endpoint).catch(() => {});
          await sub.unsubscribe();
        }
        setPushState("off");
      } else {
        const perm = await Notification.requestPermission();
        if (perm !== "granted") { setPushState("denied"); return; }
        const publicKey = await window.api.vapidKey();
        const sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: _urlBase64ToUint8Array(publicKey),
        });
        await window.api.pushSubscribe(sub.toJSON());
        setPushState("on");
      }
    } catch (err) {
      console.warn("[prefs] push toggle:", err.message);
      setPushError(err.message || "Failed to enable push notifications.");
    } finally {
      setPushBusy(false);
    }
  };

  const pushSub = pushState === "unsupported"
    ? (pushError || "Not supported in this browser.")
    : pushState === "denied"
    ? "Notifications are blocked — allow them in your browser/OS settings to enable."
    : pushError
    ? pushError
    : "Get a push notification here when a subscribed series has a new episode in your preferred language, or is auto-downloaded.";

  return (
    <div>
      <SectionHeader title="Subscriptions" subtitle="Controls how AnyLoader monitors subscribed series for new episodes." />
      <PrefRow label="Check interval" sub="How often to poll each subscribed series for new episodes.">
        <div style={{ display: "flex", gap: 6 }}>
          {[3, 6, 12, 24].map(h => (
            <button key={h} onClick={() => {
              setInterval(h);
              PREFS.subscriptions = { ...PREFS.subscriptions, checkInterval: h };
              save({ check_interval: h });
            }} style={{
              background: h === interval ? v3.text : "transparent",
              color: h === interval ? v3.bg : v3.text,
              border: `1px solid ${h === interval ? v3.text : v3.borderSoft}`,
              padding: "6px 16px", borderRadius: 5,
              fontFamily: "'Geist Mono', monospace", fontSize: 12, fontWeight: 600, cursor: "pointer",
            }}>{h}h</button>
          ))}
        </div>
      </PrefRow>
      <PrefRow label="Push notifications" sub={pushSub}>
        <Toggle on={pushState === "on"} onClick={togglePush} />
      </PrefRow>
      {!isServerMode && (
        <PrefRow label="Test notifications" sub={testMsg ? testMsg.text : "Send a one-off notification to verify the notification center and push both work."}>
          <button onClick={sendTest} disabled={testBusy} style={{
            background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.text,
            borderRadius: 6, padding: "7px 14px", fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            cursor: testBusy ? "default" : "pointer", opacity: testBusy ? 0.5 : 1,
            display: "flex", alignItems: "center", gap: 6, whiteSpace: "nowrap",
          }}>
            <Icon name="bell" size={13} /> {testBusy ? "Sending…" : "Send Test Notification"}
          </button>
        </PrefRow>
      )}
    </div>
  );
}

function V3PrefGeneral() {
  const [autoStart, setAutoStart] = React.useState(PREFS.general.autoStart ?? true);
  const [animations, setAnimations] = React.useState(PREFS.general.animations ?? false);
  const [autoRedirectMobile, setAutoRedirectMobile] = React.useState(PREFS.general.autoRedirectMobile ?? true);

  const save = (updates) => {
    if (window.api?.savePreferences) {
      window.api.savePreferences(updates).catch(err => console.warn("[prefs] save:", err.message));
    }
  };

  return (
    <div>
      <SectionHeader title="General" />
      <PrefRow label="Auto-start downloads" sub="When queueing new episodes, start immediately.">
        <Toggle on={autoStart} onClick={() => {
          const v = !autoStart;
          setAutoStart(v);
          PREFS.general.autoStart = v;
          save({ auto_start: v });
        }} />
      </PrefRow>
      <PrefRow label="Background animations" sub="Decorative motion. Disabled by default for performance.">
        <Toggle on={animations} onClick={() => {
          const v = !animations;
          setAnimations(v);
          PREFS.general.animations = v;
          save({ animations_enabled: v });
        }} />
      </PrefRow>
      <PrefRow label="Auto-redirect mobile" sub="Smartphone visitors get the mobile layout automatically.">
        <Toggle on={autoRedirectMobile} onClick={() => {
          const v = !autoRedirectMobile;
          setAutoRedirectMobile(v);
          PREFS.general.autoRedirectMobile = v;
          save({ auto_redirect_mobile: v });
          window.dispatchEvent(new Event("al:mobile-pref-changed"));
        }} />
      </PrefRow>
    </div>
  );
}

function V3PrefProviders({ providers: liveProviders = null }) {
  // Default catalogue — overridden by `liveProviders` when backend responds.
  const fallback = [
    { l: "aniworld.to",   k: "aniworld",   desc: "Anime · 6,400+ titles · German dubs/subs" },
    { l: "s.to",          k: "sto",        desc: "Series · German market" },
    { l: "movie4k.sx",    k: "movie4k",    desc: "Movies · multilingual" },
    { l: "filmpalast.to", k: "filmpalast", desc: "Movies · German" },
  ];
  const list = (liveProviders && liveProviders.length
    ? liveProviders.map(p => {
        const k = typeof p === "string" ? p : (p.key || p.name || p.label || "");
        const l = typeof p === "string" ? p : (p.label || p.name || p.key || p);
        const desc = typeof p === "string" ? "" : (p.description || p.tagline || p.url || "");
        return { l, k, desc };
      })
    : fallback
  );

  const [state, setState] = React.useState(() => {
    const s = {};
    list.forEach(p => { s[p.k] = _providerEnabled(p.k); });
    return s;
  });

  React.useEffect(() => {
    // When live providers arrive, merge their enabled flags.
    if (!liveProviders) return;
    const next = { ...state };
    liveProviders.forEach(p => {
      const k = typeof p === "string" ? p : (p.key || p.name || p.label);
      if (k && p.enabled !== undefined) next[k] = !!p.enabled;
    });
    setState(next);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [liveProviders]);

  const toggle = (k) => {
    const next = { ...state, [k]: !state[k] };
    setState(next);
    PREFS.providers = { ...PREFS.providers, ...next };
    if (window.api?.savePreferences) {
      window.api.savePreferences({ providers: next })
        .catch(err => console.warn("[prefs] save providers:", err.message));
    }
  };

  return (
    <div>
      <SectionHeader title="Providers" subtitle={
        liveProviders
          ? `${list.length} site module${list.length === 1 ? "" : "s"} loaded. Toggle to include in search.`
          : "Site modules picked up from /sites. Toggle to include in search."
      } />
      {list.length === 0 && (
        <div style={{ padding: "24px 0", fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.textMute }}>
          No provider modules detected. Drop a Python module into <span style={{ fontFamily: "'Geist Mono', monospace" }}>/sites/</span> and restart.
        </div>
      )}
      {list.map(p => (
        <PrefRow key={p.k} label={p.l} sub={p.desc}>
          <div onClick={() => toggle(p.k)} style={{ cursor: "pointer" }}>
            <Toggle on={!!state[p.k]} />
          </div>
        </PrefRow>
      ))}
    </div>
  );
}

/* Apply theme/density/accent to the document root so changes are visible. */
const ACCENT_TOKENS = {
  moss:  "oklch(0.78 0.16 142)",
  amber: "oklch(0.78 0.16 70)",
  sky:   "oklch(0.78 0.16 235)",
  rose:  "oklch(0.78 0.16 18)",
};
function applyAppearance({ theme, density, accent }) {
  const root = document.documentElement;
  if (theme) {
    root.setAttribute("data-theme", theme);
    // Flip background for light theme (subtle — the V3 token palette stays dark for now,
    // but the body background follows the preference so the choice is visible.)
    if (theme === "light") {
      document.body.style.background = "oklch(0.97 0.005 270)";
      document.body.style.color = "oklch(0.18 0.006 270)";
    } else if (theme === "dark") {
      document.body.style.background = "oklch(0.135 0.005 270)";
      document.body.style.color = "#fff";
    } else {
      const prefersDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      document.body.style.background = prefersDark ? "oklch(0.135 0.005 270)" : "oklch(0.97 0.005 270)";
      document.body.style.color = prefersDark ? "#fff" : "oklch(0.18 0.006 270)";
    }
  }
  if (density) {
    root.setAttribute("data-density", density);
    root.style.setProperty("--row-pad", density === "compact" ? "6px" : "12px");
  }
  if (accent && ACCENT_TOKENS[accent]) {
    v3.active = ACCENT_TOKENS[accent];
    root.style.setProperty("--accent", ACCENT_TOKENS[accent]);
  }
}

function V3PrefAppearance() {
  const [theme, setTheme]     = React.useState(PREFS.appearance.theme);
  const [density, setDensity] = React.useState(PREFS.appearance.density);
  const [accent, setAccent]   = React.useState(PREFS.appearance.accent);

  // Apply immediately on mount so the saved prefs are reflected.
  React.useEffect(() => { applyAppearance({ theme, density, accent }); }, []); // eslint-disable-line

  const save = (updates) => {
    if (window.api?.savePreferences) {
      window.api.savePreferences(updates).catch(err => console.warn("[prefs] save appearance:", err.message));
    }
  };

  const onTheme = (k) => {
    setTheme(k); PREFS.appearance.theme = k;
    applyAppearance({ theme: k });
    save({ theme: k });
  };
  const onDensity = (k) => {
    setDensity(k); PREFS.appearance.density = k;
    applyAppearance({ density: k });
    save({ density: k });
  };
  const onAccent = (k) => {
    setAccent(k); PREFS.appearance.accent = k;
    applyAppearance({ accent: k });
    save({ accent: k });
  };

  return (
    <div>
      <SectionHeader title="Appearance" />
      <PrefRow label="Theme">
        <div style={{ display: "flex", gap: 6 }}>
          {[{ k: "light", l: "Light" }, { k: "dark", l: "Dark" }, { k: "auto", l: "System" }].map(t => {
            const on = t.k === theme;
            return (
              <button key={t.k} onClick={() => onTheme(t.k)} style={{
                background: on ? v3.text : "transparent",
                color: on ? v3.bg : v3.text,
                border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 500,
                cursor: "pointer",
              }}>{t.l}</button>
            );
          })}
        </div>
      </PrefRow>
      <PrefRow label="Density">
        <div style={{ display: "flex", gap: 6 }}>
          {[{ k: "comfortable" }, { k: "compact" }].map(d => {
            const on = d.k === density;
            return (
              <button key={d.k} onClick={() => onDensity(d.k)} style={{
                background: on ? v3.text : "transparent",
                color: on ? v3.bg : v3.text,
                border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 500,
                cursor: "pointer", textTransform: "capitalize",
              }}>{d.k}</button>
            );
          })}
        </div>
      </PrefRow>
      <PrefRow label="Accent color" sub="Reserved for active-download states only.">
        <div style={{ display: "flex", gap: 6 }}>
          {[
            { k: "moss",   c: ACCENT_TOKENS.moss  },
            { k: "amber",  c: ACCENT_TOKENS.amber },
            { k: "sky",    c: ACCENT_TOKENS.sky   },
            { k: "rose",   c: ACCENT_TOKENS.rose  },
          ].map(a => {
            const on = a.k === accent;
            return (
              <button key={a.k} onClick={() => onAccent(a.k)} title={a.k} style={{
                width: 28, height: 28, borderRadius: "50%", background: a.c,
                border: on ? `2px solid ${v3.text}` : `2px solid transparent`,
                outline: on ? `1px solid ${v3.text}` : "none",
                outlineOffset: 2, cursor: "pointer",
              }} />
            );
          })}
        </div>
      </PrefRow>
    </div>
  );
}

function V3PrefAbout() {
  const [version, setVersion] = React.useState(null);
  const [modules, setModules] = React.useState(null);
  const [expanded, setExpanded] = React.useState(null);

  React.useEffect(() => {
    window.api?.info?.().then(d => {
      if (d?.version) setVersion(d.version);
    }).catch(() => {});
    window.api?.providers?.().then(p => {
      if (Array.isArray(p)) setModules(p.length);
    }).catch(() => {});
  }, []);

  return (
    <div>
      <SectionHeader title="About" />
      <PrefRow label="Version">
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text }}>
          AnyLoader {version ? `v${version}` : "v1.0.3"}
        </span>
      </PrefRow>
      <PrefRow label="Modules loaded">
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text }}>
          {modules != null ? `${modules} sites` : "4 sites"} · 11 extractors
        </span>
      </PrefRow>
      <PrefRow label="Bug reports">
        <a href="https://discord.gg/5FvATPsPSa" target="_blank" rel="noopener noreferrer" style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.textDim, display: "flex", alignItems: "center", gap: 5, textDecoration: "none" }}>
          <Icon name="bug" size={12} />
          discord.gg/5FvATPsPSa ↗
        </a>
      </PrefRow>

      <SectionHeader title="Changelog" />
      <div style={{ paddingBottom: 8 }}>
        {CHANGELOG.map(({ version: v, label, entries }) => {
          const isOpen = expanded === v;
          return (
            <div key={v} style={{ borderBottom: `1px solid ${v3.borderSoft}40` }}>
              <button
                onClick={() => setExpanded(isOpen ? null : v)}
                style={{
                  width: "100%", display: "flex", alignItems: "center", justifyContent: "space-between",
                  background: "transparent", border: "none", cursor: "pointer",
                  padding: "10px 0", color: v3.text,
                }}
              >
                <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text }}>v{v}</span>
                  {label && (
                    <span style={{
                      fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.active,
                      textTransform: "uppercase", letterSpacing: "0.08em",
                      border: `1px solid ${v3.active}60`, borderRadius: 4, padding: "1px 5px",
                    }}>{label}</span>
                  )}
                </span>
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, userSelect: "none" }}>
                  {isOpen ? "▲" : "▼"}
                </span>
              </button>
              {isOpen && (
                <ul style={{ margin: "0 0 10px 0", padding: "0 0 0 4px", listStyle: "none" }}>
                  {entries.map((e, i) => (
                    <li key={i} style={{
                      display: "flex", alignItems: "flex-start", gap: 8,
                      padding: "3px 0", fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.textDim,
                    }}>
                      <span style={{ color: v3.textMute, fontSize: 10, marginTop: 2, flexShrink: 0 }}>—</span>
                      {e}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* My Stats — self-service stats (server mode, any user)           */
/* ---------------------------------------------------------------- */
function V3PrefMyStats() {
  const [stats, setStats] = React.useState(null);
  const [error, setError] = React.useState(null);

  React.useEffect(() => {
    let cancelled = false;
    window.api.myStats()
      .then(s => { if (!cancelled) setStats(s); })
      .catch(err => { if (!cancelled) setError(err.message || "Failed to load stats"); });
    return () => { cancelled = true; };
  }, []);

  const chip = { fontFamily: "'Geist Mono', monospace", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.06em", color: v3.textMute };
  const value = { fontFamily: "Geist, sans-serif", fontSize: 20, fontWeight: 600, color: v3.text, marginTop: 4 };

  return (
    <div>
      <SectionHeader title="My Stats" />
      {error && <div style={{ padding: "12px 0", fontSize: 12.5, color: "oklch(0.75 0.1 20)" }}>{error}</div>}
      {!error && !stats && <div style={{ padding: "12px 0", fontSize: 12.5, color: v3.textMute }}>Loading stats…</div>}
      {stats && (
        <div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 14, marginBottom: 20 }}>
            <div style={{ background: v3.bgInset, border: `1px solid ${v3.borderSoft}`, borderRadius: 8, padding: "14px 16px" }}>
              <div style={chip}>Minutes watched</div>
              <div style={value}>{_adminFmtMinutes(stats.minutes_streamed)}</div>
            </div>
            <div style={{ background: v3.bgInset, border: `1px solid ${v3.borderSoft}`, borderRadius: 8, padding: "14px 16px" }}>
              <div style={chip}>Medias downloaded</div>
              <div style={value}>{stats.downloads_count}</div>
            </div>
          </div>

          <div style={{ ...chip, marginBottom: 8 }}>Top series/anime</div>
          {stats.top_series.length === 0 && <div style={{ fontSize: 12.5, color: v3.textMute }}>No downloads yet.</div>}
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {stats.top_series.map((s, i) => (
              <div key={i} style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, color: v3.textDim }}>
                <span>{i + 1}. {s.title}</span>
                <span style={{ color: v3.textMute }}>{s.count} ep{s.count !== 1 ? "s" : ""}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Admin — user management (server mode + admin only)              */
/* ---------------------------------------------------------------- */
function _adminRelTime(iso) {
  if (!iso) return "never";
  const then = new Date(iso).getTime();
  if (isNaN(then)) return "never";
  const diffMin = Math.max(0, Math.floor((Date.now() - then) / 60000));
  if (diffMin < 1)  return "just now";
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${Math.floor(diffHr / 24)}d ago`;
}
function _adminFmtMinutes(mins) {
  mins = mins || 0;
  if (mins < 60) return `${mins}m`;
  const h = Math.floor(mins / 60), m = mins % 60;
  return m ? `${h}h ${m}m` : `${h}h`;
}
function _adminIsOnline(iso) {
  if (!iso) return false;
  const then = new Date(iso).getTime();
  return !isNaN(then) && (Date.now() - then) < 2 * 60 * 1000;
}

function V3UserStatsPanel({ username }) {
  const [stats, setStats]   = React.useState(null);
  const [error, setError]   = React.useState(null);

  React.useEffect(() => {
    let cancelled = false;
    window.api.getUserStats(username)
      .then(s => { if (!cancelled) setStats(s); })
      .catch(err => { if (!cancelled) setError(err.message || "Failed to load stats"); });
    return () => { cancelled = true; };
  }, [username]);

  const chip = { fontFamily: "'Geist Mono', monospace", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.06em", color: v3.textMute };
  const value = { fontFamily: "Geist, sans-serif", fontSize: 13, color: v3.text, marginTop: 2 };

  if (error) return <div style={{ padding: "12px 0", fontSize: 12.5, color: "oklch(0.75 0.1 20)" }}>{error}</div>;
  if (!stats) return <div style={{ padding: "12px 0", fontSize: 12.5, color: v3.textMute }}>Loading stats…</div>;

  return (
    <div style={{ background: v3.bgInset, border: `1px solid ${v3.borderSoft}`, borderRadius: 8, padding: "16px 18px", marginTop: 4, marginBottom: 14 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))", gap: 14, marginBottom: 16 }}>
        <div><div style={chip}>First login</div><div style={value}>{stats.first_login_at ? _adminRelTime(stats.first_login_at) : "—"}</div></div>
        <div><div style={chip}>Last seen</div><div style={value}>{stats.last_seen_at ? _adminRelTime(stats.last_seen_at) : "—"}</div></div>
        <div><div style={chip}>Minutes streamed</div><div style={value}>{_adminFmtMinutes(stats.minutes_streamed)}</div></div>
        <div><div style={chip}>Medias downloaded</div><div style={value}>{stats.downloads_count}</div></div>
        <div><div style={chip}>Logins</div><div style={value}>{stats.login_count || 0}</div></div>
      </div>

      {stats.top_series && stats.top_series.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <div style={{ ...chip, marginBottom: 6 }}>Top series/anime</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {stats.top_series.map((s, i) => (
              <div key={i} style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, color: v3.textDim }}>
                <span>{i + 1}. {s.title}</span>
                <span style={{ color: v3.textMute }}>{s.count} ep{s.count !== 1 ? "s" : ""}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      <div>
        <div style={{ ...chip, marginBottom: 6 }}>Devices ({stats.devices.length})</div>
        {stats.devices.length === 0 && <div style={{ fontSize: 12.5, color: v3.textMute }}>No devices recorded yet.</div>}
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {stats.devices.map(d => (
            <div key={d.device_id} style={{
              display: "flex", alignItems: "center", gap: 10, padding: "8px 10px",
              background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`, borderRadius: 6, fontSize: 12,
            }}>
              <Icon name="monitor" size={14} style={{ color: v3.textMute, flexShrink: 0 }} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ color: v3.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {d.ip || "unknown IP"}
                </div>
                <div style={{ color: v3.textMute, fontSize: 11, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {d.user_agent || "unknown device"}
                </div>
              </div>
              <div style={{ textAlign: "right", flexShrink: 0 }}>
                <div style={{ color: v3.textMute, fontSize: 11 }}>seen {_adminRelTime(d.last_seen)}</div>
                <div style={{
                  fontSize: 10.5, marginTop: 2,
                  color: d.helper_installed ? v3.active : v3.textMute,
                }}>
                  {d.helper_installed ? `Helper installed${d.helper_version ? " · v" + d.helper_version : ""}` : "No Helper"}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function V3PrefAdmin() {
  const [users, setUsers]         = React.useState([]);
  const [loading, setLoading]     = React.useState(true);
  const [newUser, setNewUser]     = React.useState("");
  const [newPass, setNewPass]     = React.useState("");
  const [newAdmin, setNewAdmin]   = React.useState(false);
  const [busy, setBusy]           = React.useState(false);
  const [msg, setMsg]             = React.useState(null);
  const [changePw, setChangePw]   = React.useState({});
  const [expanded, setExpanded]   = React.useState(null);
  const [testTitle, setTestTitle] = React.useState("Test Notification");
  const [testBody, setTestBody]   = React.useState("This is a test notification from the AnyLoader admin panel.");
  const [testBusy, setTestBusy]   = React.useState(false);

  React.useEffect(() => {
    window.api?.getUsers?.().then(u => { setUsers(u || []); setLoading(false); }).catch(() => setLoading(false));
  }, []);

  const showMsg = (text, ok = true) => {
    setMsg({ text, ok });
    setTimeout(() => setMsg(null), 3500);
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!newUser.trim() || !newPass) return;
    setBusy(true);
    try {
      await window.api.createUser(newUser.trim(), newPass, newAdmin);
      const updated = await window.api.getUsers();
      setUsers(updated);
      setNewUser(""); setNewPass(""); setNewAdmin(false);
      showMsg(`User "${newUser.trim()}" created`);
    } catch (err) { showMsg(err.message || "Create failed", false); }
    finally { setBusy(false); }
  };

  const handleDelete = async (username) => {
    if (!window.confirm(`Delete user "${username}"? This cannot be undone.`)) return;
    try {
      await window.api.deleteUser(username);
      setUsers(u => u.filter(x => x.username !== username));
      showMsg(`User "${username}" deleted`);
    } catch (err) { showMsg(err.message || "Delete failed", false); }
  };

  const handlePwChange = async (username) => {
    const pw = changePw[username] || "";
    if (pw.length < 6) { showMsg("Password must be at least 6 characters", false); return; }
    try {
      await window.api.changePassword(username, pw);
      setChangePw(p => { const c = {...p}; delete c[username]; return c; });
      showMsg(`Password updated for "${username}"`);
    } catch (err) { showMsg(err.message || "Update failed", false); }
  };

  const handleSendTest = async (e) => {
    e.preventDefault();
    if (!testTitle.trim()) return;
    setTestBusy(true);
    try {
      const res = await window.api.sendTestNotification(testTitle.trim(), testBody.trim());
      const push = res?.push || { sent: 0, total: 0 };
      showMsg(`Sent — in-app notification added, push delivered to ${push.sent}/${push.total} subscription(s)`);
    } catch (err) { showMsg(err.message || "Failed to send test notification", false); }
    finally { setTestBusy(false); }
  };

  return (
    <div>
      <SectionHeader title="User Management" subtitle="Add, remove, or update user accounts for server mode." />

      {msg && (
        <div style={{
          padding: "10px 14px", borderRadius: 6, marginBottom: 16, fontSize: 12.5,
          background: msg.ok ? "oklch(0.22 0.06 145)" : "oklch(0.22 0.06 20)",
          border: `1px solid ${msg.ok ? "oklch(0.38 0.1 145)" : "oklch(0.38 0.1 20)"}`,
          color: msg.ok ? "oklch(0.8 0.1 145)" : "oklch(0.8 0.1 20)",
        }}>{msg.text}</div>
      )}

      {/* Current users */}
      <div style={{ marginBottom: 28 }}>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.1em", color: v3.textMute, marginBottom: 10 }}>
          {loading ? "Loading…" : `${users.length} user${users.length !== 1 ? "s" : ""}`}
        </div>
        {users.map(u => (
          <div key={u.username} style={{ borderBottom: `1px solid ${v3.borderSoft}` }}>
            <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "12px 0" }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13.5, fontWeight: 500, display: "flex", alignItems: "center", gap: 8 }}>
                  {_adminIsOnline(u.last_seen_at) && (
                    <span title="Active now" style={{ width: 7, height: 7, borderRadius: "50%", background: v3.active, flexShrink: 0 }} />
                  )}
                  {u.username}
                  {u.is_admin && (
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, textTransform: "uppercase", letterSpacing: "0.1em", background: "oklch(0.22 0.01 270)", border: `1px solid ${v3.borderSoft}`, borderRadius: 4, padding: "1px 5px", color: v3.textDim }}>admin</span>
                  )}
                  {u.username === window.CURRENT_USER && (
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute }}>(you)</span>
                  )}
                </div>
                {/* Summary stats chips */}
                <div style={{ display: "flex", gap: 12, marginTop: 4, fontSize: 11, color: v3.textMute, flexWrap: "wrap" }}>
                  <span>seen {_adminRelTime(u.last_seen_at)}</span>
                  <span>{_adminFmtMinutes(u.minutes_streamed)} streamed</span>
                  <span>{u.downloads_count} downloaded</span>
                  <span style={{ color: u.helper_installed ? v3.active : v3.textMute }}>
                    {u.helper_installed ? "Helper installed" : "No Helper"}
                  </span>
                  {u.device_count > 0 && <span>{u.device_count} device{u.device_count !== 1 ? "s" : ""}</span>}
                </div>
                {/* Inline password change */}
                <div style={{ display: "flex", gap: 6, marginTop: 8, alignItems: "center" }}>
                  <input
                    type="password" placeholder="New password…"
                    value={changePw[u.username] || ""}
                    onChange={e => setChangePw(p => ({...p, [u.username]: e.target.value}))}
                    style={{ ...inputStyle, fontSize: 12, padding: "5px 10px", width: 180 }}
                  />
                  <button onClick={() => handlePwChange(u.username)} disabled={!changePw[u.username]} style={{
                    background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
                    borderRadius: 5, padding: "5px 10px", fontFamily: "Geist, sans-serif", fontSize: 12,
                    cursor: changePw[u.username] ? "pointer" : "default", opacity: changePw[u.username] ? 1 : 0.4,
                  }}>Update</button>
                </div>
              </div>
              <button onClick={() => setExpanded(x => x === u.username ? null : u.username)} style={{
                background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
                borderRadius: 5, padding: "6px 12px", fontFamily: "Geist, sans-serif", fontSize: 12, cursor: "pointer",
                display: "flex", alignItems: "center", gap: 5,
              }}>
                <Icon name="chart-bar" size={12} /> Stats
                <Icon name={expanded === u.username ? "chevron-up" : "chevron-down"} size={11} />
              </button>
              {u.username !== window.CURRENT_USER && (
                <button onClick={() => handleDelete(u.username)} style={{
                  background: "transparent", border: `1px solid oklch(0.38 0.1 20)`,
                  color: "oklch(0.75 0.1 20)", borderRadius: 5, padding: "6px 12px",
                  fontFamily: "Geist, sans-serif", fontSize: 12, cursor: "pointer",
                  display: "flex", alignItems: "center", gap: 5,
                }}>
                  <Icon name="trash" size={12} /> Remove
                </button>
              )}
            </div>
            {expanded === u.username && <V3UserStatsPanel username={u.username} />}
          </div>
        ))}
      </div>

      {/* Add new user */}
      <form onSubmit={handleCreate} style={{ background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`, borderRadius: 8, padding: "18px 20px" }}>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.1em", color: v3.textMute, marginBottom: 14 }}>
          Add new user
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <label style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim }}>Username</label>
            <input
              type="text" value={newUser} onChange={e => setNewUser(e.target.value)}
              placeholder="username" required
              style={{ ...inputStyle, width: 160 }}
            />
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <label style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim }}>Password</label>
            <input
              type="password" value={newPass} onChange={e => setNewPass(e.target.value)}
              placeholder="min 6 chars" required minLength={6}
              style={{ ...inputStyle, width: 160 }}
            />
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 6, paddingBottom: 2 }}>
            <input type="checkbox" id="new-user-admin" checked={newAdmin} onChange={e => setNewAdmin(e.target.checked)} />
            <label htmlFor="new-user-admin" style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.textDim, cursor: "pointer" }}>Admin</label>
          </div>
          <button type="submit" disabled={busy || !newUser.trim() || !newPass} style={{
            background: v3.text, color: v3.bg, border: "none", borderRadius: 6,
            padding: "8px 18px", fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            cursor: busy || !newUser.trim() || !newPass ? "default" : "pointer",
            opacity: busy || !newUser.trim() || !newPass ? 0.5 : 1,
          }}>
            {busy ? "Creating…" : "Create User"}
          </button>
        </div>
      </form>

      {/* Test notifications */}
      <form onSubmit={handleSendTest} style={{ background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`, borderRadius: 8, padding: "18px 20px", marginTop: 20 }}>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.1em", color: v3.textMute, marginBottom: 6 }}>
          Test notifications
        </div>
        <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.textDim, marginBottom: 14, lineHeight: 1.5 }}>
          Sends a custom notification to your own notification center and broadcasts it as a push notification to every registered subscription — use this to verify both delivery paths work end-to-end.
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <label style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim }}>Title</label>
            <input
              type="text" value={testTitle} onChange={e => setTestTitle(e.target.value)}
              placeholder="Test Notification" required maxLength={200}
              style={{ ...inputStyle, width: 220 }}
            />
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 4, flex: 1, minWidth: 220 }}>
            <label style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim }}>Message</label>
            <input
              type="text" value={testBody} onChange={e => setTestBody(e.target.value)}
              placeholder="Notification body…" maxLength={500}
              style={{ ...inputStyle, width: "100%" }}
            />
          </div>
          <button type="submit" disabled={testBusy || !testTitle.trim()} style={{
            background: v3.text, color: v3.bg, border: "none", borderRadius: 6,
            padding: "8px 18px", fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            cursor: testBusy || !testTitle.trim() ? "default" : "pointer",
            opacity: testBusy || !testTitle.trim() ? 0.5 : 1,
            display: "flex", alignItems: "center", gap: 6, whiteSpace: "nowrap",
          }}>
            <Icon name="bell" size={13} /> {testBusy ? "Sending…" : "Send Test Notification"}
          </button>
        </div>
      </form>
    </div>
  );
}

function SectionHeader({ title, subtitle }) {
  return (
    <div style={{ marginBottom: 8 }}>
      <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: 18, fontWeight: 600, letterSpacing: "-0.02em", margin: 0 }}>
        {title}
      </h2>
      {subtitle && (
        <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.textDim, marginTop: 4, lineHeight: 1.5, maxWidth: 560 }}>
          {subtitle}
        </div>
      )}
    </div>
  );
}

Object.assign(window, {
  V3FileBrowser, V3Subscriptions, V3Preferences, V3HelperLibrary,
  applyAppearance, ACCENT_TOKENS,
  LIBRARY, SUBSCRIPTIONS, PREFS,
});
