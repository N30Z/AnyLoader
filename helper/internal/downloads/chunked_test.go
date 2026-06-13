package downloads

import (
	"bytes"
	"context"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
)

const testETag = `"test-etag"`

// rangeServer serves content with Accept-Ranges: bytes and a fixed ETag,
// honoring "Range: bytes=start-end" requests.
func rangeServer(t *testing.T, content []byte) *httptest.Server {
	t.Helper()
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Accept-Ranges", "bytes")
		w.Header().Set("ETag", testETag)

		rangeHeader := r.Header.Get("Range")
		if rangeHeader == "" {
			w.Header().Set("Content-Length", fmt.Sprintf("%d", len(content)))
			if r.Method == http.MethodHead {
				return
			}
			_, _ = w.Write(content)
			return
		}

		var start, end int
		if _, err := fmt.Sscanf(rangeHeader, "bytes=%d-%d", &start, &end); err != nil {
			http.Error(w, "bad range", http.StatusBadRequest)
			return
		}
		if end >= len(content) {
			end = len(content) - 1
		}
		chunk := content[start : end+1]
		w.Header().Set("Content-Range", fmt.Sprintf("bytes %d-%d/%d", start, end, len(content)))
		w.Header().Set("Content-Length", fmt.Sprintf("%d", len(chunk)))
		w.WriteHeader(http.StatusPartialContent)
		if r.Method != http.MethodHead {
			_, _ = w.Write(chunk)
		}
	}))
}

func testContent(size int) []byte {
	content := make([]byte, size)
	for i := range content {
		content[i] = byte(i % 251)
	}
	return content
}

func TestDownloadRanged_ByteIdentical(t *testing.T) {
	content := testContent(100_000)
	srv := rangeServer(t, content)
	defer srv.Close()

	dir := t.TempDir()
	dest := filepath.Join(dir, "video.mp4")

	q := NewQueue(func() string { return dir }, NewEventBus(), nil)
	item := &Item{ID: "dl_test", Chunks: 4}

	total, acceptsRanges, etag, lastModified, err := probeURL(context.Background(), q.client, srv.URL, map[string]string{})
	if err != nil {
		t.Fatalf("probeURL: %v", err)
	}
	if !acceptsRanges {
		t.Fatal("expected Accept-Ranges: bytes")
	}
	if total != int64(len(content)) {
		t.Fatalf("total = %d, want %d", total, len(content))
	}

	if err := q.downloadRanged(context.Background(), item, srv.URL, map[string]string{}, dest, total, 4, etag, lastModified); err != nil {
		t.Fatalf("downloadRanged: %v", err)
	}

	got, err := os.ReadFile(dest)
	if err != nil {
		t.Fatalf("ReadFile: %v", err)
	}
	if !bytes.Equal(got, content) {
		t.Error("downloaded content does not match source")
	}

	if _, err := os.Stat(dest + ".part.json"); !os.IsNotExist(err) {
		t.Error("sidecar should be removed after successful completion")
	}
	if _, err := os.Stat(dest + ".part"); !os.IsNotExist(err) {
		t.Error(".part file should be renamed away after successful completion")
	}
}

// TestDownloadRanged_Resume simulates a download that was interrupted after
// completing its first chunk: a ".part" + ".part.json" sidecar already exist
// with chunk 0 marked done, containing sentinel bytes that differ from the
// server's content. If resume re-fetches chunk 0 instead of reusing it, the
// final file won't contain the sentinel.
func TestDownloadRanged_Resume(t *testing.T) {
	content := testContent(40_000)
	srv := rangeServer(t, content)
	defer srv.Close()

	dir := t.TempDir()
	dest := filepath.Join(dir, "video.mp4")
	tempPath := dest + ".part"
	sidecarPath := dest + ".part.json"

	total := int64(len(content))
	numChunks := 4
	chunks := buildChunks(total, numChunks)

	if err := preallocate(tempPath, total); err != nil {
		t.Fatalf("preallocate: %v", err)
	}
	f, err := os.OpenFile(tempPath, os.O_WRONLY, 0o644)
	if err != nil {
		t.Fatalf("open temp: %v", err)
	}
	sentinel := bytes.Repeat([]byte{0xAB}, int(chunks[0].End-chunks[0].Start+1))
	if _, err := f.WriteAt(sentinel, chunks[0].Start); err != nil {
		t.Fatalf("WriteAt: %v", err)
	}
	if err := f.Close(); err != nil {
		t.Fatalf("close temp: %v", err)
	}

	chunks[0].Done = true
	meta := &partMeta{URL: srv.URL, TotalBytes: total, ETag: testETag, Chunks: chunks}
	if err := meta.save(sidecarPath); err != nil {
		t.Fatalf("save sidecar: %v", err)
	}

	q := NewQueue(func() string { return dir }, NewEventBus(), nil)
	item := &Item{ID: "dl_resume", Chunks: numChunks}

	if err := q.downloadRanged(context.Background(), item, srv.URL, map[string]string{}, dest, total, numChunks, testETag, ""); err != nil {
		t.Fatalf("downloadRanged: %v", err)
	}

	got, err := os.ReadFile(dest)
	if err != nil {
		t.Fatalf("ReadFile: %v", err)
	}

	want := append([]byte{}, content...)
	copy(want[chunks[0].Start:chunks[0].End+1], sentinel)

	if !bytes.Equal(got, want) {
		t.Error("resumed download re-fetched a chunk that was already marked done")
	}
}

