package server

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/config"
	"github.com/N30Z/AnyLoader/helper/internal/downloads"
)

// fakeApprover approves or rejects every pairing request without prompting.
type fakeApprover struct{ approve bool }

func (f fakeApprover) RequestApproval(_ context.Context, _ auth.PairingRequest) (bool, error) {
	return f.approve, nil
}

// newTestServer builds a Server with an isolated token store and config,
// redirecting config.Save() to a temp directory so tests never touch the
// real user config dir.
func newTestServer(t *testing.T, approve bool) (*httptest.Server, *auth.TokenStore, *ConfigStore, *downloads.Queue) {
	t.Helper()

	t.Setenv("XDG_CONFIG_HOME", t.TempDir())

	tokens, err := auth.NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}

	cfgStore := NewConfigStore(config.Default())
	bus := downloads.NewEventBus()
	queue := downloads.NewQueue(cfgStore.LibraryPath, bus, nil)

	ctx, cancel := context.WithCancel(context.Background())
	t.Cleanup(cancel)
	queue.Start(ctx, 1)

	pairing := auth.NewManager(tokens, fakeApprover{approve: approve})

	handler := New(Options{
		Config:        cfgStore,
		Tokens:        tokens,
		Pairing:       pairing,
		Downloads:     queue,
		Bus:           bus,
		HelperVersion: "test",
		Platform:      "test",
	})

	srv := httptest.NewServer(handler)
	t.Cleanup(srv.Close)

	return srv, tokens, cfgStore, queue
}

func decodeJSON(t *testing.T, resp *http.Response, v any) {
	t.Helper()
	defer resp.Body.Close()
	if err := json.NewDecoder(resp.Body).Decode(v); err != nil {
		t.Fatalf("decode response: %v", err)
	}
}

func TestPairingFlow(t *testing.T) {
	srv, _, _, _ := newTestServer(t, true)

	// GET /info is unauthenticated and reports paired=false before pairing.
	resp, err := http.Get(srv.URL + "/api/v1/info")
	if err != nil {
		t.Fatalf("GET /info: %v", err)
	}
	var info infoResponse
	decodeJSON(t, resp, &info)
	if info.Paired {
		t.Error("expected paired=false before pairing")
	}
	if info.APIVersion != APIVersion {
		t.Errorf("api_version = %d, want %d", info.APIVersion, APIVersion)
	}

	// POST /pair with an invalid origin is rejected before any approval step.
	resp, err = http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(`{"origin":"http://example.com","client_name":"bad"}`))
	if err != nil {
		t.Fatalf("POST /pair (invalid origin): %v", err)
	}
	if resp.StatusCode != http.StatusBadRequest {
		t.Errorf("invalid origin: status = %d, want %d", resp.StatusCode, http.StatusBadRequest)
	}
	resp.Body.Close()

	// POST /pair with a valid (localhost) origin succeeds and issues a token.
	pairOrigin := "http://localhost:5173"
	resp, err = http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(fmt.Sprintf(`{"origin":%q,"client_name":"test-client"}`, pairOrigin)))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("POST /pair: status = %d, want %d", resp.StatusCode, http.StatusOK)
	}
	var pairResp pairResponse
	decodeJSON(t, resp, &pairResp)
	if pairResp.Token == "" || !strings.HasPrefix(pairResp.Token, auth.TokenPrefix) {
		t.Fatalf("pair response token = %q, want %s<hex>", pairResp.Token, auth.TokenPrefix)
	}
	if pairResp.ClientID == "" {
		t.Error("pair response client_id is empty")
	}

	// GET /info now reports paired=true.
	resp, err = http.Get(srv.URL + "/api/v1/info")
	if err != nil {
		t.Fatalf("GET /info (after pairing): %v", err)
	}
	decodeJSON(t, resp, &info)
	if !info.Paired {
		t.Error("expected paired=true after pairing")
	}

	// Authenticated endpoint without a token is rejected.
	resp, err = http.Get(srv.URL + "/api/v1/library")
	if err != nil {
		t.Fatalf("GET /library (no token): %v", err)
	}
	if resp.StatusCode != http.StatusUnauthorized {
		t.Errorf("no token: status = %d, want %d", resp.StatusCode, http.StatusUnauthorized)
	}
	resp.Body.Close()

	// Authenticated endpoint with a valid token + matching Origin succeeds.
	req, err := http.NewRequest(http.MethodGet, srv.URL+"/api/v1/library", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Authorization", "Bearer "+pairResp.Token)
	req.Header.Set("Origin", pairOrigin)
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET /library (with token): %v", err)
	}
	if resp.StatusCode != http.StatusOK {
		t.Errorf("with token: status = %d, want %d", resp.StatusCode, http.StatusOK)
	}
	resp.Body.Close()

	// Same token with a mismatched Origin is rejected (DNS-rebinding defense).
	req, err = http.NewRequest(http.MethodGet, srv.URL+"/api/v1/library", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Authorization", "Bearer "+pairResp.Token)
	req.Header.Set("Origin", "http://evil.example")
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET /library (mismatched origin): %v", err)
	}
	if resp.StatusCode != http.StatusForbidden {
		t.Errorf("mismatched origin: status = %d, want %d", resp.StatusCode, http.StatusForbidden)
	}
	resp.Body.Close()
}

