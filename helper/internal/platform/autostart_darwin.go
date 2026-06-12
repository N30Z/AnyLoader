//go:build darwin

package platform

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

// launchAgentLabel and launchAgentPath follow HELPER_CONCEPT.md §1: a
// per-user LaunchAgent plist with RunAtLoad=true, KeepAlive=false (so a
// manual Quit is respected until the next login).
const launchAgentLabel = "com.anyloader.helper"

const launchAgentPlist = `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>%s</string>
	<key>ProgramArguments</key>
	<array>
		<string>%s</string>
		<string>--background</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<false/>
</dict>
</plist>
`

func launchAgentPath() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, "Library", "LaunchAgents", launchAgentLabel+".plist"), nil
}

// SetAutostart enables or disables launching the Helper at login by writing
// (or removing) a per-user LaunchAgent plist and loading/unloading it via
// launchctl.
func SetAutostart(enabled bool) error {
	path, err := launchAgentPath()
	if err != nil {
		return fmt.Errorf("locate LaunchAgents directory: %w", err)
	}

	if !enabled {
		_ = exec.Command("launchctl", "unload", "-w", path).Run()
		if err := os.Remove(path); err != nil && !errors.Is(err, os.ErrNotExist) {
			return fmt.Errorf("remove LaunchAgent plist: %w", err)
		}
		return nil
	}

	exe, err := os.Executable()
	if err != nil {
		return fmt.Errorf("locate executable: %w", err)
	}

	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return fmt.Errorf("create LaunchAgents directory: %w", err)
	}

	contents := fmt.Sprintf(launchAgentPlist, launchAgentLabel, exe)
	if err := os.WriteFile(path, []byte(contents), 0o644); err != nil {
		return fmt.Errorf("write LaunchAgent plist: %w", err)
	}

	// Best-effort: take effect immediately rather than only on next login.
	_ = exec.Command("launchctl", "load", "-w", path).Run()
	return nil
}
