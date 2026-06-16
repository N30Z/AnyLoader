package downloads

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"sort"
	"strings"
	"sync"
	"sync/atomic"

	"github.com/N30Z/AnyLoader/helper/internal/platform"
)

// defaultUserAgent mirrors the header sent by
// core/download_manager.py:_download_direct.
const defaultUserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"

const chunkBufferSize = 512 * 1024

// ffmpegErrTailBytes bounds how much of ffmpeg's stderr is appended to the
// error surfaced to the API/UI (item.Error) — enough to show the actual
// failure reason without bloating the response.
const ffmpegErrTailBytes = 300

// ffmpegLogTailBytes bounds how much of ffmpeg's stderr is written to
// helper.log on failure — more generous than ffmpegErrTailBytes since the
// log file is the primary place to diagnose issues.
const ffmpegLogTailBytes = 4000

// tail returns the last n bytes of s, trimmed of surrounding whitespace.
func tail(s string, n int) string {
	s = strings.TrimSpace(s)
	if len(s) <= n {
		return s
	}
	return "…" + s[len(s)-n:]
}

func mergeHeaders(custom map[string]string) map[string]string {
	headers := map[string]string{"User-Agent": defaultUserAgent}
	for k, v := range custom {
		if v != "" {
			headers[k] = v
		}
	}
	return headers
}

// ffmpegHeaders formats headers for ffmpeg's "-headers" option: one
// "Key: Value\r\n" per header, sorted for determinism. Used by downloadHLS
// so candidate headers (e.g. Referer, set by the AnyLoader server for
// anti-leech hosters) reach ffmpeg the same way they reach the chunked/simple
// downloaders via applyHeaders, mirroring _run_ffmpeg_remux in
// core/download_manager.py.
func ffmpegHeaders(custom map[string]string) string {
	headers := mergeHeaders(custom)
	keys := make([]string, 0, len(headers))
	for k := range headers {
		keys = append(keys, k)
	}
	sort.Strings(keys)

	var b strings.Builder
	for _, k := range keys {
		b.WriteString(k)
		b.WriteString(": ")
		b.WriteString(headers[k])
		b.WriteString("\r\n")
	}
	return b.String()
}

func applyHeaders(req *http.Request, headers map[string]string) {
	for k, v := range headers {
		req.Header.Set(k, v)
	}
}

// probeURL issues a HEAD request to determine content length, range support,
// and a cache validator (ETag or Last-Modified), mirroring the HEAD check in
// core/download_manager.py:_download_direct.
func probeURL(ctx context.Context, client *http.Client, url string, headers map[string]string) (total int64, acceptsRanges bool, etag, lastModified string, err error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodHead, url, nil)
	if err != nil {
		return 0, false, "", "", err
	}
	applyHeaders(req, headers)

	resp, err := client.Do(req)
	if err != nil {
		return 0, false, "", "", err
	}
	defer resp.Body.Close()

	if resp.StatusCode >= 400 {
		return 0, false, "", "", fmt.Errorf("HEAD %s: status %d", url, resp.StatusCode)
	}

	total = resp.ContentLength
	acceptsRanges = strings.EqualFold(resp.Header.Get("Accept-Ranges"), "bytes")
	etag = resp.Header.Get("ETag")
	lastModified = resp.Header.Get("Last-Modified")
	return total, acceptsRanges, etag, lastModified, nil
}

// downloadCandidate downloads one Candidate to dest, dispatching to the HLS,
// ranged, or streaming downloader as appropriate. It returns nil on success;
// callers move on to the next candidate on any non-nil, non-cancellation
// error (HELPER_CONCEPT.md §8 hoster failover).
func (q *Queue) downloadCandidate(ctx context.Context, item *Item, cand Candidate, dest string) error {
	if cand.Remux || strings.Contains(strings.ToLower(cand.URL), ".m3u8") {
		ffmpegPath, err := FindFFmpeg()
		if err != nil {
			// Last resort: try installing ffmpeg via the platform package
			// manager (winget/Homebrew). InstallFFmpeg is attempted at most
			// once per process, so this is cheap on subsequent candidates.
			ffmpegPath, err = InstallFFmpeg(context.Background())
			if err != nil {
				return fmt.Errorf("HLS candidate skipped: ffmpeg not found (bundled, PATH, or auto-install): %w", err)
			}
		}
		if cand.Remux {
			return q.downloadStagedHLS(ctx, item, cand, dest, ffmpegPath)
		}
		return q.downloadHLS(ctx, item, cand, dest, ffmpegPath)
	}

	headers := mergeHeaders(cand.Headers)

	chunks := item.Chunks
	if chunks < 1 {
		chunks = 1
	}

	// A resumable ranged download requires both a known size and range
	// support; otherwise fall back to a plain (non-resumable) stream.
	total, acceptsRanges, etag, lastModified, err := probeURL(ctx, q.client, cand.URL, headers)
	if err == nil && total > 0 && acceptsRanges {
		return q.downloadRanged(ctx, item, cand.URL, headers, dest, total, chunks, etag, lastModified)
	}

	return q.downloadStream(ctx, item, cand.URL, headers, dest)
}

