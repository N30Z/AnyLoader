package server

import (
	"encoding/json"
	"net/http"

	"github.com/N30Z/AnyLoader/helper/internal/progress"
)

// progressResponse mirrors GET /api/v1/progress (HELPER_CONCEPT.md §5): the
// full local progress store, keyed the same way as the AnyLoader server's
// own watch_progress.json so the SPA can reconcile the two.
type progressResponse struct {
	Progress map[string]progress.Entry `json:"progress"`
}

func (s *Server) handleGetProgress(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, progressResponse{Progress: s.progress.All()})
}

// setProgressRequest is the body of POST /api/v1/progress (HELPER_CONCEPT.md §5).
type setProgressRequest struct {
	Key string `json:"key"`
	progress.Entry
}

func (s *Server) handleSetProgress(w http.ResponseWriter, r *http.Request) {
	var req setProgressRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid JSON body")
		return
	}
	if req.Key == "" {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "key is required")
		return
	}

	if err := s.progress.Set(req.Key, req.Entry); err != nil {
		writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		return
	}

	writeJSON(w, http.StatusOK, map[string]bool{"success": true})
}
