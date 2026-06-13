package updater

import (
	"strconv"
	"strings"
)

// IsNewer reports whether candidate is a strictly newer version than current.
// Versions are compared as dot-separated numeric components ("0.4.0");
// missing or non-numeric components are treated as 0.
func IsNewer(current, candidate string) bool {
	return compareVersions(candidate, current) > 0
}

func compareVersions(a, b string) int {
	pa, pb := strings.Split(a, "."), strings.Split(b, ".")
	n := len(pa)
	if len(pb) > n {
		n = len(pb)
	}
	for i := 0; i < n; i++ {
		na, nb := versionPart(pa, i), versionPart(pb, i)
		switch {
		case na < nb:
			return -1
		case na > nb:
			return 1
		}
	}
	return 0
}

func versionPart(parts []string, i int) int {
	if i >= len(parts) {
		return 0
	}
	n, _ := strconv.Atoi(parts[i])
	return n
}
