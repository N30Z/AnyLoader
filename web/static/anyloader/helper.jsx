/* helper.jsx — client for the optional AnyLoader Helper companion service.
 *
 * The Helper is a local Go binary (Tray-Icon) bound to 127.0.0.1 that gives
 * remote/server-mode users a real, structured library on their own device —
 * see docs/HELPER_CONCEPT.md for the full concept.
 *
 * HelperClient wraps fetches to http://127.0.0.1:<port>/api/v1/... and
 * persists the discovered port + pairing token in localStorage.
 * useHelper() exposes detection + pairing state to components.
 *
 * Globals exposed: window.HelperClient, window.helperClient, window.useHelper
 */

const HELPER_DEFAULT_PORT = 53211;
const HELPER_FALLBACK_PORTS = [53212, 53213, 53214, 53215];
const HELPER_PORT_KEY = "al_helper_port";
const HELPER_TOKEN_KEY = "al_helper_token";
const HELPER_DETECT_INTERVAL_MS = 30000;

// How often the SPA relays the paired Helper's helper.log to the AnyLoader
// server (stored under the user's data directory) for support/debugging.
const HELPER_LOG_UPLOAD_INTERVAL_MS = 10 * 60 * 1000;

// How often the SPA reconciles the Helper's local watch-progress store
// against the AnyLoader server's — catches up positions recorded while the
// server was unreachable (offline playback of Helper-library files) and
// pushes the server's view down to the Helper so resume works fully offline.
const HELPER_PROGRESS_SYNC_INTERVAL_MS = 5 * 60 * 1000;

class HelperClient {
  constructor() {
    this.port = Number(localStorage.getItem(HELPER_PORT_KEY)) || null;
    this.token = localStorage.getItem(HELPER_TOKEN_KEY) || null;
  }

  get baseUrl() {
    return `http://127.0.0.1:${this.port || HELPER_DEFAULT_PORT}`;
  }

  setPort(port) {
    this.port = port;
    localStorage.setItem(HELPER_PORT_KEY, String(port));
  }

  setToken(token) {
    this.token = token || null;
    if (token) localStorage.setItem(HELPER_TOKEN_KEY, token);
    else localStorage.removeItem(HELPER_TOKEN_KEY);
  }

  async _fetch(path, opts = {}) {
    if (!this.port) throw new Error("Helper not detected");
    const headers = { "Content-Type": "application/json", ...(opts.headers || {}) };
    const needsAuth = path !== "/api/v1/info" && path !== "/api/v1/pair";
    if (needsAuth && this.token) headers["Authorization"] = `Bearer ${this.token}`;

    const res = await fetch(`${this.baseUrl}${path}`, { ...opts, headers });
    let json = null;
    try { json = await res.json(); } catch (_) { /* empty body */ }

    if (!res.ok) {
      const err = (json && json.error) || {};
      const e = new Error(err.message || `HTTP ${res.status}`);
      e.code = err.code || "internal_error";
      e.status = res.status;
      throw e;
    }
    return json;
  }

  async info()                 { return this._fetch("/api/v1/info"); }
  async pair(origin, clientName) {
    const data = await this._fetch("/api/v1/pair", {
      method: "POST",
      body: JSON.stringify({ origin, client_name: clientName }),
    });
    if (data && data.token) this.setToken(data.token);
    return data;
  }

  async getLibrary()           { return this._fetch("/api/v1/library"); }
  async setLibrary(path)       { return this._fetch("/api/v1/library", { method: "POST", body: JSON.stringify({ path }) }); }
  async pickLibraryFolder()    { return this._fetch("/api/v1/library/pick", { method: "POST" }); }
  async browseLibrary(type)    { return this._fetch(`/api/v1/library/browse${type ? `?type=${encodeURIComponent(type)}` : ""}`); }

  /** URL for an <img> tag pointing at a cover.jpg referenced by SeriesEntry/
   *  MovieEntry.cover — <img> requests can't set an Authorization header, so
   *  the token travels via the ?token= fallback (HELPER_CONCEPT.md §5). */
  coverURL(path) {
    if (!path || !this.port || !this.token) return null;
    return `${this.baseUrl}/api/v1/library/cover?path=${encodeURIComponent(path)}&token=${encodeURIComponent(this.token)}`;
  }

