//go:build !windows && !darwin

package platform

import "os/exec"

// OpenFolder opens path in the desktop file manager via xdg-open. Not part
// of HELPER_CONCEPT.md's shipped platforms (Windows/macOS only), but kept
// for development/testing on Linux.
func OpenFolder(path string) error {
	return exec.Command("xdg-open", path).Start()
}