// preallocate ensures path exists and has exactly size bytes (sparse on
// filesystems that support it), matching the pre-allocation step of
// core/download_manager.py:_download_parallel.
func preallocate(path string, size int64) error {
	f, err := os.OpenFile(path, os.O_RDWR|os.O_CREATE, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()

	info, err := f.Stat()
	if err != nil {
		return err
	}
	if info.Size() != size {
		if err := f.Truncate(size); err != nil {
			return err
		}
	}
	return nil
}

// downloadRanged downloads url to dest in numChunks parallel byte-range
// requests, writing into a pre-allocated "<dest>.part" via WriteAt and
// persisting progress to "<dest>.part.json" so an interrupted download can
// resume (HELPER_CONCEPT.md §8). It is a port of
// core/download_manager.py:_download_parallel generalized to numChunks==1
// for resumable single-stream downloads.
func (q *Queue) downloadRanged(ctx context.Context, item *Item, url string, headers map[string]string, dest string, total int64, numChunks int, etag, lastModified string) error {
	tempPath := dest + ".part"
	sidecarPath := dest + ".part.json"

	meta := &partMeta{URL: url, TotalBytes: total, ETag: etag, LastModified: lastModified, Chunks: buildChunks(total, numChunks)}
	if existing, err := loadPartMeta(sidecarPath); err == nil && existing.matches(url, total, etag, lastModified) {
		meta = existing
	}

	if err := preallocate(tempPath, total); err != nil {
		return fmt.Errorf("allocate %s: %w", tempPath, err)
	}

	f, err := os.OpenFile(tempPath, os.O_WRONLY, 0o644)
	if err != nil {
		return err
	}
	defer f.Close()

	var metaMu sync.Mutex
	saveMeta := func() {
		metaMu.Lock()
		_ = meta.save(sidecarPath)
		metaMu.Unlock()
	}
	saveMeta()

	var downloaded int64
	for _, c := range meta.Chunks {
		if c.Done {
			downloaded += c.End - c.Start + 1
		}
	}

	var downloadedTotal atomic.Int64
	downloadedTotal.Store(downloaded)
	progress, speed, eta := item.updateProgress(downloaded, total)
	q.bus.Publish(Event{Type: EventProgress, ID: item.ID, Progress: progress, SpeedBps: speed, ETASeconds: eta})

	dlCtx, cancel := context.WithCancel(ctx)
	defer cancel()

	var wg sync.WaitGroup
	var firstErr error
	var errMu sync.Mutex

	for i := range meta.Chunks {
		if meta.Chunks[i].Done {
			continue
		}
		i := i
		c := meta.Chunks[i]
		wg.Add(1)
		go func() {
			defer wg.Done()
			err := q.fetchChunk(dlCtx, item, f, url, headers, c, &downloadedTotal, total)
			if err != nil {
				errMu.Lock()
				if firstErr == nil {
					firstErr = err
				}
				errMu.Unlock()
				cancel()
				return
			}
			metaMu.Lock()
			meta.Chunks[i].Done = true
			_ = meta.save(sidecarPath)
			metaMu.Unlock()
		}()
	}
	wg.Wait()

	if firstErr != nil {
		return firstErr
	}
	if err := ctx.Err(); err != nil {
		return err
	}

	if err := f.Close(); err != nil {
		return err
	}
	if err := os.Rename(tempPath, dest); err != nil {
		return fmt.Errorf("finalize download: %w", err)
	}
	_ = os.Remove(sidecarPath)
	return nil
}

// fetchChunk issues a single ranged GET for c and writes the response body
// into f at the corresponding offsets, reporting cumulative progress via
// downloadedTotal.
func (q *Queue) fetchChunk(ctx context.Context, item *Item, f *os.File, url string, headers map[string]string, c chunkRange, downloadedTotal *atomic.Int64, total int64) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return err
	}
	applyHeaders(req, headers)
	req.Header.Set("Range", fmt.Sprintf("bytes=%d-%d", c.Start, c.End))

	resp, err := q.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusPartialContent && resp.StatusCode != http.StatusOK {
		return fmt.Errorf("chunk request failed: status %d", resp.StatusCode)
	}

	offset := c.Start
	buf := make([]byte, chunkBufferSize)
	for {
		if err := ctx.Err(); err != nil {
			return err
		}
		n, rerr := resp.Body.Read(buf)
		if n > 0 {
			if _, werr := f.WriteAt(buf[:n], offset); werr != nil {
				return werr
			}
			offset += int64(n)
			downloaded := downloadedTotal.Add(int64(n))
			progress, speed, eta := item.updateProgress(downloaded, total)
			q.bus.Publish(Event{Type: EventProgress, ID: item.ID, Progress: progress, SpeedBps: speed, ETASeconds: eta})
		}
		if rerr == io.EOF {
			return nil
		}
		if rerr != nil {
			return rerr
		}
	}
}

