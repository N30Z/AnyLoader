package updater

import (
	"context"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"time"
)

// CheckInterval is how often the Helper checks for updates in the
// background, in addition to a check shortly after startup
// (HELPER_CONCEPT.md §9).
const CheckInterval = 6 * time.Hour

// selfCheckTimeout/selfCheckInterval bound how long Apply waits for the
// restarted process to report the new version via GET /api/v1/info before
// rolling back (HELPER_CONCEPT.md §9). Variables (not consts) so tests can
// shrink them.
var (
	selfCheckTimeout  = 10 * time.Second
	selfCheckInterval = 200 * time.Millisecond
)

// Updater checks a paired AnyLoader server's GET /api/helper/manifest for
// newer Helper releases and applies them.
type Updater struct {
	CurrentVersion string
	Platform       string // runtime.GOOS, eg "windows" or "darwin"
	Client         *http.Client
	Logger         *slog.Logger

	// PubKey verifies manifest signatures (HELPER_CONCEPT.md §9). New sets
	// this to PublicKey(); tests may override it with a throwaway keypair.
	PubKey ed25519.PublicKey
}

// New constructs an Updater for the running Helper's version and platform.
func New(currentVersion, platform string, logger *slog.Logger) *Updater {
	if logger == nil {
		logger = slog.Default()
	}
	return &Updater{
		CurrentVersion: currentVersion,
		Platform:       platform,
		// Release zips now bundle ffmpeg (tens of MB) — 30s was enough for the
		// JSON manifest but too tight for download() on a slow connection,
		// surfacing as "context deadline exceeded (Client.Timeout ... while
		// reading body)" from the tray's manual update check.
		Client: &http.Client{Timeout: 5 * time.Minute},
		Logger: logger,
		PubKey: PublicKey(),
	}
}

// AssetKey returns the manifest asset key for this platform/arch, eg
// "windows-amd64" or "darwin-universal" (a single fat binary covers both
// macOS architectures).
func (u *Updater) AssetKey() string {
	if u.Platform == "darwin" {
		return "darwin-universal"
	}
	return u.Platform + "-" + runtime.GOARCH
}

// Check fetches and verifies the manifest from origin. It returns (nil, nil)
// if the manifest is missing/equal/older than CurrentVersion. It returns an
// error if the manifest is unreachable, fails signature verification, or
// describes a newer version with no asset for this platform/arch.
func (u *Updater) Check(ctx context.Context, origin string) (*Manifest, error) {
	m, err := FetchManifest(ctx, u.Client, origin)
	if err != nil {
		return nil, err
	}
	if err := m.Verify(u.PubKey); err != nil {
		return nil, err
	}
	if !IsNewer(u.CurrentVersion, m.Version()) {
		return nil, nil
	}
	if _, ok := m.Asset(u.AssetKey()); !ok {
		return nil, fmt.Errorf("updater: manifest %s has no asset for %s", m.Version(), u.AssetKey())
	}
	return m, nil
}

// download fetches the asset for this platform/arch from
// <origin>/api/helper/releases/<path> and verifies its size and SHA-256
// against the manifest.
func (u *Updater) download(ctx context.Context, origin string, m *Manifest) ([]byte, error) {
	asset, ok := m.Asset(u.AssetKey())
	if !ok {
		return nil, fmt.Errorf("updater: no asset for %s", u.AssetKey())
	}

	url := strings.TrimRight(origin, "/") + "/api/helper/releases/" + asset.Path
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return nil, err
	}

	resp, err := u.Client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("updater: GET %s: %s", url, resp.Status)
	}

	data, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, err
	}

	if asset.Size > 0 && int64(len(data)) != asset.Size {
		return nil, fmt.Errorf("updater: asset size mismatch: got %d bytes, manifest says %d", len(data), asset.Size)
	}
	sum := sha256.Sum256(data)
	if !strings.EqualFold(hex.EncodeToString(sum[:]), asset.SHA256) {
		return nil, errors.New("updater: asset checksum mismatch")
	}
	return data, nil
}

// RestartHooks bundles the running-process state Apply needs to hand off
// from the old process to its replacement.
type RestartHooks struct {
	// ExePath is the path to the currently-running executable (os.Executable()).
	ExePath string
	// Args are the original command-line arguments (os.Args[1:]) to preserve
	// across the restart (eg --port, --debug, --background).
	Args []string
	// Addr is the Helper's "127.0.0.1:<port>" listen address, used for the
	// post-restart health check.
	Addr string
	// Shutdown stops the current process's HTTP listener and releases the
	// single-instance lock so the restarted process can bind both. Apply
	// calls this at most once, immediately before spawning the replacement
	// process.
	Shutdown func(context.Context) error
}

