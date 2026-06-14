package downloads

import (
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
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

var (
	hlsExtArgsMu    sync.Mutex
	hlsExtArgsCache = map[string][]string{}
)

// ffmpegHLSExtensionArgs returns the -allowed_extensions / -allowed_segment_extensions
// / -extension_picky arguments to pass to ffmpegPath for HLS input. FFmpeg 8
// added a stricter hls demuxer "test_segment" check: -allowed_segment_extensions
// ALL alone isn't enough, since with extension_picky (default on) it also
// errors with "detected format ... mismatches allowed extensions" for segment
// URLs that carry a query string after the extension — e.g. the proxied URLs
// from /api/helper/stream-proxy. test_segment returns immediately if
// extension_picky is 0, so that alone disables both checks; -allowed_segment_extensions
// ALL is kept too for defense in depth. Older ffmpeg errors out entirely on
// these unrecognized options, so support is probed once per ffmpegPath via
// "-h demuxer=hls" and cached.
func ffmpegHLSExtensionArgs(ffmpegPath string) []string {
	hlsExtArgsMu.Lock()
	defer hlsExtArgsMu.Unlock()

	if args, ok := hlsExtArgsCache[ffmpegPath]; ok {
		return args
	}

	args := []string{"-allowed_extensions", "ALL"}
	if out, err := exec.Command(ffmpegPath, "-hide_banner", "-h", "demuxer=hls").CombinedOutput(); err == nil {
		help := string(out)
		if strings.Contains(help, "allowed_segment_extensions") {
			args = append(args, "-allowed_segment_extensions", "ALL")
		}
		if strings.Contains(help, "extension_picky") {
			args = append(args, "-extension_picky", "0")
		}
	}
	hlsExtArgsCache[ffmpegPath] = args
	return args
}
