# Technisches Gesamtkonzept: AnyLoader Helper (lokaler Companion-Dienst)

## Kontext

AnyLoader bietet im **Local Mode** (Flask läuft lokal beim Nutzer) bereits Vorteile, die im **Server Mode** (`--serv`, Remote-Zugriff per Browser) bewusst fehlen:

- Der "Library"/Files-Tab (`LiveV3FileBrowser`, siehe `web/templates/anyloader.html:172,187,193`) browst die Server-Festplatte und ist deshalb im Server Mode **ausgeblendet** — bei Remote-Zugriff wäre das Browsen der Server-Festplatte ein Sicherheitsproblem für andere Nutzer.
- Downloads landen lokal direkt strukturiert nach `Series/<Titel>/S01E01.mp4` bzw. `Movies/<Titel>.mp4` inkl. Cover/`series.json` (`core/download_manager.py:775-828`, `_make_dest_path`/`_sanitize_path_component`).
- Im Server Mode läuft Download stattdessen über `/api/download-direct` (server-seitiges Staging + Remux) → `/api/download-direct/fetch/<id>` (Stream zum Browser, capped via `DIRECT_DOWNLOAD_LIMIT`, ~30 Min TTL) — der Browser bestimmt den Speicherort, keine Bibliotheksstruktur.

**Ziel des Helpers:** Remote-Nutzern via optionalem lokalen Companion-Dienst dieselbe Funktionalität geben — eine echte, strukturierte Library auf dem eigenen Gerät, befüllt durch direkte, resumable Downloads, ohne den Umweg über server-seitiges Staging. Ohne Helper bleibt alles wie bisher (`direct_download`).

**Tech-Entscheidungen (vom Nutzer bestätigt):**
- Sprache/Runtime: **Go**, statisches Binary pro Plattform (Windows/macOS)
- Pairing/Auth: **Tray-Allow/Deny-Bestätigung** (kein Code) → langlebiger Bearer-Token
- UI: **Tray-Icon mit Minimal-Menü** (Status, Library-Pfad, Pairing-Anfragen, Logs, Updates, Quit)

**Referenz-Deployment:** Die produktive Server-Mode-Instanz läuft unter `https://anyloader.gamingduces.de/` — dient in den Beispiel-Abläufen (§15) als konkreter "Remote AnyLoader Server".

---

## 1. Technologieauswahl

