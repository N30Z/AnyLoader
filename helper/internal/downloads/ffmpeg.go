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

// ffmpegHLSStabilityArgs returns input-side ffmpeg options that stabilize
// HLS segment fetches over flaky/proxied connections. Mirrors
// ffmpeg_hls_stability_args in core/download_manager.py:
//
// -seekable 0 tells ffmpeg's http protocol the input isn't seekable, so it
// never issues a Range request for a segment in the first place — segments
// are always fetched as a plain full GET, matching the AnyLoader server's
// verbatim segment passthrough (_proxy_segment in core/routes.py) and
// avoiding the byte-splicing that corrupts the mpegts/AAC stream ffmpeg is
// assembling. On a network error mid-segment, -reconnect/-reconnect_streamed/
// -reconnect_on_network_error/-reconnect_on_http_error make ffmpeg reopen the
// same segment URL from scratch instead of aborting — turning a transient
// "tls: bad record MAC" / SChannel 0x80090330 / "Packet corrupt" / AAC ADTS
// error into a transparent retry instead of a failed download. -rw_timeout
// bounds how long ffmpeg waits on a stalled read before treating it as an
// error worth reconnecting over.
func ffmpegHLSStabilityArgs() []string {
	return []string{
		"-seekable", "0",
		"-reconnect", "1",
		"-reconnect_streamed", "1",
		"-reconnect_on_network_error", "1",
		"-reconnect_on_http_error", "4xx,5xx",
		"-reconnect_delay_max", "2",
		"-rw_timeout", "15000000",
	}
}
