/* Mobile variants of V1, V2, V3 — 390 × 844 (iPhone-ish).
   Same design DNA as their desktop counterparts; rethought for one-thumb use.
*/

/* ---------- Shared mobile chrome ---------- */
function StatusBar({ color = "#000", time = "9:41" }) {
  return (
    <div style={{
      height: 44, display: "flex", alignItems: "center", justifyContent: "space-between",
      padding: "0 22px", flexShrink: 0,
    }}>
      <span style={{ fontFamily: "Geist, sans-serif", fontSize: 15, fontWeight: 600, color }}>
        {time}
      </span>
      <div style={{ display: "flex", alignItems: "center", gap: 5, color }}>
        {/* signal */}
        <svg width="17" height="11" viewBox="0 0 17 11" fill="none">
          {[2, 4, 6, 8].map((h, i) => (
            <rect key={i} x={1 + i * 4} y={11 - h - 1} width="3" height={h} rx="0.5" fill={color} />
          ))}
        </svg>
        {/* wifi */}
        <svg width="15" height="11" viewBox="0 0 15 11" fill="none">
          <path d="M7.5 9.5a1 1 0 1 0 0-2 1 1 0 0 0 0 2zM2.5 4.8a7 7 0 0 1 10 0M0 2.4a10.5 10.5 0 0 1 15 0" stroke={color} strokeWidth="1.2" strokeLinecap="round" fill="none" />
        </svg>
        {/* battery */}
        <svg width="25" height="12" viewBox="0 0 25 12" fill="none">
          <rect x="0.5" y="0.5" width="21" height="11" rx="2.5" stroke={color} fill="none" opacity="0.4" />
          <rect x="22.5" y="4" width="1.5" height="4" rx="0.5" fill={color} opacity="0.4" />
          <rect x="2" y="2" width="17" height="8" rx="1.5" fill={color} />
        </svg>
      </div>
    </div>
  );
}

function HomeIndicator({ color = "rgba(255,255,255,0.5)" }) {
  return (
    <div style={{ height: 34, display: "flex", alignItems: "flex-end", justifyContent: "center", paddingBottom: 8, flexShrink: 0 }}>
      <div style={{ width: 134, height: 5, background: color, borderRadius: 3 }}></div>
    </div>
  );
}

