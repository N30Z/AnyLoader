//go:build !windows

package library

import "syscall"

// freeBytes reports the number of free bytes available to the current user
// on the filesystem containing path.
func freeBytes(path string) (uint64, error) {
	var stat syscall.Statfs_t
	if err := syscall.Statfs(path, &stat); err != nil {
		return 0, err
	}
	return stat.Bavail * uint64(stat.Bsize), nil
}
