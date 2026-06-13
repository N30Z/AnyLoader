package updater

import (
	"context"
	"crypto/ed25519"
	"crypto/rand"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"
)

func testManifest() *Manifest {
	return NewManifest("0.2.0", 1, 1, map[string]Asset{
		"windows-amd64": {Path: "windows-amd64/AnyLoaderHelper.exe", SHA256: "abc123", Size: 42},
	})
}

func TestManifestSignVerifyRoundtrip(t *testing.T) {
	pub, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}

	m := testManifest()
	if err := m.Sign(priv); err != nil {
		t.Fatalf("Sign: %v", err)
	}
	if m.Signature == "" {
		t.Fatal("Sign left Signature empty")
	}

	if err := m.Verify(pub); err != nil {
		t.Errorf("Verify with correct key: %v", err)
	}
}

func TestManifestVerifyWrongKey(t *testing.T) {
	_, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	otherPub, _, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}

	m := testManifest()
	if err := m.Sign(priv); err != nil {
		t.Fatalf("Sign: %v", err)
	}

	if err := m.Verify(otherPub); err != ErrInvalidSignature {
		t.Errorf("Verify with wrong key = %v, want ErrInvalidSignature", err)
	}
}

func TestManifestVerifyTamperedPayload(t *testing.T) {
	_, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	pub := priv.Public().(ed25519.PublicKey)

	m := testManifest()
	if err := m.Sign(priv); err != nil {
		t.Fatalf("Sign: %v", err)
	}

	m.payload.Version = "9.9.9"
	if err := m.Verify(pub); err != ErrInvalidSignature {
		t.Errorf("Verify after tampering = %v, want ErrInvalidSignature", err)
	}
}

func TestManifestJSONRoundtrip(t *testing.T) {
	_, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}
	pub := priv.Public().(ed25519.PublicKey)

	m := testManifest()
	if err := m.Sign(priv); err != nil {
		t.Fatalf("Sign: %v", err)
	}

	data, err := json.Marshal(m)
	if err != nil {
		t.Fatalf("Marshal: %v", err)
	}

	var decoded Manifest
	if err := json.Unmarshal(data, &decoded); err != nil {
		t.Fatalf("Unmarshal: %v", err)
	}

	if decoded.Version() != m.Version() {
		t.Errorf("Version = %q, want %q", decoded.Version(), m.Version())
	}
	if decoded.APIVersion() != m.APIVersion() {
		t.Errorf("APIVersion = %d, want %d", decoded.APIVersion(), m.APIVersion())
	}
	asset, ok := decoded.Asset("windows-amd64")
	if !ok {
		t.Fatal("decoded manifest missing windows-amd64 asset")
	}
	if asset.SHA256 != "abc123" || asset.Size != 42 {
		t.Errorf("asset = %+v, want SHA256=abc123 Size=42", asset)
	}

	if err := decoded.Verify(pub); err != nil {
		t.Errorf("Verify decoded manifest: %v", err)
	}
}

func TestFetchManifest(t *testing.T) {
	_, priv, err := ed25519.GenerateKey(rand.Reader)
	if err != nil {
		t.Fatal(err)
	}

	m := testManifest()
	if err := m.Sign(priv); err != nil {
		t.Fatalf("Sign: %v", err)
	}

	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/helper/manifest" {
			http.NotFound(w, r)
			return
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(m)
	}))
	defer srv.Close()

	fetched, err := FetchManifest(context.Background(), srv.Client(), srv.URL)
	if err != nil {
		t.Fatalf("FetchManifest: %v", err)
	}
	if fetched.Version() != m.Version() {
		t.Errorf("Version = %q, want %q", fetched.Version(), m.Version())
	}
	if err := fetched.Verify(priv.Public().(ed25519.PublicKey)); err != nil {
		t.Errorf("Verify fetched manifest: %v", err)
	}
}

func TestFetchManifestNotFound(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.NotFound(w, r)
	}))
	defer srv.Close()

	if _, err := FetchManifest(context.Background(), srv.Client(), srv.URL); err == nil {
		t.Error("FetchManifest with 404 = nil error, want error")
	}
}
