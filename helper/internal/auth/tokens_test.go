package auth

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestIssue_Format(t *testing.T) {
	store, err := NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}

	token, rec, err := store.Issue("https://anyloader.example", "AnyLoader Web (Chrome)")
	if err != nil {
		t.Fatalf("Issue: %v", err)
	}

	if !strings.HasPrefix(token, TokenPrefix) {
		t.Errorf("token %q missing prefix %q", token, TokenPrefix)
	}
	if got := len(token) - len(TokenPrefix); got != 64 {
		t.Errorf("token hex part length = %d, want 64", got)
	}
	if rec.Origin != "https://anyloader.example" {
		t.Errorf("rec.Origin = %q", rec.Origin)
	}
	if rec.ClientID == "" {
		t.Error("rec.ClientID is empty")
	}
}

func TestValidate_RoundTrip(t *testing.T) {
	store, err := NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}

	token, rec, err := store.Issue("https://anyloader.example", "Client")
	if err != nil {
		t.Fatalf("Issue: %v", err)
	}

	got, ok := store.Validate(token)
	if !ok {
		t.Fatal("Validate of issued token returned false")
	}
	if got.ClientID != rec.ClientID {
		t.Errorf("ClientID = %q, want %q", got.ClientID, rec.ClientID)
	}
	if got.LastUsed.IsZero() {
		t.Error("LastUsed was not updated")
	}
}

func TestValidate_RejectsUnknownOrTampered(t *testing.T) {
	store, err := NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}

	token, _, err := store.Issue("https://anyloader.example", "Client")
	if err != nil {
		t.Fatalf("Issue: %v", err)
	}

	cases := []string{
		"",
		"alh_not-a-real-token",
		token + "x",
		token[:len(token)-1],
	}
	for _, c := range cases {
		if _, ok := store.Validate(c); ok {
			t.Errorf("Validate(%q) unexpectedly succeeded", c)
		}
	}
}

func TestPersistence_Roundtrip(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "tokens.json")

	store1, err := NewTokenStore(path)
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}
	token, rec, err := store1.Issue("https://anyloader.example", "Client")
	if err != nil {
		t.Fatalf("Issue: %v", err)
	}

	if _, err := os.Stat(path); err != nil {
		t.Fatalf("tokens.json was not written: %v", err)
	}

	store2, err := NewTokenStore(path)
	if err != nil {
		t.Fatalf("NewTokenStore (reload): %v", err)
	}
	got, ok := store2.Validate(token)
	if !ok {
		t.Fatal("token not valid after reload")
	}
	if got.ClientID != rec.ClientID {
		t.Errorf("ClientID after reload = %q, want %q", got.ClientID, rec.ClientID)
	}
}

func TestRevoke(t *testing.T) {
	store, err := NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}
	token, rec, err := store.Issue("https://anyloader.example", "Client")
	if err != nil {
		t.Fatalf("Issue: %v", err)
	}

	ok, err := store.Revoke(rec.ClientID)
	if err != nil {
		t.Fatalf("Revoke: %v", err)
	}
	if !ok {
		t.Fatal("Revoke returned false for existing client")
	}

	if _, ok := store.Validate(token); ok {
		t.Error("token still valid after revocation")
	}

	if ok, _ := store.Revoke(rec.ClientID); ok {
		t.Error("Revoke of already-revoked client returned true")
	}
}

func TestAny(t *testing.T) {
	store, err := NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}
	if store.Any() {
		t.Error("Any() true for empty store")
	}
	if _, _, err := store.Issue("https://anyloader.example", "Client"); err != nil {
		t.Fatalf("Issue: %v", err)
	}
	if !store.Any() {
		t.Error("Any() false after Issue")
	}
}
