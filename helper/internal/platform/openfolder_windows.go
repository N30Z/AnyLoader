//go:build windows

package platform

import "os/exec"

// OpenFolder opens path in Explorer (HELPER_CONCEPT.md §7: "Tray-Menü zeigt
// aktuellen Pfad - Klick -> öffnet im Explorer/Finder").
func OpenFolder(path string) error {
	return exec.Command("explorer", path).Start()
}
