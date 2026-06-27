package progress

import (
	"path/filepath"
	"testing"
)

func TestOpen_MissingFile(t *testing.T) {
	s, err := Open(filepath.Join(t.TempDir(), "progress.json"))
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	if got := len(s.All()); got != 0 {
		t.Errorf("All() len = %d, want 0", got)
	}
}

func TestSetAndGet(t *testing.T) {
	s, err := Open(filepath.Join(t.TempDir(), "progress.json"))
	if err != nil {
		t.Fatalf("Open: %v", err)
	}

	entry := Entry{CurrentTime: 120, Duration: 1400, Percentage: 8.57, LastWatched: 1735689600}
	if err := s.Set("helper:Series/Some Show/S01E01.mp4", entry); err != nil {
		t.Fatalf("Set: %v", err)
	}

	got, ok := s.Get("helper:Series/Some Show/S01E01.mp4")
	if !ok {
		t.Fatal("Get: not found")
	}
	if got != entry {
		t.Errorf("Get = %+v, want %+v", got, entry)
	}

	if _, ok := s.Get("missing-key"); ok {
		t.Error("Get(missing-key) found an entry, want none")
	}
}

func TestSet_PersistsAcrossReopen(t *testing.T) {
	path := filepath.Join(t.TempDir(), "progress.json")

	s, err := Open(path)
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	entry := Entry{CurrentTime: 30, Duration: 1200, Percentage: 2.5, LastWatched: 1735689600}
	if err := s.Set("ep1", entry); err != nil {
		t.Fatalf("Set: %v", err)
	}

	reopened, err := Open(path)
	if err != nil {
		t.Fatalf("Open (reopen): %v", err)
	}
	got, ok := reopened.Get("ep1")
	if !ok {
		t.Fatal("reopened Get: not found")
	}
	if got != entry {
		t.Errorf("reopened Get = %+v, want %+v", got, entry)
	}
}

func TestAll_ReturnsCopy(t *testing.T) {
	s, err := Open(filepath.Join(t.TempDir(), "progress.json"))
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	if err := s.Set("ep1", Entry{CurrentTime: 5}); err != nil {
		t.Fatalf("Set: %v", err)
	}

	all := s.All()
	all["ep1"] = Entry{CurrentTime: 999}

	got, _ := s.Get("ep1")
	if got.CurrentTime != 5 {
		t.Errorf("mutating All() result affected the store: CurrentTime = %v, want 5", got.CurrentTime)
	}
}

func TestSet_Overwrites(t *testing.T) {
	s, err := Open(filepath.Join(t.TempDir(), "progress.json"))
	if err != nil {
		t.Fatalf("Open: %v", err)
	}
	if err := s.Set("ep1", Entry{CurrentTime: 5}); err != nil {
		t.Fatalf("Set: %v", err)
	}
	if err := s.Set("ep1", Entry{CurrentTime: 50}); err != nil {
		t.Fatalf("Set (overwrite): %v", err)
	}

	got, ok := s.Get("ep1")
	if !ok || got.CurrentTime != 50 {
		t.Errorf("Get after overwrite = %+v, want CurrentTime 50", got)
	}
}
