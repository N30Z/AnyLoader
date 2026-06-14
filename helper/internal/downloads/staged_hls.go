package downloads

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"os"
	"os/exec"
	"time"

	"github.com/N30Z/AnyLoader/helper/internal/platform"
)

// hlsStagePollInterval is how often downloadStagedHLS polls a candidate's
// StatusURL while the AnyLoader server concatenates HLS segments into a raw
// .ts file.
const hlsStagePollInterval = 2 * time.Second

// hlsStageStatus mirrors the JSON returned by
// GET /api/helper/hls-stage/<id>/status on the AnyLoader server.
type hlsStageStatus struct {
	Status string `json:"status"`
	Bytes  int64  `json:"bytes"`
	Error  string `json:"error,omitempty"`
}

// stagedHLSDownloadRetries is the number of attempts for downloading the
// staged .ts file from the AnyLoader server. Transient TLS errors (e.g.
// "tls: bad record MAC") are common over long-lived connections; retrying
// with a fresh connection usually succeeds.
const stagedHLSDownloadRetries = 3

// downloadStagedHLS handles a "remux" candidate produced by
// /api/helper/resolve: the AnyLoader server concatenates an HLS stream's
// segments into one raw .ts file server-side (no ffmpeg involved, so it
// can't hit the live ffmpeg/Cloudflare/SChannel TLS issues that affect the
// stream-proxy/stream-remux fallback candidates). This downloads that .ts
// file with the normal resumable downloader and then remuxes it to dest with
// a local ffmpeg invocation — no network I/O during the remux.
func (q *Queue) downloadStagedHLS(ctx context.Context, item *Item, cand Candidate, dest string, ffmpegPath string) error {
	if err := q.waitForHLSStage(ctx, cand); err != nil {
		return err
	}

	tsPath := dest + ".ts"
	defer os.Remove(tsPath)

	var lastErr error
	for attempt := 0; attempt < stagedHLSDownloadRetries; attempt++ {
		if attempt > 0 {
			q.logger.Warn("retrying staged HLS download", "id", item.ID, "attempt", attempt+1, "error", lastErr)
			select {
			case <-ctx.Done():
				return ctx.Err()
			case <-time.After(time.Duration(attempt) * 2 * time.Second):
			}
		}

		headers := mergeHeaders(cand.Headers)
		total, acceptsRanges, etag, lastModified, err := probeURL(ctx, q.client, cand.URL, headers)
		if err == nil && total > 0 && acceptsRanges {
			err = q.downloadRanged(ctx, item, cand.URL, headers, tsPath, total, 1, etag, lastModified)
		} else {
			err = q.downloadStream(ctx, item, cand.URL, headers, tsPath)
		}
		if err == nil {
			return q.remuxLocalFile(ctx, item, tsPath, dest, ffmpegPath)
		}
		lastErr = err
		if ctx.Err() != nil {
			return ctx.Err()
		}
	}
	return lastErr
}

// waitForHLSStage polls cand.StatusURL until the server reports the staged
// .ts file is ready, or returns an error if staging failed or ctx is done.
func (q *Queue) waitForHLSStage(ctx context.Context, cand Candidate) error {
	if cand.StatusURL == "" {
		return nil
	}
	for {
		status, err := q.fetchHLSStageStatus(ctx, cand.StatusURL)
		if err != nil {
			return fmt.Errorf("hls-stage status: %w", err)
		}
		switch status.Status {
		case "ready":
			return nil
		case "error":
			return fmt.Errorf("hls-stage failed: %s", status.Error)
		}

		select {
		case <-ctx.Done():
			return ctx.Err()
		case <-time.After(hlsStagePollInterval):
		}
	}
}

func (q *Queue) fetchHLSStageStatus(ctx context.Context, statusURL string) (*hlsStageStatus, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, statusURL, nil)
	if err != nil {
		return nil, err
	}
	resp, err := q.client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	if resp.StatusCode >= 400 {
		return nil, fmt.Errorf("status %d", resp.StatusCode)
	}
	var status hlsStageStatus
	if err := json.NewDecoder(resp.Body).Decode(&status); err != nil {
		return nil, err
	}
	return &status, nil
}

// remuxLocalFile remuxes srcPath (a local raw .ts file) to dest as MP4 via
// ffmpeg. Unlike downloadHLS, ffmpeg here only ever touches local files — no
// -headers, no network input — so it can't hit live-stream TLS/Range issues.
func (q *Queue) remuxLocalFile(ctx context.Context, item *Item, srcPath, dest, ffmpegPath string) error {
	tempPath := dest + ".part"
	_ = os.Remove(tempPath)

	args := []string{"-y", "-i", srcPath, "-c", "copy", "-f", "mp4", "-progress", "pipe:1", "-nostats", tempPath}

	var stderr safeStderr
	cmd := exec.CommandContext(ctx, ffmpegPath, args...)
	cmd.Stderr = &stderr
	platform.HideConsoleWindow(cmd)

	stdout, err := cmd.StdoutPipe()
	if err != nil {
		return err
	}
	if err := cmd.Start(); err != nil {
		return err
	}

	progressDone := make(chan struct{})
	go func() {
		defer close(progressDone)
		watchFFmpegProgress(stdout, stderr.String, func(downloaded, total int64) {
			progress, speed, eta := item.updateProgress(downloaded, total)
			q.bus.Publish(Event{Type: EventProgress, ID: item.ID, Progress: progress, SpeedBps: speed, ETASeconds: eta})
		})
	}()

	runErr := cmd.Wait()
	<-progressDone

	if runErr != nil {
		_ = os.Remove(tempPath)
		if ctx.Err() != nil {
			return ctx.Err()
		}
		q.logger.Error("local remux failed", "id", item.ID, "src", srcPath, "error", runErr, "stderr", tail(stderr.String(), ffmpegLogTailBytes))
		return fmt.Errorf("ffmpeg: %w: %s", runErr, tail(stderr.String(), ffmpegErrTailBytes))
	}

	if err := os.Rename(tempPath, dest); err != nil {
		return fmt.Errorf("finalize download: %w", err)
	}

	info, err := os.Stat(dest)
	var size int64
	if err == nil {
		size = info.Size()
	}
	progress, speed, eta := item.updateProgress(size, size)
	q.bus.Publish(Event{Type: EventProgress, ID: item.ID, Progress: progress, SpeedBps: speed, ETASeconds: eta})
	return nil
}
