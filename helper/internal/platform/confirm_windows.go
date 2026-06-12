//go:build windows

package platform

import (
	"context"

	"github.com/sqweek/dialog"
)

// ConfirmDialog shows a native Yes/No dialog (HELPER_CONCEPT.md §5: the
// pairing Allow/Deny "Tray-Popup"). It returns true if the user chose Yes,
// or false (with ctx.Err()) if ctx is done before the user responds.
func ConfirmDialog(ctx context.Context, title, message string) (bool, error) {
	resultCh := make(chan bool, 1)
	go func() {
		resultCh <- dialog.Message("%s", message).Title(title).YesNo()
	}()

	select {
	case <-ctx.Done():
		return false, ctx.Err()
	case ok := <-resultCh:
		return ok, nil
	}
}