func TestPairingFlow_Rejected(t *testing.T) {
	srv, _, _, _ := newTestServer(t, false)

	resp, err := http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(`{"origin":"http://localhost:5173","client_name":"test-client"}`))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusForbidden {
		t.Fatalf("status = %d, want %d", resp.StatusCode, http.StatusForbidden)
	}

	var body map[string]map[string]string
	decodeJSON(t, resp, &body)
	if got := body["error"]["code"]; got != string(CodePairingRejected) {
		t.Errorf("error.code = %q, want %q", got, CodePairingRejected)
	}
}

// TestPrivateNetworkAccessHeader verifies HELPER_CONCEPT.md §6: every
// response — not just GET /api/v1/info — carries
// Access-Control-Allow-Private-Network: true. The Helper only ever binds to
// 127.0.0.1, so any cross-origin request from a non-loopback page (the
// normal Server Mode case) triggers Chrome's Private Network Access
// preflight for *every* request, including the POST /api/v1/pair preflight
// used for pairing. Missing this header on that preflight surfaces to the
// page as an opaque "Failed to fetch" with nothing reaching the application.
func TestPrivateNetworkAccessHeader(t *testing.T) {
	srv, _, _, _ := newTestServer(t, true)

	for _, tc := range []struct {
		method, path string
	}{
		{http.MethodGet, "/api/v1/info"},
		{http.MethodOptions, "/api/v1/pair"},
	} {
		req, err := http.NewRequest(tc.method, srv.URL+tc.path, nil)
		if err != nil {
			t.Fatalf("new request %s %s: %v", tc.method, tc.path, err)
		}
		req.Header.Set("Origin", "https://anyloader.example")
		if tc.method == http.MethodOptions {
			req.Header.Set("Access-Control-Request-Method", "POST")
			req.Header.Set("Access-Control-Request-Private-Network", "true")
		}
		resp, err := http.DefaultClient.Do(req)
		if err != nil {
			t.Fatalf("%s %s: %v", tc.method, tc.path, err)
		}
		resp.Body.Close()

		if got := resp.Header.Get("Access-Control-Allow-Private-Network"); got != "true" {
			t.Errorf("%s %s: Access-Control-Allow-Private-Network = %q, want %q", tc.method, tc.path, got, "true")
		}
	}
}

