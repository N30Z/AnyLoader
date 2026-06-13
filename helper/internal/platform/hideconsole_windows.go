//go:build windows

package platform

import (
	"os/exec"
	"syscall"
)

// createNoWindow is CREATE_NO_WINDOW, undocumented in os/exec's portable
// CreationFlags but required in addition to HideWindow to suppress the
// console window a subprocess (e.g. ffmpeg) would otherwise flash on
// screen — the Helper itself is built with -H=windowsgui and has no
// console to inherit, so subprocesses spawn their own visible one without
// this flag.
const createNoWindow = 0x08000000

// HideConsoleWindow prevents cmd from flashing a console window when it
// runs (HELPER_CONCEPT.md — ffmpeg remux for HLS downloads).
func HideConsoleWindow(cmd *exec.Cmd) {
	if cmd.SysProcAttr == nil {
		cmd.SysProcAttr = &syscall.SysProcAttr{}
	}
	cmd.SysProcAttr.HideWindow = true
	cmd.SysProcAttr.CreationFlags |= createNoWindow
}
