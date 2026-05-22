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
function QueueRow({ item, onPause, onCancel, onRestart }) {
  const isActive = item.status === "downloading";
  const isDone   = item.status === "complete";
  const isError  = item.status === "error";
  const hue = item.hue ?? _qHueFor(item.title);

  let statusLabel = "Queued";
  let statusColor = v3.textMute;
  if (isActive) { statusLabel = `${item.pct}% · ${item.speed} · ETA ${item.eta}`; statusColor = v3.active; }
  else if (isDone)   { statusLabel = `Done · ${item.size}`;         statusColor = v3.textDim; }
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
          <div style={{ flex: 1 }} />
          <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: statusColor, letterSpacing: "0.02em" }}>
            {statusLabel}
          </span>
        </div>

        <QueueProgressBar pct={isDone ? 100 : item.pct} active={isActive} />
      </div>

      <div style={{ display: "flex", gap: 4 }}>
        {isActive && (
          <button onClick={onPause} title="Pause" style={iconBtn()}>
            <Icon name="pause" size={12} />
          </button>
        )}
        {(isError || isDone) && (
          <button onClick={onRestart} title="Restart" style={iconBtn()}>
            <Icon name="download" size={12} />
          </button>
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

/* ---------------------------------------------------------------- */
/* V3QueueModal — desktop                                           */
/* ---------------------------------------------------------------- */
function V3QueueModal({ onClose = () => {}, items = null }) {
  // Allow caller to inject items (Live wrapper does); else mock data.
  const [queue, setQueue] = React.useState(items || SAMPLE_QUEUE);
  const [tab, setTab]     = React.useState("active");

  // If the host passes new items prop, keep state in sync.
  React.useEffect(() => { if (items) setQueue(items); }, [items]);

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
    setQueue(qs => qs.filter(q => q.id !== id));
    if (window.liveActions?.cancelDownload) window.liveActions.cancelDownload(id);
  };
  const restartOne = (id) => {
    setQueue(qs => qs.map(q => q.id === id ? { ...q, status: "queued", pct: 0 } : q));
    if (window.liveActions?.restartDownload) window.liveActions.restartDownload(id);
  };
  const pauseOne = (id) => {
    setQueue(qs => qs.map(q => q.id === id ? { ...q, status: "queued", speed: "—" } : q));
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
                onPause={()  => pauseOne(q.id)}
                onCancel={() => cancelOne(q.id)}
                onRestart={()=> restartOne(q.id)}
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
            <button onClick={() => setQueue(q => q.filter(x => x.status !== "complete"))} style={{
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
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* V3MovieModal — desktop one-shot movie download                   */
/* ---------------------------------------------------------------- */
function V3MovieModal({ series, onClose = () => {} }) {
  const m = series || {};
  const langs = m.langs && m.langs.length ? m.langs : ["de-dub", "en-sub"];
  const hosters = m.hosters && m.hosters.length ? m.hosters : ["VOE"];

  const [lang, setLang]       = React.useState(langs[0]);
  const [quality, setQuality] = React.useState("1080p");
  const [hoster, setHoster]   = React.useState(hosters[0]);

  const sizeFor = q => ({ "1080p": 4.6, "720p": 2.8, "480p": 1.4 })[q] || 4.6;
  const size = sizeFor(quality);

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
          <MediaCover title={m.title || "Untitled"} hue={m.hue ?? _qHueFor(m.title)} kind="movie" width={112} />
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

        {/* Body — three pickers */}
        <div style={{ padding: "20px 28px 6px", display: "flex", flexDirection: "column", gap: 18 }}>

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

          {/* Quality */}
          <div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Quality
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              {["1080p", "720p", "480p"].map(q => {
                const on = quality === q;
                return (
                  <button key={q} onClick={() => setQuality(q)} style={{
                    flex: 1,
                    background: on ? v3.text : "transparent",
                    color: on ? v3.bg : v3.text,
                    border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                    padding: "10px 14px", borderRadius: 5,
                    fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
                    display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 2,
                    cursor: "pointer",
                  }}>
                    <span>{q}</span>
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, opacity: 0.7, fontWeight: 400 }}>
                      ≈ {sizeFor(q).toFixed(1)} GB
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Hoster */}
          <div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Hoster
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {hosters.map((h, i) => {
                const on = hoster === h;
                return (
                  <button key={h} onClick={() => setHoster(h)} style={{
                    background: on ? v3.text : "transparent",
                    color: on ? v3.bg : v3.text,
                    border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                    padding: "6px 12px", borderRadius: 5,
                    fontFamily: "'Geist Mono', monospace", fontSize: 11, fontWeight: 600,
                    letterSpacing: "0.04em",
                    cursor: "pointer",
                    display: "flex", alignItems: "center", gap: 6,
                  }}>
                    {h}
                    {i === 0 && <span style={{ fontSize: 9, opacity: on ? 0.7 : 0.5, textTransform: "uppercase" }}>preferred</span>}
                  </button>
                );
              })}
            </div>
          </div>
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
              ≈ {size.toFixed(1)} GB · {quality} · {lang} · via {hoster}
            </div>
          </div>
          <div style={{ flex: 1 }} />
          <button onClick={onClose} style={{
            background: "transparent", border: "none", color: v3.textDim,
            padding: "8px 14px", fontFamily: "Geist, sans-serif", fontSize: 12.5, cursor: "pointer",
          }}>
            Cancel
          </button>
          <button style={{
            background: v3.text, color: v3.bg, border: "none",
            padding: "8px 22px", borderRadius: 5, fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
            cursor: "pointer", display: "flex", alignItems: "center", gap: 6,
          }}>
            <Icon name="download" size={13} /> Start download
          </button>
        </div>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- */
/* Mobile bottom-sheets                                             */
/* ---------------------------------------------------------------- */
function V3MobileQueueSheet({ onClose = () => {}, items = null }) {
  const [queue, setQueue] = React.useState(items || SAMPLE_QUEUE);
  React.useEffect(() => { if (items) setQueue(items); }, [items]);
  const active   = queue.filter(q => q.status === "downloading");
  const queued   = queue.filter(q => q.status === "queued");
  const complete = queue.filter(q => q.status === "complete");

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
              onPause={() => setQueue(qs => qs.map(x => x.id === q.id ? { ...x, status: "queued" } : x))}
              onCancel={() => setQueue(qs => qs.filter(x => x.id !== q.id))}
              onRestart={() => setQueue(qs => qs.map(x => x.id === q.id ? { ...x, status: "queued", pct: 0 } : x))}
            />
          ))}
        </div>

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
  const langs = m.langs && m.langs.length ? m.langs : ["de-dub", "en-sub"];
  const hosters = m.hosters && m.hosters.length ? m.hosters : ["VOE"];
  const [lang, setLang]       = React.useState(langs[0]);
  const [quality, setQuality] = React.useState("1080p");
  const [hoster, setHoster]   = React.useState(hosters[0]);

  const sizeFor = q => ({ "1080p": 4.6, "720p": 2.8, "480p": 1.4 })[q] || 4.6;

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
          <MediaCover title={m.title || "Untitled"} hue={m.hue ?? _qHueFor(m.title)} kind="movie" width={70} />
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

          <div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Quality
            </div>
            <div style={{ display: "flex", gap: 6 }}>
              {["1080p", "720p", "480p"].map(q => {
                const on = quality === q;
                return (
                  <button key={q} onClick={() => setQuality(q)} style={{
                    flex: 1,
                    background: on ? v3.text : "transparent", color: on ? v3.bg : v3.text,
                    border: `1px solid ${on ? v3.text : v3.borderSoft}`,
                    padding: "10px 8px", borderRadius: 5,
                    fontFamily: "Geist, sans-serif", fontSize: 12.5, fontWeight: 600,
                    display: "flex", flexDirection: "column", alignItems: "center", gap: 2, cursor: "pointer",
                  }}>
                    <span>{q}</span>
                    <span style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, opacity: 0.7, fontWeight: 400 }}>{sizeFor(q).toFixed(1)} GB</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 9.5, letterSpacing: "0.1em", textTransform: "uppercase", color: v3.textMute, marginBottom: 8 }}>
              Hoster
            </div>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {hosters.map(h => {
                const on = hoster === h;
                return (
                  <button key={h} onClick={() => setHoster(h)} style={{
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
        </div>

        <div style={{ padding: "14px 20px", borderTop: `1px solid ${v3.borderSoft}`, display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ fontFamily: "'Geist Mono', monospace", fontSize: 10.5, color: v3.textMute, textAlign: "center" }}>
            ≈ {sizeFor(quality).toFixed(1)} GB · {quality} · {lang} · via {hoster}
          </div>
          <button style={{
            width: "100%", background: v3.text, color: v3.bg, border: "none",
            padding: "14px 22px", borderRadius: 10, fontFamily: "Geist, sans-serif", fontSize: 14, fontWeight: 600, cursor: "pointer",
            display: "flex", alignItems: "center", justifyContent: "center", gap: 8,
          }}>
            <Icon name="download" size={14} /> Start download
          </button>
        </div>
      </div>
    </div>
  );
}

Object.assign(window, {
  V3QueueModal, V3MovieModal,
  V3MobileQueueSheet, V3MobileMovieSheet,
});
