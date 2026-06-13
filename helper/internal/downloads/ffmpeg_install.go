package downloads

import (
	"context"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"

	"github.com/N30Z/AnyLoader/helper/internal/platform"
)

// ffmpegInstallOnce ensures InstallFFmpeg is attempted at most once per
// process: winget/brew installs take tens of seconds to minutes, and a
// failed attempt (no winget/Homebrew, no internet, ...) shouldn't retry on
// every HLS candidate.
var (
	ffmpegInstallOnce sync.Once
	ffmpegInstallPath string
	ffmpegInstallErr  error
)

// InstallFFmpeg is the last-resort fallback when FindFFmpeg finds neither a
// bundled nor a PATH ffmpeg (HELPER_CONCEPT.md §5/§8): it installs ffmpeg via
// the platform's package manager — "winget install Gyan.FFmpeg" on Windows,
// "brew install ffmpeg" on macOS (only if Homebrew is already present;
// installing Homebrew itself is out of scope) — and returns the path to the
// newly installed binary.
func InstallFFmpeg(ctx context.Context) (string, error) {
	ffmpegInstallOnce.Do(func() {
		ffmpegInstallPath, ffmpegInstallErr = installFFmpeg(ctx)
	})
	return ffmpegInstallPath, ffmpegInstallErr
}

func installFFmpeg(ctx context.Context) (string, error) {
	switch runtime.GOOS {
	case "windows":
		return installFFmpegWindows(ctx)
	case "darwin":
		return installFFmpegDarwin(ctx)
	default:
		return "", errors.New("ffmpeg auto-install is not supported on this platform")
	}
}

func installFFmpegWindows(ctx context.Context) (string, error) {
	if _, err := exec.LookPath("winget"); err != nil {
		return "", errors.New("winget not available, can't auto-install ffmpeg")
	}

	cmd := exec.CommandContext(ctx, "winget", "install", "--id", "Gyan.FFmpeg", "-e",
		"--accept-package-agreements", "--accept-source-agreements", "--silent",
		"--disable-interactivity")
	platform.HideConsoleWindow(cmd)
	out, err := cmd.CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("winget install ffmpeg: %w: %s", err, tail(string(out), ffmpegErrTailBytes))
	}

	packagesDir := filepath.Join(os.Getenv("LOCALAPPDATA"), "Microsoft", "WinGet", "Packages")
	return findFFmpegUnder(packagesDir, "ffmpeg.exe")
}

func installFFmpegDarwin(ctx context.Context) (string, error) {
	brew, err := exec.LookPath("brew")
	if err != nil {
		return "", errors.New("Homebrew not found, can't auto-install ffmpeg")
	}

	if out, err := exec.CommandContext(ctx, brew, "install", "ffmpeg").CombinedOutput(); err != nil {
		return "", fmt.Errorf("brew install ffmpeg: %w: %s", err, tail(string(out), ffmpegErrTailBytes))
	}

	prefix, err := exec.CommandContext(ctx, brew, "--prefix", "ffmpeg").Output()
	if err != nil {
		return "", fmt.Errorf("brew --prefix ffmpeg: %w", err)
	}
	path := filepath.Join(strings.TrimSpace(string(prefix)), "bin", "ffmpeg")
	if _, err := os.Stat(path); err != nil {
		return "", fmt.Errorf("ffmpeg not found after brew install: %w", err)
	}
	return path, nil
}

// findFFmpegUnder walks root looking for a file named name — winget installs
// packages under a version-specific subdirectory whose exact name isn't
// predictable.
func findFFmpegUnder(root, name string) (string, error) {
	var found string
	err := filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return nil // skip unreadable entries
		}
		if !d.IsDir() && strings.EqualFold(d.Name(), name) {
			found = path
			return filepath.SkipAll
		}
		return nil
	})
	if err != nil {
		return "", err
	}
	if found == "" {
		return "", fmt.Errorf("%s not found under %s after install", name, root)
	}
	return found, nil
}
