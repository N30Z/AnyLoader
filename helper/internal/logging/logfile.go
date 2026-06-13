// Package logging provides a small size-capped log file for the Helper, so
// the (often invisible, since the Windows release build has no console)
// stderr output is still captured on disk for diagnosing issues like ffmpeg
// failures, without growing without bound.
package logging

import (
	"io"
	"os"
	"path/filepath"
	"sync"
)

// DefaultMaxBytes is the size at which helper.log is rotated. One rotated
// backup (helper.log.1) is kept, so total disk usage is bounded at roughly
// 2 * DefaultMaxBytes.
const DefaultMaxBytes = 5 * 1024 * 1024

const fileName = "helper.log"

// fileWriter is an io.WriteCloser that appends to "<dir>/helper.log",
// rotating to "helper.log.1" (overwriting any previous backup) once the
// current file reaches maxBytes.
type fileWriter struct {
	mu       sync.Mutex
	path     string
	maxBytes int64
	f        *os.File
	size     int64
}

// NewFileWriter opens (or creates) "<dir>/helper.log" for appending.
func NewFileWriter(dir string, maxBytes int64) (io.WriteCloser, error) {
	if maxBytes <= 0 {
		maxBytes = DefaultMaxBytes
	}
	path := filepath.Join(dir, fileName)
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o644)
	if err != nil {
		return nil, err
	}
	var size int64
	if info, err := f.Stat(); err == nil {
		size = info.Size()
	}
	return &fileWriter{path: path, maxBytes: maxBytes, f: f, size: size}, nil
}

func (w *fileWriter) Write(p []byte) (int, error) {
	w.mu.Lock()
	defer w.mu.Unlock()

	if w.size+int64(len(p)) > w.maxBytes {
		if err := w.rotate(); err != nil {
			return 0, err
		}
	}

	n, err := w.f.Write(p)
	w.size += int64(n)
	return n, err
}

// rotate closes the current file, moves it to "helper.log.1" (replacing any
// previous backup), and opens a fresh empty "helper.log".
func (w *fileWriter) rotate() error {
	if err := w.f.Close(); err != nil {
		return err
	}
	backup := w.path + ".1"
	_ = os.Remove(backup)
	_ = os.Rename(w.path, backup)

	f, err := os.OpenFile(w.path, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o644)
	if err != nil {
		return err
	}
	w.f = f
	w.size = 0
	return nil
}

func (w *fileWriter) Close() error {
	w.mu.Lock()
	defer w.mu.Unlock()
	return w.f.Close()
}
