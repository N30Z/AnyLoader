// Command anyloader-helper is the AnyLoader Helper companion service
// (docs/HELPER_CONCEPT.md): a local HTTP/WS API on 127.0.0.1 that resolves
// the configured library path and runs the download queue.
package main

import (
	"context"
	"errors"
	"flag"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"runtime"
	"syscall"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/config"
	"github.com/N30Z/AnyLoader/helper/internal/downloads"
	"github.com/N30Z/AnyLoader/helper/internal/platform"
	"github.com/N30Z/AnyLoader/helper/internal/server"
	"github.com/N30Z/AnyLoader/helper/internal/tray"
)

// Version is the AnyLoader Helper release version, reported via
// GET /api/v1/info (HELPER_CONCEPT.md §5).
const Version = "0.1.0"

// portFallbackRange is the number of alternate ports tried after the
// preferred one (HELPER_CONCEPT.md §6: 53212-53215, i.e. DefaultPort + 1..4).
const portFallbackRange = 4

func main() {
	background := flag.Bool("background", false, "run without an interactive pairing approver")
	debug := flag.Bool("debug", false, "enable debug logging")
	port := flag.Int("port", 0, "override the configured listen port")
	flag.Parse()

	level := slog.LevelInfo
	if *debug {
		level = slog.LevelDebug
	}
	logger := slog.New(slog.NewTextHandler(os.Stderr, &slog.HandlerOptions{Level: level}))
	slog.SetDefault(logger)

	if err := run(*background, *port, logger); err != nil {
		logger.Error("fatal", "error", err)
		os.Exit(1)
	}
}

func run(background bool, portOverride int, logger *slog.Logger) error {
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

	// --background has no tray to show the pairing Allow/Deny popup, so
	// pairing requests are rejected outright rather than blocking for the
	// full 60s pairing timeout.
	var approver auth.Approver = autoRejectApprover{}
	var trayInstance *tray.Tray
	if !background {
		trayInstance = tray.New(tray.Options{
			Version:   Version,
			Platform:  runtime.GOOS,
			Port:      cfg.Port,
			ConfigDir: configDir,
			Config:    cfgStore,
			Tokens:    tokens,
			Logger:    logger,
		})
		approver = trayInstance.Approver()
	}
	pairing := auth.NewManager(tokens, approver)

	bus := downloads.NewEventBus()
	queue := downloads.NewQueue(cfgStore.LibraryPath, bus)
	queue.Start(ctx, 2)

	capabilities := []string{"downloads", "library"}
	if _, err := exec.LookPath("ffmpeg"); err == nil {
		capabilities = append(capabilities, "hls")
	}

	handler := server.New(server.Options{
		Config:        cfgStore,
		Tokens:        tokens,
		Pairing:       pairing,
		Downloads:     queue,
		Bus:           bus,
		HelperVersion: Version,
		Platform:      runtime.GOOS,
		Capabilities:  capabilities,
		Logger:        logger,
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
