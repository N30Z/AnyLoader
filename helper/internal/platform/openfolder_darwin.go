//go:build darwin

package platform

import "os/exec"

// OpenFolder opens path in Finder (HELPER_CONCEPT.md §7: "Tray-Menü zeigt
// aktuellen Pfad - Klick -> öffnet im Explorer/Finder").
func OpenFolder(path string) error {
	return exec.Command("open", path).Start()
}
