// Command fakehelper is a minimal stand-in for the AnyLoader Helper binary,
// used by internal/updater's Apply integration tests. It serves
// GET /api/v1/info (the endpoint waitHealthy polls) reporting a
// build-time-injected version, and writes its own pid to a file so tests can
// terminate it. With mode=crash (set via -ldflags -X) it exits immediately
// without binding, simulating a broken update that never becomes healthy.
package main

import (
	"encoding/json"
	"net"
	"net/http"
	"os"
	"strconv"
)

var (
	version = "dev"
	mode    = "serve"
)

func main() {
	if mode == "crash" {
		os.Exit(1)
	}

	addr := os.Args[1]
	if len(os.Args) > 2 && os.Args[2] != "" {
		_ = os.WriteFile(os.Args[2], []byte(strconv.Itoa(os.Getpid())), 0o644)
	}

	ln, err := net.Listen("tcp", addr)
	if err != nil {
		os.Exit(1)
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/api/v1/info", func(w http.ResponseWriter, r *http.Request) {
		_ = json.NewEncoder(w).Encode(map[string]string{"helper_version": version})
	})
	_ = http.Serve(ln, mux)
}
