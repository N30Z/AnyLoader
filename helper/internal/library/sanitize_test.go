package library

import "testing"

func TestSanitizePathComponent(t *testing.T) {
	cases := []struct {
		name  string
		input string
		want  string
	}{
		{"plain title", "Frieren", "Frieren"},
		{"invalid chars replaced", `Foo: Bar/Baz\Qux*?"<>|`, "Foo_ Bar_Baz_Qux______"},
		{"trailing dots and spaces trimmed", "Trailing.. ", "Trailing"},
		{"collapses internal whitespace", "Too   Many   Spaces", "Too Many Spaces"},
		{"empty becomes download", "", "download"},
		{"only spaces becomes download", "   ", "download"},
		{"only dots becomes download", "...", "download"},
		{"reserved name CON", "CON", "_CON"},
		{"reserved name lowercase con", "con", "_con"},
		{"reserved name COM1", "COM1", "_COM1"},
		{"reserved name LPT9", "LPT9", "_LPT9"},
		{"non-reserved similar name", "CONTROL", "CONTROL"},
		{"control characters replaced", "Foo\x00Bar\x01", "Foo_Bar_"},
		{"unicode preserved", "Attack on Titan: 進撃の巨人", "Attack on Titan_ 進撃の巨人"},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			got := SanitizePathComponent(tc.input)
			if got != tc.want {
				t.Errorf("SanitizePathComponent(%q) = %q, want %q", tc.input, got, tc.want)
			}
		})
	}
}
