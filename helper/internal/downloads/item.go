package downloads

import (
	"context"
	"fmt"
	"math"
	"sync"
	"time"
)

// Status mirrors the lifecycle of a queued download.
type Status string

const (
	StatusQueued      Status = "queued"
	StatusDownloading Status = "downloading"
	StatusCompleted   Status = "completed"
	StatusError       Status = "error"
	StatusCancelled   Status = "cancelled"
)

// Candidate is one hoster-resolved URL the worker may try, in order
// (HELPER_CONCEPT.md §8 — "Kandidaten werden in Reihenfolge versucht").
type Candidate struct {
	URL     string            `json:"url"`
	Headers map[string]string `json:"headers,omitempty"`

	// Remux marks a "staged HLS" candidate: the AnyLoader server has (or
	// will) concatenate an HLS stream's segments into one raw .ts file at
	// URL, and StatusURL reports its staging progress. downloadCandidate
	// downloads the staged file normally, then remuxes it to the
	// destination with a local ffmpeg (no network during that step).
	Remux     bool   `json:"remux,omitempty"`
	StatusURL string `json:"status_url,omitempty"`
}

// EnqueueRequest is the body of POST /api/v1/downloads (HELPER_CONCEPT.md §5).
type EnqueueRequest struct {
	Title      string      `json:"title"`
	Season     *int        `json:"season,omitempty"`
	Episode    *int        `json:"episode,omitempty"`
	Kind       string      `json:"kind"`
	Candidates []Candidate `json:"candidates"`
	Cover      string      `json:"cover,omitempty"`
	SeriesURL  string      `json:"series_url,omitempty"`
	Site       string      `json:"site,omitempty"`
	Chunks     int         `json:"chunks,omitempty"`
	Overwrite  bool        `json:"overwrite,omitempty"`
}

// Item is one queued/active/completed download. All mutable fields are
// guarded by mu so the worker and HTTP handlers can access it concurrently.
type Item struct {
	ID         string
	Title      string
	Season     *int
	Episode    *int
	Kind       string
	Candidates []Candidate
	Cover      string
	SeriesURL  string
	Site       string
	Chunks     int
	DestPath   string
	RelPath    string
	CreatedAt  time.Time

	mu              sync.Mutex
	status          Status
	progress        float64
	speedBps        float64
	etaSeconds      *int
	sizeBytes       int64
	downloadedBytes int64
	errMsg          string
	filePath        string

	lastProgressAt time.Time
	lastBytes      int64

	cancel context.CancelFunc
}

// ActiveEntry mirrors one element of the "active" array in
// GET /api/v1/downloads (HELPER_CONCEPT.md §5).
type ActiveEntry struct {
	ID         string  `json:"id"`
	Title      string  `json:"title"`
	Episode    string  `json:"episode,omitempty"`
	Status     string  `json:"status"`
	Progress   float64 `json:"progress"`
	SpeedBps   float64 `json:"speed_bps"`
	ETASeconds *int    `json:"eta_seconds,omitempty"`
	SizeBytes  int64   `json:"size_bytes"`
}

// CompletedEntry mirrors one element of the "completed" array in
// GET /api/v1/downloads (HELPER_CONCEPT.md §5).
type CompletedEntry struct {
	ID       string `json:"id"`
	Title    string `json:"title"`
	Episode  string `json:"episode,omitempty"`
	Status   string `json:"status"`
	FilePath string `json:"file_path,omitempty"`
	Error    string `json:"error,omitempty"`
}

func (it *Item) episodeLabel() string {
	if it.Season != nil && it.Episode != nil {
		return fmt.Sprintf("S%02dE%02d", *it.Season, *it.Episode)
	}
	return ""
}

func (it *Item) setCancel(cancel context.CancelFunc) {
	it.mu.Lock()
	defer it.mu.Unlock()
	it.cancel = cancel
}

func (it *Item) requestCancel() {
	it.mu.Lock()
	cancel := it.cancel
	it.mu.Unlock()
	if cancel != nil {
		cancel()
	}
}

func (it *Item) setStatus(status Status) {
	it.mu.Lock()
	defer it.mu.Unlock()
	it.status = status
}

func (it *Item) setError(msg string) {
	it.mu.Lock()
	defer it.mu.Unlock()
	it.status = StatusError
	it.errMsg = msg
}

func (it *Item) setFilePath(relPath string) {
	it.mu.Lock()
	defer it.mu.Unlock()
	it.filePath = relPath
}

func (it *Item) getStatus() Status {
	it.mu.Lock()
	defer it.mu.Unlock()
	return it.status
}

// updateProgress records a new (downloaded, total) sample, updates the
// smoothed speed (EMA, 30% weight on the new sample) and ETA — a direct port
// of core/download_manager.py:_update_stats — and returns the current
// progress percentage, speed, and ETA for event publication.
func (it *Item) updateProgress(downloaded, total int64) (progress float64, speedBps float64, eta *int) {
	it.mu.Lock()
	defer it.mu.Unlock()

	now := time.Now()
	if it.lastProgressAt.IsZero() {
		it.lastProgressAt = now
		it.lastBytes = downloaded
	} else if dt := now.Sub(it.lastProgressAt).Seconds(); dt >= 0.5 {
		instant := float64(downloaded-it.lastBytes) / dt
		var speed float64
		if it.speedBps > 0 {
			speed = 0.3*instant + 0.7*it.speedBps
		} else {
			speed = instant
		}
		if speed < 0 {
			speed = 0
		}
		it.speedBps = speed
		it.lastProgressAt = now
		it.lastBytes = downloaded
	}

	if total > 0 {
		it.progress = math.Round(float64(downloaded)/float64(total)*1000) / 10
	}
	it.downloadedBytes = downloaded
	it.sizeBytes = total

	if it.speedBps > 0 && total > 0 {
		etaVal := int(math.Round(float64(total-downloaded) / it.speedBps))
		it.etaSeconds = &etaVal
	} else {
		it.etaSeconds = nil
	}

	return it.progress, it.speedBps, it.etaSeconds
}

func (it *Item) toActiveEntry() ActiveEntry {
	it.mu.Lock()
	defer it.mu.Unlock()
	return ActiveEntry{
		ID:         it.ID,
		Title:      it.Title,
		Episode:    it.episodeLabel(),
		Status:     string(it.status),
		Progress:   it.progress,
		SpeedBps:   it.speedBps,
		ETASeconds: it.etaSeconds,
		SizeBytes:  it.sizeBytes,
	}
}

func (it *Item) toCompletedEntry() CompletedEntry {
	it.mu.Lock()
	defer it.mu.Unlock()
	return CompletedEntry{
		ID:       it.ID,
		Title:    it.Title,
		Episode:  it.episodeLabel(),
		Status:   string(it.status),
		FilePath: it.filePath,
		Error:    it.errMsg,
	}
}

func (it *Item) isFinished() bool {
	switch it.getStatus() {
	case StatusCompleted, StatusError, StatusCancelled:
		return true
	default:
		return false
	}
}
