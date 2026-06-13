package server

import (
	"log/slog"
	"net/http"
	"strings"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
)

// isLibraryPath reports whether path is "/api/v1/library" or one of its
// sub-routes ("/library/pick", "/library/browse").
func isLibraryPath(path string) bool {
	return path == "/api/v1/library" || strings.HasPrefix(path, "/api/v1/library/")
}

// corsMiddleware implements the CORS policy from HELPER_CONCEPT.md §5:
//   - GET /api/v1/info: Access-Control-Allow-Origin: *  (no credentials, no
//     sensitive data).
//   - POST /api/v1/pair: reflects the request Origin if it is a valid pairing
//     origin (https://... or http://localhost|127.0.0.1) — this is the
//     bootstrap request before any token exists.
//   - /api/v1/library*, while no client has paired yet: same bootstrap CORS
//     rule as /pair (HELPER_CONCEPT.md §15b — library setup must be reachable
//     before the first pairing).
//   - All other endpoints: reflects the request Origin only if it matches the
//     origin stored for the presented bearer token at pairing time. CORS
//     preflight (OPTIONS) requests never carry the Authorization header, so
//     for those we instead reflect the Origin if it matches *any* paired
//     client's origin (TokenStore.HasOrigin) — the actual request that
//     follows still goes through authMiddleware, which enforces the
//     per-token origin match (HELPER_CONCEPT.md §10).
//
// Access-Control-Allow-Private-Network is set on *every* response (§6):
// Chrome's Private Network Access gates any cross-origin request whose
// target is "more private" than the page's own address space — which is
// every request here, since the Helper only ever binds to 127.0.0.1. If the
// AnyLoader page is served from a non-loopback origin (LAN IP or public
// domain — the normal Server Mode case), every preflighted request
// (including the POST /api/v1/pair used for pairing, not just GET
// /api/v1/info) carries a PNA preflight that fails without this header,
// surfacing to the page as an opaque "Failed to fetch" with nothing reaching
// application-level request logging.
func (s *Server) corsMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		origin := r.Header.Get("Origin")

		switch {
		case r.URL.Path == "/api/v1/info":
			w.Header().Set("Access-Control-Allow-Origin", "*")
		case r.URL.Path == "/api/v1/pair", isLibraryPath(r.URL.Path) && !s.tokens.Any():
			if origin != "" && auth.ValidOrigin(origin) {
				w.Header().Set("Access-Control-Allow-Origin", origin)
				w.Header().Set("Vary", "Origin")
			}
		default:
			if origin != "" {
				if r.Method == http.MethodOptions {
					if s.tokens.HasOrigin(origin) {
						w.Header().Set("Access-Control-Allow-Origin", origin)
						w.Header().Set("Vary", "Origin")
					}
				} else if rec, ok := s.tokens.Validate(bearerToken(r)); ok && rec.Origin == origin {
					w.Header().Set("Access-Control-Allow-Origin", origin)
					w.Header().Set("Vary", "Origin")
				}
			}
		}

		w.Header().Set("Access-Control-Allow-Private-Network", "true")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
		w.Header().Set("Access-Control-Allow-Headers", "Authorization, Content-Type")
		w.Header().Set("Access-Control-Allow-Credentials", "false")

		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}

		next.ServeHTTP(w, r)
	})
}

// authMiddleware enforces "Authorization: Bearer <token>" (or "?token=" for
// the WS endpoint) on every route it wraps, plus the defense-in-depth Origin
// check from HELPER_CONCEPT.md §10 (DNS-rebinding: the Origin header cannot
// be spoofed by a rebound DNS name).
func (s *Server) authMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		token := bearerToken(r)
		if token == "" {
			writeError(w, http.StatusUnauthorized, CodeUnauthorized, "Missing bearer token")
			return
		}

		rec, ok := s.tokens.Validate(token)
		if !ok {
			writeError(w, http.StatusUnauthorized, CodeUnauthorized, "Invalid or expired token")
			return
		}

		if origin := r.Header.Get("Origin"); origin != "" && origin != rec.Origin {
			writeError(w, http.StatusForbidden, CodeForbiddenOrigin, "Origin does not match paired origin")
			return
		}

		next.ServeHTTP(w, r)
	})
}

// libraryAuthMiddleware guards /api/v1/library* the same way as
// authMiddleware, except while no client has paired yet: HELPER_CONCEPT.md
// §15b requires library setup to be reachable before the first pairing
// ("/api/v1/library* unauthentifiziert erlaubt solange paired == false,
// danach gesperrt").
func (s *Server) libraryAuthMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !s.tokens.Any() {
			next.ServeHTTP(w, r)
			return
		}
		s.authMiddleware(next).ServeHTTP(w, r)
	})
}

// recoverer converts panics in downstream handlers into a 500 internal_error
// response instead of crashing the process.
func recoverer(logger *slog.Logger) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			defer func() {
				if rec := recover(); rec != nil {
					logger.Error("panic handling request", "error", rec, "path", r.URL.Path)
					writeError(w, http.StatusInternalServerError, CodeInternalError, "internal error")
				}
			}()
			next.ServeHTTP(w, r)
		})
	}
}

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (rec *statusRecorder) WriteHeader(status int) {
	rec.status = status
	rec.ResponseWriter.WriteHeader(status)
}

// requestLogger logs each request's method, path, status, and duration via
// slog.
func requestLogger(logger *slog.Logger) func(http.Handler) http.Handler {
	return func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			start := time.Now()
			rec := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
			next.ServeHTTP(rec, r)
			logger.Debug("request",
				"method", r.Method,
				"path", r.URL.Path,
				"status", rec.status,
				"duration", time.Since(start),
			)
		})
	}
}
