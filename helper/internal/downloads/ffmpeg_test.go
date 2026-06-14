package downloads

import (
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"slices"
	"testing"
)

func TestFindFFmpeg_Bundled(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("fake ffmpeg is a shell script, not runnable on windows")
	}

	exePath, err := os.Executable()
	if err != nil {
		t.Fatalf("os.Executable: %v", err)
	}
	bundled := filepath.Join(filepath.Dir(exePath), ffmpegBinaryName())

	// A minimal script that satisfies the "-version" sanity check.
	if err := os.WriteFile(bundled, []byte("#!/bin/sh\nexit 0\n"), 0o755); err != nil {
		t.Fatalf("write fake bundled ffmpeg: %v", err)
	}
	t.Cleanup(func() { _ = os.Remove(bundled) })

	got, err := FindFFmpeg()
	if err != nil {
		t.Fatalf("FindFFmpeg: %v", err)
	}
	if got != bundled {
		t.Errorf("FindFFmpeg = %q, want bundled path %q", got, bundled)
	}
}

func TestFindFFmpeg_BundledUnrunnable_FallsBackToPath(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("requires a non-executable-format bundled file")
	}
	if _, err := exec.LookPath("ffmpeg"); err != nil {
		t.Skip("ffmpeg not in PATH, can't test fallback")
	}

	exePath, err := os.Executable()
	if err != nil {
		t.Fatalf("os.Executable: %v", err)
	}
	bundled := filepath.Join(filepath.Dir(exePath), ffmpegBinaryName())

	// Not a valid executable — simulates an arch-mismatched bundled ffmpeg.
	if err := os.WriteFile(bundled, []byte("not an executable"), 0o755); err != nil {
		t.Fatalf("write fake bundled ffmpeg: %v", err)
	}
	t.Cleanup(func() { _ = os.Remove(bundled) })

	got, err := FindFFmpeg()
	if err != nil {
		t.Fatalf("FindFFmpeg: %v", err)
	}
	if got == bundled {
		t.Errorf("FindFFmpeg = %q, want fallback to PATH (not unrunnable bundled binary)", got)
	}
}

func TestFindFFmpeg_PathFallback(t *testing.T) {
	if _, err := exec.LookPath("ffmpeg"); err != nil {
		t.Skip("ffmpeg not in PATH, can't test fallback")
	}

	got, err := FindFFmpeg()
	if err != nil {
		t.Fatalf("FindFFmpeg: %v", err)
	}
	if got == "" {
		t.Error("FindFFmpeg returned empty path")
	}
}

func TestFFmpegHLSExtensionArgs(t *testing.T) {
	if runtime.GOOS == "windows" {
		t.Skip("fake ffmpeg is a shell script, not runnable on windows")
	}

	writeFakeFFmpeg := func(t *testing.T, helpOutput string) string {
		dir := t.TempDir()
		path := filepath.Join(dir, "ffmpeg")
		script := "#!/bin/sh\ncat <<'EOF'\n" + helpOutput + "\nEOF\n"
		if err := os.WriteFile(path, []byte(script), 0o755); err != nil {
			t.Fatalf("write fake ffmpeg: %v", err)
		}
		return path
	}

	t.Run("supported", func(t *testing.T) {
		path := writeFakeFFmpeg(t, "  -allowed_segment_extensions <string>  ...\n  -extension_picky <boolean>  ...")
		got := ffmpegHLSExtensionArgs(path)
		want := []string{"-allowed_extensions", "ALL", "-allowed_segment_extensions", "ALL", "-extension_picky", "0"}
		if !slices.Equal(got, want) {
			t.Errorf("ffmpegHLSExtensionArgs() = %v, want %v", got, want)
		}
	})

	t.Run("unsupported", func(t *testing.T) {
		path := writeFakeFFmpeg(t, "  -allowed_extensions <string>  ...")
		got := ffmpegHLSExtensionArgs(path)
		want := []string{"-allowed_extensions", "ALL"}
		if !slices.Equal(got, want) {
			t.Errorf("ffmpegHLSExtensionArgs() = %v, want %v", got, want)
		}
	})
}

func TestFFmpegBinaryName(t *testing.T) {
	want := "ffmpeg"
	if runtime.GOOS == "windows" {
		want = "ffmpeg.exe"
	}
	if got := ffmpegBinaryName(); got != want {
		t.Errorf("ffmpegBinaryName() = %q, want %q", got, want)
	}
}
