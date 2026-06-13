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

// InfoDialog shows a native OK-only message box (used for "Check for
// updates…" results). It returns once the user dismisses the dialog, or
// ctx.Err() if ctx is done first — the dialog itself is left open in that
// case, as dialog.MsgBuilder has no programmatic dismiss.
func InfoDialog(ctx context.Context, title, message string) error {
	doneCh := make(chan struct{})
	go func() {
		dialog.Message("%s", message).Title(title).Info()
		close(doneCh)
	}()

	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-doneCh:
		return nil
	}
}
