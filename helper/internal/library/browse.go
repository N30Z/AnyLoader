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
