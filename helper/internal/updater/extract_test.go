package updater

import (
	"archive/zip"
	"bytes"
	"os"
	"path/filepath"
	"testing"
)

// buildZip creates an in-memory zip from name -> (content, mode).
func buildZip(t *testing.T, files map[string]struct {
	data []byte
	mode os.FileMode
}) []byte {
	t.Helper()
	var buf bytes.Buffer
	zw := zip.NewWriter(&buf)
	for name, f := range files {
		hdr := &zip.FileHeader{Name: name, Method: zip.Deflate}
		hdr.SetMode(f.mode)
		w, err := zw.CreateHeader(hdr)
		if err != nil {
			t.Fatal(err)
		}
		if _, err := w.Write(f.data); err != nil {
			t.Fatal(err)
		}
	}
	if err := zw.Close(); err != nil {
		t.Fatal(err)
	}
	return buf.Bytes()
}

func TestExtractRelease(t *testing.T) {
	data := buildZip(t, map[string]struct {
		data []byte
		mode os.FileMode
	}{
		"AnyLoaderHelper.exe": {data: []byte("exe bytes"), mode: 0o755},
		"ffmpeg.exe":          {data: []byte("ffmpeg bytes"), mode: 0o755},
	})

	exe, extras, err := extractRelease(data, "AnyLoaderHelper.exe")
	if err != nil {
		t.Fatalf("extractRelease: %v", err)
	}
	if string(exe) != "exe bytes" {
		t.Errorf("exe = %q, want %q", exe, "exe bytes")
	}
	ff, ok := extras["ffmpeg.exe"]
	if !ok {
		t.Fatalf("extras missing ffmpeg.exe, got %v", extras)
	}
	if string(ff.data) != "ffmpeg bytes" {
		t.Errorf("ffmpeg.exe data = %q, want %q", ff.data, "ffmpeg bytes")
	}
}

func TestExtractReleaseMissingExe(t *testing.T) {
	data := buildZip(t, map[string]struct {
		data []byte
		mode os.FileMode
	}{
		"ffmpeg.exe": {data: []byte("ffmpeg bytes"), mode: 0o755},
	})

	if _, _, err := extractRelease(data, "AnyLoaderHelper.exe"); err == nil {
		t.Error("extractRelease with missing exe = nil error, want error")
	}
}

func TestExtractReleaseNotAZip(t *testing.T) {
	if _, _, err := extractRelease([]byte("not a zip"), "AnyLoaderHelper.exe"); err == nil {
		t.Error("extractRelease on non-zip data = nil error, want error")
	}
}

func TestWriteExtras(t *testing.T) {
	dir := t.TempDir()

	extras := map[string]extraFile{
		"ffmpeg.exe":        {data: []byte("ffmpeg v1"), mode: 0o755},
		"libs/libfoo.dylib": {data: []byte("dylib bytes"), mode: 0o644},
	}
	if err := writeExtras(dir, extras); err != nil {
		t.Fatalf("writeExtras: %v", err)
	}

	got, err := os.ReadFile(filepath.Join(dir, "ffmpeg.exe"))
	if err != nil || string(got) != "ffmpeg v1" {
		t.Errorf("ffmpeg.exe = %q, %v, want %q, nil", got, err, "ffmpeg v1")
	}
	got, err = os.ReadFile(filepath.Join(dir, "libs", "libfoo.dylib"))
	if err != nil || string(got) != "dylib bytes" {
		t.Errorf("libs/libfoo.dylib = %q, %v, want %q, nil", got, err, "dylib bytes")
	}

	// Overwriting an existing file (simulating an update) must succeed.
	extras["ffmpeg.exe"] = extraFile{data: []byte("ffmpeg v2"), mode: 0o755}
	if err := writeExtras(dir, extras); err != nil {
		t.Fatalf("writeExtras (overwrite): %v", err)
	}
	got, err = os.ReadFile(filepath.Join(dir, "ffmpeg.exe"))
	if err != nil || string(got) != "ffmpeg v2" {
		t.Errorf("ffmpeg.exe after overwrite = %q, %v, want %q, nil", got, err, "ffmpeg v2")
	}
	if _, err := os.Stat(filepath.Join(dir, "ffmpeg.exe.old")); !os.IsNotExist(err) {
		t.Errorf("ffmpeg.exe.old left behind after overwrite: err=%v", err)
	}
}

func TestExeName(t *testing.T) {
	if got := exeName("windows"); got != "AnyLoaderHelper.exe" {
		t.Errorf("exeName(windows) = %q, want AnyLoaderHelper.exe", got)
	}
	if got := exeName("darwin"); got != "AnyLoaderHelper" {
		t.Errorf("exeName(darwin) = %q, want AnyLoaderHelper", got)
	}
}