  async listSeriesFiles(path)  { return this._fetch(`/api/v1/library/files?path=${encodeURIComponent(path)}`); }

  /** URL for a <video src> tag pointing at a video file under the Helper's
   *  library — mirrors coverURL: the token travels via ?token= since
   *  <video> requests can't set an Authorization header. */
  streamURL(path) {
    if (!path || !this.port || !this.token) return null;
    return `${this.baseUrl}/api/v1/library/stream?path=${encodeURIComponent(path)}&token=${encodeURIComponent(this.token)}`;
  }

  /** Local watch-progress store on the Helper's device — lets playback
   *  position survive even when the AnyLoader server itself is unreachable
   *  (HELPER_CONCEPT.md). Mirrors the shape of GET/POST /api/watch-progress. */
  async getProgress()              { return (await this._fetch("/api/v1/progress")).progress; }
  async setProgress(key, entry)    { return this._fetch("/api/v1/progress", { method: "POST", body: JSON.stringify({ key, ...entry }) }); }

  async enqueueDownload(payload) { return this._fetch("/api/v1/downloads", { method: "POST", body: JSON.stringify(payload) }); }
  async listDownloads()          { return this._fetch("/api/v1/downloads"); }
  async cancelDownload(id)       { return this._fetch(`/api/v1/downloads/${encodeURIComponent(id)}/cancel`, { method: "POST" }); }

  /** Plain-text fetch of the Helper's local helper.log, for periodic relay
   *  to the AnyLoader server (POST /api/helper/log). Returns null if the
   *  Helper isn't paired or has no log file yet. */
  async getLog() {
    if (!this.port || !this.token) return null;
    const res = await fetch(`${this.baseUrl}/api/v1/log`, {
      headers: { Authorization: `Bearer ${this.token}` },
    });
    if (res.status === 404) return null;
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.text();
  }

  /** Open a progress WebSocket. onMessage receives parsed {type, ...} frames.
   *  Returns a cleanup function. No-op (returns noop) if not paired. */
  connectWS(onMessage) {
    if (!this.port || !this.token) return () => {};
    let ws;
    try {
      ws = new WebSocket(`ws://127.0.0.1:${this.port}/api/v1/downloads/ws?token=${encodeURIComponent(this.token)}`);
    } catch (_) {
      return () => {};
    }
    ws.onmessage = (ev) => {
      try { onMessage(JSON.parse(ev.data)); } catch (_) { /* ignore malformed frame */ }
    };
    return () => { try { ws.close(); } catch (_) {} };
  }
}

const helperClient = new HelperClient();

