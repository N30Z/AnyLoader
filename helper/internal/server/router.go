// Package server implements the Helper's HTTP/WS API under /api/v1/
// (HELPER_CONCEPT.md §5): routing, middleware (CORS, origin-check, auth,
// recover, slog logging), and handlers for info/pairing/library/downloads.
package server

import (
	"log/slog"
	"net/http"
	"strings"

	"github.com/go-chi/chi/v5"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/downloads"
	"github.com/N30Z/AnyLoader/helper/internal/progress"
)

// APIVersion is the Helper's API version, reported in GET /api/v1/info and
// compared by the SPA to detect breaking changes (HELPER_CONCEPT.md §9).
const APIVersion = 1

// Options configures a new Server.
type Options struct {
	Config        *ConfigStore
	Tokens        *auth.TokenStore
	Pairing       *auth.Manager
	Downloads     *downloads.Queue
	Bus           *downloads.EventBus
	Progress      *progress.Store
	HelperVersion string
	Platform      string
	Capabilities  []string
	Logger        *slog.Logger

	// LogDir is the directory containing helper.log (see
	// internal/logging/logfile.go), exposed read-only via GET
	// /api/v1/log so the SPA can relay it to the AnyLoader server.
	LogDir string
}

// Server holds the dependencies shared by all HTTP/WS handlers.
type Server struct {
	cfg           *ConfigStore
	tokens        *auth.TokenStore
	pairing       *auth.Manager
	downloads     *downloads.Queue
	bus           *downloads.EventBus
	progress      *progress.Store
	helperVersion string
	platform      string
	capabilities  []string
	logger        *slog.Logger
	logDir        string
}

// New builds the Helper's HTTP handler: chi router with global
// recover/logging middleware and the /api/v1/ route group from
// HELPER_CONCEPT.md §5.
func New(opts Options) http.Handler {
	if opts.Logger == nil {
		opts.Logger = slog.Default()
	}
	if opts.Capabilities == nil {
		opts.Capabilities = []string{"downloads", "library"}
	}
	if opts.Progress == nil {
		opts.Progress = progress.NewInMemory()
	}

	s := &Server{
		cfg:           opts.Config,
		tokens:        opts.Tokens,
		pairing:       opts.Pairing,
		downloads:     opts.Downloads,
		bus:           opts.Bus,
		progress:      opts.Progress,
		helperVersion: opts.HelperVersion,
		platform:      opts.Platform,
		capabilities:  opts.Capabilities,
		logger:        opts.Logger,
		logDir:        opts.LogDir,
	}

	r := chi.NewRouter()
	r.Use(recoverer(s.logger))
	r.Use(requestLogger(s.logger))
	r.Use(s.corsMiddleware)

	r.Route("/api/v1", func(r chi.Router) {
		r.Get("/info", s.handleInfo)
		r.Post("/pair", s.handlePair)

		r.Group(func(r chi.Router) {
			r.Use(s.libraryAuthMiddleware)

			r.Get("/library", s.handleGetLibrary)
			r.Post("/library", s.handleSetLibrary)
			r.Post("/library/pick", s.handlePickLibrary)
			r.Get("/library/browse", s.handleBrowseLibrary)
			r.Get("/library/cover", s.handleLibraryCover)
			r.Get("/library/files", s.handleLibraryFiles)
			r.Get("/library/stream", s.handleLibraryStream)
		})

		r.Group(func(r chi.Router) {
			r.Use(s.authMiddleware)

			r.Post("/downloads", s.handleEnqueue)
			r.Get("/downloads", s.handleListDownloads)
			r.Post("/downloads/{id}/cancel", s.handleCancelDownload)
			r.Get("/downloads/ws", s.handleDownloadsWS)
			r.Get("/log", s.handleLog)

			r.Get("/progress", s.handleGetProgress)
			r.Post("/progress", s.handleSetProgress)
		})
	})

	return r
}

// bearerToken extracts the bearer token from the Authorization header, or
// falls back to a "token" query parameter for the WS endpoint
// (HELPER_CONCEPT.md §5 — "Auth via ?token= Query-Param, da Browser-WS keine
// Custom-Header setzen").
func bearerToken(r *http.Request) string {
	if h := r.Header.Get("Authorization"); h != "" {
		if rest, ok := strings.CutPrefix(h, "Bearer "); ok {
			return rest
		}
	}
	return r.URL.Query().Get("token")
}
