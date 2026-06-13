//go:build !windows && !darwin

package platform

import "errors"

// SetAutostart has no implementation on platforms other than Windows/macOS
// (HELPER_CONCEPT.md §1/§2 ship only those two). Kept so the platform
// package — and its callers' test suites — build on any GOOS.
func SetAutostart(enabled bool) error {
	return errors.New("autostart is not supported on this platform")
}
