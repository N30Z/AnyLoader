// Command anyloader-helper is the AnyLoader Helper companion service
// (docs/HELPER_CONCEPT.md): a local HTTP/WS API on 127.0.0.1 that resolves
// the configured library path and runs the download queue.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/signal"
	"path/filepath"
	"runtime"
	"syscall"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/config"
	"github.com/N30Z/AnyLoader/helper/internal/downloads"
	"github.com/N30Z/AnyLoader/helper/internal/logging"
	"github.com/N30Z/AnyLoader/helper/internal/platform"
	"github.com/N30Z/AnyLoader/helper/internal/progress"
	"github.com/N30Z/AnyLoader/helper/internal/server"
	"github.com/N30Z/AnyLoader/helper/internal/tray"
	"github.com/N30Z/AnyLoader/helper/internal/updater"
)

// Version is the AnyLoader Helper release version, reported via
// GET /api/v1/info (HELPER_CONCEPT.md §5) and compared against
// internal/updater manifests. A var (not const) so .github/workflows/helper-release.yml
// can set it via -ldflags "-X main.Version=<tag>" at build time; defaults to
// "0.0.0-dev" for local/dev builds so IsNewer always sees a real release as newer.
var Version = "0.0.0-dev"

// portFallbackRange is the number of alternate ports tried after the
// preferred one (HELPER_CONCEPT.md §6: 53212-53215, i.e. DefaultPort + 1..4).
const portFallbackRange = 4

func main() {
	background := flag.Bool("background", false, "run without an interactive pairing approver")
	debug := flag.Bool("debug", false, "enable debug logging")
	port := flag.Int("port", 0, "override the configured listen port")
	postUpdateCheck := flag.Bool("post-update-check", false, "internal flag set when relaunched after a self-update")
	flag.Parse()

	level := slog.LevelInfo
	if *debug {
		level = slog.LevelDebug
	}

	// The Windows release build is "-H=windowsgui" and has no console for
	// stderr to go to, so also persist logs to a size-capped helper.log
	// (HELPER_CONCEPT.md) — this is the only way to diagnose issues like
	// ffmpeg failures on that platform.
	out := io.Writer(os.Stderr)
	if dir, err := config.Dir(); err == nil {
		if fw, err := logging.NewFileWriter(dir, logging.DefaultMaxBytes); err == nil {
			// fw must come first: on a -H=windowsgui build os.Stderr has no
			// backing console and Write returns an error, which would make
			// io.MultiWriter bail out before reaching fw if stderr were first.
			out = io.MultiWriter(fw, os.Stderr)
			defer fw.Close()
		}
	}
	logger := slog.New(slog.NewTextHandler(out, &slog.HandlerOptions{Level: level}))
	slog.SetDefault(logger)

	if err := run(*background, *port, *postUpdateCheck, logger); err != nil {
		logger.Error("fatal", "error", err)
		os.Exit(1)
	}
}

