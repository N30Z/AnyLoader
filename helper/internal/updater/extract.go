package updater

import (
	"archive/zip"
	"bytes"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
)

// exeName returns the Helper executable's filename inside a release zip for
// the given platform, matching .github/workflows/helper-release.yml's "Zip"
// steps (which bundle AnyLoaderHelper(.exe) alongside ffmpeg(.exe) and, on
// macOS, libs/*.dylib).
func exeName(platform string) string {
	if platform == "windows" {
		return "AnyLoaderHelper.exe"
	}
	return "AnyLoaderHelper"
}

// extraFile is one non-executable file bundled in a release zip (ffmpeg,
// dylibs, ...), to be written alongside the new Helper executable.
type extraFile struct {
	data []byte
	mode fs.FileMode
}

// extractRelease parses a release zip — as published by
// .github/workflows/helper-release.yml and referenced by the manifest's
// asset path — and splits it into the Helper executable's bytes (the file
// named exe) and the remaining bundled files (e.g. ffmpeg/dylibs), keyed by
// their zip-relative path.
func extractRelease(data []byte, exe string) ([]byte, map[string]extraFile, error) {
	zr, err := zip.NewReader(bytes.NewReader(data), int64(len(data)))
	if err != nil {
		return nil, nil, fmt.Errorf("open release zip: %w", err)
	}

	var exeData []byte
	extras := make(map[string]extraFile)
	for _, f := range zr.File {
		if f.FileInfo().IsDir() {
			continue
		}
		rc, err := f.Open()
		if err != nil {
			return nil, nil, fmt.Errorf("open %s in release zip: %w", f.Name, err)
		}
		content, err := io.ReadAll(rc)
		rc.Close()
		if err != nil {
			return nil, nil, fmt.Errorf("read %s in release zip: %w", f.Name, err)
		}
		if f.Name == exe {
			exeData = content
			continue
		}
		extras[f.Name] = extraFile{data: content, mode: f.Mode()}
	}
	if exeData == nil {
		return nil, nil, fmt.Errorf("release zip does not contain %s", exe)
	}
	return exeData, extras, nil
}

// writeExtras writes each of files relative to dir (the Helper executable's
// directory), creating any needed subdirectories (e.g. macOS's
// "libs/*.dylib") and preserving the zip's recorded file mode so the bundled
// ffmpeg/dylibs keep their execute bit.
//
// Apply treats errors from this as non-fatal: a stale or missing bundled
// ffmpeg falls back to FindFFmpeg's PATH/auto-install paths
// (HELPER_CONCEPT.md §5/§8), unlike the Helper executable itself.
func writeExtras(dir string, files map[string]extraFile) error {
	var errs []error
	for name, f := range files {
		path := filepath.Join(dir, filepath.FromSlash(name))
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			errs = append(errs, fmt.Errorf("create %s: %w", filepath.Dir(path), err))
			continue
		}
		mode := f.mode
		if mode == 0 {
			mode = 0o644
		}
		if err := writeExtraFile(path, f.data, mode); err != nil {
			errs = append(errs, fmt.Errorf("write %s: %w", path, err))
		}
	}
	return errors.Join(errs...)
}

// writeExtraFile writes data to path, working around Windows' refusal to
// overwrite a file that is currently open (e.g. ffmpeg.exe mid-remux) by
// renaming the existing file aside first, the same way SwapBinary does for
// the Helper executable itself.
func writeExtraFile(path string, data []byte, mode fs.FileMode) error {
	if err := os.WriteFile(path, data, mode); err == nil {
		return nil
	}

	old := path + ".old"
	_ = os.Remove(old)
	if err := os.Rename(path, old); err != nil {
		// Nothing to rename aside (e.g. file doesn't exist yet) — surface the
		// original write error.
		return os.WriteFile(path, data, mode)
	}
	if err := os.WriteFile(path, data, mode); err != nil {
		_ = os.Rename(old, path)
		return err
	}
	_ = os.Remove(old)
	return nil
}
