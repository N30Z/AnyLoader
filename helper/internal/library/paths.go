package library

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"strings"
)

// ErrPathTraversal is returned by SafeJoin when the resulting path would
// escape the library root.
var ErrPathTraversal = errors.New("path escapes library root")

// SafeJoin joins root with the given relative path components and ensures
// the resulting absolute path stays within root. Title-derived components
// are already passed through SanitizePathComponent (which strips "/" and
// "\\"), so traversal via titles is structurally prevented; this check is
// defense-in-depth per HELPER_CONCEPT.md §10.
func SafeJoin(root string, parts ...string) (string, error) {
	absRoot, err := filepath.Abs(root)
	if err != nil {
		return "", err
	}
	absRoot = filepath.Clean(absRoot)

	for _, part := range parts {
		if filepath.IsAbs(part) {
			return "", ErrPathTraversal
		}
	}

	joined := filepath.Clean(filepath.Join(append([]string{absRoot}, parts...)...))
	if joined != absRoot && !strings.HasPrefix(joined, absRoot+string(filepath.Separator)) {
		return "", ErrPathTraversal
	}
	return joined, nil
}

// BuildDestPath ports the path-construction half of
// core/download_manager.py:_make_dest_path (lines 775-792). When season and
// episode are both non-nil, the result is
// "<root>/Series/<sanitized title>/S{season:02d}E{episode:02d}.mp4";
// otherwise "<root>/Movies/<sanitized title>.mp4".
func BuildDestPath(root, title string, season, episode *int) (string, error) {
	safeTitle := SanitizePathComponent(title)

	if season != nil && episode != nil {
		filename := fmt.Sprintf("S%02dE%02d.mp4", *season, *episode)
		return SafeJoin(root, "Series", safeTitle, filename)
	}

	return SafeJoin(root, "Movies", safeTitle+".mp4")
}

// SeriesDir returns "<root>/Series/<sanitized title>" for series metadata
// (series.json, cover.jpg) that lives alongside the episode files.
func SeriesDir(root, title string) (string, error) {
	return SafeJoin(root, "Series", SanitizePathComponent(title))
}

// MoviesDir returns "<root>/Movies".
func MoviesDir(root string) (string, error) {
	return SafeJoin(root, "Movies")
}

var windowsSystemDirs = []string{
	`C:\Windows`,
	`C:\Program Files`,
	`C:\Program Files (x86)`,
	`C:\ProgramData`,
}

var unixSystemDirs = []string{
	"/System",
	"/Applications",
	"/Library",
	"/bin",
	"/sbin",
	"/usr",
	"/etc",
	"/proc",
	"/dev",
}

// ValidateLibraryPath checks that path is usable as a library root per
// HELPER_CONCEPT.md §7: it must exist or be creatable, be writable, must not
// be a filesystem root, and must not be (inside) a denylisted system
// directory. Series/Movies subdirectories are intentionally NOT created here
// — they are created lazily on first download (BuildDestPath callers use
// MkdirAll).
func ValidateLibraryPath(path string) error {
	if strings.TrimSpace(path) == "" {
		return errors.New("library path must not be empty")
	}

	abs, err := filepath.Abs(path)
	if err != nil {
		return fmt.Errorf("resolve path: %w", err)
	}
	abs = filepath.Clean(abs)

	if isFilesystemRoot(abs) {
		return errors.New("library path must not be a filesystem root")
	}

	if inDenylist(abs) {
		return fmt.Errorf("library path %q is inside a system directory", abs)
	}

	if err := os.MkdirAll(abs, 0o755); err != nil {
		return fmt.Errorf("create library directory: %w", err)
	}

	probe := filepath.Join(abs, ".anyloader-helper-write-test")
	if err := os.WriteFile(probe, []byte("ok"), 0o644); err != nil {
		return fmt.Errorf("library path is not writable: %w", err)
	}
	_ = os.Remove(probe)

	return nil
}

// isFilesystemRoot reports whether abs is a filesystem root: "/" on
// Unix-likes, or "C:\\" (a bare drive letter + separator) on Windows.
func isFilesystemRoot(abs string) bool {
	if abs == string(filepath.Separator) {
		return true
	}
	if runtime.GOOS == "windows" {
		vol := filepath.VolumeName(abs)
		rest := strings.TrimPrefix(abs, vol)
		if rest == `\` || rest == "" {
			return true
		}
	}
	return false
}

// inDenylist reports whether abs is, or is inside, a well-known system
// directory that must never be used as a library root.
func inDenylist(abs string) bool {
	var denylist []string
	if runtime.GOOS == "windows" {
		denylist = windowsSystemDirs
	} else {
		denylist = unixSystemDirs
	}

	normalized := abs
	if runtime.GOOS == "windows" {
		normalized = strings.ToUpper(abs)
	}

	for _, dir := range denylist {
		d := dir
		if runtime.GOOS == "windows" {
			d = strings.ToUpper(d)
		}
		if normalized == d || strings.HasPrefix(normalized, d+string(filepath.Separator)) {
			return true
		}
	}
	return false
}
