package library

import (
	"os"
	"path/filepath"
	"testing"
)

func TestListSeriesFiles(t *testing.T) {
	root := t.TempDir()
	seriesDir := filepath.Join(root, "Series", "Some Show")
	if err := os.MkdirAll(filepath.Join(seriesDir, "Season 01"), 0o755); err != nil {
		t.Fatalf("MkdirAll: %v", err)
	}

	files := map[string]string{
		filepath.Join(seriesDir, "Season 01", "S01E01.mp4"): "video",
		filepath.Join(seriesDir, "Season 01", "S01E02.mkv"): "video",
		filepath.Join(seriesDir, "cover.jpg"):               "image",
		filepath.Join(seriesDir, "series.json"):             "{}",
	}
	for path, content := range files {
		if err := os.WriteFile(path, []byte(content), 0o644); err != nil {
			t.Fatalf("WriteFile(%s): %v", path, err)
		}
	}

	got, err := ListSeriesFiles(root, "Series/Some Show")
	if err != nil {
		t.Fatalf("ListSeriesFiles: %v", err)
	}

	if len(got) != 2 {
		t.Fatalf("got %d files, want 2: %+v", len(got), got)
	}

	want := []string{
		"Series/Some Show/Season 01/S01E01.mp4",
		"Series/Some Show/Season 01/S01E02.mkv",
	}
	for i, w := range want {
		if got[i].Path != w {
			t.Errorf("got[%d].Path = %q, want %q", i, got[i].Path, w)
		}
		if got[i].Size <= 0 {
			t.Errorf("got[%d].Size = %d, want > 0", i, got[i].Size)
		}
	}
}

func TestListSeriesFiles_MissingDir(t *testing.T) {
	root := t.TempDir()

	got, err := ListSeriesFiles(root, "Series/Does Not Exist")
	if err != nil {
		t.Fatalf("ListSeriesFiles: %v", err)
	}
	if len(got) != 0 {
		t.Errorf("got %d files, want 0", len(got))
	}
}

func TestListSeriesFiles_TraversalGuard(t *testing.T) {
	root := t.TempDir()

	if _, err := ListSeriesFiles(root, "../escape"); err != ErrPathTraversal {
		t.Errorf("got err = %v, want ErrPathTraversal", err)
	}
}
