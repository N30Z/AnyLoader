# V3 Frontend — Migration Guide

This bundle contains a complete redesign of the AnyLoader frontend, ready to
drop into your Flask app. It's a React + Babel SPA that loads from the
existing `/api/*` endpoints, with mock-data fallback when the backend is
unreachable.

## What's in this bundle

```
deploy/
├── BACKEND_TODO.md              # Backend changes needed (start here)
├── MIGRATION.md                 # This file
└── web/
    ├── templates/
    │   └── anyloader.html       # Single Jinja2 template, hydrates server prefs
    └── static/
        └── anyloader/           # JSX modules served as static files
            ├── shared.jsx           # Tokens, icons, sample/mock data
            ├── api.jsx              # Thin fetch wrapper over /api/*
            ├── v3-editorial-hero.jsx   # Desktop home
            ├── v3-screens.jsx          # Search results · download modal
            ├── v3-screens-2.jsx        # Library · subscriptions · preferences
            ├── v-mobile.jsx            # Mobile home
            ├── v3-mobile-screens.jsx   # Mobile library/subs/prefs/search
            └── v3-live.jsx          # Live* wrappers (data fetching layer)
```

Total payload: **~150 KB of JSX source**. (React + Babel are CDN.)

## Install

1. Copy `web/templates/anyloader.html` into your repo's `web/templates/`.
2. Copy `web/static/anyloader/` into your repo's `web/static/`.
3. Add the route from `BACKEND_TODO.md §1` to `core/routes.py`.
4. Restart the Flask dev server.
5. Open `http://localhost:5000/v3` (or `/` if you swapped the default).

That's it. The frontend auto-detects mobile vs desktop, loads popular
content, library, subscriptions, and preferences from real endpoints.

## How it's wired

### Architecture

```
   ┌─────────────────────────────────────────────────────────────┐
   │ anyloader.html (Jinja2 + React boot)                        │
   │                                                             │
   │   <App>                                                     │
   │     ├── auto-detects mobile vs desktop                      │
   │     ├── tracks {screen, query, modalItem}                   │
   │     └── renders one of:                                     │
   │         ┌──────────────────┐    ┌───────────────────┐       │
   │         │ LiveV3HomePage   │    │ LiveV3Subs        │ … etc │
   │         └────────┬─────────┘    └─────────┬─────────┘       │
   │                  │                        │                 │
   │                  ▼                        ▼                 │
   │             v3-live.jsx       (fetches via api.jsx,         │
   │                                normalises payload,          │
   │                                wraps base screen)           │
   │                  │                                          │
   │                  ▼                                          │
   │             api.jsx → fetch("/api/…") → Flask routes        │
   └─────────────────────────────────────────────────────────────┘
```

### The Live\* wrapper pattern

Each screen has two layers:

1. **`V3HomePage`** (etc.) — the pure UI component. Knows nothing about HTTP.
   Reads its data from global mock objects (`SAMPLE_TITLES`, `STATS`, …).
2. **`LiveV3HomePage`** — wraps the pure component. Fetches real data on
   mount, normalises it into the same shape as the mocks, mutates the global
   in place, and bumps a key to force re-render.

This means:
- The pure screens stay testable and design-canvas-friendly.
- Falling back to mock data is automatic — if the API throws, nothing was
  mutated, so the screen renders mocks.
- A small badge appears in the corner during loading / on error so you can
  see live-vs-mock state at a glance.

### Adding a write action (worked example)

The modal's **"Start download"** button is currently a placeholder. Wiring
it up takes ~6 lines in `v3-screens.jsx`:

```jsx
// At the top of V3DownloadModal:
const [busy, setBusy] = React.useState(false);
const handleStart = async () => {
  setBusy(true);
  try {
    const episodes = Object.entries(sel)
      .filter(([, v]) => v)
      .map(([key]) => {
        const [season, episode] = key.split("-").map(Number);
        return { url: `${s.url}/staffel-${season}/episode-${episode}`,
                 season, episode };
      });
    await window.liveActions.startDownload(episodes, s.title, lang);
    onClose();
  } catch (err) {
    alert("Download failed: " + err.message);
  } finally { setBusy(false); }
};

// Then on the Start download button:
<button onClick={handleStart} disabled={busy}>
  …
</button>
```

