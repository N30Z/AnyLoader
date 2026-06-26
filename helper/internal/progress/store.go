// Package progress implements the Helper's local watch-progress store
// (progress.json under the Helper's config dir, see config.Dir), so
// playback position can be recorded and resumed even when the AnyLoader
// server is unreachable. Reconciliation against the server's own per-user
// watch_progress.json is performed by the SPA — per HELPER_CONCEPT.md's
// "the Helper never calls out to the AnyLoader server" invariant, this
// package only stores whatever entries it's told to, it never syncs itself.
package progress

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sync"
)

// Entry mirrors one entry of the AnyLoader server's watch_progress.json
// shape (core/routes.py api_watch_progress: current_time/duration/
// percentage/last_watched, the last a Unix timestamp in seconds), keyed by
// the same progress key the SPA uses (local file path / hoster URL /
// "helper:"+helper_path). Using the server's exact field names/types lets
// the SPA reconcile entries from both sides without translation.
type Entry struct {
	CurrentTime float64 `json:"current_time"`
	Duration    float64 `json:"duration"`
	Percentage  float64 `json:"percentage"`
	LastWatched float64 `json:"last_watched"`
}

// Store is a JSON-backed, mutex-guarded map of progress key -> Entry.
type Store struct {
	mu      sync.Mutex
	path    string
	entries map[string]Entry
}

// NewInMemory returns a Store that never persists to disk — used as a
// zero-value fallback when no progress.json path is configured.
func NewInMemory() *Store {
	return &Store{entries: map[string]Entry{}}
}

// Open loads path, returning an empty Store if it does not exist yet.
func Open(path string) (*Store, error) {
	s := &Store{path: path, entries: map[string]Entry{}}

	data, err := os.ReadFile(path)
	if os.IsNotExist(err) {
		return s, nil
	}
	if err != nil {
		return nil, err
	}
	if len(data) == 0 {
		return s, nil
	}
	if err := json.Unmarshal(data, &s.entries); err != nil {
		return nil, err
	}
	return s, nil
}

// All returns a copy of every stored entry, keyed by progress key.
func (s *Store) All() map[string]Entry {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make(map[string]Entry, len(s.entries))
	for k, v := range s.entries {
		out[k] = v
	}
	return out
}

// Get returns the entry for key, if any.
func (s *Store) Get(key string) (Entry, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	e, ok := s.entries[key]
	return e, ok
}

// Set stores (or overwrites) the entry for key and persists the store.
// Whether an incoming entry is actually newer than what's stored is a
// decision made by the caller (the SPA's reconciliation logic) — Set always
// overwrites unconditionally.
func (s *Store) Set(key string, e Entry) error {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.entries[key] = e
	return s.save()
}

func (s *Store) save() error {
	if s.path == "" {
		return nil
	}
	data, err := json.MarshalIndent(s.entries, "", "  ")
	if err != nil {
		return err
	}
	if err := os.MkdirAll(filepath.Dir(s.path), 0o700); err != nil {
		return err
	}
	return os.WriteFile(s.path, data, 0o600)
}
