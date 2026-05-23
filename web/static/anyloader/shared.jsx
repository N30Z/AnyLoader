/* Shared bits across all three home-page variations:
   - MediaCover: placeholder cover art with title baked in (no fake hand-drawn SVG)
   - Sample data (titles, durations, providers)
   - Tiny inline icons
*/

const SAMPLE_TITLES = { continueWatching: [], anime: [], series: [], movies: [] };

const SAMPLE_QUEUE = [];

const SAMPLE_SUBS = [];

const STATS = { series: 0, episodes: 0, movies: 0, size: "—", subscriptions: 0 };

/* ------------------------------------------------------------------ */
/* MediaCover — shows real cover art when available, gradient placeholder otherwise.
   Pass `cover` (URL string) to render the actual image; gradient shows on load/error. */
function MediaCover({ title, cover, hue = 220, kind = "series", width = "100%", aspect = "2 / 3", style = {} }) {
  const bg1 = `oklch(0.32 0.06 ${hue})`;
  const bg2 = `oklch(0.18 0.04 ${hue})`;
  const accent = `oklch(0.78 0.12 ${hue})`;
  return (
    <div style={{
      width, aspectRatio: aspect, borderRadius: 6, overflow: "hidden",
      position: "relative", background: `linear-gradient(135deg, ${bg1} 0%, ${bg2} 100%)`,
      ...style,
    }}>
      {/* subtle stripe field — visible when no cover or while image loads */}
      <div style={{
        position: "absolute", inset: 0,
        backgroundImage: `repeating-linear-gradient(135deg, transparent 0, transparent 14px, ${accent}10 14px, ${accent}10 15px)`,
        opacity: 0.6,
      }} />
      {/* Real cover image — overlays gradient; hides itself on error */}
      {cover && (
        <img src={cover} alt={title} style={{
          position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover",
        }} onError={e => { e.target.style.display = "none"; }} />
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ */
/* Tiny inline icons (replaces Font Awesome). Stroke-based, 16px default. */
const Icon = ({ name, size = 16, style = {} }) => {
  const s = { width: size, height: size, ...style };
  const props = {
    width: size, height: size, viewBox: "0 0 24 24", fill: "none",
    stroke: "currentColor", strokeWidth: 1.6, strokeLinecap: "round", strokeLinejoin: "round",
    style: s,
  };
  switch (name) {
    case "search":    return <svg {...props}><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>;
    case "download":  return <svg {...props}><path d="M12 4v12" /><path d="m6 12 6 6 6-6" /><path d="M4 20h16" /></svg>;
    case "play":      return <svg {...props}><path d="M6 4v16l14-8z" fill="currentColor" stroke="none" /></svg>;
    case "pause":     return <svg {...props}><rect x="7" y="5" width="3" height="14" fill="currentColor" stroke="none" /><rect x="14" y="5" width="3" height="14" fill="currentColor" stroke="none" /></svg>;
    case "folder":    return <svg {...props}><path d="M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" /></svg>;
    case "star":      return <svg {...props}><path d="m12 3 2.6 5.6L21 9.4l-4.6 4.3 1.1 6.3L12 17l-5.5 3 1.1-6.3L3 9.4l6.4-.8z" /></svg>;
    case "settings":  return <svg {...props}><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8v0a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></svg>;
    case "filter":    return <svg {...props}><path d="M3 5h18" /><path d="M6 12h12" /><path d="M10 19h4" /></svg>;
    case "chevron-down":  return <svg {...props}><path d="m6 9 6 6 6-6" /></svg>;
    case "chevron-right": return <svg {...props}><path d="m9 6 6 6-6 6" /></svg>;
    case "chevron-up":    return <svg {...props}><path d="m18 15-6-6-6 6" /></svg>;
    case "close":     return <svg {...props}><path d="m6 6 12 12" /><path d="m18 6-12 12" /></svg>;
    case "plus":      return <svg {...props}><path d="M12 5v14" /><path d="M5 12h14" /></svg>;
    case "more":      return <svg {...props}><circle cx="5" cy="12" r="1.2" fill="currentColor" /><circle cx="12" cy="12" r="1.2" fill="currentColor" /><circle cx="19" cy="12" r="1.2" fill="currentColor" /></svg>;
    case "tv":        return <svg {...props}><rect x="3" y="6" width="18" height="12" rx="2" /><path d="M8 21h8" /></svg>;
    case "film":      return <svg {...props}><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4" /></svg>;
    case "sparkle":   return <svg {...props}><path d="M12 3v6M12 15v6M3 12h6M15 12h6" /></svg>;
    case "library":   return <svg {...props}><path d="M4 5v14M9 5v14M14 5l5 14" /></svg>;
    case "bell":          return <svg {...props}><path d="M6 8a6 6 0 1 1 12 0c0 7 3 7 3 9H3c0-2 3-2 3-9z" /><path d="M10 21h4" /></svg>;
    case "check":         return <svg {...props}><path d="m4 12 5 5 11-11" /></svg>;
    case "bookmark":      return <svg {...props}><path d="M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-3.5L5 21z" /></svg>;
    case "bookmark-fill": return <svg {...props}><path d="M5 5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-3.5L5 21z" fill="currentColor" stroke="none" /></svg>;
    case "trash":         return <svg {...props}><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" /></svg>;
    default: return null;
  }
};

/* ------------------------------------------------------------------ */
/* Favourites manager — persists to localStorage, syncs to API when   */
/* available, and emits "al:favourites-changed" on every mutation.    */
const _FAV_KEY = "al_favourites";

const favourites = {
  _picks: [],

  async init() {
    // Try localStorage first (instant, no flicker)
    try {
      const s = localStorage.getItem(_FAV_KEY);
      if (s) { this._picks = JSON.parse(s); this._emit(); return; }
    } catch (e) {}
    // Fall back to the static defaults bundled with the app
    try {
      const r = await fetch("/static/anyloader/data/favourites.json");
      const d = await r.json();
      if (d.picks?.length) { this._picks = d.picks; this._emit(); }
    } catch (e) {}
  },

  _emit() { window.dispatchEvent(new Event("al:favourites-changed")); },

  _save() {
    try { localStorage.setItem(_FAV_KEY, JSON.stringify(this._picks)); } catch (e) {}
    if (window.api?.saveFavourites) window.api.saveFavourites(this._picks).catch(() => {});
  },

  getAll() { return [...this._picks]; },
  has(title) { return this._picks.some(p => p.title === title); },

  add(item) {
    if (this.has(item.title)) return;
    const kindLabel = item.kind === "movie" ? "Film" : item.kind === "anime" ? "Anime" : "Series";
    this._picks = [...this._picks, {
      title:       item.title,
      badge:       `Favourites · ${kindLabel}`,
      description: "",
      meta:        [item.site, item.hosters?.length ? `${item.hosters.length} hoster${item.hosters.length !== 1 ? "s" : ""}` : ""].filter(Boolean).join(" · "),
      hue:         item.hue || 220,
      kind:        item.kind || "series",
      url:         item.url || item.series_url || "",
      site:        item.site || "",
      cover:       item.cover || "",
    }];
    this._save(); this._emit();
  },

  remove(title) {
    this._picks = this._picks.filter(p => p.title !== title);
    this._save(); this._emit();
  },

  set(picks) { this._picks = picks; this._save(); this._emit(); },
};

favourites.init();

Object.assign(window, { SAMPLE_TITLES, SAMPLE_QUEUE, SAMPLE_SUBS, STATS, MediaCover, Icon, favourites });