func run(background bool, portOverride int, postUpdateCheck bool, logger *slog.Logger) error {
	release, acquired := platform.AcquireSingleInstanceLock()
	if !acquired {
		return errors.New("another instance of AnyLoader Helper is already running")
	}
	defer release()

	cfg, err := config.Load()
	if err != nil {
		return fmt.Errorf("load config: %w", err)
	}
	if portOverride != 0 {
		cfg.Port = portOverride
	}

	configDir, err := config.Dir()
	if err != nil {
		return fmt.Errorf("config dir: %w", err)
	}

	tokens, err := auth.NewTokenStore(filepath.Join(configDir, "tokens.json"))
	if err != nil {
		return fmt.Errorf("open token store: %w", err)
	}

	progressStore, err := progress.Open(filepath.Join(configDir, "progress.json"))
	if err != nil {
		return fmt.Errorf("open progress store: %w", err)
	}

	cfgStore := server.NewConfigStore(cfg)

	if cfgStore.AutostartEnabled() {
		if err := platform.SetAutostart(true); err != nil {
			logger.Warn("enable autostart", "error", err)
		}
	}

	if root := cfgStore.LibraryPath(); root != "" {
		if err := downloads.CleanupOrphans(root, downloads.OrphanMaxAge); err != nil {
			logger.Warn("cleanup orphaned downloads", "error", err)
		}
	}

	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()

	// manualUpdateCh lets the tray's "Check for updates…" item trigger an
	// immediate check (HELPER_CONCEPT.md §9: "Ticker 6h + 'Jetzt prüfen'");
	// runUpdateLoop below owns the receive side.
	manualUpdateCh := make(chan chan error)
	checkForUpdates := func(ctx context.Context) error {
		respCh := make(chan error, 1)
		select {
		case manualUpdateCh <- respCh:
		case <-ctx.Done():
			return ctx.Err()
		}
		select {
		case err := <-respCh:
			return err
		case <-ctx.Done():
			return ctx.Err()
		}
	}

	bus := downloads.NewEventBus()
	queue := downloads.NewQueue(cfgStore.LibraryPath, bus, logger)
	queue.Start(ctx, 2)

	go runAutostartHealLoop(ctx, cfgStore, logger)

	// --background has no tray to show the pairing Allow/Deny popup, so
	// pairing requests are rejected outright rather than blocking for the
	// full 60s pairing timeout.
	var approver auth.Approver = autoRejectApprover{}
	var trayInstance *tray.Tray
	if !background {
		trayInstance = tray.New(tray.Options{
			Version:         Version,
			Platform:        runtime.GOOS,
			Port:            cfg.Port,
			ConfigDir:       configDir,
			Config:          cfgStore,
			Tokens:          tokens,
			Downloads:       queue,
			Logger:          logger,
			CheckForUpdates: checkForUpdates,
		})
		approver = trayInstance.Approver()
	}
	pairing := auth.NewManager(tokens, approver)

	capabilities := []string{"downloads", "library"}
	if _, err := downloads.FindFFmpeg(); err == nil {
		capabilities = append(capabilities, "hls")
	}

	handler := server.New(server.Options{
		Config:        cfgStore,
		Tokens:        tokens,
		Pairing:       pairing,
		Downloads:     queue,
		Bus:           bus,
		Progress:      progressStore,
		HelperVersion: Version,
		Platform:      runtime.GOOS,
		Capabilities:  capabilities,
		Logger:        logger,
		LogDir:        configDir,
	})

	listener, boundPort, err := listen(cfg.Port)
	if err != nil {
		return fmt.Errorf("listen: %w", err)
	}
	if boundPort != cfg.Port {
		if err := cfgStore.SetPort(boundPort); err != nil {
			logger.Warn("persist fallback port", "error", err)
		}
	}

	httpServer := &http.Server{Handler: handler}

	go func() {
		if err := httpServer.Serve(listener); err != nil && !errors.Is(err, http.ErrServerClosed) {
			logger.Error("http server", "error", err)
		}
	}()

	logger.Info("AnyLoader Helper listening", "addr", listener.Addr().String(), "version", Version)

	upd := updater.New(Version, runtime.GOOS, logger)
	hooksFn := func() updater.RestartHooks {
		exePath, err := os.Executable()
		if err != nil {
			exePath = os.Args[0]
		}
		return updater.RestartHooks{
			ExePath: exePath,
			Args:    filterArgs(os.Args[1:]),
			Addr:    listener.Addr().String(),
			Shutdown: func(shutdownCtx context.Context) error {
				err := httpServer.Shutdown(shutdownCtx)
				release()
				return err
			},
		}
	}
	go runUpdateLoop(ctx, upd, cfgStore, postUpdateCheck, manualUpdateCh, hooksFn, logger)

	if trayInstance != nil {
		trayInstance.Run(ctx, stop)
	} else {
		<-ctx.Done()
	}

	shutdownCtx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_ = httpServer.Shutdown(shutdownCtx)
	return nil
}

