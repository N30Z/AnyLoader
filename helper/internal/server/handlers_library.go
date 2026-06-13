package server

import (
	"context"
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/library"
	"github.com/N30Z/AnyLoader/helper/internal/platform"
)

// coverExtensions bounds handleLibraryCover to known image extensions, so it
// cannot be used to serve arbitrary files (e.g. the video files themselves)
// from the library.
var coverExtensions = map[string]bool{
	".jpg":  true,
	".jpeg": true,
	".png":  true,
	".webp": true,
}

// pickFolderTimeout bounds POST /api/v1/library/pick (HELPER_CONCEPT.md §5:
// "Timeout 120s").
const pickFolderTimeout = 120 * time.Second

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

	path, err := platform.PickFolder(ctx)
	if err != nil {
		switch {
		case errors.Is(err, platform.ErrPickCancelled):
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

// handleLibraryCover implements GET /api/v1/library/cover?path=... — serves a
// cover.jpg/poster image referenced by the "cover" field of SeriesEntry or
// MovieEntry (HELPER_CONCEPT.md §5). path is relative to the library root and
// resolved via library.SafeJoin, so it cannot escape the root; it is also
// restricted to known image extensions so this endpoint can't be used to
// serve arbitrary library files (e.g. the videos themselves).
func (s *Server) handleLibraryCover(w http.ResponseWriter, r *http.Request) {
	root := s.cfg.LibraryPath()
	if root == "" {
		writeError(w, http.StatusNotFound, CodeNotFound, "library not configured")
		return
	}

	rel := r.URL.Query().Get("path")
	if rel == "" || !coverExtensions[strings.ToLower(filepath.Ext(rel))] {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "path must reference an image file")
		return
	}

	abs, err := library.SafeJoin(root, rel)
	if err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid path")
		return
	}

	info, err := os.Stat(abs)
	if err != nil || info.IsDir() {
		writeError(w, http.StatusNotFound, CodeNotFound, "cover not found")
		return
	}

	http.ServeFile(w, r, abs)
}

// filesResponse mirrors GET /api/v1/library/files (HELPER_CONCEPT.md §5).
type filesResponse struct {
	Files []library.FileEntry `json:"files"`
}

// handleLibraryFiles implements GET /api/v1/library/files?path=<series-relative-path>
// — lists the video files under a series folder so the SPA can match
// episodes already present in the Helper's library (HELPER_CONCEPT.md §5).
func (s *Server) handleLibraryFiles(w http.ResponseWriter, r *http.Request) {
	root := s.cfg.LibraryPath()
	if root == "" {
		writeError(w, http.StatusNotFound, CodeNotFound, "library not configured")
		return
	}

	rel := r.URL.Query().Get("path")
	if rel == "" {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "path is required")
		return
	}

	files, err := library.ListSeriesFiles(root, rel)
	if err != nil {
		if errors.Is(err, library.ErrPathTraversal) {
			writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid path")
			return
		}
		writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		return
	}

	writeJSON(w, http.StatusOK, filesResponse{Files: files})
}

// handleLibraryStream implements GET /api/v1/library/stream?path=<file-relative-path>&token=...
// — serves a video file from the library with Range support, for use as a
// <video src> (HELPER_CONCEPT.md §5). path is relative to the library root
// and resolved via library.SafeJoin, and restricted to known video
// extensions so this endpoint can't be used to serve arbitrary files.
func (s *Server) handleLibraryStream(w http.ResponseWriter, r *http.Request) {
	root := s.cfg.LibraryPath()
	if root == "" {
		writeError(w, http.StatusNotFound, CodeNotFound, "library not configured")
		return
	}

	rel := r.URL.Query().Get("path")
	if rel == "" || !library.IsVideoFile(rel) {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "path must reference a video file")
		return
	}

	abs, err := library.SafeJoin(root, rel)
	if err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid path")
		return
	}

	info, err := os.Stat(abs)
	if err != nil || info.IsDir() {
		writeError(w, http.StatusNotFound, CodeNotFound, "file not found")
		return
	}

	http.ServeFile(w, r, abs)
}
