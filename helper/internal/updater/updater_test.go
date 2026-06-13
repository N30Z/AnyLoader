package updater

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"io"
	"log/slog"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"testing"
	"time"
)

func testKeypair(t *testing.T) (ed25519.PublicKey, ed25519.PrivateKey) {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	return pub, priv
}

func newTestUpdater(pub ed25519.PublicKey, client *http.Client) *Updater {
	return &Updater{
		CurrentVersion: "1.0.0",
		Platform:       "windows",
		Client:         client,
		Logger:         slog.New(slog.NewTextHandler(io.Discard, nil)),
		PubKey:         pub,
	}
}

// newOriginServer serves a signed manifest at /api/helper/manifest and the
// given release assets at /api/helper/releases/<path>.
func newOriginServer(t *testing.T, m *Manifest, assets map[string][]byte) *httptest.Server {
	mux := http.NewServeMux()
	mux.HandleFunc("/api/helper/manifest", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		if err := json.NewEncoder(w).Encode(m); err != nil {
			t.Fatal(err)
		}
	})
	for path, data := range assets {
		data := data
		mux.HandleFunc("/api/helper/releases/"+path, func(w http.ResponseWriter, r *http.Request) {
			_, _ = w.Write(data)
		})
	}
	srv := httptest.NewServer(mux)
	t.Cleanup(srv.Close)
	return srv
}

func TestCheckNewerVersionAvailable(t *testing.T) {
	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	m := NewManifest("2.0.0", 1, 1, map[string]Asset{
		u.AssetKey(): {Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: "abc", Size: 1},
	})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, nil)
	u.Client = srv.Client()

	got, err := u.Check(context.Background(), srv.URL)
	if err != nil {
		t.Fatalf("Check: %v", err)
	}
	if got == nil || got.Version() != "2.0.0" {
		t.Fatalf("Check = %v, want manifest version 2.0.0", got)
	}
}

func TestCheckUpToDate(t *testing.T) {
	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	m := NewManifest("1.0.0", 1, 1, map[string]Asset{
		u.AssetKey(): {Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: "abc", Size: 1},
	})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, nil)
	u.Client = srv.Client()

	got, err := u.Check(context.Background(), srv.URL)
	if err != nil {
		t.Fatalf("Check: %v", err)
	}
	if got != nil {
		t.Fatalf("Check = %v, want nil (already up to date)", got)
	}
}

func TestCheckInvalidSignature(t *testing.T) {
	pub, _ := testKeypair(t)
	_, otherPriv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	m := NewManifest("2.0.0", 1, 1, map[string]Asset{
		u.AssetKey(): {Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: "abc", Size: 1},
	})
	if err := m.Sign(otherPriv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, nil)
	u.Client = srv.Client()

	if _, err := u.Check(context.Background(), srv.URL); err != ErrInvalidSignature {
		t.Errorf("Check with wrong key = %v, want ErrInvalidSignature", err)
	}
}

func TestCheckMissingAsset(t *testing.T) {
	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	// Newer version, but no asset for u.AssetKey() ("windows-...").
	m := NewManifest("2.0.0", 1, 1, map[string]Asset{
		"darwin-universal": {Path: "darwin-universal/AnyLoaderHelper", SHA256: "abc", Size: 1},
	})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, nil)
	u.Client = srv.Client()

	if _, err := u.Check(context.Background(), srv.URL); err == nil {
		t.Error("Check with no matching asset = nil error, want error")
	}
}

func TestDownloadSuccess(t *testing.T) {
	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	data := []byte("fake release bytes")
	sum := sha256.Sum256(data)
	asset := Asset{Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: hex.EncodeToString(sum[:]), Size: int64(len(data))}

	m := NewManifest("2.0.0", 1, 1, map[string]Asset{u.AssetKey(): asset})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, map[string][]byte{asset.Path: data})
	u.Client = srv.Client()

	got, err := u.download(context.Background(), srv.URL, m)
	if err != nil {
		t.Fatalf("download: %v", err)
	}
	if string(got) != string(data) {
		t.Errorf("download = %q, want %q", got, data)
	}
}

func TestDownloadChecksumMismatch(t *testing.T) {
	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	data := []byte("fake release bytes")
	asset := Asset{Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: "0000000000000000000000000000000000000000000000000000000000000", Size: int64(len(data))}

	m := NewManifest("2.0.0", 1, 1, map[string]Asset{u.AssetKey(): asset})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, map[string][]byte{asset.Path: data})
	u.Client = srv.Client()

	if _, err := u.download(context.Background(), srv.URL, m); err == nil {
		t.Error("download with bad checksum = nil error, want error")
	}
}