/* ======================================================== */
/* V1 mobile — Stacked Rails / dark / bottom queue dock      */
/* ======================================================== */
function V1MobileHomePage() {
  return (
    <div style={{
      width: 390, height: 844, background: v1.bg, color: v1.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <StatusBar color={v1.text} />

      {/* Header */}
      <div style={{ padding: "4px 20px 12px", flexShrink: 0 }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
          <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 26, fontWeight: 700, letterSpacing: "-0.025em", margin: 0 }}>
            AnyLoader
          </h1>
          <div style={{ display: "flex", gap: 4 }}>
            <button style={{ background: "transparent", border: "none", color: v1.textDim, padding: 8, position: "relative" }}>
              <Icon name="bell" size={18} />
              <span style={{ position: "absolute", top: 6, right: 6, width: 6, height: 6, borderRadius: "50%", background: v1.accent }}></span>
            </button>
          </div>
        </div>
        {/* search */}
        <div style={{
          display: "flex", alignItems: "center", gap: 9,
          background: v1.bgRaised, border: `1px solid ${v1.border}`, borderRadius: 10, padding: "11px 14px",
        }}>
          <Icon name="search" size={15} style={{ color: v1.textMute }} />
          <span style={{ flex: 1, color: v1.textMute, fontSize: 14 }}>Search or paste URL…</span>
          <Icon name="filter" size={14} style={{ color: v1.textMute }} />
        </div>
      </div>

      {/* Provider chips */}
      <div style={{ padding: "0 20px 12px", display: "flex", gap: 6, overflowX: "auto", flexShrink: 0 }}>
        {["All", "Anime", "Series", "Movies", "Subs"].map((c, i) => (
          <button key={c} style={{
            flexShrink: 0,
            background: i === 0 ? v1.text : "transparent",
            color: i === 0 ? v1.bg : v1.textDim,
            border: `1px solid ${i === 0 ? v1.text : v1.border}`,
            padding: "6px 14px", borderRadius: 999, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 500,
          }}>{c}</button>
        ))}
      </div>

      {/* Scrollable content */}
      <div style={{ flex: 1, overflow: "auto", paddingBottom: 150 }}>
        {/* Continue watching */}
        <div style={{ marginBottom: 22 }}>
          <div style={{ padding: "0 20px 10px", display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
            <h3 style={{ fontFamily: "Geist, sans-serif", fontSize: 15, fontWeight: 600, margin: 0, letterSpacing: "-0.01em" }}>
              Continue watching
            </h3>
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v1.textMute }}>04</span>
          </div>
          <div style={{ display: "flex", gap: 10, overflowX: "auto", padding: "0 20px" }}>
            {SAMPLE_TITLES.continueWatching.map(it => (
              <div key={it.id} style={{ flexShrink: 0, width: 240, background: v1.bgRaised, borderRadius: 10, padding: 10, display: "flex", gap: 10, border: `1px solid ${v1.border}` }}>
                <MediaCover title={it.title} hue={it.hue} kind={it.kind} width={54} />
                <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
                  <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600, lineHeight: 1.25, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {it.title}
                  </div>
                  <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v1.textDim, marginTop: 3, marginBottom: "auto" }}>
                    {it.sub}
                  </div>
                  <div style={{ height: 3, background: v1.bgInset, borderRadius: 2, overflow: "hidden", marginTop: 6 }}>
                    <div style={{ width: `${it.progress * 100}%`, height: "100%", background: v1.accent }}></div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Rails */}
        {[
          { title: "Trending anime", items: SAMPLE_TITLES.anime, kind: "anime" },
          { title: "New series",     items: SAMPLE_TITLES.series, kind: "series" },
          { title: "Films",          items: SAMPLE_TITLES.movies, kind: "movie" },
        ].map(rail => (
          <div key={rail.title} style={{ marginBottom: 22 }}>
            <div style={{ padding: "0 20px 10px", display: "flex", alignItems: "baseline", justifyContent: "space-between" }}>
              <h3 style={{ fontFamily: "Geist, sans-serif", fontSize: 15, fontWeight: 600, margin: 0, letterSpacing: "-0.01em" }}>
                {rail.title}
              </h3>
              <span style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v1.textDim }}>See all</span>
            </div>
            <div style={{ display: "flex", gap: 10, overflowX: "auto", padding: "0 20px" }}>
              {rail.items.slice(0, 6).map(it => (
                <div key={it.id} style={{ flexShrink: 0, width: 118 }}>
                  <MediaCover title={it.title} hue={it.hue} kind={rail.kind} />
                  <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v1.textMute, marginTop: 5, letterSpacing: "0.04em" }}>
                    {it.meta}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      {/* Queue dock (compact, expands) */}
      <div style={{
        position: "absolute", left: 8, right: 8, bottom: 92,
        background: v1.bgRaised, border: `1px solid ${v1.border}`, borderRadius: 14,
        padding: "10px 12px", boxShadow: "0 8px 30px rgba(0,0,0,0.5)",
        backdropFilter: "blur(20px)",
      }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div style={{ width: 8, height: 8, borderRadius: "50%", background: v1.accent, boxShadow: `0 0 6px ${v1.accent}`, flexShrink: 0 }}></div>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
              Severance · S2E03
            </div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v1.textDim, marginTop: 1 }}>
              84% · 12.4 MB/s · +3 in queue
            </div>
          </div>
          <Icon name="chevron-up" size={16} style={{ color: v1.textDim }} />
        </div>
        <div style={{ height: 3, background: v1.bgInset, borderRadius: 2, overflow: "hidden", marginTop: 8 }}>
          <div style={{ width: "84%", height: "100%", background: v1.accent }}></div>
        </div>
      </div>

      {/* Bottom nav */}
      <div style={{
        position: "absolute", left: 0, right: 0, bottom: 0,
        background: v1.bg, borderTop: `1px solid ${v1.border}`,
      }}>
        <div style={{ display: "flex", padding: "10px 0 0" }}>
          {[
            { i: "library", l: "Home", active: true },
            { i: "search", l: "Search" },
            { i: "star", l: "Subs" },
            { i: "folder", l: "Files" },
          ].map(t => (
            <div key={t.l} style={{
              flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 3,
              color: t.active ? v1.text : v1.textMute,
            }}>
              <Icon name={t.i} size={18} />
              <span style={{ fontFamily: "Geist, sans-serif", fontSize: 10, fontWeight: t.active ? 600 : 400 }}>{t.l}</span>
            </div>
          ))}
        </div>
        <HomeIndicator color="rgba(255,255,255,0.55)" />
      </div>
    </div>
  );
}

/* ======================================================== */
/* V2 mobile — Unified Grid / warm light / queue tab nav     */
/* ======================================================== */
function V2MobileHomePage() {
  const allItems = [
    ...SAMPLE_TITLES.anime.map(x => ({ ...x, kind: "anime" })),
    ...SAMPLE_TITLES.series.map(x => ({ ...x, kind: "series" })),
    ...SAMPLE_TITLES.movies.map(x => ({ ...x, kind: "movie" })),
  ];
  const visible = allItems.slice(0, 12);

  return (
    <div style={{
      width: 390, height: 844, background: v2.bg, color: v2.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <StatusBar color={v2.text} />

      {/* Header */}
      <div style={{ padding: "4px 20px 12px", flexShrink: 0, background: v2.bg }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 14 }}>
          <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 26, fontWeight: 700, letterSpacing: "-0.025em", margin: 0, color: v2.text }}>
            AnyLoader
          </h1>
          <div style={{ display: "flex", gap: 4 }}>
            <button style={{ background: "transparent", border: "none", color: v2.textDim, padding: 8 }}>
              <Icon name="settings" size={18} />
            </button>
          </div>
        </div>
        <div style={{
          display: "flex", alignItems: "center", gap: 9,
          background: v2.bgRaised, border: `1px solid ${v2.border}`, borderRadius: 10, padding: "11px 14px",
        }}>
          <Icon name="search" size={15} style={{ color: v2.textMute }} />
          <span style={{ flex: 1, color: v2.textMute, fontSize: 14 }}>Search or paste URL…</span>
          <Icon name="filter" size={14} style={{ color: v2.textMute }} />
        </div>
      </div>

      {/* Category chips */}
      <div style={{ padding: "0 20px 14px", display: "flex", gap: 4, flexShrink: 0 }}>
        {[
          { l: "All",      active: true, count: 96 },
          { l: "Anime",    count: 32 },
          { l: "Series",   count: 28 },
          { l: "Movies",   count: 36 },
        ].map(c => (
          <button key={c.l} style={{
            flexShrink: 0,
            background: c.active ? v2.text : "transparent",
            color: c.active ? v2.bg : v2.text,
            border: "none",
            padding: "6px 12px", borderRadius: 6, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 500,
            display: "flex", alignItems: "center", gap: 5,
          }}>
            {c.l}
            <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, opacity: 0.7 }}>{c.count}</span>
          </button>
        ))}
      </div>

      {/* Scrollable */}
      <div style={{ flex: 1, overflow: "auto", paddingBottom: 90 }}>
        {/* Continue watching strip */}
        <div style={{ padding: "0 20px 18px" }}>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v2.textMute, textTransform: "uppercase", letterSpacing: "0.1em", marginBottom: 10 }}>
            Continue watching
          </div>
          <div style={{ display: "flex", gap: 8, overflowX: "auto", margin: "0 -20px", padding: "0 20px" }}>
            {SAMPLE_TITLES.continueWatching.map(it => (
              <div key={it.id} style={{
                flexShrink: 0, width: 220,
                background: v2.bgRaised, border: `1px solid ${v2.border}`, borderRadius: 8,
                padding: 9, display: "flex", gap: 9, alignItems: "center",
              }}>
                <MediaCover title={it.title} hue={it.hue} kind={it.kind} width={38} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontFamily: "Geist, sans-serif", fontWeight: 600, fontSize: 12, color: v2.text, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                    {it.title}
                  </div>
                  <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v2.textMute, marginTop: 1 }}>{it.sub}</div>
                  <div style={{ height: 2, background: v2.bgInset, borderRadius: 1, overflow: "hidden", marginTop: 5 }}>
                    <div style={{ width: `${it.progress * 100}%`, height: "100%", background: v2.accent }}></div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Grid */}
        <div style={{ padding: "0 20px" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 12 }}>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v2.textMute, textTransform: "uppercase", letterSpacing: "0.1em" }}>
              Everything · 96
            </div>
            <span style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v2.textDim }}>
              Trending ↓
            </span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: "14px 10px" }}>
            {visible.map(it => (
              <div key={it.id}>
                <MediaCover title={it.title} hue={it.hue} kind={it.kind} />
                <div style={{
                  fontFamily: "Geist, sans-serif", fontWeight: 600, fontSize: 11.5, color: v2.text,
                  marginTop: 6, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap",
                }}>{it.title}</div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, color: v2.textMute, marginTop: 1 }}>
                  {it.meta}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom nav — queue is a tab, with badge */}
      <div style={{
        position: "absolute", left: 0, right: 0, bottom: 0,
        background: v2.bg, borderTop: `1px solid ${v2.border}`,
      }}>
        <div style={{ display: "flex", padding: "10px 0 0" }}>
          {[
            { i: "library", l: "Home", active: true },
            { i: "search", l: "Search" },
            { i: "download", l: "Queue", badge: 2 },
            { i: "star", l: "Subs" },
            { i: "settings", l: "More" },
          ].map(t => (
            <div key={t.l} style={{
              flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 3,
              color: t.active ? v2.accent : v2.textMute, position: "relative",
            }}>
              <div style={{ position: "relative" }}>
                <Icon name={t.i} size={18} />
                {t.badge && (
                  <span style={{
                    position: "absolute", top: -4, right: -6,
                    background: v2.accent, color: "#fff", borderRadius: 8,
                    fontFamily: "'Geist Mono', monospace", fontSize: 9, fontWeight: 700,
                    padding: "1px 4px", minWidth: 14, textAlign: "center", lineHeight: 1.2,
                  }}>{t.badge}</span>
                )}
              </div>
              <span style={{ fontFamily: "Geist, sans-serif", fontSize: 10, fontWeight: t.active ? 600 : 400 }}>{t.l}</span>
            </div>
          ))}
        </div>
        <HomeIndicator color="rgba(0,0,0,0.35)" />
      </div>
    </div>
  );
}

