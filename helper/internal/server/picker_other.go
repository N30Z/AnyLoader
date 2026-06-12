//go:build !windows && !darwin

package server

import (
	"context"
	"errors"
)

// pickFolder has no implementation on platforms other than Windows/macOS
// (HELPER_CONCEPT.md §1/§2 ship only those two). Kept so the server package
// — and its test suite — builds on any GOOS.
func pickFolder(ctx context.Context) (string, error) {
	return "", errors.New("folder picker is not supported on this platform")
}
