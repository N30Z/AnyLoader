// Package library implements the Helper's local library: path sanitization,
// destination-path construction, traversal-safe joins, library-root
// validation, and browsing of an existing library (Series/Movies).
package library

import (
	"fmt"
	"regexp"
	"strings"
	"unicode"
)

var (
	invalidPathChars = regexp.MustCompile(`[<>:"/\\|?*]`)
	collapseSpaces   = regexp.MustCompile(`\s+`)
	reservedNames    = buildReservedNames()
)

func buildReservedNames() map[string]bool {
	names := map[string]bool{"CON": true, "PRN": true, "AUX": true, "NUL": true}
	for i := 1; i <= 9; i++ {
		names[fmt.Sprintf("COM%d", i)] = true
		names[fmt.Sprintf("LPT%d", i)] = true
	}
	return names
}

// SanitizePathComponent ports core/download_manager.py:_sanitize_path_component.
// It strips non-printable characters and characters invalid in Windows/macOS
// path components, trims surrounding dots/spaces, collapses internal
// whitespace, falls back to "download" if the result is empty, and prefixes
// reserved Windows device names (CON, PRN, AUX, NUL, COM1-9, LPT1-9) with "_".
func SanitizePathComponent(value string) string {
	var b strings.Builder
	for _, r := range value {
		if r == 0 || !unicode.IsPrint(r) {
			b.WriteRune('_')
			continue
		}
		b.WriteRune(r)
	}
	text := b.String()
	text = invalidPathChars.ReplaceAllString(text, "_")
	text = strings.Trim(text, " .")
	text = collapseSpaces.ReplaceAllString(text, " ")
	if text == "" {
		text = "download"
	}
	if reservedNames[strings.ToUpper(text)] {
		text = "_" + text
	}
	return text
}
