package server

import "net/http"

// infoResponse mirrors GET /api/v1/info from HELPER_CONCEPT.md §5 — the only
// unauthenticated, CORS-open endpoint. It deliberately exposes no paths or
// tokens (HELPER_CONCEPT.md §10).
type infoResponse struct {
	APIVersion        int      `json:"api_version"`
	HelperVersion     string   `json:"helper_version"`
	Platform          string   `json:"platform"`
	LibraryConfigured bool     `json:"library_configured"`
	Paired            bool     `json:"paired"`
	Capabilities      []string `json:"capabilities"`
}

func (s *Server) handleInfo(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, infoResponse{
		APIVersion:        APIVersion,
		HelperVersion:     s.helperVersion,
		Platform:          s.platform,
		LibraryConfigured: s.cfg.LibraryPath() != "",
		Paired:            s.tokens.Any(),
		Capabilities:      s.capabilities,
	})
}
