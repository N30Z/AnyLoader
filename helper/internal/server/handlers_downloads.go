package server

import (
	"encoding/json"
	"errors"
	"net/http"

	"github.com/go-chi/chi/v5"

	"github.com/N30Z/AnyLoader/helper/internal/downloads"
)

// enqueueResponse is the success response of POST /api/v1/downloads
// (HELPER_CONCEPT.md §5).
type enqueueResponse struct {
	ID string `json:"id"`
}

func (s *Server) handleEnqueue(w http.ResponseWriter, r *http.Request) {
	var req downloads.EnqueueRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid JSON body")
		return
	}

	item, err := s.downloads.Enqueue(req)
	if err != nil {
		var conflict *downloads.ConflictError
		var invalidReq *downloads.InvalidRequestError

		switch {
		case errors.As(err, &conflict):
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusConflict)
			_ = json.NewEncoder(w).Encode(map[string]any{
				"error":         errorBody{Code: CodeConflict, Message: err.Error()},
				"existing_path": conflict.ExistingPath,
			})
		case errors.As(err, &invalidReq), errors.Is(err, downloads.ErrLibraryNotConfigured):
			writeError(w, http.StatusBadRequest, CodeInvalidRequest, err.Error())
		default:
			writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		}
		return
	}

	writeJSON(w, http.StatusOK, enqueueResponse{ID: item.ID})
}

func (s *Server) handleListDownloads(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, s.downloads.Snapshot())
}

func (s *Server) handleCancelDownload(w http.ResponseWriter, r *http.Request) {
	id := chi.URLParam(r, "id")
	if !s.downloads.Cancel(id) {
		writeError(w, http.StatusNotFound, CodeNotFound, "unknown download id")
		return
	}
	writeJSON(w, http.StatusOK, map[string]bool{"ok": true})
}
