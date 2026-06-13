package updater

import (
	"os"
	"path/filepath"
	"testing"
)

func TestSwapBinaryReplacesContents(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "helper")
	if err := os.WriteFile(path, []byte("old"), 0o755); err != nil {
		t.Fatal(err)
	}

	oldPath, err := SwapBinary(path, []byte("new"))
	if err != nil {
		t.Fatalf("SwapBinary: %v", err)
	}

	got, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(got) != "new" {
		t.Errorf("path contents = %q, want %q", got, "new")
	}

	old, err := os.ReadFile(oldPath)
	if err != nil {
		t.Fatal(err)
	}
	if string(old) != "old" {
		t.Errorf("oldPath contents = %q, want %q", old, "old")
	}
}

func TestSwapBinaryPreservesMode(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "helper")
	if err := os.WriteFile(path, []byte("old"), 0o744); err != nil {
		t.Fatal(err)
	}

	if _, err := SwapBinary(path, []byte("new")); err != nil {
		t.Fatalf("SwapBinary: %v", err)
	}

	info, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	if info.Mode().Perm() != 0o744 {
		t.Errorf("mode = %v, want %v", info.Mode().Perm(), os.FileMode(0o744))
	}
}

func TestRollbackBinary(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "helper")
	if err := os.WriteFile(path, []byte("old"), 0o755); err != nil {
		t.Fatal(err)
	}

	oldPath, err := SwapBinary(path, []byte("new"))
	if err != nil {
		t.Fatalf("SwapBinary: %v", err)
	}

	if err := RollbackBinary(path, oldPath); err != nil {
		t.Fatalf("RollbackBinary: %v", err)
	}

	got, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(got) != "old" {
		t.Errorf("path contents after rollback = %q, want %q", got, "old")
	}

	if _, err := os.Stat(oldPath); !os.IsNotExist(err) {
		t.Errorf("oldPath still exists after rollback: err=%v", err)
	}
}

func TestFinalizeSwap(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "helper")
	if err := os.WriteFile(path, []byte("old"), 0o755); err != nil {
		t.Fatal(err)
	}

	oldPath, err := SwapBinary(path, []byte("new"))
	if err != nil {
		t.Fatalf("SwapBinary: %v", err)
	}

	if err := FinalizeSwap(oldPath); err != nil {
		t.Fatalf("FinalizeSwap: %v", err)
	}

	if _, err := os.Stat(oldPath); !os.IsNotExist(err) {
		t.Errorf("oldPath still exists after finalize: err=%v", err)
	}
	if _, err := os.Stat(path); err != nil {
		t.Errorf("path missing after finalize: %v", err)
	}
}

func TestSwapBinaryCleansUpStaleFiles(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "helper")
	if err := os.WriteFile(path, []byte("old"), 0o755); err != nil {
		t.Fatal(err)
	}
	// Simulate leftovers from a previously interrupted update.
	if err := os.WriteFile(path+".old", []byte("stale-old"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path+".new", []byte("stale-new"), 0o755); err != nil {
		t.Fatal(err)
	}

	oldPath, err := SwapBinary(path, []byte("new"))
	if err != nil {
		t.Fatalf("SwapBinary: %v", err)
	}

	old, err := os.ReadFile(oldPath)
	if err != nil {
		t.Fatal(err)
	}
	if string(old) != "old" {
		t.Errorf("oldPath contents = %q, want %q (stale .old should have been removed)", old, "old")
	}

	got, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if string(got) != "new" {
		t.Errorf("path contents = %q, want %q", got, "new")
	}
}
