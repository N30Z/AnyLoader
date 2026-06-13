// Command sign-manifest builds and signs the Helper release manifest served
// at GET /api/helper/manifest (HELPER_CONCEPT.md §9, §13). It is run by
// .github/workflows/helper-release.yml after the platform/arch release
// artifacts have been built.
//
// Usage:
//
//	sign-manifest -version 0.4.0 -api-version 1 -min-api-version 1 -out manifest.json \
//	  -asset windows-amd64=dist/AnyLoaderHelper-0.4.0-windows-amd64-setup.exe \
//	  -asset windows-arm64=dist/AnyLoaderHelper-0.4.0-windows-arm64-setup.exe \
//	  -asset darwin-universal=dist/AnyLoaderHelper-0.4.0-darwin-universal.pkg
//
// The Ed25519 private key is read from the HELPER_MANIFEST_SIGNING_KEY
// environment variable as a base64-encoded ed25519.PrivateKey (64 bytes) —
// stored as a GitHub Actions secret, never committed. The corresponding
// public key is embedded in internal/updater/pubkey.go.
//
// Each asset's manifest "path" is "<key>/<basename of the local file>",
// matching the data/helper_releases/<platform-arch>/... layout an AnyLoader
// admin populates from the published release (HELPER_CONCEPT.md §13).
package main

import (
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"github.com/N30Z/AnyLoader/helper/internal/updater"
)

// assetFlag accumulates repeated -asset <platform-arch>=<file> flags into a
// manifest assets map, hashing and sizing each file as it's added.
type assetFlag map[string]updater.Asset

func (a assetFlag) String() string { return "" }

func (a assetFlag) Set(value string) error {
	key, path, ok := strings.Cut(value, "=")
	if !ok || key == "" || path == "" {
		return fmt.Errorf("invalid -asset %q, want <platform-arch>=<file>", value)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return fmt.Errorf("read %s: %w", path, err)
	}
	sum := sha256.Sum256(data)
	a[key] = updater.Asset{
		Path:   key + "/" + filepath.Base(path),
		SHA256: hex.EncodeToString(sum[:]),
		Size:   int64(len(data)),
	}
	return nil
}

func main() {
	version := flag.String("version", "", "release version (semver, e.g. 0.4.0)")
	apiVersion := flag.Int("api-version", 1, "Helper API version")
	minAPIVersion := flag.Int("min-api-version", 1, "minimum Helper API version still supported")
	out := flag.String("out", "manifest.json", "output path for the signed manifest JSON")
	assets := make(assetFlag)
	flag.Var(assets, "asset", "platform-arch=file, repeatable (e.g. windows-amd64=dist/...exe)")
	flag.Parse()

	if *version == "" {
		fmt.Fprintln(os.Stderr, "sign-manifest: -version is required")
		os.Exit(1)
	}
	if len(assets) == 0 {
		fmt.Fprintln(os.Stderr, "sign-manifest: at least one -asset is required")
		os.Exit(1)
	}

	keyB64 := os.Getenv("HELPER_MANIFEST_SIGNING_KEY")
	if keyB64 == "" {
		fmt.Fprintln(os.Stderr, "sign-manifest: HELPER_MANIFEST_SIGNING_KEY is not set")
		os.Exit(1)
	}
	keyBytes, err := base64.StdEncoding.DecodeString(keyB64)
	if err != nil || len(keyBytes) != ed25519.PrivateKeySize {
		fmt.Fprintln(os.Stderr, "sign-manifest: HELPER_MANIFEST_SIGNING_KEY is not a valid base64-encoded Ed25519 private key")
		os.Exit(1)
	}

	m := updater.NewManifest(*version, *apiVersion, *minAPIVersion, map[string]updater.Asset(assets))
	if err := m.Sign(ed25519.PrivateKey(keyBytes)); err != nil {
		fmt.Fprintf(os.Stderr, "sign-manifest: sign: %v\n", err)
		os.Exit(1)
	}

	data, err := json.MarshalIndent(m, "", "  ")
	if err != nil {
		fmt.Fprintf(os.Stderr, "sign-manifest: marshal: %v\n", err)
		os.Exit(1)
	}
	if err := os.WriteFile(*out, data, 0o644); err != nil {
		fmt.Fprintf(os.Stderr, "sign-manifest: write %s: %v\n", *out, err)
		os.Exit(1)
	}
	fmt.Printf("wrote %s (version %s, %d assets)\n", *out, m.Version(), len(assets))
}
