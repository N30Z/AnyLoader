//go:build darwin

package platform

import (
	"context"
	"errors"

	"github.com/sqweek/dialog"
)

// PickFolder opens the native Finder/NSOpenPanel folder-selection dialog
// (HELPER_CONCEPT.md §5/§7).
func PickFolder(ctx context.Context) (string, error) {
	resultCh := make(chan string, 1)
	errCh := make(chan error, 1)

	go func() {
		dir, err := dialog.Directory().Title("Select AnyLoader Library Folder").Browse()
		if err != nil {
			errCh <- err
			return
		}
		resultCh <- dir
	}()

	select {
	case <-ctx.Done():
		return "", ctx.Err()
	case err := <-errCh:
		if errors.Is(err, dialog.ErrCancelled) {
			return "", ErrPickCancelled
		}
		return "", err
	case dir := <-resultCh:
		return dir, nil
	}
}
