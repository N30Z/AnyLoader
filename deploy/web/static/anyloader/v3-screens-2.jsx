/* V3 screens (part 2): file browser + subscriptions + preferences.
   Uses v3 tokens + V3Nav from earlier scripts (classic-script scope).
*/

/* Runtime placeholders (deploy build should not ship mock content).
   The live app hydrates real values via the `LiveV3*` wrappers and the
   `api` layer — keep these minimal so the page doesn't show fake data.
*/
const LIBRARY = { series: [], movies: [], episodes: [] };
const SUBSCRIPTIONS = [];
const PREFS = window.PREFS || {
  general:    { downloadPath: "", autoStart: false, animations: false },
  downloads:  { chunks: 10, defaultLang: "de-dub", preferredHoster: "VOE", retries: 3 },
  providers:  {},
  appearance: { theme: "dark", density: "comfortable", accent: "moss" },
};

/* ---------------------------------------------------------------- */
/* File browser                                                     */
/* ---------------------------------------------------------------- */
function V3FileBrowser({ onNavigate = () => {} }) {
  const [tab, setTab]            = React.useState("series");
  const [activeSeries, setActive] = React.useState("ls1");
  const series = LIBRARY.series.find(s => s.id === activeSeries) || LIBRARY.series[0];

  return (
    <div style={{
      width: 1440, height: 900, background: v3.bg, color: v3.text,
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

      {/* Body — two-pane: series list / current series episodes */}
      <div style={{ flex: 1, overflow: "hidden", display: "flex" }}>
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
                <MediaCover title={sr.title} hue={sr.hue} kind={sr.kind} width={36} />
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
          <div style={{ display: "flex", gap: 20, marginBottom: 24 }}>
            <MediaCover title={series.title} hue={series.hue} kind={series.kind} width={120} />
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
                <button style={{
                  background: v3.text, color: v3.bg, border: "none",
                  padding: "8px 16px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
                  display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
                }}>
                  <Icon name="play" size={12} /> Resume
                </button>
                <button onClick={() => onOpenSeries && onOpenSeries({ title: series.title, url: series.id || series.title, kind: series.kind, hue: series.hue })} style={{
                  background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
                  padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
                  display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
                }}>
                  <Icon name="download" size={12} /> Find more episodes
                </button>
                <button style={{
                  background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
                  padding: "8px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
                  display: "flex", alignItems: "center", gap: 6, cursor: "pointer",
                }}>
                  <Icon name="star" size={12} /> Subscribe
                </button>
              </div>
            </div>
          </div>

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
            {LIBRARY.episodes.map(ep => (
              <div key={ep.n} style={{
                display: "grid", gridTemplateColumns: "48px 1fr 90px 90px 130px 80px",
                alignItems: "center", padding: "10px 16px",
                borderBottom: `1px solid ${v3.borderSoft}40`,
                fontFamily: "Geist, sans-serif", fontSize: 12.5, color: v3.text,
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
                  <button style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 4 }}>
                    <Icon name="play" size={12} />
                  </button>
                  <button style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 4 }}>
                    <Icon name="more" size={12} />
                  </button>
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <V3QueuePillFloating />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Subscriptions                                                    */
/* ---------------------------------------------------------------- */
function V3Subscriptions({ onNavigate = () => {} }) {
  return (
    <div style={{
      width: 1440, height: 900, background: v3.bg, color: v3.text,
      fontFamily: "Geist, sans-serif", display: "flex", flexDirection: "column",
      overflow: "hidden", position: "relative",
    }}>
      <V3Nav active="subs" onNavigate={onNavigate} />

      <div style={{ padding: "8px 56px 0", flexShrink: 0, display: "flex", alignItems: "baseline", gap: 14 }}>
        <h1 style={{ fontFamily: "Geist, sans-serif", fontSize: 28, fontWeight: 600, letterSpacing: "-0.025em", margin: 0 }}>
          Subscriptions
        </h1>
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 11, color: v3.textMute, letterSpacing: "0.04em" }}>
          {SUBSCRIPTIONS.length} active · auto-checked every 6 h
        </span>
        <div style={{ flex: 1 }}></div>
        <button style={{
          background: "transparent", border: `1px solid ${v3.borderSoft}`, color: v3.textDim,
          padding: "7px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5,
          cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
        }}>
          <Icon name="bell" size={12} /> Check now
        </button>
      </div>

      <div style={{
        padding: "0 56px", display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 10,
        marginTop: 28, flexShrink: 0,
      }}>
        {[
          { l: "Active",          v: SUBSCRIPTIONS.length },
          { l: "Auto-downloading", v: SUBSCRIPTIONS.filter(s => s.auto).length, accent: true },
          { l: "Notify only",     v: SUBSCRIPTIONS.filter(s => s.notify && !s.auto).length },
          { l: "Missed checks",   v: SUBSCRIPTIONS.reduce((a, s) => a + s.missed, 0) },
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
          {SUBSCRIPTIONS.map((s, i) => (
            <div key={s.id} style={{
              display: "flex", alignItems: "center", gap: 16,
              padding: "16px 20px",
              borderTop: i > 0 ? `1px solid ${v3.borderSoft}` : "none",
            }}>
              <MediaCover title={s.title} hue={s.hue} kind={s.kind} width={50} />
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
              <div style={{ display: "flex", alignItems: "center", gap: 10, fontFamily: "Geist, sans-serif", fontSize: 11.5 }}>
                <label style={{ display: "flex", alignItems: "center", gap: 6, color: s.auto ? v3.text : v3.textMute, cursor: "pointer" }}>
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
                <label style={{ display: "flex", alignItems: "center", gap: 6, color: s.notify ? v3.text : v3.textMute, cursor: "pointer" }}>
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
                  Next check
                </div>
                <div style={{ fontFamily: "Geist, sans-serif", fontSize: 12, color: v3.text, marginTop: 2 }}>
                  {s.next}
                </div>
              </div>

              <button style={{ background: "transparent", border: "none", color: v3.textDim, cursor: "pointer", padding: 6 }}>
                <Icon name="more" size={14} />
              </button>
            </div>
          ))}
        </div>
      </div>

      <V3QueuePillFloating />
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Preferences                                                      */
/* ---------------------------------------------------------------- */
function V3Preferences({ onNavigate = () => {} }) {
  const [section, setSection] = React.useState("downloads");

  const sections = [
    { k: "general",    l: "General" },
    { k: "downloads",  l: "Downloads" },
    { k: "providers",  l: "Providers" },
    { k: "appearance", l: "Appearance" },
    { k: "about",      l: "About" },
  ];

  return (
    <div style={{
      width: 1440, height: 900, background: v3.bg, color: v3.text,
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
          {section === "downloads" && <V3PrefDownloads />}
          {section === "general" && <V3PrefGeneral />}
          {section === "providers" && <V3PrefProviders />}
          {section === "appearance" && <V3PrefAppearance />}
          {section === "about" && <V3PrefAbout />}
        </div>
      </div>

      <V3QueuePillFloating />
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

function Toggle({ on }) {
  return (
    <div style={{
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

function V3PrefDownloads() {
  return (
    <div>
      <SectionHeader title="Downloads" subtitle="How files are pulled, chunked, and routed." />
      <PrefRow label="Download directory" sub="Where files land. Subfolders per series are created automatically.">
        <div style={{ display: "flex", gap: 6 }}>
          <input defaultValue={PREFS.general.downloadPath} style={{ ...inputStyle, width: 280 }} />
          <button style={{ ...inputStyle, cursor: "pointer", padding: "8px 14px" }}>Browse</button>
        </div>
      </PrefRow>
      <PrefRow label="Parallel chunks" sub="Number of simultaneous HTTP range requests per file. Higher is faster but heavier on the host.">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <input type="range" min={1} max={32} defaultValue={10}
            style={{ width: 180, accentColor: v3.text }} />
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text, width: 28, textAlign: "right" }}>10</span>
        </div>
      </PrefRow>
      <PrefRow label="Default language" sub="Pre-selected in the download modal. You can always override.">
        <div style={{ display: "flex", gap: 6 }}>
          {["de-dub", "en-sub", "de-sub"].map(l => (
            <button key={l} style={{
              background: l === PREFS.downloads.defaultLang ? v3.text : "transparent",
              color: l === PREFS.downloads.defaultLang ? v3.bg : v3.text,
              border: `1px solid ${l === PREFS.downloads.defaultLang ? v3.text : v3.borderSoft}`,
              padding: "6px 12px", borderRadius: 5,
              fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
              letterSpacing: "0.06em", textTransform: "uppercase", cursor: "pointer",
            }}>{l}</button>
          ))}
        </div>
      </PrefRow>
      <PrefRow label="Preferred hoster" sub="Tried first when multiple are available.">
        <select style={{ ...inputStyle, width: 200 }} defaultValue="VOE">
          {["VOE", "Vidoza", "Doodstream", "Streamtape", "Filemoon", "Vidmoly"].map(h => <option key={h}>{h}</option>)}
        </select>
      </PrefRow>
      <PrefRow label="Retry on failure" sub="Retries per file before marking as failed.">
        <input type="number" defaultValue={3} style={{ ...inputStyle, width: 60, textAlign: "center" }} />
      </PrefRow>
    </div>
  );
}

function V3PrefGeneral() {
  return (
    <div>
      <SectionHeader title="General" />
      <PrefRow label="Auto-start downloads" sub="When queueing new episodes, start immediately.">
        <Toggle on={true} />
      </PrefRow>
      <PrefRow label="Background animations" sub="Decorative motion. Disabled by default for performance.">
        <Toggle on={false} />
      </PrefRow>
      <PrefRow label="Auto-redirect mobile" sub="Smartphone visitors get the mobile layout automatically.">
        <Toggle on={true} />
      </PrefRow>
    </div>
  );
}

function V3PrefProviders() {
  const providers = [
    { l: "aniworld.to",  k: "aniworld",  desc: "Anime · 6,400+ titles · German dubs/subs",     on: true },
    { l: "s.to",         k: "sto",       desc: "Series · German market",                       on: true },
    { l: "movie4k.sx",   k: "movie4k",   desc: "Movies · multilingual",                        on: true },
    { l: "filmpalast.to", k: "filmpalast", desc: "Movies · German",                             on: true },
  ];
  return (
    <div>
      <SectionHeader title="Providers" subtitle="Site modules picked up from /sites. Toggle to include in search." />
      {providers.map(p => (
        <PrefRow key={p.k} label={p.l} sub={p.desc}>
          <Toggle on={p.on} />
        </PrefRow>
      ))}
    </div>
  );
}

function V3PrefAppearance() {
  return (
    <div>
      <SectionHeader title="Appearance" />
      <PrefRow label="Theme">
        <div style={{ display: "flex", gap: 6 }}>
          {[{ k: "light", l: "Light" }, { k: "dark", l: "Dark", active: true }, { k: "auto", l: "System" }].map(t => (
            <button key={t.k} style={{
              background: t.active ? v3.text : "transparent",
              color: t.active ? v3.bg : v3.text,
              border: `1px solid ${t.active ? v3.text : v3.borderSoft}`,
              padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 500,
              cursor: "pointer",
            }}>{t.l}</button>
          ))}
        </div>
      </PrefRow>
      <PrefRow label="Density">
        <div style={{ display: "flex", gap: 6 }}>
          {[{ k: "comfortable", active: true }, { k: "compact" }].map(d => (
            <button key={d.k} style={{
              background: d.active ? v3.text : "transparent",
              color: d.active ? v3.bg : v3.text,
              border: `1px solid ${d.active ? v3.text : v3.borderSoft}`,
              padding: "6px 14px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12, fontWeight: 500,
              cursor: "pointer", textTransform: "capitalize",
            }}>{d.k}</button>
          ))}
        </div>
      </PrefRow>
      <PrefRow label="Accent color" sub="Reserved for active-download states only.">
        <div style={{ display: "flex", gap: 6 }}>
          {[
            { k: "moss",   c: "oklch(0.78 0.16 142)", active: true },
            { k: "amber",  c: "oklch(0.78 0.16 70)" },
            { k: "sky",    c: "oklch(0.78 0.16 235)" },
            { k: "rose",   c: "oklch(0.78 0.16 18)" },
          ].map(a => (
            <button key={a.k} style={{
              width: 28, height: 28, borderRadius: "50%", background: a.c,
              border: a.active ? `2px solid ${v3.text}` : `2px solid transparent`,
              outline: a.active ? `1px solid ${v3.text}` : "none",
              outlineOffset: 2, cursor: "pointer",
            }} />
          ))}
        </div>
      </PrefRow>
    </div>
  );
}

function V3PrefAbout() {
  return (
    <div>
      <SectionHeader title="About" />
      <PrefRow label="Version">
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text }}>AnyLoader v0.9.4</span>
      </PrefRow>
      <PrefRow label="Modules loaded">
        <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.text }}>4 sites · 11 extractors</span>
      </PrefRow>
      <PrefRow label="Repository">
        <a href="#" style={{ fontFamily: "'Geist Mono', monospace", fontSize: 12, color: v3.textDim }}>github.com/N30Z/AnyLoader ↗</a>
      </PrefRow>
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
  V3FileBrowser, V3Subscriptions, V3Preferences,
  LIBRARY, SUBSCRIPTIONS, PREFS,
});
