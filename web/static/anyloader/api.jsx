/* api.jsx — thin fetch wrapper around the AnyLoader Flask API.
 *
 * Every method returns a Promise of the parsed JSON `response.data` slice
 * (e.g. `api.search("frieren")` returns `{ results: [...] }`, not the whole
 * `{ success: true, results: [...] }` envelope).
 *
 * Errors are logged and rethrown so callers can decide whether to fall back
 * to mock data. The `withFallback(promise, mock)` helper does that politely.
 *
 * Backend contract lives in core/routes.py — keep these in sync.
 *
 * Globals exposed: window.api, window.withFallback
 */

const API_BASE = ""; // same origin; set to "http://localhost:5000" for cross-origin dev

async function _fetch(method, path, body) {
  const opts = {
    method,
    headers: { "Content-Type": "application/json" },
  };
  if (body !== undefined) opts.body = JSON.stringify(body);

  const res = await fetch(API_BASE + path, opts);
  let json;
  try {
    json = await res.json();
  } catch (parseErr) {
    if (!res.ok) throw new Error(`${method} ${path} → HTTP ${res.status}`);
    console.error(`Failed to parse JSON from ${method} ${path}:`, parseErr);
    throw new Error(`${method} ${path} → Failed to parse response`);
  }
  if (!res.ok) {
    const reason = (json && typeof json === 'object' && json.error) || `HTTP ${res.status}`;
    throw new Error(`${method} ${path} → ${reason}`);
  }
  if (!json || typeof json !== 'object') {
    throw new Error(`${method} ${path} → Invalid response structure`);
  }
  if (json.success === false) {
    throw new Error(`${method} ${path} → ${json.error || "unknown error"}`);
  }
  return json;
}

