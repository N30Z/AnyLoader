//go:build windows

package platform

import (
	"errors"
	"fmt"
	"os"

	"golang.org/x/sys/windows/registry"
)

// autostartValueName is the Run-key value name under which the Helper
// registers itself (HELPER_CONCEPT.md §1: "HKCU Run-Key, per Nutzer, kein
// Admin nötig, einfach reversibel").
const autostartValueName = "AnyLoaderHelper"

const runKeyPath = `Software\Microsoft\Windows\CurrentVersion\Run`

// SetAutostart enables or disables launching the Helper at login by writing
// (or removing) a value under HKCU\...\Run that re-launches the current
// executable with --background.
func SetAutostart(enabled bool) error {
	key, err := registry.OpenKey(registry.CURRENT_USER, runKeyPath, registry.SET_VALUE)
	if err != nil {
		return fmt.Errorf("open Run key: %w", err)
	}
	defer key.Close()

	if !enabled {
		if err := key.DeleteValue(autostartValueName); err != nil && !errors.Is(err, registry.ErrNotExist) {
			return fmt.Errorf("remove Run value: %w", err)
		}
		return nil
	}

	exe, err := os.Executable()
	if err != nil {
		return fmt.Errorf("locate executable: %w", err)
	}

	cmd := fmt.Sprintf("%q --background", exe)
	if err := key.SetStringValue(autostartValueName, cmd); err != nil {
		return fmt.Errorf("set Run value: %w", err)
	}
	return nil
}
