//go:build !windows && !darwin

package platform

import (
	"context"
	"errors"
)

// ConfirmDialog has no implementation on platforms other than Windows/macOS
// (HELPER_CONCEPT.md §1/§2 ship only those two). Kept so the platform
// package — and its callers' test suites — build on any GOOS.
func ConfirmDialog(ctx context.Context, title, message string) (bool, error) {
	return false, errors.New("confirm dialog is not supported on this platform")
}

// InfoDialog has no implementation on platforms other than Windows/macOS
// (HELPER_CONCEPT.md §1/§2 ship only those two). Kept so the platform
// package — and its callers' test suites — build on any GOOS.
func InfoDialog(ctx context.Context, title, message string) error {
	return errors.New("info dialog is not supported on this platform")
}
