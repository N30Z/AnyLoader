// Package updater implements the Helper's self-update mechanism
// (HELPER_CONCEPT.md §9): periodic manifest checks against the paired
// AnyLoader server's GET /api/helper/manifest, Ed25519/SHA-256 verification,
// and an atomic binary swap + restart with health-check rollback.
package updater

import (
	"context"
	"crypto/ed25519"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"strings"
)

// ErrInvalidSignature is returned by Manifest.Verify when the manifest's
// signature does not match its payload under the embedded public key.
var ErrInvalidSignature = errors.New("updater: manifest signature verification failed")

// Asset describes one platform/arch release artifact referenced by a
// Manifest (HELPER_CONCEPT.md §9).
type Asset struct {
	Path   string `json:"path"`
	SHA256 string `json:"sha256"`
	Size   int64  `json:"size"`
}

// payload is the signed portion of a Manifest. Manifest.Signature is computed
// as base64(ed25519.Sign(priv, json.Marshal(payload))) — "ed25519-base64-über
// obiges-JSON-ohne-signature-Feld" (HELPER_CONCEPT.md §9). Field order here is
// the wire order: both Manifest.Verify and cmd/sign-manifest marshal this same
// struct, so the signed bytes are reproducible on both sides.
type payload struct {
	Version                string           `json:"version"`
	APIVersion             int              `json:"api_version"`
	MinSupportedAPIVersion int              `json:"min_supported_api_version"`
	Assets                 map[string]Asset `json:"assets"`
}

// Manifest is the Helper release manifest served at GET /api/helper/manifest.
type Manifest struct {
	payload
	Signature string `json:"signature"`
}

// NewManifest builds an unsigned manifest from its fields. Call Sign before
// serving it.
func NewManifest(version string, apiVersion, minSupportedAPIVersion int, assets map[string]Asset) *Manifest {
	return &Manifest{payload: payload{
		Version:                version,
		APIVersion:             apiVersion,
		MinSupportedAPIVersion: minSupportedAPIVersion,
		Assets:                 assets,
	}}
}

// Version returns the manifest's release version string.
func (m *Manifest) Version() string { return m.payload.Version }

// APIVersion returns the manifest's Helper API version.
func (m *Manifest) APIVersion() int { return m.payload.APIVersion }

// Asset returns the asset for the given "<platform>-<arch>" key (e.g.
// "windows-amd64", "darwin-universal"), or false if absent.
func (m *Manifest) Asset(key string) (Asset, bool) {
	a, ok := m.payload.Assets[key]
	return a, ok
}

// signingBytes returns the canonical bytes signed/verified for this manifest.
func (m *Manifest) signingBytes() ([]byte, error) {
	return json.Marshal(m.payload)
}

// Sign computes and sets m.Signature from priv (HELPER_CONCEPT.md §9). priv
// is the AnyLoader maintainer's Ed25519 private key, held as a CI secret —
// see cmd/sign-manifest.
func (m *Manifest) Sign(priv ed25519.PrivateKey) error {
	data, err := m.signingBytes()
	if err != nil {
		return err
	}
	m.Signature = base64.StdEncoding.EncodeToString(ed25519.Sign(priv, data))
	return nil
}

// Verify checks m.Signature against pub. Returns ErrInvalidSignature if the
// manifest was tampered with or signed by a different key.
func (m *Manifest) Verify(pub ed25519.PublicKey) error {
	data, err := m.signingBytes()
	if err != nil {
		return err
	}
	sig, err := base64.StdEncoding.DecodeString(m.Signature)
	if err != nil {
		return fmt.Errorf("updater: decode signature: %w", err)
	}
	if !ed25519.Verify(pub, data, sig) {
		return ErrInvalidSignature
	}
	return nil
}

// FetchManifest retrieves and parses the manifest from
// <origin>/api/helper/manifest (HELPER_CONCEPT.md §9). It does not verify the
// signature — call Verify on the result.
func FetchManifest(ctx context.Context, client *http.Client, origin string) (*Manifest, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, strings.TrimRight(origin, "/")+"/api/helper/manifest", nil)
	if err != nil {
		return nil, err
	}

	resp, err := client.Do(req)
	if err != nil {
		return nil, err
	}
	defer resp.Body.Close()

	if resp.StatusCode != http.StatusOK {
		return nil, fmt.Errorf("updater: GET %s: %s", req.URL, resp.Status)
	}

	var m Manifest
	if err := json.NewDecoder(resp.Body).Decode(&m); err != nil {
		return nil, fmt.Errorf("updater: decode manifest: %w", err)
	}
	return &m, nil
}
