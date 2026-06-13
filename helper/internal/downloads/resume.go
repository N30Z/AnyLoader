package downloads

import (
	"encoding/json"
	"os"
)

// chunkRange is one byte range [Start, End] (inclusive) of a chunked
// download, with Done set once that range has been fully written.
type chunkRange struct {
	Start int64 `json:"start"`
	End   int64 `json:"end"`
	Done  bool  `json:"done"`
}

// partMeta is the ".part.json" sidecar persisted alongside a ".part" file,
// per HELPER_CONCEPT.md §8: "{url, total_bytes, chunk_ranges,
// etag_or_last_modified}". On restart it lets the worker decide whether the
// existing ".part" file can be resumed (matching URL/size/validator) or must
// be discarded and restarted.
type partMeta struct {
	URL          string       `json:"url"`
	TotalBytes   int64        `json:"total_bytes"`
	ETag         string       `json:"etag,omitempty"`
	LastModified string       `json:"last_modified,omitempty"`
	Chunks       []chunkRange `json:"chunks"`
}

// loadPartMeta reads a ".part.json" sidecar. A missing file is reported via
// os.ErrNotExist (use os.IsNotExist).
func loadPartMeta(path string) (*partMeta, error) {
	data, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	var meta partMeta
	if err := json.Unmarshal(data, &meta); err != nil {
		return nil, err
	}
	return &meta, nil
}

// save writes the sidecar as pretty JSON.
func (m *partMeta) save(path string) error {
	data, err := json.MarshalIndent(m, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, data, 0o644)
}

// matches reports whether an existing sidecar describes the same remote
// resource as the candidate currently being downloaded, i.e. resume is safe.
func (m *partMeta) matches(url string, total int64, etag, lastModified string) bool {
	if m.URL != url || m.TotalBytes != total || m.TotalBytes <= 0 {
		return false
	}
	if etag != "" || m.ETag != "" {
		return etag == m.ETag
	}
	if lastModified != "" || m.LastModified != "" {
		return lastModified == m.LastModified
	}
	// Neither side has a validator — resuming would risk silently mixing
	// bytes from two different uploads, so require a restart.
	return false
}

// buildChunks splits [0, total) into numChunks (almost) equal byte ranges,
// the last absorbing any remainder.
func buildChunks(total int64, numChunks int) []chunkRange {
	if numChunks < 1 {
		numChunks = 1
	}
	if int64(numChunks) > total {
		numChunks = int(total)
	}
	if numChunks < 1 {
		numChunks = 1
	}

	size := total / int64(numChunks)
	chunks := make([]chunkRange, numChunks)
	for i := 0; i < numChunks; i++ {
		start := int64(i) * size
		end := start + size - 1
		if i == numChunks-1 {
			end = total - 1
		}
		chunks[i] = chunkRange{Start: start, End: end}
	}
	return chunks
}