// downloadStream performs a plain sequential download with no resume
// support, for servers that don't expose a usable Content-Length/range
// combination — a port of core/download_manager.py:_download_simple.
func (q *Queue) downloadStream(ctx context.Context, item *Item, url string, headers map[string]string, dest string) error {
	tempPath := dest + ".part"
	_ = os.Remove(tempPath + ".json")

	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return err
	}
	applyHeaders(req, headers)

	resp, err := q.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()

	if resp.StatusCode >= 400 {
		return fmt.Errorf("GET %s: status %d", url, resp.StatusCode)
	}

	total := resp.ContentLength
	if total < 0 {
		total = 0
	}

	f, err := os.Create(tempPath)
	if err != nil {
		return err
	}

	var downloaded int64
	buf := make([]byte, chunkBufferSize)
	for {
		if err := ctx.Err(); err != nil {
			f.Close()
			return err
		}
		n, rerr := resp.Body.Read(buf)
		if n > 0 {
			if _, werr := f.Write(buf[:n]); werr != nil {
				f.Close()
				return werr
			}
			downloaded += int64(n)
			progress, speed, eta := item.updateProgress(downloaded, total)
			q.bus.Publish(Event{Type: EventProgress, ID: item.ID, Progress: progress, SpeedBps: speed, ETASeconds: eta})
		}
		if rerr == io.EOF {
			break
		}
		if rerr != nil {
			f.Close()
			return rerr
		}
	}

	if err := f.Close(); err != nil {
		return err
	}
	if err := os.Rename(tempPath, dest); err != nil {
		return fmt.Errorf("finalize download: %w", err)
	}
	return nil
}

// downloadHLS remuxes an HLS (.m3u8) candidate to dest via ffmpeg, used only
// when ffmpeg is found by FindFFmpeg (HELPER_CONCEPT.md §5/§8 — otherwise the
// candidate is skipped in favor of direct MP4 candidates).
func (q *Queue) downloadHLS(ctx context.Context, item *Item, cand Candidate, dest string, ffmpegPath string) error {
	tempPath := dest + ".part"
	_ = os.Remove(tempPath)

	// -headers forwards all candidate headers (User-Agent, and Referer where
	// the server sets one for anti-leech hosters) — some HLS CDNs return 403
	// without it. ffmpegHLSExtensionArgs matches _ffmpeg_hls_extension_args in
	// core/download_manager.py, for playlists/segments referencing
	// non-standard or query-string-bearing URLs.
	// -f mp4 is required because tempPath ends in ".part", not ".mp4" — without
	// an explicit format, ffmpeg can't guess a muxer from that extension and
	// fails with "Error initializing the muxer ...: Invalid argument".
	// -progress pipe:1 -nostats redirects ffmpeg's machine-readable progress
	// to stdout (see ffmpeg_progress.go) instead of the default human-readable
	// stats lines on stderr.
	args := []string{"-headers", ffmpegHeaders(cand.Headers)}
	args = append(args, ffmpegHLSExtensionArgs(ffmpegPath)...)
	args = append(args, ffmpegHLSStabilityArgs()...)
	args = append(args, "-y", "-i", cand.URL, "-c", "copy", "-f", "mp4", "-progress", "pipe:1", "-nostats", tempPath)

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
		q.logger.Error("ffmpeg failed", "id", item.ID, "url", cand.URL, "error", runErr, "stderr", tail(stderr.String(), ffmpegLogTailBytes))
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