// TestDownloadRanged_ValidatorMismatchRestarts ensures that a sidecar whose
// ETag no longer matches the live resource is discarded — the chunk marked
// "done" with sentinel bytes must be re-fetched, yielding the server's
// content rather than the stale sentinel.
func TestDownloadRanged_ValidatorMismatchRestarts(t *testing.T) {
	content := testContent(40_000)
	srv := rangeServer(t, content)
	defer srv.Close()

	dir := t.TempDir()
	dest := filepath.Join(dir, "video.mp4")
	tempPath := dest + ".part"
	sidecarPath := dest + ".part.json"

	total := int64(len(content))
	numChunks := 4
	chunks := buildChunks(total, numChunks)

	if err := preallocate(tempPath, total); err != nil {
		t.Fatalf("preallocate: %v", err)
	}
	f, err := os.OpenFile(tempPath, os.O_WRONLY, 0o644)
	if err != nil {
		t.Fatalf("open temp: %v", err)
	}
	sentinel := bytes.Repeat([]byte{0xAB}, int(chunks[0].End-chunks[0].Start+1))
	if _, err := f.WriteAt(sentinel, chunks[0].Start); err != nil {
		t.Fatalf("WriteAt: %v", err)
	}
	if err := f.Close(); err != nil {
		t.Fatalf("close temp: %v", err)
	}

	chunks[0].Done = true
	meta := &partMeta{URL: srv.URL, TotalBytes: total, ETag: `"stale-etag"`, Chunks: chunks}
	if err := meta.save(sidecarPath); err != nil {
		t.Fatalf("save sidecar: %v", err)
	}

	q := NewQueue(func() string { return dir }, NewEventBus(), nil)
	item := &Item{ID: "dl_restart", Chunks: numChunks}

	if err := q.downloadRanged(context.Background(), item, srv.URL, map[string]string{}, dest, total, numChunks, testETag, ""); err != nil {
		t.Fatalf("downloadRanged: %v", err)
	}

	got, err := os.ReadFile(dest)
	if err != nil {
		t.Fatalf("ReadFile: %v", err)
	}
	if !bytes.Equal(got, content) {
		t.Error("stale sidecar (ETag mismatch) should have been discarded and re-downloaded")
	}
}

func TestDownloadCandidate_StreamFallback(t *testing.T) {
	content := []byte("hello world, this is a small streamed response with no range support")

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// No Accept-Ranges / Content-Length: forces the streaming fallback.
		w.Header().Set("Transfer-Encoding", "chunked")
		_, _ = w.Write(content)
	}))
	defer srv.Close()

	dir := t.TempDir()
	dest := filepath.Join(dir, "video.mp4")

	q := NewQueue(func() string { return dir }, NewEventBus(), nil)
	item := &Item{ID: "dl_stream", Chunks: 4}

	if err := q.downloadCandidate(context.Background(), item, Candidate{URL: srv.URL}, dest); err != nil {
		t.Fatalf("downloadCandidate: %v", err)
	}

	got, err := os.ReadFile(dest)
	if err != nil {
		t.Fatalf("ReadFile: %v", err)
	}
	if !bytes.Equal(got, content) {
		t.Error("streamed content does not match source")
	}
}

func TestFFmpegHeaders(t *testing.T) {
	got := ffmpegHeaders(map[string]string{
		"Referer":    "https://example.com/",
		"User-Agent": "custom-agent",
	})
	want := "Referer: https://example.com/\r\nUser-Agent: custom-agent\r\n"
	if got != want {
		t.Errorf("ffmpegHeaders = %q, want %q", got, want)
	}
}

func TestFFmpegHeaders_DefaultsUserAgent(t *testing.T) {
	got := ffmpegHeaders(nil)
	want := "User-Agent: " + defaultUserAgent + "\r\n"
	if got != want {
		t.Errorf("ffmpegHeaders(nil) = %q, want %q", got, want)
	}
}
