// Package platform implements the OS-specific glue from
// HELPER_CONCEPT.md §4/§7/§10: native folder picker and Allow/Deny dialogs
// (via sqweek/dialog on Windows/macOS), autostart (registry Run-key /
// LaunchAgent plist), "open in Explorer/Finder", and a single-instance lock.
// Build-tag-isolated per platform so github.com/sqweek/dialog (cgo/Cocoa on
// macOS) never needs to build on Linux.
package platform

import "errors"

// ErrPickCancelled is returned by PickFolder when the user closes/cancels
// the native folder dialog.
var ErrPickCancelled = errors.New("selection cancelled")