func TestDownloadSizeMismatch(t *testing.T) {
	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, http.DefaultClient)

	data := []byte("fake release bytes")
	sum := sha256.Sum256(data)
	asset := Asset{Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: hex.EncodeToString(sum[:]), Size: int64(len(data)) + 1}

	m := NewManifest("2.0.0", 1, 1, map[string]Asset{u.AssetKey(): asset})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, map[string][]byte{asset.Path: data})
	u.Client = srv.Client()

	if _, err := u.download(context.Background(), srv.URL, m); err == nil {
		t.Error("download with bad size = nil error, want error")
	}
}

// --- Apply integration tests, using a small fake Helper binary (testdata/fakehelper). ---

// buildFakeHelper compiles testdata/fakehelper with the given main.version
// and main.mode ldflags overrides into dir, returning the binary path.
func buildFakeHelper(t *testing.T, dir, name, version, mode string) string {
	out := filepath.Join(dir, name)
	if runtime.GOOS == "windows" {
		out += ".exe"
	}
	ldflags := "-X main.version=" + version + " -X main.mode=" + mode
	cmd := exec.Command("go", "build", "-ldflags", ldflags, "-o", out, "./testdata/fakehelper")
	if out, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("build fakehelper: %v\n%s", err, out)
	}
	return out
}

// zipAsset packages data as the sole file named name in a new zip archive,
// matching the release asset format Apply expects (a zip bundling the
// Helper executable, produced by .github/workflows/helper-release.yml).
func zipAsset(t *testing.T, name string, data []byte) []byte {
	t.Helper()
	var buf bytes.Buffer
	zw := zip.NewWriter(&buf)
	w, err := zw.Create(name)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := w.Write(data); err != nil {
		t.Fatal(err)
	}
	if err := zw.Close(); err != nil {
		t.Fatal(err)
	}
	return buf.Bytes()
}

// freeAddr returns a "127.0.0.1:<port>" address on a currently-unused port.
func freeAddr(t *testing.T) string {
	ln, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	addr := ln.Addr().String()
	ln.Close()
	return addr
}

// killPidFile terminates the process whose pid is recorded in pidFile, if any.
func killPidFile(pidFile string) {
	data, err := os.ReadFile(pidFile)
	if err != nil {
		return
	}
	pid, err := strconv.Atoi(strings.TrimSpace(string(data)))
	if err != nil {
		return
	}
	if proc, err := os.FindProcess(pid); err == nil {
		_ = proc.Kill()
	}
}

// waitForVersion polls <addr>/api/v1/info until it reports want or timeout elapses.
func waitForVersion(t *testing.T, addr, want string, timeout time.Duration) {
	t.Helper()
	deadline := time.Now().Add(timeout)
	url := "http://" + addr + "/api/v1/info"
	for time.Now().Before(deadline) {
		if ver, err := probeVersion(context.Background(), url); err == nil && ver == want {
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatalf("timed out waiting for %s to report version %q", addr, want)
}

func TestApplySuccess(t *testing.T) {
	dir := t.TempDir()
	addr := freeAddr(t)
	pidFile := filepath.Join(dir, "pid")
	exePath := filepath.Join(dir, "helper")
	if runtime.GOOS == "windows" {
		exePath += ".exe"
	}

	oldBin := buildFakeHelper(t, dir, "old", "1.0.0", "serve")
	if data, err := os.ReadFile(oldBin); err != nil {
		t.Fatal(err)
	} else if err := os.WriteFile(exePath, data, 0o755); err != nil {
		t.Fatal(err)
	}

	newBinPath := buildFakeHelper(t, dir, "new", "2.0.0", "serve")
	newData, err := os.ReadFile(newBinPath)
	if err != nil {
		t.Fatal(err)
	}
	zipData := zipAsset(t, exeName("windows"), newData)
	sum := sha256.Sum256(zipData)
	asset := Asset{Path: "fakehelper-new", SHA256: hex.EncodeToString(sum[:]), Size: int64(len(zipData))}

	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, nil)
	m := NewManifest("2.0.0", 1, 1, map[string]Asset{u.AssetKey(): asset})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, map[string][]byte{asset.Path: zipData})
	u.Client = srv.Client()

	oldCmd := exec.Command(exePath, addr, pidFile)
	if err := oldCmd.Start(); err != nil {
		t.Fatalf("start old process: %v", err)
	}
	waitForVersion(t, addr, "1.0.0", 5*time.Second)

	// Shorten the health-check loop so the test doesn't depend on the
	// production 10s/200ms defaults.
	origTimeout, origInterval := selfCheckTimeout, selfCheckInterval
	selfCheckTimeout, selfCheckInterval = 5*time.Second, 50*time.Millisecond
	t.Cleanup(func() { selfCheckTimeout, selfCheckInterval = origTimeout, origInterval })

	hooks := RestartHooks{
		ExePath: exePath,
		Args:    []string{addr, pidFile},
		Addr:    addr,
		Shutdown: func(context.Context) error {
			_ = oldCmd.Process.Kill()
			_ = oldCmd.Wait()
			return nil
		},
	}

	restarted, err := u.Apply(context.Background(), srv.URL, m, hooks)
	t.Cleanup(func() { killPidFile(pidFile) })
	if !restarted {
		t.Fatalf("Apply restarted = false, want true")
	}
	if err != nil {
		t.Fatalf("Apply: %v", err)
	}

	waitForVersion(t, addr, "2.0.0", 5*time.Second)

	if _, err := os.Stat(exePath + ".old"); !os.IsNotExist(err) {
		t.Errorf("%s.old still exists after successful update: err=%v", exePath, err)
	}
}

