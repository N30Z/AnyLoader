package server

import (
	"net/http"
	"os"
	"path/filepath"
)

// logFileName matches internal/logging/logfile.go's fileName.
const logFileName = "helper.log"

// handleLog serves the contents of helper.log (HELPER_CONCEPT.md), used by
// the SPA to periodically relay the Helper's local log to the AnyLoader
// server, which stores it under the paired user's data directory.
func (s *Server) handleLog(w http.ResponseWriter, r *http.Request) {
	if s.logDir == "" {
		writeError(w, http.StatusNotFound, CodeNotFound, "log file not configured")
		return
	}

	path := filepath.Join(s.logDir, logFileName)
	if _, err := os.Stat(path); err != nil {
		writeError(w, http.StatusNotFound, CodeNotFound, "log file not found")
		return
	}

	w.Header().Set("Content-Type", "text/plain; charset=utf-8")
	http.ServeFile(w, r, path)
}
