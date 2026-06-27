package server

import (
	"bytes"
	"net/http"
	"strings"
	"testing"
)

// TestProgressEndpoints verifies GET/POST /api/v1/progress: gated behind the
// bearer token (it's per-user playback data, no bootstrap-before-pairing
// exemption like /library*), round-trips a stored entry, and rejects a
// missing key.
func TestProgressEndpoints(t *testing.T) {
	srv, _, _, _ := newTestServer(t, true)

	// Unauthenticated: rejected.
	resp, err := http.Get(srv.URL + "/api/v1/progress")
	if err != nil {
		t.Fatalf("GET /progress (no token): %v", err)
	}
	if resp.StatusCode != http.StatusUnauthorized {
		t.Errorf("no token: status = %d, want %d", resp.StatusCode, http.StatusUnauthorized)
	}
	resp.Body.Close()

	// Pair to obtain a bearer token.
	resp, err = http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(`{"origin":"http://localhost:5173","client_name":"test-client"}`))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	var pairResp pairResponse
	decodeJSON(t, resp, &pairResp)

	authedRequest := func(method, path string, body []byte) *http.Response {
		t.Helper()
		req, err := http.NewRequest(method, srv.URL+path, bytes.NewReader(body))
		if err != nil {
			t.Fatalf("new request: %v", err)
		}
		req.Header.Set("Authorization", "Bearer "+pairResp.Token)
		req.Header.Set("Content-Type", "application/json")
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatalf("%s %s: %v", method, path, err)
		}
		return resp
	}

	// Empty store to start.
	resp = authedRequest(http.MethodGet, "/api/v1/progress", nil)
	var got progressResponse
	decodeJSON(t, resp, &got)
	if len(got.Progress) != 0 {
		t.Fatalf("initial progress = %+v, want empty", got.Progress)
	}

	// Missing key is rejected.
	resp = authedRequest(http.MethodPost, "/api/v1/progress", []byte(`{"current_time":5,"duration":1200}`))
	if resp.StatusCode != http.StatusBadRequest {
		t.Errorf("missing key: status = %d, want %d", resp.StatusCode, http.StatusBadRequest)
	}
	resp.Body.Close()

	// Set an entry, then read it back via GET.
	setBody := []byte(`{"key":"helper:Series/Some Show/S01E01.mp4","current_time":120,"duration":1400,"percentage":8.57,"last_watched":1735689600}`)
	resp = authedRequest(http.MethodPost, "/api/v1/progress", setBody)
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("POST /progress: status = %d, want %d", resp.StatusCode, http.StatusOK)
	}
	resp.Body.Close()

	resp = authedRequest(http.MethodGet, "/api/v1/progress", nil)
	decodeJSON(t, resp, &got)
	entry, ok := got.Progress["helper:Series/Some Show/S01E01.mp4"]
	if !ok {
		t.Fatalf("progress after set = %+v, want an entry for the helper key", got.Progress)
	}
	if entry.CurrentTime != 120 || entry.Duration != 1400 {
		t.Errorf("entry = %+v, want CurrentTime=120 Duration=1400", entry)
	}
}