// TestLibraryAccessBeforePairing verifies HELPER_CONCEPT.md §15b: GET/POST
// /api/v1/library* must be reachable without a token while no client has
// paired yet (so the user can pick a library folder before pairing), and
// must require the normal Bearer token once any client has paired.
func TestLibraryAccessBeforePairing(t *testing.T) {
	srv, _, _, _ := newTestServer(t, true)

	// Before pairing: GET /library works without a token.
	resp, err := http.Get(srv.URL + "/api/v1/library")
	if err != nil {
		t.Fatalf("GET /library (unpaired): %v", err)
	}
	if resp.StatusCode != http.StatusOK {
		t.Errorf("unpaired GET /library: status = %d, want %d", resp.StatusCode, http.StatusOK)
	}
	resp.Body.Close()

	// ... and CORS reflects a valid origin, just like /pair's bootstrap rule.
	req, err := http.NewRequest(http.MethodGet, srv.URL+"/api/v1/library", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Origin", "http://localhost:5173")
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET /library (unpaired, with origin): %v", err)
	}
	if got := resp.Header.Get("Access-Control-Allow-Origin"); got != "http://localhost:5173" {
		t.Errorf("Access-Control-Allow-Origin = %q, want %q", got, "http://localhost:5173")
	}
	resp.Body.Close()

	// Pair a client.
	resp, err = http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(`{"origin":"http://localhost:5173","client_name":"test-client"}`))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	var pairResp pairResponse
	decodeJSON(t, resp, &pairResp)

	// After pairing: GET /library without a token is rejected.
	resp, err = http.Get(srv.URL + "/api/v1/library")
	if err != nil {
		t.Fatalf("GET /library (paired, no token): %v", err)
	}
	if resp.StatusCode != http.StatusUnauthorized {
		t.Errorf("paired GET /library without token: status = %d, want %d", resp.StatusCode, http.StatusUnauthorized)
	}
	resp.Body.Close()

	// ... but works with the issued token.
	req, err = http.NewRequest(http.MethodGet, srv.URL+"/api/v1/library", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Authorization", "Bearer "+pairResp.Token)
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET /library (paired, with token): %v", err)
	}
	if resp.StatusCode != http.StatusOK {
		t.Errorf("paired GET /library with token: status = %d, want %d", resp.StatusCode, http.StatusOK)
	}
	resp.Body.Close()
}

