package logging

import (
	"os"
	"path/filepath"
	"testing"
)

func TestFileWriterRotates(t *testing.T) {
	dir := t.TempDir()

	w, err := NewFileWriter(dir, 10)
	if err != nil {
		t.Fatalf("NewFileWriter: %v", err)
	}
	defer w.Close()

	if _, err := w.Write([]byte("0123456789")); err != nil {
		t.Fatalf("Write: %v", err)
	}
	// Exceeds maxBytes (10) — should rotate before writing.
	if _, err := w.Write([]byte("abcde")); err != nil {
		t.Fatalf("Write: %v", err)
	}

	main := filepath.Join(dir, "helper.log")
	backup := main + ".1"

	mainData, err := os.ReadFile(main)
	if err != nil {
		t.Fatalf("read main: %v", err)
	}
	if string(mainData) != "abcde" {
		t.Errorf("main = %q, want %q", mainData, "abcde")
	}

	backupData, err := os.ReadFile(backup)
	if err != nil {
		t.Fatalf("read backup: %v", err)
	}
	if string(backupData) != "0123456789" {
		t.Errorf("backup = %q, want %q", backupData, "0123456789")
	}
}

func TestFileWriterAppendsAcrossOpens(t *testing.T) {
	dir := t.TempDir()

	w1, err := NewFileWriter(dir, DefaultMaxBytes)
	if err != nil {
		t.Fatalf("NewFileWriter: %v", err)
	}
	if _, err := w1.Write([]byte("hello ")); err != nil {
		t.Fatalf("Write: %v", err)
	}
	if err := w1.Close(); err != nil {
		t.Fatalf("Close: %v", err)
	}

	w2, err := NewFileWriter(dir, DefaultMaxBytes)
	if err != nil {
		t.Fatalf("NewFileWriter: %v", err)
	}
	defer w2.Close()
	if _, err := w2.Write([]byte("world")); err != nil {
		t.Fatalf("Write: %v", err)
	}

	data, err := os.ReadFile(filepath.Join(dir, "helper.log"))
	if err != nil {
		t.Fatalf("read: %v", err)
	}
	if string(data) != "hello world" {
		t.Errorf("got %q, want %q", data, "hello world")
	}
}
