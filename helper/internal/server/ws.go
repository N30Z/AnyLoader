package server

import (
	"encoding/json"
	"net/http"

	"github.com/coder/websocket"
)

// handleDownloadsWS implements WS /api/v1/downloads/ws: pushes progress/status
// events (HELPER_CONCEPT.md §5). Auth/origin checks already ran in
// authMiddleware using the "?token=" query parameter, so the WS-level origin
// check is disabled here.
func (s *Server) handleDownloadsWS(w http.ResponseWriter, r *http.Request) {
	conn, err := websocket.Accept(w, r, &websocket.AcceptOptions{
		OriginPatterns: []string{"*"},
	})
	if err != nil {
		return
	}
	defer conn.CloseNow()

	ctx := conn.CloseRead(r.Context())

	ch, cancel := s.bus.Subscribe()
	defer cancel()

	for {
		select {
		case <-ctx.Done():
			return
		case ev := <-ch:
			data, err := json.Marshal(ev)
			if err != nil {
				continue
			}
			if err := conn.Write(ctx, websocket.MessageText, data); err != nil {
				return
			}
		}
	}
}
