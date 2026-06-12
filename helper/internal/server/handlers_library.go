package server

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/library"
)

// pickFolderTimeout bounds POST /api/v1/library/pick (HELPER_CONCEPT.md §5:
// "Timeout 120s").
const pickFolderTimeout = 120 * time.Second

// ErrPickCancelled is returned by pickFolder when the user closes/cancels
// the native folder dialog.
var ErrPickCancelled = errors.New("selection cancelled")

func (s *Server) handleGetLibrary(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, library.GetInfo(s.cfg.LibraryPath()))
}

// setLibraryRequest is the body of POST /api/v1/library (HELPER_CONCEPT.md §5).
type setLibraryRequest struct {
	Path string `json:"path"`
}

func (s *Server) handleSetLibrary(w http.ResponseWriter, r *http.Request) {
	var req setLibraryRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid JSON body")
		return
	}

	if err := library.ValidateLibraryPath(req.Path); err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, err.Error())
		return
	}

	if err := s.cfg.SetLibraryPath(req.Path); err != nil {
		writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		return
	}

	writeJSON(w, http.StatusOK, library.GetInfo(req.Path))
}

// handlePickLibrary implements POST /api/v1/library/pick: opens a native
// folder-selection dialog on the Helper's machine (HELPER_CONCEPT.md §5 —
// "Ein Browser-fetch kann keinen nativen Dialog auf dem Nutzergerät öffnen").
func (s *Server) handlePickLibrary(w http.ResponseWriter, r *http.Request) {
	ctx, cancel := context.WithTimeout(r.Context(), pickFolderTimeout)
	defer cancel()

	path, err := pickFolder(ctx)
	if err != nil {
		switch {
		case errors.Is(err, ErrPickCancelled):
			writeError(w, http.StatusConflict, CodeConflict, "Selection cancelled")
		case errors.Is(err, context.DeadlineExceeded):
			writeError(w, http.StatusConflict, CodeConflict, "Selection cancelled")
		default:
			writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		}
		return
	}

	if err := library.ValidateLibraryPath(path); err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, err.Error())
		return
	}

	if err := s.cfg.SetLibraryPath(path); err != nil {
		writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		return
	}

	writeJSON(w, http.StatusOK, library.GetInfo(path))
}

// browseResponse mirrors GET /api/v1/library/browse (HELPER_CONCEPT.md §5).
type browseResponse struct {
	Series []library.SeriesEntry `json:"series"`
	Movies []library.MovieEntry  `json:"movies"`
}

func (s *Server) handleBrowseLibrary(w http.ResponseWriter, r *http.Request) {
	root := s.cfg.LibraryPath()
	resp := browseResponse{Series: []library.SeriesEntry{}, Movies: []library.MovieEntry{}}

	if root == "" {
		writeJSON(w, http.StatusOK, resp)
		return
	}

	typ := r.URL.Query().Get("type")
	if typ != "" && typ != "series" && typ != "movies" {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "type must be \"series\" or \"movies\"")
		return
	}

	if typ == "" || typ == "series" {
		series, err := library.BrowseSeries(root)
		if err != nil {
			writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
			return
		}
		resp.Series = series
	}

	if typ == "" || typ == "movies" {
		movies, err := library.BrowseMovies(root)
		if err != nil {
			writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
			return
		}
		resp.Movies = movies
	}

	writeJSON(w, http.StatusOK, resp)
}