| Bereich | Wahl | Begründung |
|---|---|---|
| HTTP-Router | `net/http` + `chi` (`go-chi/chi/v5`) | Kleine API (~12 Endpunkte unter `/api/v1/`), aber Versionierung/Middleware (CORS, Auth, Origin-Check, Logging) profitieren von Routing-Gruppen. Idiomatisch zu stdlib, minimaler Footprint — kein gin/echo nötig. |
| WebSocket | `github.com/coder/websocket` (ex-nhooyr) | Schlank, kontext-basiert, aktiv gepflegt, sichere parallele Writes — für `/api/v1/downloads/ws`. |
| System-Tray | `fyne.io/systray` | Pure-Go-Fork von `getlantern/systray` mit aktuelleren Fixes (u.a. macOS Ventura+ Menübar-Regressionen). Kein vollständiges GUI-Framework nötig. |
| Autostart Windows | `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` via `golang.org/x/sys/windows/registry` | Pro Nutzer, kein Admin nötig, einfach reversibel — kein Scheduled Task/Service (Service = Admin-Install + Auto-Restart, kollidiert mit "Quit"). |
| Autostart macOS | Per-User LaunchAgent-Plist (`~/Library/LaunchAgents/com.anyloader.helper.plist`), `RunAtLoad=true`, `KeepAlive=false` | Standardkonform, kein Admin nötig, `KeepAlive=false` respektiert manuelles Quit. |
| Self-Update | Custom (kein Framework) — Manifest-JSON + SHA-256 + Ed25519-Signatur, stdlib `crypto/ed25519` | Atomarer Swap (Windows: laufendes .exe nicht überschreibbar; macOS: Bundle/Binary-Swap) ist plattformspezifisch genug, dass eine fokussierte ~150-LOC-Implementierung leichter zu auditieren ist als generische Libraries anzupassen. |
| Config/Token-Storage | JSON via `os.UserConfigDir()`: Windows `%LOCALAPPDATA%\AnyLoaderHelper\`, macOS `~/Library/Application Support/AnyLoaderHelper/`. Tokens-Datei `0600`. | Menschenlesbar, analog zu AnyLoaders eigenem `data/*.json`-Konzept. |
| Logging | `log/slog` + eigener `internal/logging`-Writer (Rotation) | Strukturiert; ein ~80-LOC size-capped Writer (statt `lumberjack`) schreibt nach `helper.log` (max. 5 MB, ein Backup `helper.log.1` → ~10 MB Gesamt), parallel zu stderr. |
| Folder-Picker | `github.com/sqweek/dialog` (`dialog.Directory().Browse()`) | Eine API für nativen Explorer- bzw. Finder-Dialog auf beiden Plattformen. |

---

## 2. Plattformstrategie

| Aspekt | Windows | macOS |
|---|---|---|
| Installationsort | `%LOCALAPPDATA%\AnyLoaderHelper\AnyLoaderHelper.exe` (per-user) | `/Applications/AnyLoader Helper.app` oder `~/Applications/` |
| Autostart | Registry-Run-Key (s.o.) | LaunchAgent-Plist (s.o.) |
| Folder-Picker | `IFileDialog` via `sqweek/dialog` | `NSOpenPanel` via `sqweek/dialog` (cgo/Cocoa) |
| Signierung | Authenticode empfohlen (SmartScreen-Reputation), nicht blockierend, aber Build-Pipeline sollte einen `signtool`-Schritt vorsehen | **Notarisierung de facto Pflicht** — unsignierte/nicht-notarisierte Apps werden seit macOS 10.15+ von Gatekeeper komplett blockiert ("kann nicht geöffnet werden"), nicht nur gewarnt. Erfordert Apple Developer ID, `codesign --deep --sign`, `xcrun notarytool submit` + `stapler`. |
| TCC/Berechtigungen | Keine — normale Datei-I/O unter Nutzerprofil | Bei Library-Ordner unter `~/Desktop`/`~/Documents`/`~/Downloads` greift TCC auch bei notarisierten (nicht-sandboxed) Apps. Helper fragt lazy (beim ersten Zugriff) an; bei `EPERM` klare Tray-Meldung mit Verweis auf Systemeinstellungen → Datenschutz → Dateien und Ordner. |

---

## 3. Gesamtarchitektur

Drei unabhängige Teilnehmer — **der Browser orchestriert**, der Helper kennt den AnyLoader-Server nie direkt:

```
┌────────────────────────────┐        ┌──────────────────────────────────┐
│  AnyLoader Server (Flask)    │        │  Nutzers lokaler Rechner            │
│  lokal ODER remote, --serv    │        │                                     │
│                               │ HTTPS  │  ┌──────────────────────────┐     │
│  /api/search                  │◄───────┼──┤  Browser-Tab (V3 SPA)      │     │
│  /api/episodes                │◄───────┼──┤                            │     │
│  /api/download-direct/...      │◄───────┼──┤  fetch() ──┐   fetch() ──┐│     │
└────────────────────────────┘        │  └────────────┼──────────┼┘     │
                                         │               │          │      │
                                         │          HTTP (127.0.0.1)       │
                                         │               │          │      │
                                         │  ┌────────────▼──────────▼┐     │
                                         │  │  AnyLoader Helper        │     │
                                         │  │  127.0.0.1:53211 (Go,    │     │
                                         │  │  Tray-Icon)              │     │
                                         │  └────────────┬─────────────┘     │
                                         │               │ schreibt           │
                                         │  ┌────────────▼─────────────┐     │
                                         │  │  Library-Ordner            │    │
                                         │  │  D:\Library\Series\...      │   │
                                         │  │  D:\Library\Movies\...      │   │
                                         │  └───────────────────────────┘    │
                                         └────────────────────────────────────┘
```

**Invariante:** Der Helper macht **keine** Outbound-Calls zum AnyLoader-Server. Browser-Flow:
1. Browser ruft AnyLoader-Server zum Auflösen (Hoster-URL → direkte Medien-URL) — bestehende Such-/Extractor-Logik, unverändert.
2. Browser ruft `POST /api/v1/downloads` am lokalen Helper mit den aufgelösten URLs/Headern/Metadaten.
3. Browser pollt/abonniert Fortschritt vom Helper — unabhängig von der Server-Queue.

Funktioniert identisch egal ob AnyLoader lokal (`localhost:5000`, Local Mode) oder remote (`https://meine-domain.tld`, Server Mode) läuft — für den Browser ist der Helper einfach "ein weiteres Fetch-Ziel auf 127.0.0.1".

**Ausnahme von der Invarianz — Update-Check (siehe §9):** Der Helper-Updater macht als einzige bewusste Ausnahme periodische HTTPS-Calls an den AnyLoader-Server, von dem aus zuletzt erfolgreich gepairt wurde (`GET <paired-origin>/api/helper/manifest` + `/api/helper/releases/<asset>`). Dieser Origin ist bereits durch den Pairing-Vorgang als vertrauenswürdig markiert (§5/§10), daher kein neues Vertrauensproblem — der Helper "kennt" lediglich diese eine, vom Nutzer bestätigte Domain, keine generische AnyLoader-API-Logik. Für Local-Mode-Nutzer ist `http://localhost:<port>`/`http://127.0.0.1:<port>` als `update_source_origin` gleichwertig zu HTTPS-Origins zulässig (§5/§9).

---

## 4. Aufbau des Helpers

```
internal/
├── server/     HTTP/WS-Server, Routing, Middleware (CORS, Auth, Origin-Check, Recover, slog)
├── auth/        Pairing (Trust-Request → Tray-Allow/Deny, 60s-Timeout) + Token-Ausstellung/-Validierung/-Revocation
├── library/     Library-Root-Config (get/set/validate), Browse (Series/Movies-Listing), Pfad-Sanitizing
├── downloads/    Queue, Worker-Pool, chunked/resumable Download, Progress-Event-Bus, Pfadaufbau
├── updater/      Manifest-Check, Checksum/Signatur, atomarer Swap+Restart, Rollback
├── tray/         systray-Menü, Pairing-Allow/Deny-Popup, Folder-Picker-Trigger
├── config/       Config-Datei laden/speichern (JSON), OS-Pfade
└── platform/     OS-spezifisch: Autostart, "Im Explorer/Finder öffnen", Single-Instance-Lock
cmd/anyloader-helper/main.go   Einstiegspunkt (Flags: --background, --debug, --port, --post-update-check)
```

```
                 ┌─────────────┐
                 │   main.go    │
                 └──────┬───────┘
        ┌───────────────┼────────────────┬───────────────┐
        ▼                ▼                 ▼               ▼
   ┌─────────┐     ┌──────────┐     ┌────────────┐   ┌──────────┐
   │  config  │◄────┤  server   │────►│   auth      │   │   tray    │
   └─────────┘     │ (chi)     │     │ (pairing,   │◄──┤ (systray) │
                     │           │     │  tokens)    │   └────┬─────┘
        ┌────────────┤           ├────►│             │        │ Pairing-Anfrage,
        ▼            │           │     └────────────┘        │ Library-Pfad,
   ┌─────────┐       │           │     ┌────────────┐        │ "Ordner ändern"
   │ library  │◄──────┤           ├────►│  downloads  │◄───────┘
   │ manager  │       │           │     │ (Queue +    │
   └─────────┘       │           │     │  Workers)   │
                       │           │     └─────┬──────┘
                       │           │           │ schreibt
                       │           │           ▼
                       │           │     [Library-Ordner]
                       └───────────┴────►┌────────────┐
                                           │  updater    │ (Ticker 6h + "Jetzt prüfen")
                                           └────────────┘
```

---

## 5. API-Konzept (`/api/v1/`, bindet **nur** an `127.0.0.1`)

**Auth & Fehler-Envelope:** `Authorization: Bearer <token>` auf allen Endpunkten außer `GET /api/v1/info` und `POST /api/v1/pair`. Fehler:
```json
{ "error": { "code": "unauthorized", "message": "Invalid or expired token" } }
```
Codes: `unauthorized`, `forbidden_origin`, `invalid_request`, `not_found`, `conflict`, `internal_error`, `pairing_rejected`, `pairing_timeout`.

### `GET /api/v1/info` — keine Auth, CORS offen, keine sensiblen Daten
```json
{
  "api_version": 1,
  "helper_version": "0.3.2",
  "platform": "windows",
  "library_configured": true,
  "paired": true,
  "capabilities": ["downloads", "library"]
}
```
Dies ist der reine Detection-Endpunkt — bewusst auth-frei, damit Erkennung ohne Setup funktioniert, liefert aber keine Pfade/Token-Infos.

### `POST /api/v1/pair`
Request: `{ "origin": "https://anyloader.gamingduces.de", "client_name": "AnyLoader Web (Chrome)" }`
Response (Allow): `{ "token": "alh_<64hex>", "expires_at": null, "client_id": "c_3a1b" }`
- **Kein Code:** Der Request löst sofort ein **Tray-Popup** aus: *"AnyLoader-Instanz unter `<origin>` möchte sich verbinden — Erlauben / Ablehnen?"*.
- Der HTTP-Request **blockiert** (Long-Poll, max. 60s), bis der Nutzer im Tray reagiert:
  - **Erlauben** → `200` mit Token; `origin` wird im Token-Eintrag persistiert → CORS-/Origin-Allowlist pro Token. Persistiert wird nur `sha256(token)` in `tokens.json`.
  - **Ablehnen** → `403 { "error": { "code": "pairing_rejected", ... } }`.
  - **Timeout** (60s ohne Reaktion) → `408 { "error": { "code": "pairing_timeout", ... } }` — SPA zeigt "Keine Reaktion — Tray-Icon prüfen und erneut versuchen".
- `origin` muss `https://...` sein **oder** `http://` mit einem Loopback-/Private-/Link-Local-Host (`localhost`, `127.0.0.1`, `::1`, `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `169.254.0.0/16`, `fe80::/10`) oder einem `.local`-mDNS-Namen (Local-Mode + self-hosted-im-LAN-ohne-TLS); andere Origins (insb. öffentliche Hosts über `http://`) → `400 invalid_request`, ohne Tray-Popup. Das Tray-Allow/Deny bleibt das eigentliche Sicherheitsgate — diese Prüfung grenzt nur ein, welche Origins das Popup überhaupt auslösen dürfen.
- Rate-Limit (10/Min) verhindert Popup-Flooding durch wiederholte Requests.

### `GET /api/v1/library` (Auth)
```json
{ "configured": true, "path": "D:\\Library", "free_bytes": 128849018880, "writable": true }
```

### `POST /api/v1/library` (Auth) — Pfad direkt setzen
Request: `{ "path": "D:\\Library" }` → gleiche Antwort wie GET, oder `invalid_request` bei Schreibtest-Fehler/Systemverzeichnis/Root.

### `POST /api/v1/library/pick` (Auth, kein Body)
Öffnet **lokal auf dem Helper-Rechner** den nativen Ordner-Dialog (Timeout 120s), setzt/liefert Library wie oben. Abbruch → `{"error":{"code":"conflict","message":"Selection cancelled"}}`.
> Begründung: Ein Browser-`fetch` kann keinen nativen Dialog auf dem Nutzergerät öffnen — der Helper tut dies lokal.

### `GET /api/v1/library/browse?type=series|movies` (Auth)
Liefert vorhandene Einträge (für "schon vorhanden?"-Check), Shape analog zu AnyLoaders `/api/files`:
```json
{
  "series": [{ "name": "Frieren", "path": "Series/Frieren", "video_count": 12, "size": 5400000000, "modified": "...", "series_url": "...", "site": "..." }],
  "movies": [{ "name": "Movie Title", "path": "Movies/Movie Title.mp4", "size": 2100000000, "modified": "..." }]
}
```
Liest `series.json`-Sidecars wie AnyLoaders File-Browser.

### `GET /api/v1/library/cover?path=...&token=...` (Auth, `?token=` als Fallback für `<img src>`)
Liefert eine `cover.jpg`/`poster`-Datei, referenziert über `cover` aus `SeriesEntry`/`MovieEntry`. `path` ist relativ zur Library-Root, wird via `SafeJoin` aufgelöst und auf bekannte Bild-Endungen beschränkt (kann also nicht zum Ausliefern beliebiger Library-Dateien missbraucht werden). `<img>`-Requests können keinen `Authorization`-Header setzen, daher trägt das Token hier `?token=`.

### `GET /api/v1/library/files?path=<series-relative-path>` (Auth)
Listet die Video-Dateien unter einem Serien-Ordner aus `library/browse` (rekursiv, gefiltert auf bekannte Video-Endungen), damit die SPA bereits heruntergeladene Episoden erkennen kann (siehe `docs/PLAN_local_playback.md`):
```json
{ "files": [{ "name": "S01E01.mp4", "path": "Series/Frieren/Season 01/S01E01.mp4", "size": 350000000 }] }
```
`path` ist relativ zur Library-Root und wird via `SafeJoin` aufgelöst; `400 invalid_request` bei fehlendem/ungültigem `path`.

### `GET /api/v1/library/stream?path=<file-relative-path>&token=...` (Auth, `?token=` als Fallback für `<video src>`)
Liefert eine Video-Datei aus der Library für In-App-Wiedergabe (`<video src>`). `path` ist relativ zur Library-Root, wird via `SafeJoin` aufgelöst und auf bekannte Video-Endungen beschränkt (analog `/library/cover`, aber für Videos). Genau wie `/library/cover` trägt das Token hier `?token=`, da `<video>` keinen `Authorization`-Header setzen kann. Implementiert via `http.ServeFile`/`http.ServeContent`, die Range-Requests nativ unterstützen — Seeking funktioniert wie bei AnyLoaders `/api/files/stream`.

### `POST /api/v1/downloads` (Auth) — Enqueue
Request:
```json
{
  "title": "Frieren", "season": 1, "episode": 12, "kind": "series",
  "candidates": [
    { "url": "https://cdn.example.com/ep12.mp4", "headers": { "User-Agent": "Mozilla/5.0 ..." } },
    { "url": "https://cdn2.example.com/ep12.m3u8", "headers": {} }
  ],
  "cover": "https://image.tmdb.org/.../w500.jpg",
  "series_url": "https://aniworld.to/anime/stream/frieren",
  "site": "aniworld", "chunks": 8
}
```
Response: `{ "id": "dl_7f3a2c1d" }`
- Zielpfad via portierter `_make_dest_path`/`_sanitize_path_component`-Logik.
- Kandidaten werden in Reihenfolge versucht (Hoster-Failover wie im bestehenden Download-Manager).
- `.m3u8`-Kandidaten nutzen ffmpeg-Remux nur falls `internal/downloads.FindFFmpeg` ein ffmpeg findet (→ `capabilities: ["hls"]` in `/api/v1/info`, ausgewertet beim Start), sonst Überspringen zugunsten direkter MP4-Kandidaten. `FindFFmpeg` prüft zuerst ein neben dem Helper-Binary gebündeltes `ffmpeg`/`ffmpeg.exe` (siehe §13: Windows amd64/arm64 via BtbN LGPL-Static-Build, macOS via Homebrew+dylibbundler, Apple-Silicon-only — auf Intel-Macs schlägt der Sanity-Check `ffmpeg -version` fehl und es wird auf `PATH` zurückgefallen), dann `PATH`. Findet sich gar kein ffmpeg, versucht `internal/downloads.InstallFFmpeg` als letzten Ausweg einen Install via `winget install Gyan.FFmpeg` (Windows) bzw. `brew install ffmpeg` (macOS, nur falls Homebrew bereits vorhanden ist) — höchstens einmal pro Prozesslauf.

### `GET /api/v1/downloads` (Auth) — Liste/Status
```json
{
  "active": [{ "id": "dl_7f3a2c1d", "title": "Frieren", "episode": "S01E12", "status": "downloading", "progress": 0.42, "speed_bps": 5400000, "eta_seconds": 120, "size_bytes": 1200000000 }],
  "completed": [{ "id": "dl_aa11bb", "title": "Movie Title", "status": "completed", "file_path": "Movies/Movie Title.mp4" }]
}
```
Shape spiegelt bewusst `/api/queue-status` (`active`/`completed`), damit `_normalizeQueueItem` aus `v3-live.jsx` minimal angepasst werden kann.

### `POST /api/v1/downloads/{id}/cancel` (Auth) → `{ "ok": true }`

### `WS /api/v1/downloads/ws` (Auth via `?token=` Query-Param, da Browser-WS keine Custom-Header setzen)
Push-Frames:
```json
{ "type": "progress", "id": "dl_7f3a2c1d", "progress": 0.43, "speed_bps": 5500000, "eta_seconds": 118 }
{ "type": "status", "id": "dl_7f3a2c1d", "status": "completed", "file_path": "Series/Frieren/S01E12.mp4" }
```
Fallback bei WS-Fehler: Polling `GET /api/v1/downloads` alle 1-2s (analog `_startQueuePoll`).

### `GET /api/v1/log` (Auth) — `helper.log`
Liefert den aktuellen Inhalt von `helper.log` (`internal/logging/logfile.go`, größenbegrenzt auf `DefaultMaxBytes` = 5 MiB) als `text/plain`, oder `404 not_found` falls noch keine Datei existiert. Wird von der SPA periodisch (alle 10 Minuten, `HELPER_LOG_UPLOAD_INTERVAL_MS` in `helper.jsx`) abgerufen und per `POST /api/helper/log` an den AnyLoader-Server weitergeleitet, der die Datei unter dem Datenverzeichnis des eingeloggten Nutzers ablegt (`_helper_log_path` in `core/routes.py`, Server-Mode: `data/users/<username>/helper.log`, Single-User: `data/helper.log`) — für Support/Debugging, falls der Helper auf einem entfernten Gerät ohne direkten Zugriff läuft.

### `GET /api/v1/progress` (Auth) — lokaler Wiedergabe-Fortschritt
Liefert den vollständigen lokalen Fortschritts-Store des Helpers (`internal/progress`, persistiert als `progress.json` im Helper-Konfigverzeichnis):
```json
{ "progress": { "helper:Series/Frieren/S01E12.mp4": { "current_time": 612.4, "duration": 1430, "percentage": 42.8, "last_watched": 1735689600 } } }
```
Schlüssel/Feldnamen sind exakt dieselben wie im AnyLoader-Server-seitigen `watch_progress.json` (`current_time`/`duration`/`percentage`/`last_watched` als Unix-Timestamp in Sekunden) — absichtlich, damit die SPA beide Stores ohne Übersetzung abgleichen kann (siehe §8 unten).

### `POST /api/v1/progress` (Auth) — Eintrag setzen
Body: `{ "key": "helper:...", "current_time": 612.4, "duration": 1430, "percentage": 42.8, "last_watched": 1735689600 }`. Überschreibt den Eintrag für `key` unconditional — die Entscheidung, ob ein eingehender Eintrag tatsächlich neuer ist als der gespeicherte, trifft die aufrufende SPA (siehe `_reconcileHelperProgress` in `helper.jsx`), nicht der Helper selbst. `key` fehlend → `400 invalid_request`.

### CORS-Policy
- `GET /api/v1/info`: `Access-Control-Allow-Origin: *`, keine Credentials, keine sensiblen Daten.
- Alle anderen Endpunkte: `Access-Control-Allow-Origin` reflektiert Request-Origin **nur** wenn in der beim Pairing gespeicherten Allowlist des Tokens. `Access-Control-Allow-Credentials: false` (Bearer-Token, keine Cookies → kein CSRF-Cookie-Problem).
- CORS-Preflight (`OPTIONS`) trägt nie den `Authorization`-Header (Browser senden bei Preflights nur `Access-Control-Request-Method`/`-Headers`). Für `OPTIONS` wird `Access-Control-Allow-Origin` daher reflektiert, wenn der Origin zu **irgendeinem** gepaarten Client gehört (`TokenStore.HasOrigin`); der eigentliche Request danach durchläuft weiterhin `authMiddleware` mit dem strikten Token↔Origin-Abgleich.
- Zusätzlich: server-seitige Origin-Validierung bei jedem mutierenden Request gegen den beim Pairing gespeicherten Origin (Defense-in-Depth gegen DNS-Rebinding, siehe §10).

---

## 6. Erkennung durch die Webanwendung

**Strategie:** Fester Default-Port `53211` + kleiner Fallback-Scan-Bereich `53212-53215` (5 Ports), falls der Helper wegen Portkonflikt auf einen Alternativport ausgewichen ist.

1. SPA probiert zuerst `http://127.0.0.1:53211/api/v1/info` (Timeout ~800ms).
2. Bei Fehlschlag: parallele Probes auf `53212-53215`, erster Erfolg gewinnt.
3. Gefundenen Port in `localStorage` (`al_helper_port`) cachen, künftige Loads starten direkt dort; periodisches Re-Probe von `53211` im Hintergrund.

Cache-Shape:
```js
{ available: true, port: 53211, info: {...}, checkedAt: 1234567890 }
```
Re-Probe alle 30s solange Helper-relevante UI sichtbar ist (Pattern wie `_startQueuePoll`: `setInterval` + Cancel-Flag + `console.warn`).

**Mixed-Content (HTTPS-Seite → HTTP localhost):** `127.0.0.1`/`localhost` gelten in aktuellen Browsern als "potentially trustworthy origin" — kein Mixed-Content-Block. Zu beachten: Chromes **Private Network Access (PNA)** könnte künftig einen Preflight mit `Access-Control-Request-Private-Network: true` erfordern → Helper beantwortet diesen proaktiv mit `Access-Control-Allow-Private-Network: true` für `/api/v1/info`. Plain HTTP auf localhost ist die empfohlene Lösung (Self-signed-HTTPS würde eigene Zertifikatswarnungen erzeugen — schlechtere UX).

---

## 7. Library-Konzept & Ordnerverwaltung

**Config-Datei** (`config.json`):
```json
{
  "library_path": "D:\\Library",
  "port": 53211,
  "autostart_enabled": true,
  "first_run_complete": true,
  "update_channel": "stable"
}
```

**Logging:** Im selben Verzeichnis liegt `helper.log` (zusätzlich zu stderr) — strukturierte `slog`-Ausgabe inkl. Download-/ffmpeg-Fehlern (siehe §8). Size-capped via `internal/logging`: rotiert bei 5 MB nach `helper.log.1` (1 Backup, ~10 MB Gesamt), damit das Log nicht unbegrenzt wächst. Auf Windows (`-H=windowsgui`, kein Konsolenfenster) ist diese Datei die einzige Möglichkeit, Fehler wie fehlschlagende ffmpeg-Remuxe zu diagnostizieren.

**UX:**
- Tray-Menü zeigt aktuellen Pfad (Klick → öffnet im Explorer/Finder) + "Ordner ändern…" (öffnet nativen Dialog, gleicher Codepfad wie `/api/v1/library/pick`).
- Browser-seitig (oben rechts, "[Library auswählen]"): zeigt aktuellen Pfad via `GET /api/v1/library`, Button "Auf diesem Gerät auswählen" → `POST /api/v1/library/pick` (sinnvoll, da Browser und Helper auf demselben Rechner laufen — der Dialog öffnet sich immer auf dem Gerät des Nutzers, korrekt).

**Validierung** (bei `POST /api/v1/library` und `/pick`):
- Pfad existiert oder ist erstellbar (`os.MkdirAll`).
- Schreibtest (temp-Datei anlegen+löschen).
- Kein Filesystem-Root (`C:\`, `D:\`, `/`) und keine Denylist-Systemverzeichnisse (`C:\Windows`, `/System`, `/Applications`, ...) via Prefix-Match auf aufgelösten Pfad.
- `Series/`/`Movies/` werden NICHT vorab angelegt — lazy bei erstem Download (analog `mkdir(parents=True, exist_ok=True)` in `_make_dest_path`).

**Mapping auf AnyLoader-Konvention** — direkter Go-Port von `core/download_manager.py:536-828`:
- `_sanitize_path_component` → `library.SanitizePathComponent(string) string` (gleiche Regex: ungültige Zeichen, Steuerzeichen, trailing dots/spaces, reservierte Windows-Namen `CON`/`PRN`/`AUX`/`NUL`/`COM1-9`/`LPT1-9`).
- Serien: `{library_path}/Series/{sanitized_title}/S{season:02d}E{episode:02d}.mp4` + einmalig `cover.jpg`/`series.json` (`{"title":..., "series_url":..., "site":...}`).
- Filme: `{library_path}/Movies/{sanitized_title}.mp4` + Sibling-Cover.
- → Eine vom Helper befüllte Library ist strukturell identisch zu einem AnyLoader-Local-Mode-`download_dir`. Zeigt der Nutzer später AnyLoaders `download_dir`-Preference auf denselben Ordner, funktionieren `/api/files`/`LiveV3FileBrowser` unverändert.

---

## 8. Download- & Synchronisationskonzept

1. SPA löst Episode → Kandidaten-URLs/Header über `/api/helper/resolve` auf (Server-Endpunkt). Für `.m3u8`-Kandidaten hängt der Server zusätzlich zwei Fallback-Kandidaten an:
   - `<server>/api/helper/stream-proxy?url=<direct_url>&exp=<unix_ts>&sig=<hmac>` (6h gültig, HMAC-signiert mit `data/.helper_proxy_key`, kein Login erforderlich). Hintergrund: manche HLS-CDNs (z.B. `cloudwindow-route.com`) binden signierte Playlist-/Segment-URLs an die IP/ASN des Resolvers — da `/api/helper/resolve` serverseitig läuft, der Helper aber vom Client-Gerät lädt, schlägt der direkte Kandidat mit `403` fehl. Der Proxy-Kandidat routet die Anfrage (inkl. rekursiv umgeschriebener Playlist via `_rewrite_m3u8`) zurück über den Server und greift dadurch über dessen Adresse zu.
     `_rewrite_m3u8` markiert dabei jede nicht-`.m3u8`-URL (Segmente, `#EXT-X-KEY`/`#EXT-X-MAP`-URIs) mit `&_seg=1`; `/api/helper/stream-proxy` relayed solche Requests über `_proxy_segment` byte-identisch (kein Range-Emulation/Slicing — `_emulate_range_response` ist nur für direkte MP4/Seek-Requests). Der Helper startet sein ffmpeg für `.m3u8`-Kandidaten zusätzlich mit `ffmpegHLSStabilityArgs()` (`-seekable 0` + `-reconnect*`/`-rw_timeout`, Pendant zu `ffmpeg_hls_stability_args` in `core/download_manager.py`), sodass Segmente nie per Range nachgefordert werden und ein Segment bei TLS-/Netzwerkfehlern (z.B. "tls: bad record MAC", SChannel `0x80090330`) einfach komplett neu geladen wird statt den mpegts/AAC-Stream zu korrumpieren.
   - `<server>/api/helper/stream-remux?url=<base64(direct_url)>&exp=<unix_ts>&sig=<hmac>` (gleiche Signatur/TTL wie oben). Hintergrund: manche CDNs signieren Varianten-Playlists separat vom Master und lehnen unabhängige Re-Fetches der Varianten auch von der Resolver-IP/ASN ab — `/api/helper/stream-proxy` kann dann zwar den Master, aber keine Varianten laden (`parse_playlist error`/`Empty segment` im Helper-Log). Dieser Endpunkt lässt stattdessen ffmpeg serverseitig den kompletten Stream (Master + Varianten + Segmente "as is") laden und remuxt ihn on-the-fly zu MP4 (`-c copy`, fragmentiertes MP4 via `pipe:1`). Die Ziel-URL ist base64-kodiert, damit der Kandidat kein `.m3u8` enthält — der Helper lädt ihn dadurch als normale Datei (`downloadStream`/`downloadRanged`), nicht als HLS-Kandidat via lokalem ffmpeg.
     Da `-movflags empty_moov` den mp4-Header bereits vor dem ersten `-i`-Read schreibt, würde ein sofort fehlschlagendes ffmpeg (z.B. dasselbe `403` wie bei stream-proxy) trotzdem ein paar KB Header auf `pipe:1` schreiben. `_probe_remux_stdout` puffert deshalb die ersten `_HELPER_REMUX_PROBE_BYTES` (64 KB) von `stdout`, bevor der `200`-Response committed wird — endet ffmpeg vorher mit Exit-Code != 0, antwortet der Endpoint mit `502` statt einer 200-Antwort mit nur dem leeren mp4-Header (sonst speichert der Helper diesen Stub als "completed" Datei mit ~4 KB).
   
   Hoster-Failover (Schritt 4) probiert die Kandidaten in der Reihenfolge direkt → Proxy → Remux und fällt erst bei Fehler auf den jeweils nächsten zurück.
2. SPA → `POST /api/v1/downloads` mit `candidates` + Metadaten.
3. Helper berechnet Zielpfad (§7), prüft auf existierende, nicht-`.part`-Datei am Zielpfad → bei Treffer `409 conflict` mit `existing_path`, außer `"overwrite": true`.
4. Worker-Pool (Goroutines, konfigurierbare `chunks`):
   - `HEAD` auf ersten Kandidaten → `Content-Length`/`Accept-Ranges` prüfen.
   - Range-Support + `chunks > 1`: paralleler Chunk-Download in vorab via `Truncate` allokierte `.part`-Datei, jeder Worker `WriteAt` auf disjunkten Offsets (analog `_download_parallel`).
   - Sonst: sequenzieller Stream (analog `_download_simple`).
   - Kandidaten-Fehler (non-2xx/Timeout/Range-Mismatch) → nächster Kandidat (Hoster-Failover wie bestehend).
5. **Resumability:** `.part` + Sidecar `.part.json` (`{url, total_bytes, chunk_ranges, etag_or_last_modified}`). Bei Neustart: re-`HEAD` → bei ETag/Last-Modified-Match werden offene Chunk-Ranges per `Range`-Header fortgesetzt; bei Mismatch wird `.part` verworfen und neu gestartet.
6. Fortschritt: debounced (~250ms) an Aggregator → WS-Push + `GET /api/v1/downloads`-Snapshot.
7. Abschluss: atomares `os.Rename` `.part` → Zieldatei (Library-Root und Temp-Pfad müssen auf demselben Filesystem liegen → Helper validiert das bei Config-Zeit). Cover/`series.json` werden geschrieben falls noch nicht vorhanden (Cover via einfachem `http.Get` der mitgegebenen `cover`-URL — kein TMDB im Helper).
8. Orphan-Cleanup beim Start (analog `cleanup_orphaned_temp_files`): nur `.part`/`.part.json` ohne zugehörige Queue-Entry UND älter als z.B. 7 Tage werden gelöscht (Resume nach langer Downtime bleibt möglich).

**Duplicate-Detection:** `GET /api/v1/library/browse?type=series` liefert vorhandene Ordner/Episoden → SPA kann vor Anzeige des Download-Buttons "Bereits in Library"-Badge zeigen.

**Lokale Wiedergabe bereits vorhandener Dateien (siehe `docs/PLAN_local_playback.md`):** Beim Öffnen eines Eintrags in der Library matcht die SPA die Serie/den Film gegen `library/browse` (`series_url`-Match, sonst normalisierter Titel-Vergleich), holt für Serien-Treffer per `GET /api/v1/library/files?path=...` die vorhandenen Episodendateien und mappt sie via `S\d+E\d+`-Regex auf `S{2}E{2}`-Keys. Episoden/Filme mit Treffer zeigen das "ON DISK"-Badge und ein Play-Icon, das `GET /api/v1/library/stream?path=...&token=...` statt `/api/stream-play` als `<video src>` nutzt — dieselbe Logik wie für Dateien im eigenen `download_dir` (`/api/files/stream`), nur über den Helper.

**Wiedergabe-Fortschritt offline (siehe `GET/POST /api/v1/progress` in §5):** `V3VideoPlayer` (`shared.jsx`) spiegelt beim Abspielen einer Helper-Library-Datei jede Fortschritts-Aktualisierung zusätzlich an den Helper selbst (nicht nur an `/api/watch-progress` des AnyLoader-Servers) — dieser Pfad funktioniert vollständig offline, da der Stream direkt von `127.0.0.1` kommt. Schlägt der initiale Resume-Fetch gegen den AnyLoader-Server fehl, fällt der Player auf den Helper-eigenen Fortschritts-Store zurück. `useHelper()` (`helper.jsx`) gleicht beide Stores periodisch (alle 5 Minuten, `HELPER_PROGRESS_SYNC_INTERVAL_MS`) sowie direkt nach dem Pairing ab: pro Schlüssel gewinnt der Eintrag mit dem neueren `last_watched` und wird auf die andere Seite geschrieben (`_reconcileHelperProgress`). So holen Positionen, die offline nur lokal beim Helper gespeichert wurden, den Server-Stand ein, sobald beide wieder erreichbar sind — und Fortschritt von *anderen* Geräten erreicht den Helper, damit Offline-Resume auch dort die aktuellste Position zeigt. Die `/offline`-PWA-Fallback-Seite (`web/templates/offline.html`) nutzt denselben Helper-Endpunkt direkt (kein React/Babel dort), um auch ganz ohne erreichbaren AnyLoader-Server "Watched"/"Resume mm:ss"-Badges in der Episodenliste zu zeigen.

---

## 9. Update-Mechanismus

**Quelle:** Manifest + Binaries werden **vom AnyLoader-Webserver selbst** ausgeliefert, nicht von GitHub o.ä. — neue Flask-Routen in `core/routes.py`:

- `GET /api/helper/manifest` — liefert das Manifest-JSON (kein Auth, analog `/api/info`):
  ```json
  {
    "version": "0.4.0", "api_version": 1, "min_supported_api_version": 1,
    "assets": {
      "windows-amd64": { "path": "windows-amd64/AnyLoaderHelper-0.4.0-setup.exe", "sha256": "...", "size": 8421376 },
      "darwin-universal": { "path": "darwin-universal/AnyLoaderHelper-0.4.0.pkg", "sha256": "...", "size": 9123456 }
    },
    "signature": "ed25519-base64-über-obiges-JSON-ohne-signature-Feld"
  }
  ```
- `GET /api/helper/releases/<path:asset_path>` — liefert die referenzierten Binärdateien (Installer/Updates), `send_from_directory` aus `data/helper_releases/` (neues Datenverzeichnis, analog `data/`, vom Admin bei jedem Helper-Release befüllt).

Der Helper löst Asset-`path`-Werte relativ zu `<paired-origin>/api/helper/releases/` auf — funktioniert für Local Mode (`http://localhost:5000/...`) und Server Mode (`https://anyloader.gamingduces.de/...`) gleich.

**Vertrauensmodell unverändert (§10):** Der Ed25519-Public-Key bleibt im Helper-Binary eingebettet (Private Key beim AnyLoader-Maintainer, offline/CI-Secret). Die Signatur über das Manifest entkoppelt "wo gehostet" von "wer darf Updates signieren" — jede selbst-gehostete AnyLoader-Instanz kann die offiziell signierten Release-Artefakte unter `data/helper_releases/` bereitstellen, ohne dass der Helper dem Hosting-Server selbst vertrauen muss (nur der Signatur).

**Helper-Konfiguration:** `config.json` erhält `"update_source_origin"` — wird bei jedem erfolgreichen Pairing auf den `origin` aus dem Pairing-Request gesetzt (überschreibt vorherigen Wert; bei mehreren gepaarten Origins gilt "zuletzt gepaart gewinnt"). `http://localhost:*`/`http://127.0.0.1:*` ist als Update-Quelle gleichwertig zu HTTPS-Origins zulässig (§5) — Local-Mode-Nutzer erhalten Helper-Updates also genauso wie Server-Mode-Nutzer. Ist kein Origin gesetzt (noch nie gepaart), wird kein Update-Check durchgeführt.

**Ablauf** (Check bei Start + alle 6h + manuell via Tray, nur falls `update_source_origin` gesetzt):
1. Manifest von `<update_source_origin>/api/helper/manifest` holen, Semver-Vergleich. Bei neuer Version: Asset für aktuelle Plattform/Arch von `<update_source_origin>/api/helper/releases/<path>` in temp herunterladen.
2. SHA-256 + Ed25519-Signatur über Manifest verifizieren (Signatur bürgt für Checksum, über das gesamte Zip-Asset). Bei Fehlschlag: abbrechen, Log, laufendes Binary bleibt unverändert, Retry nächster Zyklus.
3. **Entpacken:** Das Asset ist ein Zip (gleiches Bundle wie für manuelle Downloads, `.github/workflows/helper-release.yml`) mit `AnyLoaderHelper(.exe)` + gebündeltem `ffmpeg(.exe)`/`libs/*.dylib`. `extractRelease` liest `AnyLoaderHelper(.exe)` für den Swap heraus; die übrigen Dateien (ffmpeg, dylibs) schreibt `writeExtras` direkt neben das (neue) Helper-Binary — Fehler dabei sind nicht fatal (`FindFFmpeg` fällt auf `PATH`/Auto-Install zurück, §5/§8).
4. **Atomarer Swap:**
   - **Windows:** Laufendes `.exe` kann nicht überschrieben werden → neues Binary als `.new` schreiben, dann: aktuelles → `.old` umbenennen, `.new` → aktiv umbenennen, neuen Prozess mit `--post-update-check` starten, alter Prozess beendet sich erst nachdem der neue seinen Health-Check (`GET /api/v1/info` auf sich selbst) bestanden hat. Schlägt der Health-Check fehl: `.old` zurückbenennen, diesen re-spawnen, neuen Prozess beenden (Rollback ohne externen Watchdog).
   - **macOS:** Analoges Rename-Swap-Restart-Pattern, ob `.app`-Bundle oder bare Binary (LaunchAgent kann auf beides zeigen).
5. **Restart-Sequenz:** alter Prozess schließt HTTP-Listener → spawnt neuen Prozess → neuer Prozess bindet Port + Self-Check → alter Prozess `os.Exit(0)`. Verfügbarkeitslücke <1s; SPA-Polling sieht höchstens einen fehlgeschlagenen Probe.
6. **SPA-Benachrichtigung:** `api_version` aus `/api/v1/info` wird mit dem zuletzt gecachten Wert verglichen. Erhöht sich `api_version` (Breaking Change), zeigt SPA Toast: "AnyLoader Helper wurde aktualisiert — Seite neu laden, um neue Funktionen zu nutzen" (Pattern aus `v3-notifications.jsx`). Bei unverändertem `api_version` (Patch/Minor): keine Aktion, da abwärtskompatibel.

---

## 10. Sicherheitskonzept

**Bedrohungsmodell:**
- **Bösartige Webseiten, die localhost scannen** (bekannte Angriffsklasse gegen lokale APIs): `GET /api/v1/info` ist absichtlich der einzige unauthentifizierte, CORS-offene Endpunkt und liefert keine sensiblen Daten (kein Pfad, kein Token) — minimiert Fingerprinting auf "Helper Version X vorhanden". Alle anderen Endpunkte erfordern gültigen Bearer-Token UND passenden `Origin`-Header. Eine bösartige Seite kann keinen gültigen Token besitzen — `POST /api/v1/pair` liefert nur nach expliziter **Allow**-Bestätigung im Tray (lokale, OS-vertrauenswürdige UI) einen Token.
- **DNS-Rebinding:** Selbst wenn eine Seite per DNS-Rebinding auf `127.0.0.1` umgeleitet wird, bleibt der `Origin`-Header `https://evil.com` — Origin-Validierung erfolgt **server-seitig bei jedem Request**, nicht nur via CORS.
- **Pairing-Popup-Spam:** Jeder `POST /api/v1/pair` löst ein Tray-Popup aus — Rate-Limit (10/Min) verhindert Popup-Flooding durch eine bösartige Seite; unbeantwortete Anfragen laufen nach 60s ab (`pairing_timeout`) ohne Token-Ausstellung.

**Token-Storage:** Opake 256-Bit-Tokens (`alh_`-Präfix, `crypto/rand`). Nur `sha256(token)` in `tokens.json` (inkl. Origin, Client-Name, Zeitstempel). Vergleich via `crypto/subtle.ConstantTimeCompare`. Browser speichert Raw-Token in `localStorage` (vergleichbar mit Session-Cookie-Modell, aber auf lokale, dateisystem-beschränkte API begrenzt).

**Revocation:** Tray-Untermenü "Gekoppelte Clients" listet Client-Name/Origin/letzte Nutzung pro Token mit "Widerrufen"-Aktion.

**Path-Traversal-Schutz:** Alle Dateioperationen via `filepath.Join(libraryRoot, ...sanitizedComponents)`, danach `filepath.Abs`+`filepath.Clean` und Prefix-Check gegen `libraryRoot`. Da Titel-Strings vorab durch `SanitizePathComponent` laufen (entfernt `/`, `\`, normalisiert trailing dots), ist Traversal über Titel strukturell verhindert; der Prefix-Check ist Defense-in-Depth.

**Local-Only Binding:** `http.Server{Addr: "127.0.0.1:53211"}` — niemals `0.0.0.0`. Wichtigste Einzelkontrolle: API ist von anderen Geräten im LAN grundsätzlich nicht erreichbar.

---

## 11. Projekt- & Ordnerstruktur

**Eigenes Go-Modul im selben Repository** — lebt als `helper/` im Wurzelverzeichnis von AnyLoader, neben `core/`, `sites/`, `web/`. Eigene Toolchain (Go statt Python), aber `go.mod` ist auf `helper/` beschränkt — der "kein Build-Schritt"-Charakter von `app.py`/`web/` bleibt unberührt, da Python nichts aus `helper/` importiert und umgekehrt:

```
helper/
├── go.mod / go.sum
├── cmd/
│   ├── anyloader-helper/main.go
│   └── sign-manifest/main.go  (CI tool: builds + signs manifest.json from release assets)
├── internal/
│   ├── server/   (router.go, middleware.go, handlers_info.go, handlers_pair.go, handlers_library.go, handlers_downloads.go, ws.go)
│   ├── auth/      (pairing.go, tokens.go, *_test.go)
│   ├── library/   (config.go, sanitize.go, paths.go, browse.go, *_test.go)
│   ├── downloads/  (queue.go, worker.go, chunked.go, resume.go, events.go, *_test.go)
│   ├── updater/    (updater.go, manifest.go, swap.go, extract.go, version.go, pubkey.go, *_test.go)
│   ├── tray/       (tray.go, menu_windows.go, menu_darwin.go)
│   ├── config/     (config.go)
│   └── platform/   (autostart_windows.go, autostart_darwin.go, openfolder_windows.go, openfolder_darwin.go, singleinstance_*.go)
├── assets/icons/ , assets/pairing_page/
├── scripts/ (build.sh/.ps1, package_windows.ps1, package_macos.sh)
├── packaging/windows/inno-setup.iss , packaging/macos/Info.plist + launchagent-template.plist
└── docs/API.md
```

`internal/updater/swap.go` has no `windows`/`darwin` build tags — renaming the running executable aside (`<path>.old`) before writing the replacement works identically on both platforms, so a single implementation covers both (the swap-sequence description in step 3 below is the same on Windows and macOS for this reason).

OS-spezifische Dateien per Go-Build-Tags (`//go:build windows` / `//go:build darwin`) getrennt. Release-Build/-Signierung läuft als eigener Workflow unter `.github/workflows/helper-release.yml` (separat vom Python-Repo-CI, triggert nur auf Tags/Pfade unter `helper/`).

---

## 12. Testbarkeit & Wartbarkeit

**Unit-Tests** (table-driven, `t.TempDir()` analog zu `tempfile.TemporaryDirectory()` in `tests/test_download_manager_cleanup.py`):
- `internal/library/sanitize_test.go`: Port von `_sanitize_path_component` — trailing dots/spaces, reservierte Windows-Namen, ungültige Zeichen; `BuildDestPath` → `Series/<Titel>/S01E02.mp4` / `Movies/<Titel>.mp4`.
- `internal/library/paths_test.go`: Path-Traversal-Guard — `..`/absolute/Drive-Letter-Injection in Titel-Feldern bleibt unter `libraryRoot`.
- `internal/downloads/chunked_test.go`: `httptest.Server` mit `Accept-Ranges: bytes` → paralleler Chunk-Download byte-identisch zur Referenz; Resume nach simuliertem Abbruch.
- `internal/auth/pairing_test.go` / `tokens_test.go`: Code-Expiry, Single-Use, Token-Hashing/Validierung, Origin-Allowlist, Persistenz-Roundtrip, Revocation.

**Integrationstests** (`httptest.NewServer` + echter Router): kompletter Pairing-Flow, Enqueue→Status-Transitions gegen lokalen `httptest.Server` als Kandidaten-Host, CORS/Origin-Rejection.

**Manuelle Testmatrix** (`docs/MANUAL_TESTING.md`): Tray-Rendering (inkl. macOS Darkmode), Autostart nach Reboot, Quit-Verhalten vs. künftiger Autostart, Folder-Picker inkl. Abbruch, Update-Zyklus inkl. Rollback bei defektem Binary, Gatekeeper-Verhalten signiert/unsigniert.

---

## 13. Deployment & Verteilung

- **Download-Links in der SPA:** Die SPA ruft `GET /api/helper/manifest` (vom AnyLoader-Server selbst, §9) und baut daraus die OS-spezifischen Download-Buttons (`/api/helper/releases/<path>` je Asset) — kein zusätzlicher Endpunkt/keine separate JSON-Datei nötig, ein Endpunkt deckt Erstinstallation UND Update-Check ab.
- **Verteilung der Release-Artefakte:** Der AnyLoader-Maintainer baut+signiert Helper-Releases aus `helper/` (Ed25519, §9) via `.github/workflows/helper-release.yml` und veröffentlicht sie z.B. via GitHub Releases. Jeder AnyLoader-Admin (self-hosted) lädt die aktuellen Artefakte einmalig herunter und legt sie unter `data/helper_releases/<platform-arch>/...` ab, inkl. eines passenden `manifest.json` (vom Maintainer mitgeliefert, signiert). `core/routes.py` liest dieses Manifest für `/api/helper/manifest` und liefert die Dateien über `/api/helper/releases/<path>` aus.
- **Installer:**
  - Windows: Inno Setup `.exe` (per-user, kein Admin), schreibt `HKCU Run`-Key, optional Autostart nach Install.
  - macOS: `.pkg` via `pkgbuild`/`productbuild` mit Postinstall-Skript, das Binary/`.app` platziert und LaunchAgent via `launchctl bootstrap` aktiviert.
- **Artefakt-Namen:** `AnyLoaderHelper-<version>-windows-amd64-setup.exe`, `-windows-arm64-setup.exe`, `-darwin-universal.pkg`, abgelegt unter `data/helper_releases/<windows-amd64|darwin-universal>/...` gemäß den `path`-Werten im Manifest.
- **Gebündeltes ffmpeg:** Jedes Release-Zip enthält neben dem Helper-Binary ein ffmpeg für HLS-Remux (§5/§8, `internal/downloads.FindFFmpeg`):
  - Windows (amd64/arm64): `ffmpeg.exe` aus dem `BtbN/FFmpeg-Builds`-LGPL-Static-Build des jeweiligen Arch.
  - macOS (darwin-universal): `ffmpeg` + `libs/*.dylib` via Homebrew + `dylibbundler` auf dem (Apple-Silicon-)CI-Runner — arm64-only; auf Intel-Macs fällt `FindFFmpeg` auf `PATH` zurück.
  - Lizenzhinweis: FFmpeg ist LGPL/GPL-lizenziert (je nach Build-Variante); der Helper ruft es als separaten Subprozess auf (keine Verlinkung), Quelltext/Lizenztexte siehe ffmpeg.org.
- **Windows Defender / SmartScreen:** Das `AnyLoaderHelper.exe` in den Releases ist aktuell **nicht Authenticode-signiert** — daher "Unbekannter Herausgeber" in SmartScreen und ein erhöhtes Risiko, dass Defenders Verhaltenserkennung die Kombination aus unsigniertem Binary + `HKCU Run`-Key-Persistenz (§1) + selbst-ersetzendem Update (§9) als `Behavior:Win32/DefenseEvasion.A!ml` einstuft. Mittelfristige, kostenlose Lösung für ein Open-Source-Projekt ohne eigenes Zertifikat: [SignPath.io](https://signpath.io/) bietet OSS-Projekten ein kostenloses OV-Zertifikat samt Signier-Workflow, der sich als zusätzlicher Step in `.github/workflows/helper-release.yml` einhängen lässt (Projekt bei SignPath registrieren → Trust-Policy für die Artefakte hinterlegen → CI ruft `signpath` Action mit Org-/Projekt-/Signing-Policy-IDs auf, Secrets liegen beim Maintainer). Eine EV-Zertifizierung (z. B. Azure Trusted Signing, ~$10/Monat) würde SmartScreen-Reputation sofort statt erst nach Download-Volumen herstellen, ist aber nicht kostenlos. Bis eine Signierung eingerichtet ist, sollten Nutzer Fehlalarme über https://www.microsoft.com/en-us/wdsi/filesubmission als False Positive melden — das baut zusätzlich Reputation für den Hash auf.

## 14. Pairing-/Download-/Update-Sequenzen (ASCII)

### Pairing
```
Browser SPA              Helper (auth)              Tray                  Nutzer
 │ POST /api/v1/pair {origin, client_name}            │                      │
 │────────────────────────────►│                       │                      │
 │   (blockiert, max. 60s)      │  zeigt Popup          │                      │
 │                              │──────────────────────►│                      │
 │                              │                       │  "Erlauben?" ────────►│
 │                              │                       │◄──────────── klickt "Erlauben"
 │                              │◄──────────────────────┤                      │
 │◄──── {token} ────────────────┤  Origin → tokens.json │                      │
 │ speichert localStorage       │                       │                      │
```

### Download
```
Browser SPA            AnyLoader Server (lokal/remote)   Helper                  Filesystem
 │ POST /api/episodes /direct │                              │                        │
 │────────────────────────────►│                              │                        │
 │◄──── aufgelöste URLs ────────┤                              │                        │
 │ POST /api/v1/downloads {candidates, title, ...}            │                        │
 │─────────────────────────────────────────────────────────────►                       │
 │◄──── {id: "dl_..."} ──────────────────────────────────────────┤                       │
 │                                                              │ HEAD candidate[0]      │
 │                                                              │───────────────────────►│ (CDN)
 │                                                              │ chunked GET Workers     │
 │                                                              │───────────────────────►│ schreibt .part
 │ WS-Progress / Poll GET /api/v1/downloads                     │                        │
 │◄─────────────────────────────────────────────────────────────┤                        │
 │                                                              │ rename .part → final   │
 │                                                              │────────────────────────►│ Series/Frieren/S01E12.mp4
```

### Update
```
Helper (v0.3.2 läuft)         Manifest-Host             Neues Binary
 │ GET manifest.json            │                        │
 │──────────────────────────────►│                        │
 │◄──── {version: 0.4.0, ...} ───┤                        │
 │ GET Asset (sha256 verify)     │                        │
 │───────────────────────────────────────────────────────►│
 │◄──── Bytes ─────────────────────────────────────────────┤
 │ verify sha256 + ed25519
 │ HTTP-Listener schließen
 │ aktuell → .old, neu → aktuell
 │ neuen Prozess --post-update-check spawnen
 │                                  neuer Prozess bindet Port, Self-Check /api/v1/info
 │ (alt) os.Exit(0) ──────────────► gesund: .old löschen
 │                                  ungesund: .old zurückbenennen, re-spawnen, exit
```

---

## 15. Beispiel-Abläufe

**a) Ohne Helper (heutiger Stand, zum Vergleich)**
1. Nutzer klickt "Download" → `GET /api/download-direct?...` (Server löst auf, lädt/remuxt server-seitig in Staging-Bereich).
2. `GET /api/download-direct/fetch/<id>` streamt fertige MP4 zum Browser-Download, Server löscht Temp-Kopie.
3. Limitierungen: `DIRECT_DOWNLOAD_LIMIT`, ~30 Min TTL, doppelter Bandbreitenverbrauch (Server lädt, dann re-streamt), Datei landet unstrukturiert im Downloads-Ordner.

**b) Erstinstallation + Pairing**
1. Nutzer öffnet `https://anyloader.gamingduces.de/` im Browser, Library-Tab → Detection (§6) findet nichts → Banner "Helper nicht installiert" + OS-spezifische Download-Buttons (über `GET /api/helper/manifest`, §9/§13).
2. Installer ausführen → Helper startet, registriert Autostart, zeigt Tray-Icon. Library-Ordner-Auswahl entweder vor oder nach Pairing möglich (`/api/v1/library*` unauthentifiziert erlaubt solange `paired == false`, danach gesperrt).
3. Detection erfolgreich (`paired: false, library_configured: true`) → Banner "Helper erkannt — Koppeln" mit Button.
4. Nutzer klickt "Koppeln" → `POST /api/v1/pair {origin: "https://anyloader.gamingduces.de", client_name: ...}` → SPA zeigt "Bitte im Tray-Icon bestätigen…" während des bis zu 60s blockierenden Requests.
5. Tray zeigt Popup "AnyLoader-Instanz unter `https://anyloader.gamingduces.de` möchte sich verbinden — Erlauben/Ablehnen?" → Nutzer klickt "Erlauben" → Token in `localStorage`. Banner zeigt "Helper gekoppelt — Library: D:\Library".

**c) Mit Helper (Suche remote → Auflösung → Helper-Download)**
1. Suche wie bisher (`api.search()`, unverändert).
2. Episode wählen → Button "In Library herunterladen (Helper)" sichtbar, wenn `paired && library_configured`.
3. SPA löst Episode über bestehenden Server-Flow zu Kandidaten-URLs auf.
4. `helperApi.enqueueDownload({title, season, episode, kind, candidates, cover, series_url, site})` → `{id}`.
5. WS/Polling zeigt Fortschritt in bestehender Queue-UI (`source: "helper"`-Tag zur Unterscheidung von Server-Queue-Items).
6. Fertig: `D:\Library\Series\Frieren\Season01\Episode12.mp4` + `cover.jpg`/`series.json` — strukturell identisch zu Local-Mode-Downloads.

**d) Automatisches Update**
1. 6h-Ticker → Helper holt `GET https://anyloader.gamingduces.de/api/helper/manifest` (gespeicherter `update_source_origin` aus letztem Pairing) → Manifest zeigt `version: 0.4.0, api_version: 2` (war 1).
2. Download von `GET https://anyloader.gamingduces.de/api/helper/releases/<path>`, Verifikation (SHA-256 + Ed25519, §9), atomarer Swap+Restart (§9).
3. Neuer Prozess bindet Port, alter beendet sich.
4. SPA-Probe (binnen 30s) sieht `helper_version: 0.4.0, api_version: 2` ≠ gecachtes `1` → Toast "Helper aktualisiert — Seite neu laden für neue Funktionen". Laufende Downloads überleben den Swap (`.part`/`.part.json`-State), abgesehen von <1s Unterbrechung mit Retry.

---

## Frontend-Integration (AnyLoader-Repo) — Design-Ebene

**Neue Datei `web/static/anyloader/helper.jsx`:**
- `HelperClient`-Klasse: wrappt Fetches an `http://127.0.0.1:<port>/api/v1/...`, hält Port+Token (`localStorage.al_helper_port`/`al_helper_token`), Methoden `info()`, `pair(code)`, `getLibrary()`, `pickLibraryFolder()`, `enqueueDownload(...)`, `listDownloads()`, `cancelDownload(id)`, `connectWS(onMessage)`.
- `useHelper()`-Hook: `{ available, paired, libraryPath, info, pair, refresh }`, intern Detection-Poll nach `_startQueuePoll`-Pattern (`v3-live.jsx:~600-654`) — `setInterval` + Cancel-Flag + `console.warn`.
- In `anyloader.html` nach `api.jsx`, vor `v3-live.jsx` eingebunden. Kein neuer Server-Bootstrap nötig — Helper-State ist rein client-seitig (localStorage + Laufzeit-Probing).

**`v3-screens-2.jsx`/`v3-screens.jsx` (Design-Ebene):**
- `HelperStatusBadge` (oben rechts, kompakte Pill): grau "Helper" (nicht verfügbar) / gelb "Helper · Koppeln" (verfügbar, ungepaart, klickbar) / grün "Helper · D:\Library" (gepaart). Baut auf `Icon` (`shared.jsx`) + bestehende Status-Badge-Styles.
- `HelperPairingModal`: kein Code-Input — ruft `helper.pair()`, zeigt während der bis zu 60s blockierenden Antwort einen Spinner + "Bitte im Tray-Icon des Helpers bestätigen…"; bei `pairing_rejected`/`pairing_timeout` Fehlermeldung mit Retry-Button. Modal-Chrome wie `V3QueueModal`.
- In `V3FileBrowser` (`v3-screens-2.jsx:~170`, Library-Tab): neue `HelperLibraryBanner` über der Tab-Zeile:
  - `!available`: "Helper herunterladen, um diese Library mit deinem Gerät zu synchronisieren" + OS-erkannte Download-Buttons aus `GET /api/helper/manifest` (§9/§13).
  - `available && !paired`: "Helper erkannt — zum Koppeln klicken" → öffnet `HelperPairingModal`.
  - `paired`: zeigt `library_path` + "Ordner ändern" → `helper.pickLibraryFolder()`.
  - Wichtig: Diese Banner-/Library-Ansicht ist **zusätzlich** und ersetzt NICHT `LiveV3FileBrowser`/`api.files()` (das bleibt die *Server*-Festplatte, korrekt im Server Mode ausgeblendet). Die Helper-Library lebt auf dem *Nutzergerät* und wird separat über `helper.getLibrary()`/`helper.browseLibrary()` abgefragt.
- Neuer Button "In Library herunterladen (Helper)" in der Episoden-Detailansicht (`v3-screens.jsx`), gerendert wenn `useHelper().paired`, ruft `helper.enqueueDownload(...)` (Flow c).

### Kritische Dateien (Referenz für Implementierung)

- `core/routes.py` — neue Routen `GET /api/helper/manifest` (liest `data/helper_releases/manifest.json`, kein Auth, analog `/api/info`) und `GET /api/helper/releases/<path:asset_path>` (`send_from_directory("data/helper_releases", ...)`) für Helper-Verteilung/Updates (§9, §13).
- `core/download_manager.py:536-913` — Quelle für `_sanitize_path_component`/`_make_dest_path`/`_download_parallel`/`_download_simple`/`cleanup_orphaned_temp_files`, zu portieren nach `helper/internal/library`/`helper/internal/downloads`.
- `web/static/anyloader/api.jsx` — Referenzmuster für `HelperClient`/Fehler-Envelope.
- `web/static/anyloader/v3-live.jsx:~600-654` (`_startQueuePoll`) — Polling-Pattern für Detection + Fortschritts-Fallback.
- `web/static/anyloader/v3-screens-2.jsx:~170` (`V3FileBrowser`), `~640-680` (`PrefRow`/`inputStyle`/`Toggle`), `~1273` (`V3PrefAbout`) — UI-Bausteine für Banner/Badge.
- `web/templates/anyloader.html:43-65` (Bootstrap-Globals), `~165-180` (Script-Load-Order) — Einbindungspunkt für `helper.jsx`.
- `tests/test_download_manager_cleanup.py` — Teststil-Referenz (table-driven, `TemporaryDirectory`) für Go-Pendants.

---

## Verifikation

Da `helper/` ein eigenständiges Go-Modul innerhalb dieses Repos ist, erfolgt Verifikation primär dort (Go-Unit-/Integrationstests via `go test ./helper/...`, manuelle OS-Matrix aus §12). Im restlichen AnyLoader-Repo:
1. `GET /api/helper/manifest` liefert korrekt und Banner zeigt richtige OS-Buttons (manuell, beide Plattformen via User-Agent-Mock testen).
2. Mit lokal laufendem Helper-Prototyp: Detection (`useHelper()`) erkennt `127.0.0.1:53211/api/v1/info`, Pairing-Flow Ende-zu-Ende, Download-Button erscheint nur bei `paired`.
3. Ohne Helper: bestehender `direct_download`-Flow bleibt unverändert funktionsfähig (Regressionstest).
4. Bestehende `tests/test_download_manager_cleanup.py` und verwandte Tests bleiben grün (keine Änderung an `core/download_manager.py` in dieser Phase).