The same pattern applies to:
- Subscribe button → `liveActions.subscribe(...)`
- Preferences toggles → `liveActions.savePref(key, value)`
- Queue cancel → `liveActions.cancelDownload(id)`

`api.jsx` already exposes everything you'd need; `liveActions` is just a
convenience layer.

## What works on day one

- **Home page**: real popular grids per provider, real media stats, real
  continue-watching from `/api/watch-progress`.
- **Search**: typing in the search bar and hitting Enter fires `/api/search`
  and renders results.
- **Library**: lists real series + movies from `/api/files`.
- **Subscriptions**: real list from `/api/subscriptions`.
- **Preferences**: loads real values from `/api/preferences` (server
  hydration eliminates the FOUC).
- **Mobile**: same screens, separate layouts, auto-selected based on
  viewport + UA.

## What's still mock on day one

- The download modal's episode tree shows hardcoded "Frieren" episodes.
  Wiring it to `/api/episodes` is the most-important Phase 2 task — see
  the worked example above.
- The queue pill shows static "downloading 2 episodes" text. It should poll
  `/api/queue-status` every 1–2s when there's an active download.
- Write actions (Start download, Subscribe, save preference) are wired in
  `api.jsx` and `liveActions` but the button `onClick`s haven't been
  connected yet — by design, to keep this PR small. ~30 lines of edits
  total to finish; see "Adding a write action" above.

## Troubleshooting

**Blank screen, "useTweaks is not defined" in console**
You opened a prototype file instead of the production one. The deploy
bundle's `anyloader.html` does not depend on the Tweaks panel.

**Mock data badge "backend offline" stays on**
Open the network tab. Most likely the JSX is loading but `/api/popular-new`
returns 404. Check the Flask app is actually running.

**Layout looks zoomed weird**
The page renders a fixed 1440×900 canvas (or 390×844 on mobile) and scales
it to fit. This is intentional — every pixel is laid out as designed
regardless of viewport. If you want true fluid layout, that's a bigger
rewrite (the existing CSS-in-JS uses absolute sizes throughout).

**Fonts look wrong**
Geist and Geist Mono load from Google Fonts. If your machine is offline or
behind a firewall that blocks `fonts.googleapis.com`, install Geist locally
and add it to `static/anyloader/fonts/`, then update the `<link>` in
`anyloader.html`.

**Date pickers, file picker, etc. don't work**
None are implemented. Preference editing currently shows current values but
doesn't post them back yet. See Phase 2.

## File-by-file reference

| File | Purpose |
|------|---------|
| `shared.jsx`            | Design tokens, inline icons, mock data (`SAMPLE_TITLES`, `STATS`, etc.), `<MediaCover>` placeholder component |
| `api.jsx`               | `window.api` — thin fetch wrapper, one method per endpoint |
| `v3-editorial-hero.jsx` | Desktop home page (`V3HomePage`) + rows / hero / stats |
| `v3-screens.jsx`        | `V3Nav`, `V3SearchResults`, `V3DownloadModal`, queue pill |
| `v3-screens-2.jsx`      | `V3FileBrowser`, `V3Subscriptions`, `V3Preferences` (+ subsections) |
| `v-mobile.jsx`          | All three V1/V2/V3 mobile home pages (only V3 is used in the deploy template) |
| `v3-mobile-screens.jsx` | Mobile library / subs / prefs / search / download sheet |
| `v3-live.jsx`           | `LiveV3*` wrappers + `liveActions` write helpers |

## Adopting incrementally

You don't have to ship V3 to everyone at once. Recommended rollout:

1. **Week 1** — Ship `/v3` route. Old UI still at `/`. Use V3 internally,
   note issues.
2. **Week 2** — Wire write actions (Phase 2 list above). V3 becomes
   feature-complete.
3. **Week 3** — Swap `/` to V3. Keep old at `/legacy`.
4. **Week 4+** — Delete legacy templates and `app.js`/`style.css` once
   confident.

The legacy UI keeps working throughout — they don't share any code, so
breaking V3 can't break the old frontend.
