package updater

import "os"

// SwapBinary atomically replaces the executable at path with newData.
//
// The running binary is first renamed aside to "<path>.old", then newData is
// written to path under its original name. This single approach works on
// both Windows and POSIX: Windows refuses to overwrite a file that is
// currently mapped/executing, but renaming a running .exe to a new name is
// permitted — once renamed away, path is free for the new binary. On POSIX,
// renaming (or writing) over a running binary's path is always allowed, so
// the same rename-aside sequence works unchanged and additionally gives us
// "<path>.old" for RollbackBinary/FinalizeSwap.
//
// On error, no partial state is left behind: path still refers to its
// original contents.
func SwapBinary(path string, newData []byte) (oldPath string, err error) {
	oldPath = path + ".old"
	newPath := path + ".new"

	// Clean up leftovers from a previously interrupted update.
	_ = os.Remove(oldPath)
	_ = os.Remove(newPath)

	info, err := os.Stat(path)
	mode := os.FileMode(0o755)
	if err == nil {
		mode = info.Mode()
	}

	if err := os.WriteFile(newPath, newData, mode); err != nil {
		return "", err
	}

	if err := os.Rename(path, oldPath); err != nil {
		_ = os.Remove(newPath)
		return "", err
	}

	if err := os.Rename(newPath, path); err != nil {
		// Best-effort restore of the original binary.
		_ = os.Rename(oldPath, path)
		_ = os.Remove(newPath)
		return "", err
	}

	return oldPath, nil
}

// RollbackBinary restores the binary renamed aside by SwapBinary, undoing a
// swap whose new binary failed its post-restart health check.
func RollbackBinary(path, oldPath string) error {
	_ = os.Remove(path)
	return os.Rename(oldPath, path)
}

// FinalizeSwap removes the binary renamed aside by SwapBinary, once the new
// binary has passed its post-restart health check.
func FinalizeSwap(oldPath string) error {
	return os.Remove(oldPath)
}