/* ======================================================== */
/* V3 mobile — Editorial Hero / near-mono / floating pill    */
/* ======================================================== */
function V3MobileHomePage({ onNavigate = () => {}, onOpenSeries = () => {} }) {
  const featured = SAMPLE_TITLES.anime[0] || { title: "", hue: 220, id: "", kind: "anime" };

  return (
    <div style={{
      width: 390, height: 844, background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <StatusBar color={v3.text} />

      {/* Minimal header */}
      <div style={{ padding: "4px 24px 14px", flexShrink: 0, display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 8 }}>
          <span style={{ fontFamily: "Geist, sans-serif", fontWeight: 700, fontSize: 17, letterSpacing: "-0.025em" }}>
            AnyLoader
          </span>
        </div>
        <div style={{ display: "flex", gap: 16 }}>
          <button onClick={() => onNavigate("search")} style={{ background: "transparent", border: "none", color: v3.textDim, padding: 4, position: "relative", cursor: "pointer" }}>
            <Icon name="search" size={18} />
          </button>
          <button onClick={() => onNavigate("subs")} style={{ background: "transparent", border: "none", color: v3.textDim, padding: 4, position: "relative", cursor: "pointer" }}>
            <Icon name="bell" size={18} />
            <span style={{ position: "absolute", top: 2, right: 2, width: 6, height: 6, borderRadius: "50%", background: v3.active }}></span>
          </button>
        </div>
      </div>

      {/* Scrollable */}
      <div style={{ flex: 1, overflow: "auto", paddingBottom: 130 }}>
        {/* Hero */}
        <div style={{ padding: "0 24px 22px" }}>
          <div style={{
            position: "relative", height: 380, borderRadius: 12, overflow: "hidden",
            background: `linear-gradient(135deg, oklch(0.35 0.07 ${featured.hue}) 0%, oklch(0.16 0.04 ${featured.hue}) 100%)`,
          }}>
            <div style={{
              position: "absolute", inset: 0,
              backgroundImage: `repeating-linear-gradient(135deg, transparent 0, transparent 24px, oklch(0.85 0.12 ${featured.hue} / 0.06) 24px, oklch(0.85 0.12 ${featured.hue} / 0.06) 25px)`,
            }} />
            <div style={{
              position: "absolute", inset: 0,
              background: "linear-gradient(180deg, transparent 0%, transparent 35%, rgba(0,0,0,0.85) 100%)",
            }} />
            <div style={{ position: "absolute", left: 20, right: 20, bottom: 20, color: "#fff" }}>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, letterSpacing: "0.16em", textTransform: "uppercase", color: "rgba(255,255,255,0.7)", marginBottom: 8 }}>
                Editor's pick · Anime
              </div>
              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 700, letterSpacing: "-0.025em", lineHeight: 1.05, marginBottom: 10 }}>
                {featured.title}
              </div>
              <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: "rgba(255,255,255,0.75)", lineHeight: 1.5, marginBottom: 14 }}>
                A demon-hunter's reluctant prodigy returns. 12 episodes, sub & dub available.
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button onClick={() => onOpenSeries(featured)} style={{
                  flex: 1, background: "#fff", color: "#000", border: "none",
                  padding: "10px 0", borderRadius: 6, fontFamily: "Geist, sans-serif", fontSize: 13, fontWeight: 600,
                  display: "flex", alignItems: "center", justifyContent: "center", gap: 6, cursor: "pointer",
                }}>
                  <Icon name="download" size={13} /> Download
                </button>
                <button style={{
                  background: "rgba(255,255,255,0.15)", color: "#fff", border: "1px solid rgba(255,255,255,0.25)",
                  padding: "10px 14px", borderRadius: 6, fontFamily: "Geist, sans-serif", fontSize: 13,
                  display: "flex", alignItems: "center", gap: 6, backdropFilter: "blur(8px)", cursor: "pointer",
                }}>
                  <Icon name="star" size={13} />
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Stats strip */}
        <div style={{
          margin: "0 24px 24px", display: "grid", gridTemplateColumns: "repeat(3, 1fr)",
          gap: 0, borderTop: `1px solid ${v3.borderSoft}`, borderBottom: `1px solid ${v3.borderSoft}`,
          padding: "16px 0",
        }}>
          {[
            { l: "Library",    v: `${STATS.series}` },
            { l: "Active",     v: "2", accent: true },
            { l: "Subscribed", v: "3" },
          ].map((s, i) => (
            <div key={s.l} style={{
              borderLeft: i > 0 ? `1px solid ${v3.borderSoft}` : "none",
              paddingLeft: i > 0 ? 16 : 0,
            }}>
              <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9, color: v3.textMute, textTransform: "uppercase", letterSpacing: "0.1em", marginBottom: 6 }}>
                {s.l}
              </div>
              <div style={{
                fontFamily: "Geist, sans-serif", fontSize: 22, fontWeight: 600,
                color: s.accent ? v3.active : v3.text, letterSpacing: "-0.025em",
              }}>
                {s.v}
              </div>
            </div>
          ))}
        </div>

        {/* Pick back up — 1-col list */}
        <div style={{ padding: "0 24px 24px" }}>
          <div style={{ display: "flex", alignItems: "baseline", marginBottom: 12, gap: 10 }}>
            <h3 style={{ fontFamily: "Geist, sans-serif", fontSize: 16, fontWeight: 600, margin: 0, letterSpacing: "-0.02em" }}>
              Pick back up
            </h3>
            <div style={{ flex: 1, height: 1, background: v3.borderSoft, marginLeft: 4 }}></div>
          </div>
          {SAMPLE_TITLES.continueWatching.slice(0, 3).map(it => (
            <div key={it.id} onClick={() => onOpenSeries(it)} style={{
              display: "flex", gap: 12, padding: "10px 0", borderBottom: `1px solid ${v3.borderSoft}`, cursor: "pointer",
            }}>
              <MediaCover title={it.title} hue={it.hue} kind={it.kind} width={48} />
              <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
                <div style={{ fontFamily: "Geist, sans-serif", fontWeight: 600, fontSize: 13, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {it.title}
                </div>
                <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textMute, marginTop: 3 }}>
                  {it.sub}
                </div>
                <div style={{ flex: 1 }}></div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 6 }}>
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

        {/* One row */}
        <div style={{ padding: "0 0 24px" }}>
          <div style={{ display: "flex", alignItems: "baseline", marginBottom: 12, gap: 10, padding: "0 24px" }}>
            <h3 style={{ fontFamily: "Geist, sans-serif", fontSize: 16, fontWeight: 600, margin: 0, letterSpacing: "-0.02em" }}>
              Anime · trending
            </h3>
            <div style={{ flex: 1, height: 1, background: v3.borderSoft, marginLeft: 4 }}></div>
            <span style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, color: v3.textDim }}>All</span>
          </div>
          <div style={{ display: "flex", gap: 10, overflowX: "auto", padding: "0 24px" }}>
            {SAMPLE_TITLES.anime.slice(0, 6).map(it => (
              <div key={it.id} onClick={() => onOpenSeries({ ...it, kind: "anime" })} style={{ flexShrink: 0, width: 120, cursor: "pointer" }}>
                <MediaCover title={it.title} hue={it.hue} kind="anime" />
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 11.5, fontWeight: 500, marginTop: 6, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {it.title}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Floating queue pill */}
      <div style={{
        position: "absolute", left: 16, right: 16, bottom: 100,
        background: v3.bgRaised, border: `1px solid ${v3.border}`,
        borderRadius: 999, padding: "10px 12px",
        display: "flex", alignItems: "center", gap: 10,
        boxShadow: "0 10px 30px rgba(0,0,0,0.45)",
        backdropFilter: "blur(20px)",
      }}>
        <div style={{ position: "relative", width: 22, height: 22, flexShrink: 0 }}>
          <svg width="22" height="22" viewBox="0 0 22 22">
            <circle cx="11" cy="11" r="9" fill="none" stroke={v3.borderSoft} strokeWidth="2" />
            <circle cx="11" cy="11" r="9" fill="none" stroke={v3.active} strokeWidth="2"
              strokeDasharray={`${0.57 * 56.5} 56.5`} strokeLinecap="round"
              transform="rotate(-90 11 11)" />
          </svg>
          <div style={{
            position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center",
            fontFamily: "'Geist Mono', monospace", fontSize: 8, fontWeight: 600,
          }}>57</div>
        </div>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            Downloading 2 · 2 queued
          </div>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, color: v3.textDim, marginTop: 1 }}>
            20.5 MB/s · ETA 04:18
          </div>
        </div>
        <Icon name="chevron-up" size={14} style={{ color: v3.textDim }} />
      </div>

      {/* Bottom nav — minimal */}
      <div style={{
        position: "absolute", left: 0, right: 0, bottom: 0,
        background: v3.bg,
      }}>
        <div style={{ display: "flex", padding: "12px 0 0" }}>
          {[
            { i: "library",  l: "Home",    k: "home",  active: true },
            { i: "tv",       l: "Library", k: "files" },
            { i: "star",     l: "Subs",    k: "subs"  },
            { i: "settings", l: "Prefs",   k: "prefs" },
          ].map(t => (
            <button key={t.l} onClick={() => onNavigate(t.k)} style={{
              flex: 1, background: "none", border: "none", padding: 0, cursor: "pointer",
              display: "flex", flexDirection: "column", alignItems: "center", gap: 4,
              color: t.active ? v3.text : v3.textMute,
            }}>
              <Icon name={t.i} size={17} />
              <span style={{ fontFamily: "Geist, sans-serif", fontSize: 10, fontWeight: t.active ? 600 : 400 }}>{t.l}</span>
            </button>
          ))}
        </div>
        <HomeIndicator color="rgba(255,255,255,0.45)" />
      </div>
    </div>
  );
}

Object.assign(window, { V1MobileHomePage, V2MobileHomePage, V3MobileHomePage });
