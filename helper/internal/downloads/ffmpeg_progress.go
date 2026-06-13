package downloads

import (
	"bufio"
	"bytes"
	"io"
	"regexp"
	"strconv"
	"strings"
	"sync"
)

// safeStderr is a concurrency-safe io.Writer + fmt.Stringer, used as
// exec.Cmd.Stderr while a separate goroutine concurrently inspects the
// captured output for the input "Duration: " line (see
// watchFFmpegProgress) — bytes.Buffer alone is not safe for that.
type safeStderr struct {
	mu  sync.Mutex
	buf bytes.Buffer
}

func (b *safeStderr) Write(p []byte) (int, error) {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.Write(p)
}

func (b *safeStderr) String() string {
	b.mu.Lock()
	defer b.mu.Unlock()
	return b.buf.String()
}

var ffmpegDurationRe = regexp.MustCompile(`Duration: (\d{2}):(\d{2}):(\d{2})\.(\d{2})`)

// ffmpegInputDuration extracts the input duration in seconds from ffmpeg's
// stderr (e.g. "Input #0, ... Duration: 00:23:40.04, start: ..."). ok is
// false if no Duration line has appeared yet; (0, true) is returned if
// ffmpeg reported "Duration: N/A" (e.g. some live HLS sources), meaning the
// duration is known to be unavailable.
func ffmpegInputDuration(stderr string) (seconds float64, ok bool) {
	if strings.Contains(stderr, "Duration: N/A") {
		return 0, true
	}
	m := ffmpegDurationRe.FindStringSubmatch(stderr)
	if m == nil {
		return 0, false
	}
	h, _ := strconv.Atoi(m[1])
	min, _ := strconv.Atoi(m[2])
	s, _ := strconv.Atoi(m[3])
	cs, _ := strconv.Atoi(m[4])
	return float64(h*3600+min*60+s) + float64(cs)/100, true
}

// watchFFmpegProgress reads "-progress pipe:1" key=value lines from r and
// calls report(downloaded, total) for each progress block, until r is
// exhausted (when the ffmpeg process exits and closes the pipe).
//
// ffmpeg's "-progress" output gives total_size (output bytes written so far)
// and out_time_us (output timestamp processed so far) but no overall byte
// total, so total is *estimated* by extrapolating total_size from the
// fraction of the input duration processed so far
// (out_time_us / durationSeconds). The duration is read lazily via stderrFn
// (once it becomes available, near the very start of ffmpeg's run) since it
// is printed to stderr, not to the progress stream. If the duration is never
// available, total stays 0 and report only conveys downloaded bytes/speed.
func watchFFmpegProgress(r io.Reader, stderrFn func() string, report func(downloaded, total int64)) {
	var durationSeconds float64
	var durationKnown bool
	var totalSize, outTimeUs int64

	scanner := bufio.NewScanner(r)
	for scanner.Scan() {
		key, value, ok := strings.Cut(scanner.Text(), "=")
		if !ok {
			continue
		}
		switch key {
		case "total_size":
			totalSize, _ = strconv.ParseInt(value, 10, 64)
		case "out_time_us":
			outTimeUs, _ = strconv.ParseInt(value, 10, 64)
		case "progress":
			if !durationKnown {
				if d, ok := ffmpegInputDuration(stderrFn()); ok {
					durationSeconds, durationKnown = d, true
				}
			}
			if totalSize <= 0 {
				continue
			}
			var total int64
			if durationSeconds > 0 && outTimeUs > 0 {
				total = int64(float64(totalSize) * durationSeconds * 1e6 / float64(outTimeUs))
			}
			report(totalSize, total)
		}
	}
}
