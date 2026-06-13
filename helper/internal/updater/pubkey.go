package updater

import (
	"crypto/ed25519"
	"encoding/hex"
)

// PublicKeyHex is the Ed25519 public key used to verify Helper release
// manifests (HELPER_CONCEPT.md §9). The corresponding private key is held by
// the AnyLoader maintainer as the HELPER_MANIFEST_SIGNING_KEY CI secret and
// used by cmd/sign-manifest in .github/workflows/helper-release.yml — it must
// never be committed to this repository.
const PublicKeyHex = "237ab25b785e8af3e5f5d9bacc4be23764d09477e164305d40a476f4019c4300"

// PublicKey returns the decoded Ed25519 public key. It panics if
// PublicKeyHex is malformed, which would indicate a build-time error in this
// file rather than a runtime condition.
func PublicKey() ed25519.PublicKey {
	b, err := hex.DecodeString(PublicKeyHex)
	if err != nil || len(b) != ed25519.PublicKeySize {
		panic("updater: invalid embedded public key")
	}
	return ed25519.PublicKey(b)
}