func TestApplyRollbackOnUnhealthy(t *testing.T) {
	dir := t.TempDir()
	addr := freeAddr(t)
	pidFile := filepath.Join(dir, "pid")
	exePath := filepath.Join(dir, "helper")
	if runtime.GOOS == "windows" {
		exePath += ".exe"
	}

	oldBin := buildFakeHelper(t, dir, "old", "1.0.0", "serve")
	if data, err := os.ReadFile(oldBin); err != nil {
		t.Fatal(err)
	} else if err := os.WriteFile(exePath, data, 0o755); err != nil {
		t.Fatal(err)
	}

	// The "broken" update exits immediately without binding, so it never
	// becomes healthy and never holds the port for rollback to reclaim.
	brokenBinPath := buildFakeHelper(t, dir, "broken", "2.0.0", "crash")
	brokenData, err := os.ReadFile(brokenBinPath)
	if err != nil {
		t.Fatal(err)
	}
	zipData := zipAsset(t, exeName("windows"), brokenData)
	sum := sha256.Sum256(zipData)
	asset := Asset{Path: "fakehelper-broken", SHA256: hex.EncodeToString(sum[:]), Size: int64(len(zipData))}

	pub, priv := testKeypair(t)
	u := newTestUpdater(pub, nil)
	m := NewManifest("2.0.0", 1, 1, map[string]Asset{u.AssetKey(): asset})
	if err := m.Sign(priv); err != nil {
		t.Fatal(err)
	}
	srv := newOriginServer(t, m, map[string][]byte{asset.Path: zipData})
	u.Client = srv.Client()

	oldCmd := exec.Command(exePath, addr, pidFile)
	if err := oldCmd.Start(); err != nil {
		t.Fatalf("start old process: %v", err)
	}
	waitForVersion(t, addr, "1.0.0", 5*time.Second)

	origTimeout, origInterval := selfCheckTimeout, selfCheckInterval
	selfCheckTimeout, selfCheckInterval = 1*time.Second, 50*time.Millisecond
	t.Cleanup(func() { selfCheckTimeout, selfCheckInterval = origTimeout, origInterval })

	hooks := RestartHooks{
		ExePath: exePath,
		Args:    []string{addr, pidFile},
		Addr:    addr,
		Shutdown: func(context.Context) error {
			_ = oldCmd.Process.Kill()
			_ = oldCmd.Wait()
			return nil
		},
	}

	restarted, err := u.Apply(context.Background(), srv.URL, m, hooks)
	t.Cleanup(func() { killPidFile(pidFile) })
	if !restarted {
		t.Fatalf("Apply restarted = false, want true")
	}
	if err == nil {
		t.Fatal("Apply with broken update = nil error, want rollback error")
	}

	// Rollback relaunches the old binary, which should come back up serving
	// the original version.
	waitForVersion(t, addr, "1.0.0", 5*time.Second)

	if _, err := os.Stat(exePath + ".old"); !os.IsNotExist(err) {
		t.Errorf("%s.old still exists after rollback: err=%v", exePath, err)
	}
}
