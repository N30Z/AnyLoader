package downloads

import (
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
)

// ffmpegBinaryName returns the bundled ffmpeg binary's filename for the
// current platform.
func ffmpegBinaryName() string {
	if runtime.GOOS == "windows" {
		return "ffmpeg.exe"
	}
	return "ffmpeg"
}

// FindFFmpeg locates the ffmpeg binary used to remux HLS candidates
// (downloadHLS). Release builds ship a bundled ffmpeg alongside the Helper
// executable (.github/workflows/helper-release.yml), so that directory is
// checked first; this also lets capabilities reporting in cmd/anyloader-helper
// see the bundled binary. Falls back to PATH for dev builds and users who
// already have ffmpeg installed.
//
// The macOS bundle is arm64-only (built via Homebrew on an Apple Silicon
// runner); on Intel Macs running it fails with "exec format error", so the
// bundled binary is sanity-checked with "-version" before being trusted —
// on failure FindFFmpeg falls back to PATH instead of returning a binary
// that can never run.
func FindFFmpeg() (string, error) {
	if exePath, err := os.Executable(); err == nil {
		bundled := filepath.Join(filepath.Dir(exePath), ffmpegBinaryName())
		if info, err := os.Stat(bundled); err == nil && !info.IsDir() {
			if exec.Command(bundled, "-version").Run() == nil {
				return bundled, nil
			}
		}
	}
	return exec.LookPath("ffmpeg")
}
