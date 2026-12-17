/* v3-update.jsx — "update available" banner (local mode only).
 *
 * Polls GET /api/update/status (the backend checks GitHub in the background).
 * - update available  -> banner with "Update now" (if the installer set up the
 *   root update helper, status.can_update) or a manual-update hint
 * - update running    -> banner with progress; reloads the page when done
 * Server mode answers 404 and the banner renders nothing.
 *
 * Globals exposed: LiveV3UpdateBanner
 */

const _UPD_DISMISS_KEY = "al_update_dismissed";

function LiveV3UpdateBanner({ mobile = false }) {
  const [st, setSt]           = React.useState(null);
  const [dismissed, setDism]  = React.useState(() => localStorage.getItem(_UPD_DISMISS_KEY) || "");
  const [busy, setBusy]       = React.useState(false);
  const [err, setErr]         = React.useState("");
  const [activeDl, setActive] = React.useState(0);
  const startVersion          = React.useRef(null);
  const waiting               = React.useRef(false); // an update was requested from this page

  const load = React.useCallback(async () => {
    try {
      const s = await api.updateStatus();
      if (startVersion.current === null) startVersion.current = s.current;
      setSt(s);
      // Update finished (or the app restarted into a newer version): reload into the new UI.
      if (waiting.current && (s.progress?.state === "done" || s.current !== startVersion.current)) {
        window.location.reload();
      }
    } catch (e) {
      // 404 = server mode (no updates). While an update runs the app restarts → keep polling quietly.
      if (!waiting.current) setSt(null);
    }
  }, []);

  React.useEffect(() => {
    load();
    const running = st?.progress?.state === "queued" || st?.progress?.state === "running" || waiting.current;
    const t = setInterval(load, running ? 3000 : 10 * 60 * 1000);
    return () => clearInterval(t);
  }, [load, st?.progress?.state]);

  if (!st || st.enabled === false) return null;
  const prog = st.progress || {};
  const running = prog.state === "queued" || prog.state === "running" || waiting.current;
  const failed  = prog.state === "failed" && !waiting.current;
  if (!st.available && !running) return null;
  if (!running && !failed && dismissed === st.latest) return null;

  const onUpdate = async () => {
    setErr("");
    try {
      const q = await api.queueStatus().catch(() => []);
      const n = (q || []).filter(x => !["completed", "error", "cancelled"].includes(x.status)).length;
      if (n > 0 && !window.confirm(`${n} download(s) are still active and will be interrupted by the restart. Update anyway?`)) return;
      setBusy(true);
      await api.updateStart();
      waiting.current = true;
      setBusy(false);
      load();
    } catch (e) {
      setBusy(false);
      setErr(String(e.message || e).replace(/^POST \S+ → /, ""));
    }
  };

  const dismiss = () => { localStorage.setItem(_UPD_DISMISS_KEY, st.latest || ""); setDism(st.latest || ""); };

  const btn = (primary) => ({
    border: `1px solid ${primary ? v3.active : v3.border}`, background: primary ? v3.active : "transparent",
    color: primary ? "oklch(0.15 0.01 142)" : v3.textDim, borderRadius: 8, padding: "6px 12px",
    fontSize: 12.5, fontWeight: 600, cursor: "pointer", fontFamily: "inherit", whiteSpace: "nowrap",
  });

  let text, actions;
  if (running) {
    text = <>Updating AnyLoader to <b>{st.latest}</b>… the page reloads automatically. {prog.message && <span style={{ color: v3.textMute }}>{prog.message}</span>}</>;
    actions = null;
  } else if (failed) {
    text = <>The last update failed. <span style={{ color: v3.textMute }}>{prog.message}</span></>;
    actions = <button style={btn(true)} onClick={onUpdate} disabled={busy}>Retry</button>;
  } else {
    text = <>AnyLoader <b>{st.latest}</b> is available <span style={{ color: v3.textMute }}>(you have {st.current})</span>
      {!st.can_update && <span style={{ color: v3.textMute }}> — update via <code>anyloader-manage update</code> or <code>git pull</code></span>}
      {err && <span style={{ color: "oklch(0.72 0.17 25)" }}> — {err}</span>}</>;
    actions = <>
      {st.can_update && <button style={btn(true)} onClick={onUpdate} disabled={busy}>{busy ? "Starting…" : "Update now"}</button>}
      <a href={st.repo_url} target="_blank" rel="noreferrer" style={{ ...btn(false), textDecoration: "none" }}>Details</a>
      <button style={btn(false)} onClick={dismiss}>Later</button>
    </>;
  }

  return (
    <div role="status" style={{
      position: "fixed", zIndex: 9999, top: mobile ? 8 : 12, left: "50%", transform: "translateX(-50%)",
      width: mobile ? "calc(100vw - 16px)" : "auto", maxWidth: mobile ? undefined : 760,
      display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", justifyContent: "space-between",
      background: v3.bgRaised, color: v3.text, border: `1px solid ${v3.border}`, borderRadius: 12,
      padding: "10px 14px", fontSize: 13, fontFamily: "Geist, sans-serif",
      boxShadow: "0 8px 30px rgba(0,0,0,0.45)",
    }}>
      <span style={{ lineHeight: 1.4 }}>{text}</span>
      {actions && <span style={{ display: "flex", gap: 8, alignItems: "center" }}>{actions}</span>}
    </div>
  );
}

window.LiveV3UpdateBanner = LiveV3UpdateBanner;
