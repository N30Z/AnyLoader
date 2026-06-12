# Prompt für neue Session: AnyLoader Helper – Teil B Phase 1 fortsetzen

Wir bauen den "AnyLoader Helper" (separates Go-Modul unter `helper/` im AnyLoader-Repo) gemäß `docs/HELPER_CONCEPT.md` (alle 15 Abschnitte + Abschnitt "Frontend-Integration" sind bindend — bei Konflikten gewinnt das Dokument).

## Bereits erledigt

**Teil A (Server + Frontend, core/routes.py, web/static/anyloader/*.jsx, anyloader.html)** ist vollständig fertig und compile-geprüft. VERSION 1.5.0, Changelogs aktualisiert. Hier nichts mehr tun, außer es ist im Rahmen von Teil B etwas anzupassen.

**Teil B Phase 1 — bereits implementiert (inkl. Unit-Tests, aber NICHT kompiliert/getestet, siehe Hinweis unten):**
- `helper/go.mod` (Modulpfad `github.com/N30Z/AnyLoader/helper`, Go 1.22; Deps: go-chi/chi/v5 v5.1.0, coder/websocket v1.8.12, sqweek/dialog, golang.org/x/sys v0.22.0)
- `helper/internal/library` — `sanitize.go`/`sanitize_test.go` (Port von `_sanitize_path_component`), `paths.go`/`paths_test.go` (SafeJoin, BuildDestPath, SeriesDir/MoviesDir, ValidateLibraryPath inkl. Denylist + Filesystem-Root-Check), `browse.go` (BrowseSeries/BrowseMovies), `manager.go` (GetInfo), `disk_windows.go`/`disk_unix.go` (freeBytes via build tags)
- `helper/internal/config` — `config.go` (Config-Struct, Default/Load/Save unter `os.UserConfigDir()/AnyLoaderHelper`, DefaultPort=53211)
- `helper/internal/auth` — `tokens.go`/`tokens_test.go` (TokenStore: Issue/Validate/Revoke/List/Any, `alh_<64hex>`, sha256-Hash in tokens.json), `pairing.go`/`pairing_test.go` (Manager.Pair: Origin-Validierung via `ValidOrigin`, 60s-Timeout, 10/Min Rate-Limit, `CLIApprover` als Phase-1-Stand-in für die Tray-Popup-Bestätigung)

## Nächste Schritte (Teil B Phase 1, ohne Tray/Updater)

1. **`helper/internal/server`** — chi-Router + Middleware (CORS, Origin-Check inkl. `http://localhost:*`/`http://127.0.0.1:*`, Auth via Bearer-Token gegen `internal/auth.TokenStore`, Recover, slog-Logging). Handler:
   - `GET /api/v1/info`
   - `POST /api/v1/pair` (nutzt `internal/auth.Manager.Pair`, Fehler-Envelope `{ "error": { "code", "message" } }` mit Codes aus §5: `unauthorized`, `forbidden_origin`, `invalid_request`, `not_found`, `conflict`, `internal_error`, `pairing_rejected`, `pairing_timeout`)
   - `GET/POST /api/v1/library` (nutzt `internal/library.GetInfo` + `internal/config`)
   - `POST /api/v1/library/pick` (via `sqweek/dialog` — Ordnerauswahl-Dialog)
   - `GET /api/v1/library/browse?type=series|movies` (nutzt `internal/library.BrowseSeries`/`BrowseMovies`)
   - Server bindet nur auf `127.0.0.1:<port>`, Standardport 53211, Fallback 53212–53215 (§6)

2. **`helper/internal/downloads`** — Queue + Worker-Pool:
   - `queue.go`/`worker.go` — Job-Queue, mehrere parallele Worker
   - `chunked.go`/`resume.go` — Port von `_download_parallel`/`_download_simple` aus `core/download_manager.py:849-941`, `.part`/`.part.json`-Sidecar-Metadaten, HEAD-basierte Range-Detection, `WriteAt` auf vorallokierte Dateien
   - `events.go` — Progress-Event-Bus (debounced ~250ms), WS-Push + GET-Snapshot
   - Orphan-Cleanup — Port von `cleanup_orphaned_temp_files` (7-Tage-Schwelle)
   - Endpunkte: `POST /api/v1/downloads`, `GET /api/v1/downloads`, `POST /api/v1/downloads/{id}/cancel`, `WS /api/v1/downloads/ws`
   - `chunked_test.go` mit `httptest.Server`

3. **`helper/cmd/anyloader-helper/main.go`** — verdrahtet config/library/auth/server/downloads, Flags `--background`/`--debug`/`--port`

4. **Integrationstests** mit `httptest.NewServer` für Pairing-Flow + Enqueue→Status-Übergänge

5. **Verifikation**:
   - `cd helper && go mod tidy && go test ./...` — muss grün sein (auch den BISHER GESCHRIEBENEN Code in `internal/library`, `internal/config`, `internal/auth` zum ersten Mal kompilieren/testen!)
   - `pytest tests/` im Hauptrepo — darf durch `helper/` nicht beeinflusst werden (keine Änderungen an `core/download_manager.py` in dieser Phase)

## Wichtige Rahmenbedingungen

- **Go-Toolchain**: War in der vorherigen Session NICHT verfügbar — der gesamte bisherige Code in `helper/internal/library`, `helper/internal/config`, `helper/internal/auth` ist ungetestet. Falls in dieser Session Go verfügbar ist: ZUERST `go mod tidy && go test ./helper/...` für den bestehenden Code laufen lassen und Fehler fixen, BEVOR neuer Code geschrieben wird.
- **Phase 2 (Tray & Autostart, §1/§2)** und **Phase 3 (Updater, §9, inkl. Signing-Keys/CI-Secrets/`.github/workflows/helper-release.yml`)** dürfen NICHT begonnen werden, ohne explizit nachzufragen.
- Tests: table-driven mit `t.TempDir()`, Integrationstests mit `httptest.NewServer` (§12).
- Referenz-Deployment zum Testen: `https://anyloader.gamingduces.de/`.

Lies bei Bedarf `docs/HELPER_CONCEPT.md` (524 Zeilen) vollständig, bevor du mit `internal/server` beginnst — die Endpunkt-Signaturen und Fehler-Codes dort sind verbindlich.
