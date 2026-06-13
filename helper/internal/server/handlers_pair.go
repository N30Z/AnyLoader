package server

import (
	"encoding/json"
	"errors"
	"net/http"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
)

// pairRequest is the body of POST /api/v1/pair (HELPER_CONCEPT.md §5).
type pairRequest struct {
	Origin     string `json:"origin"`
	ClientName string `json:"client_name"`
}

// pairResponse is the success response of POST /api/v1/pair.
type pairResponse struct {
	Token     string  `json:"token"`
	ExpiresAt *string `json:"expires_at"`
	ClientID  string  `json:"client_id"`
}

// handlePair implements POST /api/v1/pair: validates the origin, blocks (up
// to auth.PairingTimeout) on a tray allow/deny decision via s.pairing, and
// issues a bearer token on approval (HELPER_CONCEPT.md §5).
func (s *Server) handlePair(w http.ResponseWriter, r *http.Request) {
	var req pairRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeError(w, http.StatusBadRequest, CodeInvalidRequest, "invalid JSON body")
		return
	}

	token, clientID, err := s.pairing.Pair(r.Context(), req.Origin, req.ClientName)
	if err != nil {
		switch {
		case errors.Is(err, auth.ErrInvalidOrigin):
			writeError(w, http.StatusBadRequest, CodeInvalidRequest, err.Error())
		case errors.Is(err, auth.ErrRateLimited):
			writeError(w, http.StatusBadRequest, CodeInvalidRequest, err.Error())
		case errors.Is(err, auth.ErrPairingRejected):
			writeError(w, http.StatusForbidden, CodePairingRejected, "Pairing request was rejected")
		case errors.Is(err, auth.ErrPairingTimeout):
			writeError(w, http.StatusRequestTimeout, CodePairingTimeout, "No response to pairing request")
		default:
			writeError(w, http.StatusInternalServerError, CodeInternalError, err.Error())
		}
		return
	}

	if err := s.cfg.SetUpdateSourceOrigin(req.Origin); err != nil {
		s.logger.Warn("persist update_source_origin", "error", err)
	}

	writeJSON(w, http.StatusOK, pairResponse{Token: token, ExpiresAt: nil, ClientID: clientID})
}
