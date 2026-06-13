# AnyLoader Helper

The **AnyLoader Helper** is an optional, small companion app (Windows/macOS) that runs
on your own computer. It gives you a real, structured media library on your device —
with resumable, parallel downloads — even when you're using AnyLoader in
[Server Mode](../README.md#server-mode-api) from a remote browser.

> For the full technical design (architecture, API, security model), see
> [HELPER_CONCEPT.md](HELPER_CONCEPT.md).

---

## Table of Contents

- [Why use it?](#why-use-it)
- [Installation](#installation)
- [First run](#first-run)
- [Pairing](#pairing)
- [Choosing a library folder](#choosing-a-library-folder)
- [Downloading to your Helper library](#downloading-to-your-helper-library)
- [Tray menu](#tray-menu)
- [Updates](#updates)
- [Config & data locations](#config--data-locations)
- [Security & privacy](#security--privacy)
- [Troubleshooting](#troubleshooting)

---

## Why use it?

Without the Helper, downloads in Server Mode go through `/api/download-direct`: the
server downloads (and, for HLS, remuxes) the file and then streams it to your browser
for a manual save — capped by `DIRECT_DOWNLOAD_LIMIT` and a ~30 minute TTL, and landing
wherever your browser puts downloads.

With the Helper paired, AnyLoader instead hands the resolved direct media URL(s)
straight to the Helper, which downloads them **directly to your machine** — chunked,
resumable, and organized the same way Local Mode organizes `download_dir`:

```
<your library folder>/
├── Series/<Title>/S01E01.mp4 (+ cover.jpg, series.json)
└── Movies/<Title>.mp4 (+ cover)
```

The Helper never talks to the AnyLoader server directly — your browser tab resolves
links via the normal AnyLoader API, then hands them to the Helper running on
`127.0.0.1`.

---

## Installation

1. Open the AnyLoader web UI and go to the **Library** tab.
2. If the Helper isn't detected yet, you'll see a banner with a platform-specific
   download button (served from `/api/helper/manifest` / `/api/helper/releases/...`).
3. **Windows:** download and unzip, then run `AnyLoaderHelper.exe`.
   - It's an unsigned development build, so Windows SmartScreen may show a warning —
     choose **More info → Run anyway**.
4. **macOS:** a signed/notarized build may not be available yet for every release —
   check the manifest banner for a download. If unavailable, you'll need to build
   from source (see [HELPER_CONCEPT.md §13](HELPER_CONCEPT.md)).

The Helper binds **only to `127.0.0.1`** (never your network), on port `53211` by
default (falling back to `53212`–`53215` if that port is busy).

---

## First run

On first launch, a tray icon ("AnyLoader Helper") appears in your system tray /
menu bar. There's no window — everything is controlled from the tray menu and from
the AnyLoader web UI.

The Helper also registers itself to **start automatically at login** (can be toggled
off from the tray menu).

---

## Pairing

Pairing links one AnyLoader browser session (identified by its origin, e.g.
`https://your-anyloader.example` or `http://localhost:5000`) to your Helper, and
issues it a long-lived access token.

1. In the AnyLoader web UI, look for the **Helper** status pill (top right of the
   nav, and in the Library tab banner):
   - **grey** — Helper not detected on this machine.
   - **amber "Helper · Pair"** — Helper detected, not yet paired. Click it.
   - **green "Helper · <path>"** — paired, shows your library folder.
2. Clicking **Pair** sends a pairing request to the Helper and shows a spinner
   ("waiting for confirmation in the Helper's tray icon…").
3. A native **Allow / Deny** popup appears on your desktop:
   *"`<browser tab>` wants to connect to AnyLoader Helper. Origin: `<origin>`. Allow
   this client to access your library and downloads?"*
4. Click **Allow**. The browser receives an access token (stored in
   `localStorage`) and the status pill turns green.
   - **Deny** → the browser shows "Request rejected".
   - No response within **60 seconds** → "No response — check the Helper's tray
     icon and try again".

Each AnyLoader browser/origin you pair gets its own token. You can pair the same
Helper from multiple AnyLoader instances (e.g. a local dev server and your
production server) — each shows up separately under **Paired clients** in the tray.

---

## Choosing a library folder

You can pick the folder the Helper downloads into either:

- **From the tray menu** — "Change library folder…" opens a native folder picker.
- **From the AnyLoader web UI** — once paired, the Library tab banner shows your
  current path and a "Change folder" button (this also opens the native picker on
  your machine, since the Helper runs locally).

This can be done **before or after pairing** — the library endpoints are reachable
unauthenticated until the first client pairs.

The folder must be writable and isn't allowed to be a filesystem root or a system
directory (e.g. `C:\Windows`, `/System`, `/Applications`).

---

## Downloading to your Helper library

Once paired with a library folder configured:

1. Search and open an episode/movie as usual.
2. A **"Download to library (Helper)"** button appears alongside the normal download
   options.
3. AnyLoader resolves the direct media URL(s) (same hoster-failover logic as
   server-side downloads) and hands them to the Helper.
4. The Helper downloads the file with parallel chunked requests (resumable across
   restarts), writing into `Series/<Title>/S##E##.mp4` or `Movies/<Title>.mp4`,
   alongside a cover image and `series.json` sidecar.
5. Progress is shown in the same download queue UI as server-side downloads, tagged
   as a Helper download.

HLS (`.m3u8`) sources are remuxed to MP4 if `ffmpeg` is available on your `PATH`;
otherwise the Helper falls back to a direct MP4 candidate if one exists.

A library folder populated by the Helper is structurally identical to a Local Mode
`download_dir` — if you point AnyLoader's own file browser at the same folder, it
works unchanged.

---

## Tray menu

| Item | Description |
|---|---|
| Status | Shows the listen address/port and number of paired clients |
| Library: `<path>` | Click to open the library folder in Explorer/Finder |
| Change library folder… | Opens the native folder picker |
| Start at login | Toggle autostart |
| Paired clients | Lists each paired client (name + origin) with a **Revoke** action |
| Open logs/config folder | Opens the Helper's config/data directory |
| Check for updates… | Manually trigger an update check |
| Quit | Stops the Helper |

---

## Updates

The Helper checks for updates **on startup and every 6 hours**, plus on demand via
**"Check for updates…"** in the tray. Update manifests and binaries are served by
the *same AnyLoader server you last paired with*, via `/api/helper/manifest` and
`/api/helper/releases/<asset>` — no third-party update server is contacted.

Updates are verified (SHA-256 + Ed25519 signature) before being applied. The swap
happens atomically and the Helper restarts itself — running downloads survive the
restart (at most a brief, automatically-retried pause).

If the AnyLoader server's `api_version` increases (a breaking API change), the web UI
shows a toast asking you to reload the page.

---

## Config & data locations

The Helper stores its config and pairing tokens as JSON under your OS's per-user
config directory:

| OS | Path |
|---|---|
| Windows | `%LOCALAPPDATA%\AnyLoaderHelper\` |
| macOS | `~/Library/Application Support/AnyLoaderHelper/` |

Use **"Open logs/config folder"** in the tray menu to jump there directly. The
pairing tokens file only stores a hash of each token, never the raw value.

---

## Security & privacy

- The Helper's HTTP API binds **only to `127.0.0.1`** — it's never reachable from
  other devices on your network.
- `GET /api/v1/info` is the only endpoint reachable without a token, and returns no
  paths or sensitive data — just enough for the browser to detect "a Helper is
  running here".
- Every other endpoint requires both a valid bearer token **and** a matching
  `Origin` header, checked server-side (defense against malicious sites and DNS
  rebinding).
- A pairing request **always** requires an explicit "Allow" click in the native tray
  popup — a malicious website cannot obtain a token silently. Repeated pairing
  requests are rate-limited (10/minute) to prevent popup spam.
- You can revoke any paired client at any time from the tray's "Paired clients" menu.

---

## Troubleshooting

**Helper status pill stays grey ("Helper not detected")**
- Make sure the Helper is running (check your tray/menu bar).
- The browser probes `127.0.0.1:53211` and `53212`–`53215`. If you're running the
  Helper on a different machine than your browser, detection will never succeed —
  the Helper must run on the *same device* as the browser.
- Browser extensions that block localhost requests can interfere with detection.

**Pairing times out / no popup appears**
- The Allow/Deny popup is a native OS dialog — it may appear behind other windows or
  on a different virtual desktop/monitor.
- Try again; pairing requests are rate-limited to 10/minute.

**Windows SmartScreen warning on install**
- Expected for unsigned development builds — choose "More info → Run anyway".
  Authenticode signing is planned but not yet in place.

**"Library: not configured" / can't pick a folder**
- Pick a writable, non-system folder (not a drive root, `C:\Windows`, `/System`,
  `/Applications`, etc.).

**Downloads stuck/paused after a Helper update**
- This should self-resolve within a few seconds (the Helper restarts and resumes
  `.part` downloads automatically). If a download stays stuck, cancel and re-queue it.
