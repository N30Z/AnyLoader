// Package downloads implements the Helper's download queue: a worker pool
// that resolves candidate URLs to files under the configured library root,
// using chunked/resumable HTTP downloads (HELPER_CONCEPT.md §8).
package downloads

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"path/filepath"
	"sync"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/library"
)

// ErrLibraryNotConfigured is returned by Enqueue when no library root is
// configured yet.
var ErrLibraryNotConfigured = errors.New("library path is not configured")

// InvalidRequestError indicates a malformed EnqueueRequest (maps to the
// invalid_request error code).
type InvalidRequestError struct{ msg string }

func (e *InvalidRequestError) Error() string { return e.msg }

func newInvalidRequest(format string, args ...any) error {
	return &InvalidRequestError{msg: fmt.Sprintf(format, args...)}
}

// ConflictError is returned by Enqueue when the destination file already
// exists and Overwrite was not set (HELPER_CONCEPT.md §8 step 3).
type ConflictError struct {
	ExistingPath string
}

func (e *ConflictError) Error() string {
	return fmt.Sprintf("file already exists: %s", e.ExistingPath)
}

const (
	defaultChunks = 8
	maxChunks     = 16
)

// Snapshot is the response shape of GET /api/v1/downloads
// (HELPER_CONCEPT.md §5).
type Snapshot struct {
	Active    []ActiveEntry    `json:"active"`
	Completed []CompletedEntry `json:"completed"`
}

// Queue is the Helper's download queue and worker pool.
type Queue struct {
	mu    sync.RWMutex
	items map[string]*Item
	order []string

	libraryRoot func() string
	bus         *EventBus
	client      *http.Client
	logger      *slog.Logger

	jobs chan string
}

// NewQueue constructs a Queue. libraryRoot is called on every Enqueue/process
// to resolve the current library root (it may change at runtime via
// POST /api/v1/library). logger is used to record download failures
// (including ffmpeg errors); if nil, slog.Default() is used.
func NewQueue(libraryRoot func() string, bus *EventBus, logger *slog.Logger) *Queue {
	if logger == nil {
		logger = slog.Default()
	}
	return &Queue{
		items:       make(map[string]*Item),
		libraryRoot: libraryRoot,
		bus:         bus,
		client:      &http.Client{},
		logger:      logger,
		jobs:        make(chan string, 64),
	}
}

// Start launches numWorkers worker goroutines that process queued downloads
// until ctx is cancelled.
func (q *Queue) Start(ctx context.Context, numWorkers int) {
	if numWorkers < 1 {
		numWorkers = 1
	}
	for i := 0; i < numWorkers; i++ {
		go q.workerLoop(ctx)
	}
}

// Enqueue validates req, computes the destination path under the current
// library root, and schedules the download. It returns ErrLibraryNotConfigured,
// *InvalidRequestError, or *ConflictError on validation failure.
func (q *Queue) Enqueue(req EnqueueRequest) (*Item, error) {
	if len(req.Candidates) == 0 {
		return nil, newInvalidRequest("at least one candidate is required")
	}
	for _, c := range req.Candidates {
		if c.URL == "" {
			return nil, newInvalidRequest("candidate url must not be empty")
		}
	}
	if req.Title == "" {
		return nil, newInvalidRequest("title is required")
	}

	switch req.Kind {
	case "series":
		if req.Season == nil || req.Episode == nil {
			return nil, newInvalidRequest("season and episode are required for kind=series")
		}
	case "movie":
		if req.Season != nil || req.Episode != nil {
			return nil, newInvalidRequest("season and episode must not be set for kind=movie")
		}
	default:
		return nil, newInvalidRequest("kind must be \"series\" or \"movie\"")
	}

	root := q.libraryRoot()
	if root == "" {
		return nil, ErrLibraryNotConfigured
	}

	dest, err := library.BuildDestPath(root, req.Title, req.Season, req.Episode)
	if err != nil {
		return nil, newInvalidRequest("invalid title: %v", err)
	}

	if !req.Overwrite {
		if _, statErr := os.Stat(dest); statErr == nil {
			rel, relErr := filepath.Rel(root, dest)
			if relErr != nil {
				rel = dest
			}
			return nil, &ConflictError{ExistingPath: filepath.ToSlash(rel)}
		}
	}

	chunks := req.Chunks
	if chunks < 1 {
		chunks = defaultChunks
	}
	if chunks > maxChunks {
		chunks = maxChunks
	}

	id, err := newItemID()
	if err != nil {
		return nil, fmt.Errorf("generate id: %w", err)
	}

	rel, relErr := filepath.Rel(root, dest)
	if relErr != nil {
		rel = dest
	}

	item := &Item{
		ID:         id,
		Title:      req.Title,
		Season:     req.Season,
		Episode:    req.Episode,
		Kind:       req.Kind,
		Candidates: req.Candidates,
		Cover:      req.Cover,
		SeriesURL:  req.SeriesURL,
		Site:       req.Site,
		Chunks:     chunks,
		DestPath:   dest,
		RelPath:    filepath.ToSlash(rel),
		CreatedAt:  time.Now(),
		status:     StatusQueued,
	}

	q.mu.Lock()
	q.items[id] = item
	q.order = append(q.order, id)
	q.mu.Unlock()

	q.jobs <- id

	return item, nil
}

// Get returns the item with the given id.
func (q *Queue) Get(id string) (*Item, bool) {
	q.mu.RLock()
	defer q.mu.RUnlock()
	item, ok := q.items[id]
	return item, ok
}

// Cancel requests cancellation of the download with the given id. It returns
// false if no such download exists.
func (q *Queue) Cancel(id string) bool {
	item, ok := q.Get(id)
	if !ok {
		return false
	}
	if !item.isFinished() {
		item.requestCancel()
	}
	return true
}

// Snapshot returns the current active/completed lists for
// GET /api/v1/downloads.
func (q *Queue) Snapshot() Snapshot {
	q.mu.RLock()
	defer q.mu.RUnlock()

	active := make([]ActiveEntry, 0)
	completed := make([]CompletedEntry, 0)

	for _, id := range q.order {
		item := q.items[id]
		if item.isFinished() {
			completed = append(completed, item.toCompletedEntry())
		} else {
			active = append(active, item.toActiveEntry())
		}
	}

	return Snapshot{Active: active, Completed: completed}
}

func newItemID() (string, error) {
	buf := make([]byte, 4)
	if _, err := rand.Read(buf); err != nil {
		return "", err
	}
	return "dl_" + hex.EncodeToString(buf), nil
}
