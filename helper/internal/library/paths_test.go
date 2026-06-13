package library

import (
	"os"
	"path/filepath"
	"runtime"
	"testing"
)

func intp(i int) *int { return &i }

func TestBuildDestPath_Series(t *testing.T) {
	root := t.TempDir()
	got, err := BuildDestPath(root, "Frieren: Beyond Journey's End", intp(1), intp(12))
	if err != nil {
		t.Fatalf("BuildDestPath: %v", err)
	}
	want := filepath.Join(root, "Series", "Frieren_ Beyond Journey's End", "S01E12.mp4")
	if got != want {
		t.Errorf("got %q, want %q", got, want)
	}
}

func TestBuildDestPath_Movie(t *testing.T) {
	root := t.TempDir()
	got, err := BuildDestPath(root, "Some Movie", nil, nil)
	if err != nil {
		t.Fatalf("BuildDestPath: %v", err)
	}
	want := filepath.Join(root, "Movies", "Some Movie.mp4")
	if got != want {
		t.Errorf("got %q, want %q", got, want)
	}
}

func TestSafeJoin_TraversalGuard(t *testing.T) {
	root := t.TempDir()

	cases := []struct {
		name  string
		parts []string
	}{
		{"dotdot escape", []string{"Series", "..", "..", "evil"}},
		{"absolute path injection", []string{"/etc/passwd"}},
		{"nested dotdot", []string{"Series", "Foo", "..", "..", "..", "evil"}},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got, err := SafeJoin(root, tc.parts...)
			if err == nil {
				t.Errorf("expected traversal error, got path %q", got)
			}
		})
	}
}

func TestSafeJoin_WithinRoot(t *testing.T) {
	root := t.TempDir()
	got, err := SafeJoin(root, "Series", "Frieren", "S01E01.mp4")
	if err != nil {
		t.Fatalf("SafeJoin: %v", err)
	}
	want := filepath.Join(root, "Series", "Frieren", "S01E01.mp4")
	if got != want {
		t.Errorf("got %q, want %q", got, want)
	}
}

func TestValidateLibraryPath_AcceptsTempDir(t *testing.T) {
	root := t.TempDir()
	sub := filepath.Join(root, "MyLibrary")
	if err := ValidateLibraryPath(sub); err != nil {
		t.Fatalf("ValidateLibraryPath(%q): %v", sub, err)
	}
	if _, err := os.Stat(sub); err != nil {
		t.Errorf("expected directory to be created: %v", err)
	}
}

func TestValidateLibraryPath_RejectsEmpty(t *testing.T) {
	if err := ValidateLibraryPath(""); err == nil {
		t.Error("expected error for empty path")
	}
}

func TestValidateLibraryPath_RejectsFilesystemRoot(t *testing.T) {
	var root string
	if runtime.GOOS == "windows" {
		root = `C:\`
	} else {
		root = "/"
	}
	if err := ValidateLibraryPath(root); err == nil {
		t.Errorf("expected error for filesystem root %q", root)
	}
}

func TestValidateLibraryPath_RejectsSystemDir(t *testing.T) {
	var p string
	if runtime.GOOS == "windows" {
		p = `C:\Windows\AnyLoaderLibrary`
	} else {
		p = "/System/AnyLoaderLibrary"
	}
	if err := ValidateLibraryPath(p); err == nil {
		t.Errorf("expected error for system directory %q", p)
	}
}