// TestLibraryFilesAndStream verifies GET /api/v1/library/files and
// GET /api/v1/library/stream: reachable without a token before pairing
// (HELPER_CONCEPT.md §15b), gated behind the bearer token afterwards, and
// that /library/stream rejects non-video paths and serves the file with
// Range support once authorized.
func TestLibraryFilesAndStream(t *testing.T) {
	srv, _, cfgStore, _ := newTestServer(t, true)

	libraryDir := t.TempDir()
	seriesDir := filepath.Join(libraryDir, "Series", "Some Show", "Season 01")
	if err := os.MkdirAll(seriesDir, 0o755); err != nil {
		t.Fatalf("MkdirAll: %v", err)
	}
	content := []byte("video bytes")
	if err := os.WriteFile(filepath.Join(seriesDir, "S01E01.mp4"), content, 0o644); err != nil {
		t.Fatalf("WriteFile: %v", err)
	}
	if err := cfgStore.SetLibraryPath(libraryDir); err != nil {
		t.Fatalf("SetLibraryPath: %v", err)
	}

	// Before pairing: /library/files works without a token.
	resp, err := http.Get(srv.URL + "/api/v1/library/files?path=" + url.QueryEscape("Series/Some Show"))
	if err != nil {
		t.Fatalf("GET /library/files (unpaired): %v", err)
	}
	var filesResp filesResponse
	decodeJSON(t, resp, &filesResp)
	if len(filesResp.Files) != 1 || filesResp.Files[0].Path != "Series/Some Show/Season 01/S01E01.mp4" {
		t.Fatalf("unpaired /library/files = %+v, want one entry for S01E01.mp4", filesResp.Files)
	}

	// /library/stream rejects non-video extensions.
	resp, err = http.Get(srv.URL + "/api/v1/library/stream?path=" + url.QueryEscape("Series/Some Show/series.json"))
	if err != nil {
		t.Fatalf("GET /library/stream (non-video): %v", err)
	}
	if resp.StatusCode != http.StatusBadRequest {
		t.Errorf("/library/stream non-video: status = %d, want %d", resp.StatusCode, http.StatusBadRequest)
	}
	resp.Body.Close()

	// Before pairing: /library/stream serves the video without a token.
	resp, err = http.Get(srv.URL + "/api/v1/library/stream?path=" + url.QueryEscape("Series/Some Show/Season 01/S01E01.mp4"))
	if err != nil {
		t.Fatalf("GET /library/stream (unpaired): %v", err)
	}
	got, err := io.ReadAll(resp.Body)
	resp.Body.Close()
	if err != nil {
		t.Fatalf("read body: %v", err)
	}
	if !bytes.Equal(got, content) {
		t.Errorf("unpaired /library/stream body = %q, want %q", got, content)
	}

	// Pair a client.
	resp, err = http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(`{"origin":"http://localhost:5173","client_name":"test-client"}`))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	var pairResp pairResponse
	decodeJSON(t, resp, &pairResp)

	// After pairing: both endpoints require the bearer token.
	for _, path := range []string{
		"/api/v1/library/files?path=" + url.QueryEscape("Series/Some Show"),
		"/api/v1/library/stream?path=" + url.QueryEscape("Series/Some Show/Season 01/S01E01.mp4"),
	} {
		resp, err = http.Get(srv.URL + path)
		if err != nil {
			t.Fatalf("GET %s (paired, no token): %v", path, err)
		}
		if resp.StatusCode != http.StatusUnauthorized {
			t.Errorf("paired GET %s without token: status = %d, want %d", path, resp.StatusCode, http.StatusUnauthorized)
		}
		resp.Body.Close()

		req, err := http.NewRequest(http.MethodGet, srv.URL+path, nil)
		if err != nil {
			t.Fatalf("new request: %v", err)
		}
		req.Header.Set("Authorization", "Bearer "+pairResp.Token)
		resp, err = http.DefaultClient.Do(req)
		if err != nil {
			t.Fatalf("GET %s (paired, with token): %v", path, err)
		}
		if resp.StatusCode != http.StatusOK {
			t.Errorf("paired GET %s with token: status = %d, want %d", path, resp.StatusCode, http.StatusOK)
		}
		resp.Body.Close()
	}
}

// TestLibraryPreflightAfterPairing verifies that once a client has paired,
// CORS preflight (OPTIONS) requests to authenticated endpoints like
// /api/v1/library reflect Access-Control-Allow-Origin for the paired origin —
// even though preflight requests never carry the Authorization header that
// the actual-request CORS check (and authMiddleware) rely on. Without this,
// Chrome blocks the preflight and the real GET never goes out, breaking every
// authenticated endpoint after pairing.
func TestLibraryPreflightAfterPairing(t *testing.T) {
	srv, _, _, _ := newTestServer(t, true)

	pairOrigin := "http://192.168.179.59:4001"
	resp, err := http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(fmt.Sprintf(`{"origin":%q,"client_name":"test-client"}`, pairOrigin)))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	resp.Body.Close()

	// Preflight from the paired origin reflects Access-Control-Allow-Origin.
	req, err := http.NewRequest(http.MethodOptions, srv.URL+"/api/v1/library", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Origin", pairOrigin)
	req.Header.Set("Access-Control-Request-Method", "GET")
	req.Header.Set("Access-Control-Request-Headers", "Authorization")
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("OPTIONS /library (paired origin): %v", err)
	}
	resp.Body.Close()
	if got := resp.Header.Get("Access-Control-Allow-Origin"); got != pairOrigin {
		t.Errorf("Access-Control-Allow-Origin = %q, want %q", got, pairOrigin)
	}

	// Preflight from a different, unpaired origin does not get reflected.
	req, err = http.NewRequest(http.MethodOptions, srv.URL+"/api/v1/library", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Origin", "http://evil.example")
	req.Header.Set("Access-Control-Request-Method", "GET")
	req.Header.Set("Access-Control-Request-Headers", "Authorization")
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("OPTIONS /library (unpaired origin): %v", err)
	}
	resp.Body.Close()
	if got := resp.Header.Get("Access-Control-Allow-Origin"); got != "" {
		t.Errorf("Access-Control-Allow-Origin = %q, want empty for unpaired origin", got)
	}
}

