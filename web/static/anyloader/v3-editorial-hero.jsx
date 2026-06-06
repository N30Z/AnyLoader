/* V3 — Editorial Hero
   Near-monochrome (single accent reserved for "active download" state only).
   Large featured hero up top, curated rows below.
   Queue lives as a floating PILL bottom-center; click to expand into sheet.
*/

const v3 = {
  bg:        "oklch(0.135 0.005 270)",   // near-black, very subtle cool
  bgRaised:  "oklch(0.18 0.006 270)",
  bgInset:   "oklch(0.10 0.005 270)",
  border:    "oklch(0.26 0.008 270)",
  borderSoft:"oklch(0.22 0.006 270)",
  text:      "oklch(0.97 0.005 270)",
  textDim:   "oklch(0.70 0.008 270)",
  textMute:  "oklch(0.50 0.008 270)",
  // ONE functional color, reserved for "downloading right now"
  active:    "oklch(0.78 0.16 142)",     // mossy green — the only color in the UI
};

function V3HeroCard({ item, onOpen = () => {}, pick = null }) {
  const [subscribed, setSubscribed] = React.useState(false);
  const [subBusy, setSubBusy] = React.useState(false);

  React.useEffect(() => {
    const subs = window.SUBSCRIPTIONS || [];
    setSubscribed(subs.some(s =>
      (item && s.title === item.title) ||
      (item && item.url && s.series_url === item.url)
    ));
  }, [item && item.title, item && item.url]);

  const onSubscribe = async (e) => {
    e.stopPropagation();
    if (subBusy || !item) return;
    setSubBusy(true);
    try {
      if (subscribed) {
        const subs = window.SUBSCRIPTIONS || [];
        const sub = subs.find(s => s.title === item.title || s.series_url === item.url);
        if (sub) {
          await window.api.deleteSubscription(sub.id);
          window.SUBSCRIPTIONS = subs.filter(s => s.id !== sub.id);
        }
        setSubscribed(false);
      } else {
        const newSub = await window.api.addSubscription({
          series_url: item.url || item.series_url || "",
          title: item.title, site: item.site || "", kind: item.kind || "series",
        });
        if (newSub) {
          window.SUBSCRIPTIONS = window.SUBSCRIPTIONS || [];
          window.SUBSCRIPTIONS.push({ id: newSub.id, title: item.title, series_url: item.url || "" });
        }
        setSubscribed(true);
      }
    } catch (err) { console.warn("[hero] subscribe:", err.message); }
    finally { setSubBusy(false); }
  };

  if (!item) return (
    <div style={{
      position: "relative", height: 340, borderRadius: 10, overflow: "hidden",
      background: v3.bgRaised, border: `1px solid ${v3.border}`,
      display: "flex", alignItems: "center", justifyContent: "center",
    }}>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.08em" }}>
        LOADING…
      </span>
    </div>
  );
  return (
    <div style={{
      position: "relative", height: 340, borderRadius: 10, overflow: "hidden",
      background: `linear-gradient(135deg, oklch(0.35 0.07 ${item.hue}) 0%, oklch(0.18 0.04 ${item.hue}) 100%)`,
    }}>
      {/* stripe field */}
      <div style={{
        position: "absolute", inset: 0,
        backgroundImage: `repeating-linear-gradient(135deg, transparent 0, transparent 24px, oklch(0.85 0.12 ${item.hue} / 0.06) 24px, oklch(0.85 0.12 ${item.hue} / 0.06) 25px)`,
      }} />
      {/* shade */}
      <div style={{
        position: "absolute", inset: 0,
        background: "linear-gradient(180deg, transparent 0%, transparent 40%, rgba(0,0,0,0.8) 100%)",
      }} />
      <div style={{
        position: "absolute", left: 36, right: 36, bottom: 28, color: "#fff",
      }}>
        <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.16em", textTransform: "uppercase", color: "rgba(255,255,255,0.7)", marginBottom: 10 }}>
          {pick?.badge || "Favourites"}
        </div>
        <div style={{
          fontFamily: "Geist, sans-serif", fontSize: 44, fontWeight: 700, letterSpacing: "-0.025em",
          lineHeight: 1.05, marginBottom: 10, maxWidth: 600,
        }}>
          {item.title}
        </div>
        {(pick?.description) && (
          <div style={{ fontFamily: "Geist, sans-serif", fontSize: 13, color: "rgba(255,255,255,0.78)", lineHeight: 1.5, maxWidth: 520, marginBottom: 18 }}>
            {pick.description}
          </div>
        )}
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <button onClick={() => onOpen(item)} style={{
            background: "#fff", color: "#000", border: "none",
            padding: "9px 18px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600,
            cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
          }}>
            <Icon name="download" size={13} /> Download series
          </button>
          <button onClick={onSubscribe} disabled={subBusy} style={{
            background: subscribed ? "rgba(255,255,255,0.22)" : "rgba(255,255,255,0.12)",
            color: "#fff", border: `1px solid ${subscribed ? "rgba(255,255,255,0.5)" : "rgba(255,255,255,0.25)"}`,
            padding: "9px 16px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 13,
            cursor: subBusy ? "default" : "pointer", opacity: subBusy ? 0.6 : 1,
            display: "flex", alignItems: "center", gap: 6, backdropFilter: "blur(8px)",
          }}>
            <Icon name="star" size={13} /> {subscribed ? "Subscribed" : "Subscribe"}
          </button>
          <div style={{ flex: 1 }}></div>
          {pick?.meta && (
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: "rgba(255,255,255,0.6)" }}>
              {pick.meta}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

function V3ViewAllModal({ title, kind, items, onClose = () => {}, onOpen = () => {} }) {
  return (
    <div style={{
      position: "absolute", inset: 0, background: "rgba(0,0,0,0.7)",
      display: "flex", alignItems: "center", justifyContent: "center", zIndex: 100,
      backdropFilter: "blur(8px)",
    }} onClick={e => { if (e.target === e.currentTarget) onClose(); }}>
      <div style={{
        width: 1200, maxHeight: 820, background: v3.bgRaised,
        border: `1px solid ${v3.border}`, borderRadius: 12,
        display: "flex", flexDirection: "column", overflow: "hidden",
        boxShadow: "0 30px 80px rgba(0,0,0,0.6)",
      }}>
        <div style={{
          padding: "24px 32px", borderBottom: `1px solid ${v3.borderSoft}`,
          display: "flex", alignItems: "center", gap: 14,
        }}>
          <h2 style={{ fontFamily: "Geist, sans-serif", fontSize: 22, fontWeight: 600, letterSpacing: "-0.025em", margin: 0, color: v3.text }}>
            {title}
          </h2>
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, letterSpacing: "0.06em" }}>
            {String(items.length).padStart(2, "0")} ITEMS
          </span>
          <div style={{ flex: 1 }}></div>
          <button onClick={onClose} style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6 }}>
            <Icon name="close" size={18} />
          </button>
        </div>
        <div style={{ flex: 1, overflow: "auto", padding: "24px 32px 32px" }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: "24px 18px" }}>
            {items.slice(0, 30).map((it, i) => (
              <div key={`${it.id}-${i}`} onClick={() => { onOpen({ ...it, kind }); onClose(); }} style={{ cursor: "pointer", minWidth: 0 }}>
                <MediaCover title={it.title} cover={it.cover} hue={it.hue} kind={kind} />
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 500, color: v3.text, marginTop: 8, lineHeight: 1.25, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {it.title}
                </div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 2 }}>
                  {it.meta}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function V3Row({ title, kind, items, accent, onOpen = () => {}, onViewAll }) {
  return (
    <div style={{ marginBottom: 32 }}>
      <div style={{ display: "flex", alignItems: "baseline", marginBottom: 14, gap: 12 }}>
        <div>
          <h3 style={{ fontFamily: "Geist, sans-serif", fontSize: 18, fontWeight: 600, color: v3.text, margin: 0, letterSpacing: "-0.02em" }}>
            {title}
          </h3>
        </div>
        <div style={{ flex: 1, height: 1, background: v3.borderSoft, marginLeft: 4 }}></div>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, letterSpacing: "0.06em" }}>
          {String(items.length).padStart(2, "0")} ITEMS
        </span>
        <button onClick={() => onViewAll && onViewAll()} style={{ background: "none", border: "none", color: v3.textDim, fontFamily: "Geist, sans-serif", fontSize: 12, cursor: "pointer" }}>
          View all →
        </button>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 16 }}>
        {items.slice(0, 6).map((it, i) => (
          <div key={`${it.id}-${i}`} onClick={() => onOpen({ ...it, kind })} style={{ cursor: "pointer", minWidth: 0 }}>
            <MediaCover title={it.title} cover={it.cover} hue={it.hue} kind={kind} />
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 500, color: v3.text, marginTop: 8, lineHeight: 1.25, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              {it.title}
            </div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 2 }}>
              {it.meta}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

function V3QueuePill({ onOpenQueue = () => {} }) {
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
    <div onClick={onOpenQueue} style={{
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
    <div onClick={onOpenQueue} style={{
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
        <button onClick={onOpenQueue} style={{ background: v3.text, color: v3.bg, border: "none", padding: "0 14px", height: 30, borderRadius: 999, cursor: "pointer", fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 600, display: "flex", alignItems: "center", gap: 5 }}>
          Open queue <Icon name="chevron-up" size={11} />
        </button>
      </div>
    </div>
  );
}

function V3HeroRotator({ onOpen = () => {} }) {
  const [picks, setPicks]   = React.useState(() => window.favourites?.getAll() || []);
  const [idx, setIdx]       = React.useState(0);
  const [progress, setProg] = React.useState(0);

  React.useEffect(() => {
    const handler = () => { setPicks(window.favourites?.getAll() || []); setIdx(0); };
    window.addEventListener("al:favourites-changed", handler);
    return () => window.removeEventListener("al:favourites-changed", handler);
  }, []);

  React.useEffect(() => {
    if (picks.length <= 1) return;
    setProg(0);
    const INTERVAL = 10000;
    const STEP     = 100;
    let elapsed = 0;
    const id = setInterval(() => {
      elapsed += STEP;
      setProg(Math.min(100, (elapsed / INTERVAL) * 100));
      if (elapsed >= INTERVAL) {
        elapsed = 0;
        setIdx(i => (i + 1) % picks.length);
      }
    }, STEP);
    return () => clearInterval(id);
  }, [picks.length, idx]);

  const item = picks[idx] || SAMPLE_TITLES.anime[0];
  if (!item) return (
    <div style={{
      height: 340, borderRadius: 10, background: v3.bgRaised,
      border: `1px solid ${v3.border}`, display: "flex", alignItems: "center", justifyContent: "center",
    }}>
      <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.08em" }}>
        LOADING…
      </span>
    </div>
  );

  const pick = picks[idx];
  return (
    <div style={{ position: "relative", marginBottom: 0 }}>
      <V3HeroCard item={item} onOpen={onOpen} pick={pick} />
      {picks.length > 1 && (
        <div style={{
          position: "absolute", bottom: 16, right: 16,
          display: "flex", alignItems: "center", gap: 8,
        }}>
          {picks.map((_, i) => (
            <button key={i} onClick={() => { setIdx(i); setProg(0); }} style={{
              background: "none", border: "none", padding: 0, cursor: "pointer",
              display: "flex", alignItems: "center",
            }}>
              {i === idx ? (
                <div style={{ width: 24, height: 3, borderRadius: 999, background: "rgba(255,255,255,0.9)", overflow: "hidden" }}>
                  <div style={{ width: `${progress}%`, height: "100%", background: "#fff", transition: "width 0.1s linear" }} />
                </div>
              ) : (
                <div style={{ width: 6, height: 3, borderRadius: 999, background: "rgba(255,255,255,0.35)" }} />
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function V3HomePage({ onNavigate = () => {}, onOpenSeries = () => {}, onOpenQueue = () => {} }) {
  const isServerMode = !!window.SERVER_MODE;
  const [queue, setQueue]   = React.useState(window.SAMPLE_QUEUE || []);
  const [subs, setSubs]     = React.useState(window.SUBSCRIPTIONS || []);
  const [viewAll, setViewAll] = React.useState(null);
  const [version, setVersion] = React.useState(null);
  React.useEffect(() => {
    const id = setInterval(() => {
      setQueue([...(window.SAMPLE_QUEUE || [])]);
      setSubs([...(window.SUBSCRIPTIONS || [])]);
    }, 2000);
    return () => clearInterval(id);
  }, []);
  React.useEffect(() => {
    window.api?.info?.().then(d => { if (d?.version) setVersion(d.version); }).catch(() => {});
  }, []);

  return (
    <div style={{
      width: "100%", height: "100%", background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", position: "relative", overflow: "hidden",
      display: "flex", flexDirection: "column",
    }}>
      {/* Top nav — minimal */}
      <div style={{
        display: "flex", alignItems: "center", padding: "18px 56px", gap: 32, flexShrink: 0,
      }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 10 }}>
          <span style={{ fontFamily: "Geist, sans-serif", fontWeight: 700, fontSize: 18, letterSpacing: "-0.025em", color: v3.text }}>
            AnyLoader
          </span>
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, letterSpacing: "0.04em" }}>
            {version ? `v${version}` : ""}
          </span>
        </div>

        {/* nav links — text only, no background */}
        <div style={{ display: "flex", gap: 22 }}>
          {[
            { l: "Home", k: "home", active: true },
            ...(!isServerMode ? [{ l: "Library", k: "files" }] : []),
            { l: "Subscriptions", k: "subs" },
          ].map(n => (
            <button key={n.l} onClick={() => onNavigate(n.k)} style={{
              background: "none", border: "none", padding: "6px 0",
              fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: n.active ? 600 : 400,
              color: n.active ? v3.text : v3.textDim,
              borderBottom: n.active ? `1px solid ${v3.text}` : "1px solid transparent",
              cursor: "pointer",
            }}>{n.l}</button>
          ))}
        </div>

        <div style={{ flex: 1 }}></div>

        {/* search — minimal */}
        <div style={{
          display: "flex", alignItems: "center", gap: 10, width: 360,
          background: v3.bgRaised, border: `1px solid ${v3.border}`, borderRadius: 999, padding: "8px 16px",
        }}>
          <Icon name="search" size={13} style={{ color: v3.textMute }} />
          <input
            placeholder="Search or paste a URL…"
            onKeyDown={e => { if (e.key === "Enter") onNavigate("search", e.target.value); }}
            style={{ flex: 1, background: "transparent", border: "none", outline: "none", color: v3.text, fontFamily: "Geist, sans-serif", fontSize: 12.5 }}
          />
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute }}>⌘K</span>
        </div>

        <button onClick={() => onNavigate("subs")} style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6, display: "flex", alignItems: "center", gap: 6, position: "relative" }}>
          <Icon name="bell" size={15} />
          <span style={{ position: "absolute", top: 2, right: 2, width: 6, height: 6, borderRadius: "50%", background: v3.active }}></span>
        </button>
        <a href="https://discord.gg/5FvATPsPSa" target="_blank" rel="noopener noreferrer" title="Report a bug on Discord" style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6, display: "flex", alignItems: "center", textDecoration: "none" }}>
          <Icon name="bug" size={15} />
        </a>
        <button onClick={() => onNavigate("prefs")} style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6 }}>
          <Icon name="settings" size={15} />
        </button>
      </div>

      {/* Body — scrollable */}
      <div style={{ flex: 1, overflow: "auto", padding: "8px 56px 96px" }}>
        {/* Hero — rotates through editors-pick.json */}
        <V3HeroRotator onOpen={onOpenSeries} />

        {/* Stats strip — hidden in server mode (library stats not applicable) */}
        {!isServerMode && (
        <div style={{
          display: "flex", gap: 0, padding: "22px 0 30px",
          borderBottom: `1px solid ${v3.borderSoft}`, marginBottom: 32,
        }}>
          {[
            { l: "Series",    v: STATS.series },
            { l: "Episodes",  v: STATS.episodes },
            { l: "Films",     v: STATS.movies },
            { l: "On disk",   v: STATS.size },
            { l: "Active",    v: queue.filter(q => q.status === "downloading").length, accent: true },
            { l: "Subscribed", v: subs.length },
          ].map((s, i) => (
            <div key={s.l} style={{
              flex: 1,
              borderRight: i < 5 ? `1px solid ${v3.borderSoft}` : "none",
              paddingLeft: i === 0 ? 0 : 20,
            }}>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.1em", marginBottom: 8 }}>
                {s.l}
              </div>
              <div style={{
                fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600,
                color: s.accent ? v3.active : v3.text,
                letterSpacing: "-0.025em",
              }}>
                {s.v}
              </div>
            </div>
          ))}
        </div>
        )}

        {/* Continue watching — single horizontal row */}
        <V3ContinueRow items={SAMPLE_TITLES.continueWatching} />

        {/* Rows */}
        <V3Row title="Anime · trending"   kind="anime"  items={SAMPLE_TITLES.anime}  onOpen={onOpenSeries} onViewAll={() => setViewAll({ title: "Anime · trending",  kind: "anime",  items: SAMPLE_TITLES.anime  })} />
        <V3Row title="Series · new"       kind="series" items={SAMPLE_TITLES.series} onOpen={onOpenSeries} onViewAll={() => setViewAll({ title: "Series · new",       kind: "series", items: SAMPLE_TITLES.series })} />
        <V3Row title="Films · this week"  kind="movie"  items={SAMPLE_TITLES.movies} onOpen={onOpenSeries} onViewAll={() => setViewAll({ title: "Films · this week",  kind: "movie",  items: SAMPLE_TITLES.movies })} />
      </div>

      <V3QueuePill onOpenQueue={onOpenQueue} />
      {viewAll && (
        <V3ViewAllModal
          title={viewAll.title}
          kind={viewAll.kind}
          items={viewAll.items}
          onOpen={onOpenSeries}
          onClose={() => setViewAll(null)}
        />
      )}
    </div>
  );
}

function V3ContinueRow({ items }) {
  if (!items || items.length === 0) return null;
  return (
    <div style={{ marginBottom: 36 }}>
      <div style={{ display: "flex", alignItems: "baseline", marginBottom: 14, gap: 12 }}>
        <h3 style={{ fontFamily: "Geist, sans-serif", fontSize: 18, fontWeight: 600, color: v3.text, margin: 0, letterSpacing: "-0.02em" }}>
          Pick back up
        </h3>
        <div style={{ flex: 1, height: 1, background: v3.borderSoft, marginLeft: 4 }}></div>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, letterSpacing: "0.06em" }}>
          {items.length} IN PROGRESS
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 14 }}>
        {items.map(it => (
          <div key={it.id} style={{
            background: v3.bgRaised, border: `1px solid ${v3.borderSoft}`, borderRadius: 8,
            padding: 12, display: "flex", gap: 12, cursor: "pointer",
          }}>
            <MediaCover title={it.title} hue={it.hue} kind={it.kind} width={56} />
            <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
              <div style={{ fontFamily: "Geist, sans-serif", fontWeight: 600, fontSize: 12.5, color: v3.text, lineHeight: 1.2, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {it.title}
              </div>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 4 }}>
                {it.sub}
              </div>
              <div style={{ flex: 1 }}></div>
              <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8 }}>
                <div style={{ flex: 1, height: 2, background: v3.bgInset, borderRadius: 1, overflow: "hidden" }}>
                  <div style={{ width: `${it.progress * 100}%`, height: "100%", background: v3.text }}></div>
                </div>
                <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v3.textMute, minWidth: 24, textAlign: "right" }}>
                  {Math.round(it.progress * 100)}%
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

Object.assign(window, { V3HomePage, V3HeroRotator, V3ViewAllModal });
