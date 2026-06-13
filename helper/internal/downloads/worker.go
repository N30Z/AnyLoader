package downloads

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"

	"github.com/N30Z/AnyLoader/helper/internal/library"
)

// workerLoop processes queued download ids until ctx is cancelled.
func (q *Queue) workerLoop(ctx context.Context) {
	for {
		select {
		case <-ctx.Done():
			return
		case id := <-q.jobs:
			q.process(ctx, id)
		}
	}
}

func (q *Queue) publishStatus(item *Item) {
	entry := item.toCompletedEntry()
	q.bus.Publish(Event{Type: EventStatus, ID: item.ID, Status: Status(entry.Status), FilePath: entry.FilePath})
}

// process runs one download to completion (or failure/cancellation),
// trying each candidate in order (HELPER_CONCEPT.md §8).
func (q *Queue) process(ctx context.Context, id string) {
	item, ok := q.Get(id)
	if !ok {
		return
	}

	itemCtx, cancel := context.WithCancel(ctx)
	item.setCancel(cancel)
	defer cancel()

	if itemCtx.Err() != nil {
		item.setStatus(StatusCancelled)
		q.publishStatus(item)
		return
	}

	item.setStatus(StatusDownloading)
	q.publishStatus(item)

	if err := os.MkdirAll(filepath.Dir(item.DestPath), 0o755); err != nil {
		item.setError(err.Error())
		q.publishStatus(item)
		return
	}

	var lastErr error
	for _, cand := range item.Candidates {
		if itemCtx.Err() != nil {
			break
		}
		if err := q.downloadCandidate(itemCtx, item, cand, item.DestPath); err != nil {
			lastErr = err
			q.logger.Warn("download candidate failed",
				"id", item.ID, "title", item.Title, "url", cand.URL, "error", err)
			continue
		}

		item.setFilePath(item.RelPath)
		item.setStatus(StatusCompleted)
		q.finalizeMetadata(ctx, item)
		q.publishStatus(item)
		q.logger.Info("download completed", "id", item.ID, "title", item.Title, "path", item.RelPath)
		return
	}

	if itemCtx.Err() != nil {
		item.setStatus(StatusCancelled)
		q.publishStatus(item)
		return
	}

	if lastErr == nil {
		lastErr = errors.New("no candidates available")
	}
	item.setError(lastErr.Error())
	q.publishStatus(item)
	q.logger.Error("download failed", "id", item.ID, "title", item.Title, "error", lastErr)
}

// finalizeMetadata writes series.json and/or cover.jpg next to a completed
// download, mirroring core/download_manager.py:_write_series_meta and
// _save_cover_if_missing. Failures are non-fatal — the download itself
// already succeeded.
func (q *Queue) finalizeMetadata(ctx context.Context, item *Item) {
	dir := filepath.Dir(item.DestPath)

	if item.Season != nil && item.Episode != nil {
		safeTitle := library.SanitizePathComponent(item.Title)
		if item.SeriesURL != "" {
			writeSeriesMeta(dir, safeTitle, item.SeriesURL, item.Site)
		}
		if item.Cover != "" {
			saveCoverIfMissing(ctx, q.client, dir, "cover", item.Cover)
		}
		return
	}

	if item.Cover != "" {
		base := filepath.Base(item.DestPath)
		stem := strings.TrimSuffix(base, filepath.Ext(base))
		saveCoverIfMissing(ctx, q.client, dir, stem, item.Cover)
	}
}

// writeSeriesMeta writes "<dir>/series.json" if it does not already exist and
// seriesURL is non-empty, matching the shape written by
// core/download_manager.py:_write_series_meta.
func writeSeriesMeta(dir, title, seriesURL, site string) {
	if seriesURL == "" {
		return
	}
	metaPath := filepath.Join(dir, "series.json")
	if _, err := os.Stat(metaPath); err == nil {
		return
	}

	data, err := json.Marshal(map[string]string{
		"title":      title,
		"series_url": seriesURL,
		"site":       site,
	})
	if err != nil {
		return
	}
	_ = os.WriteFile(metaPath, data, 0o644)
}

// saveCoverIfMissing downloads coverURL to "<dir>/<stem>.jpg" if that file
// does not already exist, matching
// core/download_manager.py:_save_cover_if_missing (without the TMDB
// fallback — HELPER_CONCEPT.md §8 notes the Helper has no TMDB access).
func saveCoverIfMissing(ctx context.Context, client *http.Client, dir, stem, coverURL string) {
	dest := filepath.Join(dir, stem+".jpg")
	if _, err := os.Stat(dest); err == nil {
		return
	}

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, coverURL, nil)
	if err != nil {
		return
	}
	resp, err := client.Do(req)
	if err != nil {
		return
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return
	}

	f, err := os.Create(dest)
	if err != nil {
		return
	}
	defer f.Close()
	_, _ = io.Copy(f, resp.Body)
}