async function _probeHelperPort(port, timeoutMs = 800) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`http://127.0.0.1:${port}/api/v1/info`, { signal: ctrl.signal });
    if (!res.ok) return null;
    return await res.json();
  } catch (_) {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/** Detection per §6: try the cached/default port first, then a small
 *  fallback scan range. Returns { available, port, info, checkedAt }. */
async function _detectHelper() {
  const cachedPort = Number(localStorage.getItem(HELPER_PORT_KEY)) || HELPER_DEFAULT_PORT;
  let info = await _probeHelperPort(cachedPort);
  let port = cachedPort;

  if (!info) {
    const candidates = [HELPER_DEFAULT_PORT, ...HELPER_FALLBACK_PORTS].filter(p => p !== cachedPort);
    const results = await Promise.all(candidates.map(async p => ({ p, info: await _probeHelperPort(p) })));
    const hit = results.find(r => r.info);
    if (hit) { info = hit.info; port = hit.p; }
  }

  if (info) {
    localStorage.setItem(HELPER_PORT_KEY, String(port));
    return { available: true, port, info, checkedAt: Date.now() };
  }
  return { available: false, port: null, info: null, checkedAt: Date.now() };
}

/** Merge the Helper's local progress store with the AnyLoader server's: for
 *  every key present on either side, whichever has the newer `last_watched`
 *  wins and is pushed to the other side. This is what lets a position saved
 *  while the AnyLoader server was unreachable (only the Helper, bound to
 *  127.0.0.1, still was) catch up once both are reachable again — and lets
 *  progress from *other* devices reach the Helper so offline resume still
 *  picks up the latest position. Per HELPER_CONCEPT.md, the Helper itself
 *  never calls the AnyLoader server — this reconciliation runs in the SPA. */
async function _reconcileHelperProgress(client) {
  let serverProgress, helperProgress;
  try {
    [serverProgress, helperProgress] = await Promise.all([
      window.api.watchProgress(),
      client.getProgress(),
    ]);
  } catch (_) {
    return; // server or Helper unreachable right now — try again next tick
  }
  serverProgress = serverProgress || {};
  helperProgress = helperProgress || {};

  const keys = new Set([...Object.keys(serverProgress), ...Object.keys(helperProgress)]);
  for (const key of keys) {
    const onServer = serverProgress[key];
    const onHelper = helperProgress[key];
    const serverTime = (onServer && onServer.last_watched) || 0;
    const helperTime = (onHelper && onHelper.last_watched) || 0;
    if (helperTime > serverTime) {
      window.api.saveProgress(key, onHelper.current_time, onHelper.duration).catch(() => {});
    } else if (serverTime > helperTime) {
      client.setProgress(key, onServer).catch(() => {});
    }
  }
}

/** React hook: { available, paired, libraryPath, info, client, pair, refresh, pickLibraryFolder } */
function useHelper() {
  const [state, setState] = React.useState({ available: false, paired: false, libraryPath: null, info: null });

  const refresh = React.useCallback(async () => {
    const detection = await _detectHelper();
    if (!detection.available) {
      setState({ available: false, paired: false, libraryPath: null, info: null });
      return;
    }
    helperClient.setPort(detection.port);
    window.api?.helperCheckin?.(detection.info).catch(() => {});

    let paired = !!detection.info.paired && !!helperClient.token;
    let libraryPath = null;
    if (paired) {
      try {
        const lib = await helperClient.getLibrary();
        libraryPath = lib.path || null;
      } catch (err) {
        if (err.code === "unauthorized") {
          helperClient.setToken(null);
          paired = false;
        }
      }
    }
    setState({ available: true, paired, libraryPath, info: detection.info });
  }, []);

  React.useEffect(() => {
    let cancelled = false;
    const tick = async () => {
      try { await refresh(); }
      catch (err) { if (!cancelled) console.warn("[helper] detect:", err.message); }
    };
    tick();
    const id = setInterval(tick, HELPER_DETECT_INTERVAL_MS);
    return () => { cancelled = true; clearInterval(id); };
  }, [refresh]);

  // Periodically relay the paired Helper's helper.log to the AnyLoader
  // server, which stores it under the user's data directory for support.
  React.useEffect(() => {
    if (!state.paired) return;
    let cancelled = false;
    const tick = async () => {
      try {
        const log = await helperClient.getLog();
        if (cancelled || !log) return;
        await window.api.uploadHelperLog(log);
      } catch (err) {
        if (!cancelled) console.warn("[helper] log upload:", err.message);
      }
    };
    tick();
    const id = setInterval(tick, HELPER_LOG_UPLOAD_INTERVAL_MS);
    return () => { cancelled = true; clearInterval(id); };
  }, [state.paired]);

  // Periodically reconcile watch progress between the Helper and the
  // AnyLoader server (see _reconcileHelperProgress above).
  React.useEffect(() => {
    if (!state.paired) return;
    let cancelled = false;
    const tick = async () => {
      try { await _reconcileHelperProgress(helperClient); }
      catch (err) { if (!cancelled) console.warn("[helper] progress sync:", err.message); }
    };
    tick();
    const id = setInterval(tick, HELPER_PROGRESS_SYNC_INTERVAL_MS);
    return () => { cancelled = true; clearInterval(id); };
  }, [state.paired]);

  const pair = React.useCallback(async (origin, clientName) => {
    const data = await helperClient.pair(origin, clientName);
    await refresh();
    return data;
  }, [refresh]);

  const pickLibraryFolder = React.useCallback(async () => {
    const res = await helperClient.pickLibraryFolder();
    setState(s => ({ ...s, libraryPath: res.path }));
    return res;
  }, []);

  return { ...state, client: helperClient, pair, refresh, pickLibraryFolder };
}

Object.assign(window, { HelperClient, helperClient, useHelper });
