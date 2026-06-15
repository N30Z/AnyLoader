package server

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/config"
	"github.com/N30Z/AnyLoader/helper/internal/downloads"
)

// newLogTestServer builds a paired test server with LogDir set to logDir,
// returning the server and the bearer token issued during pairing.
func newLogTestServer(t *testing.T, logDir string) (*httptest.Server, string) {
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

	pairing := auth.NewManager(tokens, fakeApprover{approve: true})

	handler := New(Options{
		Config:        cfgStore,
		Tokens:        tokens,
		Pairing:       pairing,
		Downloads:     queue,
		Bus:           bus,
		HelperVersion: "test",
		Platform:      "test",
		LogDir:        logDir,
	})

	srv := httptest.NewServer(handler)
	t.Cleanup(srv.Close)

	resp, err := http.Post(srv.URL+"/api/v1/pair", "application/json",
		strings.NewReader(`{"origin":"http://localhost:5173","client_name":"test-client"}`))
	if err != nil {
		t.Fatalf("POST /pair: %v", err)
	}
	var pairResp pairResponse
	decodeJSON(t, resp, &pairResp)

	return srv, pairResp.Token
}

// TestHandleLog verifies GET /api/v1/log requires auth and serves helper.log's
// contents — used by the SPA to relay the Helper's log to the AnyLoader server
// (HELPER_CONCEPT.md).
func TestHandleLog(t *testing.T) {
	logDir := t.TempDir()
	content := "hello from helper.log\n"
	if err := os.WriteFile(filepath.Join(logDir, "helper.log"), []byte(content), 0o644); err != nil {
		t.Fatalf("WriteFile: %v", err)
	}

	srv, token := newLogTestServer(t, logDir)

	// Without a token: unauthorized.
	resp, err := http.Get(srv.URL + "/api/v1/log")
	if err != nil {
		t.Fatalf("GET /log (no token): %v", err)
	}
	resp.Body.Close()
	if resp.StatusCode != http.StatusUnauthorized {
		t.Errorf("no token: status = %d, want %d", resp.StatusCode, http.StatusUnauthorized)
	}

	// With a valid token: serves the file's contents.
	req, err := http.NewRequest(http.MethodGet, srv.URL+"/api/v1/log", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err = http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET /log (with token): %v", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("with token: status = %d, want %d", resp.StatusCode, http.StatusOK)
	}
	got, err := io.ReadAll(resp.Body)
	if err != nil {
		t.Fatalf("read body: %v", err)
	}
	if string(got) != content {
		t.Errorf("body = %q, want %q", got, content)
	}
}

// TestHandleLogMissingFile verifies a 404 not_found is returned when
// helper.log doesn't exist yet.
func TestHandleLogMissingFile(t *testing.T) {
	srv, token := newLogTestServer(t, t.TempDir())

	req, err := http.NewRequest(http.MethodGet, srv.URL+"/api/v1/log", nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	req.Header.Set("Authorization", "Bearer "+token)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("GET /log: %v", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusNotFound {
		t.Errorf("status = %d, want %d", resp.StatusCode, http.StatusNotFound)
	}
}