// autostartHealInterval is how often runAutostartHealLoop re-asserts the
// Run-key entry while autostart is enabled. Windows Defender's behavioral
// heuristics (Behavior:Win32/DefenseEvasion.A!ml) can flag an unsigned
// binary that writes a Run key and treat the entry itself as malware
// persistence, silently deleting it as "remediation" — re-writing it
// periodically recovers from that without requiring the user to notice and
// re-toggle the tray checkbox.
const autostartHealInterval = 30 * time.Minute

// runAutostartHealLoop re-applies platform.SetAutostart(true) on an interval
// for as long as the user's autostart preference remains enabled, healing a
// Run-key entry that an AV product removed after the initial write at
// startup (see autostartHealInterval).
func runAutostartHealLoop(ctx context.Context, cfgStore *server.ConfigStore, logger *slog.Logger) {
	ticker := time.NewTicker(autostartHealInterval)
	defer ticker.Stop()

	for {
		select {
		case <-ctx.Done():
			return
		case <-ticker.C:
			if !cfgStore.AutostartEnabled() {
				continue
			}
			if err := platform.SetAutostart(true); err != nil {
				logger.Warn("re-assert autostart", "error", err)
			}
		}
	}
}

// listen binds 127.0.0.1:<preferred>, falling back to the next
// portFallbackRange ports if it is unavailable (HELPER_CONCEPT.md §6).
func listen(preferred int) (net.Listener, int, error) {
	if preferred <= 0 {
		preferred = config.DefaultPort
	}

	var lastErr error
	for p := preferred; p < preferred+1+portFallbackRange; p++ {
		ln, err := net.Listen("tcp", fmt.Sprintf("127.0.0.1:%d", p))
		if err == nil {
			return ln, p, nil
		}
		lastErr = err
	}
	return nil, 0, lastErr
}

// autoRejectApprover rejects all pairing requests — used for --background
// mode, which has no tray to show the Allow/Deny popup.
type autoRejectApprover struct{}

func (autoRejectApprover) RequestApproval(_ context.Context, _ auth.PairingRequest) (bool, error) {
	return false, nil
}

// runUpdateLoop checks ConfigStore.UpdateSourceOrigin for newer Helper
// releases shortly after startup and every updater.CheckInterval thereafter,
// plus on demand via manualCh (the tray's "Check for updates…" item),
// (HELPER_CONCEPT.md §9). If an update is applied, the replacement process
// takes over the listener and single-instance lock (via hooksFn's Shutdown)
// and this process exits immediately.
func runUpdateLoop(ctx context.Context, upd *updater.Updater, cfgStore *server.ConfigStore, postUpdateCheck bool, manualCh <-chan chan error, hooksFn func() updater.RestartHooks, logger *slog.Logger) {
	check := func() error {
		origin := cfgStore.UpdateSourceOrigin()
		if origin == "" {
			return nil
		}

		m, err := upd.Check(ctx, origin)
		if err != nil {
			return err
		}
		if m == nil {
			return nil
		}

		logger.Info("update available", "version", m.Version())
		restarted, err := upd.Apply(ctx, origin, m, hooksFn())
		if restarted {
			if err != nil {
				logger.Error("update rollback", "error", err)
			} else {
				logger.Info("update applied, restarting", "version", m.Version())
			}
			os.Exit(0)
		}
		return err
	}

	// A process relaunched after a self-update has nothing new to find yet,
	// so its first check waits a full cycle rather than ~30s.
	initialDelay := 30 * time.Second
	if postUpdateCheck {
		initialDelay = updater.CheckInterval
	}

	timer := time.NewTimer(initialDelay)
	defer timer.Stop()

	for {
		select {
		case <-ctx.Done():
			return
		case <-timer.C:
			if err := check(); err != nil {
				logger.Warn("update check failed", "error", err)
			}
			timer.Reset(updater.CheckInterval)
		case respCh := <-manualCh:
			respCh <- check()
		}
	}
}

// filterArgs strips --post-update-check/-post-update-check from args so
// Updater.Apply can append a single canonical copy for the relaunched
// process.
func filterArgs(args []string) []string {
	out := make([]string, 0, len(args))
	for _, a := range args {
		if a == "--post-update-check" || a == "-post-update-check" {
			continue
		}
		out = append(out, a)
	}
	return out
}
