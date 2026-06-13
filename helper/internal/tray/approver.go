package tray

import (
	"context"
	"fmt"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/platform"
)

// TrayApprover implements auth.Approver via a native Allow/Deny dialog
// (HELPER_CONCEPT.md §5: "Der Request löst sofort ein Tray-Popup aus").
type TrayApprover struct{}

// RequestApproval shows a native Yes/No dialog and blocks until the user
// responds or ctx is done (POST /api/v1/pair enforces the 60s timeout via
// ctx).
func (TrayApprover) RequestApproval(ctx context.Context, req auth.PairingRequest) (bool, error) {
	title := "AnyLoader Helper - Pairing Request"
	message := fmt.Sprintf("%q wants to connect to AnyLoader Helper.\n\nOrigin: %s\n\nAllow this client to access your library and downloads?", req.ClientName, req.Origin)
	return platform.ConfirmDialog(ctx, title, message)
}