// TestEnqueueDownloadFlow pairs a client, configures the library root, enqueues
// a download from a small streaming HTTP server, and polls GET /downloads
// until the item transitions from queued/downloading to completed.
func TestEnqueueDownloadFlow(t *testing.T) {
	srv, _, cfgStore, _ := newTestServer(t, true)

	libraryDir := t.TempDir()
	if err := cfgStore.SetLibraryPath(libraryDir); err != nil {
		t.Fatalf("SetLibraryPath: %v", err)
	}

	content := []byte("hello from the enqueue/status integration test")
	fileSrv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// No Accept-Ranges/Content-Length: forces the streaming fallback,
		// matching downloads.TestDownloadCandidate_StreamFallback.
		w.Header().Set("Transfer-Encoding", "chunked")
		_, _ = w.Write(content)
	}))
	defer fileSrv.Close()

	// Pair to obtain a bearer token.
	pairOrigin := "http://localhost:5173"
	resp, err := http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(fmt.Sprintf(`{"origin":%q,"client_name":"test-client"}`, pairOrigin)))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	var pairResp pairResponse
	decodeJSON(t, resp, &pairResp)

	authedRequest := func(method, path string, body []byte) *http.Response {
		t.Helper()
		var reader *bytes.Reader
		if body != nil {
			reader = bytes.NewReader(body)
		} else {
			reader = bytes.NewReader(nil)
		}
		req, err := http.NewRequest(method, srv.URL+path, reader)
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

	enqueueBody, err := json.Marshal(downloads.EnqueueRequest{
		Title: "Test Movie",
		Kind:  "movie",
		Candidates: []downloads.Candidate{
			{URL: fileSrv.URL},
		},
	})
	if err != nil {
		t.Fatalf("marshal enqueue request: %v", err)
	}

	resp = authedRequest(http.MethodPost, "/api/v1/downloads", enqueueBody)
	if resp.StatusCode != http.StatusOK {
		body, _ := json.Marshal(resp.Header)
		t.Fatalf("POST /downloads: status = %d, headers = %s", resp.StatusCode, body)
	}
	var enqueueResp enqueueResponse
	decodeJSON(t, resp, &enqueueResp)
	if enqueueResp.ID == "" {
		t.Fatal("enqueue response id is empty")
	}

	// Poll GET /downloads until the item shows up as completed.
	deadline := time.Now().Add(5 * time.Second)
	var snapshot downloads.Snapshot
	for {
		resp = authedRequest(http.MethodGet, "/api/v1/downloads", nil)
		decodeJSON(t, resp, &snapshot)

		found := false
		for _, c := range snapshot.Completed {
			if c.ID == enqueueResp.ID {
				found = true
				if c.Status != string(downloads.StatusCompleted) {
					t.Fatalf("download %s finished with status %q, error %q", c.ID, c.Status, c.Error)
				}
			}
		}
		if found {
			break
		}
		if time.Now().After(deadline) {
			t.Fatalf("timed out waiting for download %s to complete; snapshot = %+v", enqueueResp.ID, snapshot)
		}
		time.Sleep(50 * time.Millisecond)
	}

	dest := filepath.Join(libraryDir, "Movies", "Test Movie.mp4")
	got, err := os.ReadFile(dest)
	if err != nil {
		t.Fatalf("ReadFile(%s): %v", dest, err)
	}
	if !bytes.Equal(got, content) {
		t.Errorf("downloaded content = %q, want %q", got, content)
	}
}
