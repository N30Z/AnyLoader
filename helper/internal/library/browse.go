package library

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"
)

var videoExtensions = map[string]bool{
	".mp4":  true,
	".mkv":  true,
	".avi":  true,
	".webm": true,
	".mov":  true,
	".ts":   true,
	".m4v":  true,
}

// IsVideoFile reports whether path has a known video file extension.
func IsVideoFile(path string) bool {
	return videoExtensions[strings.ToLower(filepath.Ext(path))]
}

// SeriesEntry describes one series folder under "<root>/Series/".
type SeriesEntry struct {
	Name       string `json:"name"`
	Path       string `json:"path"`
	VideoCount int    `json:"video_count"`
	Size       int64  `json:"size"`
	Modified   string `json:"modified"`
	SeriesURL  string `json:"series_url,omitempty"`
	Site       string `json:"site,omitempty"`
	Cover      string `json:"cover,omitempty"`
}

// MovieEntry describes one movie file under "<root>/Movies/".
type MovieEntry struct {
	Name     string `json:"name"`
	Path     string `json:"path"`
	Size     int64  `json:"size"`
	Modified string `json:"modified"`
	Cover    string `json:"cover,omitempty"`
}

// seriesMeta mirrors the series.json sidecar written by
// core/download_manager.py:_write_series_meta.
type seriesMeta struct {
	Title     string `json:"title"`
	SeriesURL string `json:"series_url"`
	Site      string `json:"site"`
}

// BrowseSeries lists "<root>/Series/*" folders, reading series.json sidecars
// where present. Returns an empty slice (not an error) if the Series
// directory does not exist.
func BrowseSeries(root string) ([]SeriesEntry, error) {
	dir, err := SeriesRootDir(root)
	if err != nil {
		return nil, err
	}

	entries, err := os.ReadDir(dir)
	if err != nil {
		if os.IsNotExist(err) {
			return []SeriesEntry{}, nil
		}
		return nil, err
	}

	result := make([]SeriesEntry, 0, len(entries))
	for _, entry := range entries {
		if !entry.IsDir() {
			continue
		}
		seriesPath := filepath.Join(dir, entry.Name())

		se := SeriesEntry{
			Name: entry.Name(),
			Path: filepath.ToSlash(filepath.Join("Series", entry.Name())),
		}

		var totalSize int64
		var latest time.Time
		_ = filepath.WalkDir(seriesPath, func(p string, d os.DirEntry, walkErr error) error {
			if walkErr != nil || d.IsDir() {
				return nil
			}
			if videoExtensions[strings.ToLower(filepath.Ext(p))] {
				if info, statErr := d.Info(); statErr == nil {
					se.VideoCount++
					totalSize += info.Size()
					if info.ModTime().After(latest) {
						latest = info.ModTime()
					}
				}
			}
			return nil
		})
		se.Size = totalSize
		if !latest.IsZero() {
			se.Modified = latest.UTC().Format(time.RFC3339)
		}

		if meta, ok := readSeriesMeta(filepath.Join(seriesPath, "series.json")); ok {
			se.SeriesURL = meta.SeriesURL
			se.Site = meta.Site
		}

		if _, err := os.Stat(filepath.Join(seriesPath, "cover.jpg")); err == nil {
			se.Cover = filepath.ToSlash(filepath.Join("Series", entry.Name(), "cover.jpg"))
		}

		result = append(result, se)
	}

	sort.Slice(result, func(i, j int) bool { return result[i].Name < result[j].Name })
	return result, nil
}

// BrowseMovies lists video files directly under "<root>/Movies/". Returns an
// empty slice (not an error) if the Movies directory does not exist.
func BrowseMovies(root string) ([]MovieEntry, error) {
	dir, err := MoviesDir(root)
	if err != nil {
		return nil, err
	}

	entries, err := os.ReadDir(dir)
	if err != nil {
		if os.IsNotExist(err) {
			return []MovieEntry{}, nil
		}
		return nil, err
	}

	result := make([]MovieEntry, 0, len(entries))
	for _, entry := range entries {
		if entry.IsDir() {
			continue
		}
		if !videoExtensions[strings.ToLower(filepath.Ext(entry.Name()))] {
			continue
		}
		info, err := entry.Info()
		if err != nil {
			continue
		}
		stem := strings.TrimSuffix(entry.Name(), filepath.Ext(entry.Name()))
		me := MovieEntry{
			Name:     stem,
			Path:     filepath.ToSlash(filepath.Join("Movies", entry.Name())),
			Size:     info.Size(),
			Modified: info.ModTime().UTC().Format(time.RFC3339),
		}
		if _, err := os.Stat(filepath.Join(dir, stem+".jpg")); err == nil {
			me.Cover = filepath.ToSlash(filepath.Join("Movies", stem+".jpg"))
		}
		result = append(result, me)
	}

	sort.Slice(result, func(i, j int) bool { return result[i].Name < result[j].Name })
	return result, nil
}

// FileEntry describes one video file found under a series folder.
type FileEntry struct {
	Name string `json:"name"`
	Path string `json:"path"`
	Size int64  `json:"size"`
}

// ListSeriesFiles recursively walks "<root>/<relPath>" and returns every
// video file found, with Path relative to root (filepath.ToSlash). relPath
// is resolved via SafeJoin so it cannot escape root.
func ListSeriesFiles(root, relPath string) ([]FileEntry, error) {
	dir, err := SafeJoin(root, relPath)
	if err != nil {
		return nil, err
	}

	absRoot, err := filepath.Abs(root)
	if err != nil {
		return nil, err
	}
	absRoot = filepath.Clean(absRoot)

	result := []FileEntry{}
	err = filepath.WalkDir(dir, func(p string, d os.DirEntry, walkErr error) error {
		if walkErr != nil {
			if os.IsNotExist(walkErr) {
				return nil
			}
			return walkErr
		}
		if d.IsDir() {
			return nil
		}
		if !videoExtensions[strings.ToLower(filepath.Ext(p))] {
			return nil
		}
		info, err := d.Info()
		if err != nil {
			return nil
		}
		rel, err := filepath.Rel(absRoot, p)
		if err != nil {
			return nil
		}
		result = append(result, FileEntry{
			Name: d.Name(),
			Path: filepath.ToSlash(rel),
			Size: info.Size(),
		})
		return nil
	})
	if err != nil {
		if os.IsNotExist(err) {
			return []FileEntry{}, nil
		}
		return nil, err
	}

	sort.Slice(result, func(i, j int) bool { return result[i].Path < result[j].Path })
	return result, nil
}

// SeriesRootDir returns "<root>/Series".
func SeriesRootDir(root string) (string, error) {
	return SafeJoin(root, "Series")
}

func readSeriesMeta(path string) (seriesMeta, bool) {
	data, err := os.ReadFile(path)
	if err != nil {
		return seriesMeta{}, false
	}
	var meta seriesMeta
	if err := json.Unmarshal(data, &meta); err != nil {
		return seriesMeta{}, false
	}
	return meta, true
}