// Apply downloads and verifies the release described by m, swaps it into
// place, and restarts the Helper (HELPER_CONCEPT.md §9).
//
// restarted reports whether hooks.Shutdown was called. If true, a
// replacement process now owns the HTTP listener and single-instance lock —
// running either the new version (if it passed its health check) or, after
// rollback, a freshly relaunched copy of the old binary — and the calling
// process must exit immediately. If restarted is false, nothing was changed
// (the failure happened before any state was touched) and the caller should
// continue running normally.
func (u *Updater) Apply(ctx context.Context, origin string, m *Manifest, hooks RestartHooks) (restarted bool, err error) {
	data, err := u.download(ctx, origin, m)
	if err != nil {
		return false, fmt.Errorf("download release: %w", err)
	}

	// Release assets are zips bundling the Helper executable alongside
	// ffmpeg/dylibs (.github/workflows/helper-release.yml) — extract the
	// executable for SwapBinary and write the rest alongside it.
	exeData, extras, err := extractRelease(data, exeName(u.Platform))
	if err != nil {
		return false, fmt.Errorf("extract release: %w", err)
	}

	oldPath, err := SwapBinary(hooks.ExePath, exeData)
	if err != nil {
		return false, fmt.Errorf("swap binary: %w", err)
	}

	if err := writeExtras(filepath.Dir(hooks.ExePath), extras); err != nil {
		u.Logger.Warn("updater: write bundled extras (e.g. ffmpeg)", "error", err)
	}

	if err := hooks.Shutdown(ctx); err != nil {
		u.Logger.Warn("updater: shutdown before restart", "error", err)
	}

	if err := u.spawn(hooks.ExePath, hooks.Args, true); err != nil {
		u.rollback(hooks, oldPath)
		return true, fmt.Errorf("spawn new process: %w (rolled back)", err)
	}

	if err := u.waitHealthy(ctx, hooks.Addr, m.Version()); err != nil {
		u.rollback(hooks, oldPath)
		return true, fmt.Errorf("new process unhealthy: %w (rolled back)", err)
	}

	if err := FinalizeSwap(oldPath); err != nil {
		u.Logger.Warn("updater: remove old binary", "error", err)
	}
	return true, nil
}

// rollback restores the pre-update binary and relaunches it (without
// --post-update-check) after Shutdown has already released the port/lock.
func (u *Updater) rollback(hooks RestartHooks, oldPath string) {
	if err := RollbackBinary(hooks.ExePath, oldPath); err != nil {
		u.Logger.Error("updater: rollback failed, Helper will not restart automatically", "error", err)
		return
	}
	if err := u.spawn(hooks.ExePath, hooks.Args, false); err != nil {
		u.Logger.Error("updater: rollback restart failed, Helper will not restart automatically", "error", err)
	}
}

func (u *Updater) spawn(exePath string, args []string, postUpdateCheck bool) error {
	full := append([]string{}, args...)
	if postUpdateCheck {
		full = append(full, "--post-update-check")
	}
	cmd := exec.Command(exePath, full...)
	return cmd.Start()
}

// waitHealthy polls <addr>/api/v1/info until it reports wantVersion or
// selfCheckTimeout elapses.
func (u *Updater) waitHealthy(ctx context.Context, addr, wantVersion string) error {
	ctx, cancel := context.WithTimeout(ctx, selfCheckTimeout)
	defer cancel()

	url := "http://" + addr + "/api/v1/info"
	ticker := time.NewTicker(selfCheckInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return fmt.Errorf("health check timed out waiting for %s", url)
		case <-ticker.C:
			if ver, err := probeVersion(ctx, url); err == nil && ver == wantVersion {
				return nil
			}
		}
	}
}

func probeVersion(ctx context.Context, url string) (string, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return "", err
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return "", err
	}
	defer resp.Body.Close()

	var info struct {
		HelperVersion string `json:"helper_version"`
	}
	if err := json.NewDecoder(resp.Body).Decode(&info); err != nil {
		return "", err
	}
	return info.HelperVersion, nil
}
