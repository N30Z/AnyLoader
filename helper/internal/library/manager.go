package library

import "os"

// Info mirrors the GET/POST /api/v1/library response shape from
// HELPER_CONCEPT.md §5.
type Info struct {
	Configured bool   `json:"configured"`
	Path       string `json:"path"`
	FreeBytes  uint64 `json:"free_bytes"`
	Writable   bool   `json:"writable"`
}

// GetInfo reports the current state of a library root. An empty path means
// "not configured". Errors obtaining free space are non-fatal — FreeBytes is
// left at 0.
func GetInfo(path string) Info {
	if path == "" {
		return Info{Configured: false}
	}

	info := Info{Configured: true, Path: path}

	if _, err := os.Stat(path); err == nil {
		info.Writable = ValidateLibraryPath(path) == nil
		if free, err := freeBytes(path); err == nil {
			info.FreeBytes = free
		}
	}

	return info
}