const api = {
  /* ── Info & preferences ─────────────────────────────────────────── */
  async info()                    { return _fetch("GET",  "/api/info"); },
  async getPreferences()          { return (await _fetch("GET", "/api/preferences")).preferences; },
  async savePreferences(updates)  { return _fetch("POST", "/api/preferences", { preferences: updates }); },
  async providers()               { return (await _fetch("GET", "/api/providers")).providers; },

  /* ── Search & episode tree ──────────────────────────────────────── */
  async search(query, sites)      { return (await _fetch("POST", "/api/search",   { query, sites })).results; },
  async resolveUrl(url)           { return (await _fetch("POST", "/api/direct",   { url })).result; },
  async episodes(seriesUrl, sources, opts) {
    const body = sources ? { sources, series_url: seriesUrl || "" } : { series_url: seriesUrl };
    if (opts?.forceRefresh) body.force_refresh = true;
    const data = await _fetch("POST", "/api/episodes", body);
    // strip envelope
    const { success, ...rest } = data;
    return rest;
  },

  /* ── Downloads & queue ──────────────────────────────────────────── */
  async download(episodes, animeTitle, language, seriesUrl, site, cover, hoster) {
    return (await _fetch("POST", "/api/download", {
      episodes, anime_title: animeTitle, language,
      series_url: seriesUrl || "", site: site || "", cover: cover || "", hoster: hoster || "",
    })).ids;
  },
  async hosters(url, allUrls, lang) {
    const data = await _fetch("POST", "/api/hosters", { url, all_urls: allUrls || [], lang: lang || "" });
    return { hosters: data.hosters || [], sources: data.sources || [] };
  },
  async queueStatus()             { return (await _fetch("GET", "/api/queue-status")).queue; },
  async cancelDownload(id)        { return _fetch("POST", `/api/queue/cancel/${id}`); },
  async restartDownload(id)       { return _fetch("POST", `/api/queue/restart/${id}`); },
  async downloadPath()            { return (await _fetch("GET", "/api/download-path")).path; },
  async browseFolder(path)        { return _fetch("POST", "/api/browse-folder", { path }); },

  /* ── Files ──────────────────────────────────────────────────────── */
  async files()                   { return _fetch("GET", "/api/files"); },
  async filesIn(path)             { return _fetch("GET", `/api/files?path=${encodeURIComponent(path)}`); },
  async deleteFile(path)          { return _fetch("POST", "/api/files/delete", { path }); },
  streamUrl(path)                 { return `/api/files/stream?path=${encodeURIComponent(path)}`; },

  /* ── Watch progress ─────────────────────────────────────────────── */
  async watchProgress()           { return (await _fetch("GET", "/api/watch-progress")).progress; },
  async saveProgress(file, current_time, duration) {
    return _fetch("POST", "/api/watch-progress", { file, current_time, duration });
  },
  async continueWatching()        { return (await _fetch("GET", "/api/continue-watching")).items; },

  /* ── Popular / new (per-provider) ───────────────────────────────── */
  async popularAniworld(force)    { return _fetch("GET", `/api/popular-new${force ? "?force=true" : ""}`); },
  async popularSto(force)         { return _fetch("GET", `/api/popular-new-sto${force ? "?force=true" : ""}`); },
  async popularMovie4k(force)     { return _fetch("GET", `/api/popular-new-movie4k${force ? "?force=true" : ""}`); },
  async popularFilmpalast(force)  { return _fetch("GET", `/api/popular-new-filmpalast${force ? "?force=true" : ""}`); },
  async mediaStats()              { return _fetch("GET", "/api/media-stats"); },

  /* ── Subscriptions ──────────────────────────────────────────────── */
  async subscriptions()           { return (await _fetch("GET", "/api/subscriptions")); },
  async addSubscription(sub) {
    const result = (await _fetch("POST", "/api/subscriptions", sub)).subscription;
    window.dispatchEvent(new Event("al:subscriptions-changed"));
    return result;
  },
  async checkSubscriptionUrl(url) { return (await _fetch("POST", "/api/subscriptions/check-url", { series_url: url })).subscription; },
  async triggerSubscriptionCheck() { return _fetch("POST", "/api/subscriptions/check"); },
  async recacheLibrary()          { return _fetch("POST", "/api/library/recache"); },
  async updateSubscription(id, patch) {
    const result = await _fetch("PUT", `/api/subscriptions/${id}`, patch);
    window.dispatchEvent(new Event("al:subscriptions-changed"));
    return result;
  },
  async deleteSubscription(id) {
    const result = await _fetch("DELETE", `/api/subscriptions/${id}`);
    window.dispatchEvent(new Event("al:subscriptions-changed"));
    return result;
  },

  /* ── Notifications ──────────────────────────────────────────────── */
  async notifications()           { return (await _fetch("GET", "/api/notifications")).notifications; },
  async setNotificationRead(id, read) { return _fetch("PUT", `/api/notifications/${id}`, { read }); },
  async markAllNotificationsRead()    { return _fetch("POST", "/api/notifications/read-all"); },
  async deleteNotification(id)        { return _fetch("DELETE", `/api/notifications/${id}`); },
  async sendTestNotification(title, body) { return _fetch("POST", "/api/notifications/test", { title, body }); },

  /* ── Favourites ─────────────────────────────────────────────────── */
  async getFavourites()           { return (await _fetch("GET",  "/api/favourites")).picks; },
  async saveFavourites(picks)     { return _fetch("POST", "/api/favourites", { picks }); },

  /* ── Admin ──────────────────────────────────────────────────────── */
  async reloadModules()           { return _fetch("POST", "/api/admin/reload"); },

  /* ── Server mode auth ───────────────────────────────────────────── */
  async authStatus()              { return _fetch("GET", "/api/auth/status"); },
  async login(username, password) { return _fetch("POST", "/api/auth/login", { username, password }); },
  async logout()                  { return _fetch("POST", "/api/auth/logout"); },

  /* ── Server mode user management ───────────────────────────────── */
  async getUsers()                         { return (await _fetch("GET", "/api/admin/users")).users; },
  async createUser(username, password, isAdmin) {
    return _fetch("POST", "/api/admin/users", { username, password, is_admin: !!isAdmin });
  },
  async deleteUser(username)               { return _fetch("DELETE", `/api/admin/users/${encodeURIComponent(username)}`); },
  async changePassword(username, password) { return _fetch("PUT", `/api/admin/users/${encodeURIComponent(username)}/password`, { password }); },
  async getUserStats(username)             { return _fetch("GET", `/api/admin/users/${encodeURIComponent(username)}/stats`); },

  /* ── Server mode download history ──────────────────────────────── */
  async userDownloads()           { return (await _fetch("GET", "/api/user/downloads")).downloads; },
  async myStats()                 { return _fetch("GET", "/api/user/stats"); },

  /* ── Update checker (local mode only) ─────────────────────────────── */
  async updateStatus()            { return _fetch("GET",  "/api/update/status"); },
  async updateCheck()             { return _fetch("POST", "/api/update/check", {}); },
  async updateStart()             { return _fetch("POST", "/api/update/start", {}); },

  /* ── Helper companion ─────────────────────────────────────────────── */
  async uploadHelperLog(log)      { return _fetch("POST", "/api/helper/log", { log }); },
  async helperCheckin(info)       {
    return _fetch("POST", "/api/helper/checkin", {
      helper_version: info?.helper_version || "",
      helper_platform: info?.platform || "",
    });
  },

  /* ── Push notifications ───────────────────────────────────────────── */
  async vapidKey()                { return (await _fetch("GET", "/api/push/vapid-key")).public_key; },
  async pushSubscribe(sub)        { return _fetch("POST", "/api/push/subscribe", sub); },
  async pushUnsubscribe(endpoint) { return _fetch("POST", "/api/push/unsubscribe", { endpoint }); },

  /* ── AniSkip ─────────────────────────────────────────────────────── */
  /** Fetch OP/ED skip timestamps for an anime episode.  Returns
   *  { op: {start, end}|null, ed: {start, end}|null }.
   *  Both null for non-anime or if no data is available. */
  async aniskip(title, episode) {
    const params = new URLSearchParams({ title, episode });
    return _fetch("GET", `/api/aniskip?${params}`);
  },
};

/* withFallback(promise, mock)
 * Resolve to the promise's value if it succeeds, otherwise log and return
 * the mock. Use to keep mock-data behaviour when the backend isn't live
 * (e.g. opening the HTML file directly without running Flask).
 */
async function withFallback(promise, mock, label) {
  try {
    return await promise;
  } catch (err) {
    console.warn(`[api] ${label || "request"} failed, using mock data:`, err.message);
    return mock;
  }
}

/* useApi(loader, mock)
 * Convenience hook that runs `loader()` once on mount and tracks
 * { data, loading, error }. Falls back to `mock` on error.
 *
 *   const { data, loading, error, refetch } = useApi(
 *     () => api.search("frieren"),
 *     SEARCH_RESULTS
 *   );
 */
function useApi(loader, mock, deps = []) {
  const [state, setState] = React.useState({ data: mock, loading: true, error: null });

  const run = React.useCallback(async () => {
    setState(s => ({ ...s, loading: true, error: null }));
    try {
      const data = await loader();
      setState({ data, loading: false, error: null });
    } catch (err) {
      console.warn("[useApi] using mock fallback:", err.message);
      setState({ data: mock, loading: false, error: err.message });
    }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  React.useEffect(() => { run(); }, [run]);

  return { ...state, refetch: run };
}

Object.assign(window, { api, withFallback, useApi });
