package downloads

import (
	"io/fs"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// OrphanMaxAge is the minimum age a ".part"/".part.json" file must reach
// before CleanupOrphans removes it, giving resumable downloads a grace
// period across restarts (HELPER_CONCEPT.md §8 step 8).
const OrphanMaxAge = 7 * 24 * time.Hour

// CleanupOrphans removes ".part" and ".part.json" files under root that are
// older than maxAge, a port of
// core/download_manager.py:cleanup_orphaned_temp_files extended with the
// sidecar file and an age threshold (the Go Helper supports resuming
// in-progress downloads across restarts, so fresh ".part" files must not be
// deleted on startup).
func CleanupOrphans(root string, maxAge time.Duration) error {
	if root == "" {
		return nil
	}
	if _, err := os.Stat(root); err != nil {
		return nil
	}

	cutoff := time.Now().Add(-maxAge)

	return filepath.WalkDir(root, func(path string, d fs.DirEntry, err error) error {
		if err != nil || d.IsDir() {
			return nil
		}
		if !strings.HasSuffix(path, ".part") && !strings.HasSuffix(path, ".part.json") {
			return nil
		}
		info, err := d.Info()
		if err != nil {
			return nil
		}
		if info.ModTime().Before(cutoff) {
			_ = os.Remove(path)
		}
		return nil
	})
}
