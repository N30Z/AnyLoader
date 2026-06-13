package updater

import "testing"

func TestIsNewer(t *testing.T) {
	cases := []struct {
		current, candidate string
		want               bool
	}{
		{"0.1.0", "0.2.0", true},
		{"0.2.0", "0.1.0", false},
		{"0.1.0", "0.1.0", false},
		{"0.1.0", "0.1.1", true},
		{"1.0.0", "0.9.9", false},
		{"0.9.0", "0.9.0.1", true},
		{"1.2", "1.2.0", false},
		{"1.2.3", "1.2.10", true},
		{"1.2.10", "1.2.3", false},
		{"0.1.0", "abc", false},
	}

	for _, c := range cases {
		if got := IsNewer(c.current, c.candidate); got != c.want {
			t.Errorf("IsNewer(%q, %q) = %v, want %v", c.current, c.candidate, got, c.want)
		}
	}
}
