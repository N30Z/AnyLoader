// Package auth implements pairing (tray allow/deny → bearer token) and
// token issuance/validation/revocation per HELPER_CONCEPT.md §5/§10.
package auth

import (
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sync"
	"time"
)

// TokenPrefix is prepended to every issued bearer token (alh_<64 hex>).
const TokenPrefix = "alh_"

// TokenRecord is the persisted (hashed) representation of an issued token.
// Only sha256(token) is stored, never the raw token, per HELPER_CONCEPT.md §10.
type TokenRecord struct {
	HashHex    string    `json:"hash"`
	Origin     string    `json:"origin"`
	ClientName string    `json:"client_name"`
	ClientID   string    `json:"client_id"`
	CreatedAt  time.Time `json:"created_at"`
	LastUsed   time.Time `json:"last_used,omitempty"`
}

type tokenFile struct {
	Tokens []TokenRecord `json:"tokens"`
}

// TokenStore persists issued tokens to tokens.json (0600) and validates
// presented bearer tokens via constant-time hash comparison.
type TokenStore struct {
	mu     sync.RWMutex
	path   string
	tokens []TokenRecord
}

// NewTokenStore loads tokens.json from path, creating an empty store if the
// file does not exist yet.
func NewTokenStore(path string) (*TokenStore, error) {
	s := &TokenStore{path: path}

	data, err := os.ReadFile(path)
	if errors.Is(err, os.ErrNotExist) {
		return s, nil
	}
	if err != nil {
		return nil, err
	}

	var tf tokenFile
	if err := json.Unmarshal(data, &tf); err != nil {
		return nil, err
	}
	s.tokens = tf.Tokens
	return s, nil
}

// Issue generates a new opaque token (alh_<64 hex>), persists its hash with
// the given origin/client name, and returns the raw token (shown to the
// caller exactly once) plus the stored record.
func (s *TokenStore) Issue(origin, clientName string) (string, TokenRecord, error) {
	raw := make([]byte, 32)
	if _, err := rand.Read(raw); err != nil {
		return "", TokenRecord{}, err
	}
	token := TokenPrefix + hex.EncodeToString(raw)

	clientIDBytes := make([]byte, 4)
	if _, err := rand.Read(clientIDBytes); err != nil {
		return "", TokenRecord{}, err
	}
	clientID := "c_" + hex.EncodeToString(clientIDBytes)

	rec := TokenRecord{
		HashHex:    hashToken(token),
		Origin:     origin,
		ClientName: clientName,
		ClientID:   clientID,
		CreatedAt:  time.Now().UTC(),
	}

	s.mu.Lock()
	s.tokens = append(s.tokens, rec)
	err := s.saveLocked()
	s.mu.Unlock()
	if err != nil {
		return "", TokenRecord{}, err
	}

	return token, rec, nil
}

// Validate looks up token by constant-time hash comparison and, if found,
// updates its LastUsed timestamp. The second return value is false for
// unknown or malformed tokens.
func (s *TokenStore) Validate(token string) (TokenRecord, bool) {
	if token == "" {
		return TokenRecord{}, false
	}
	want := hashToken(token)

	s.mu.Lock()
	defer s.mu.Unlock()

	for i := range s.tokens {
		if subtle.ConstantTimeCompare([]byte(s.tokens[i].HashHex), []byte(want)) == 1 {
			s.tokens[i].LastUsed = time.Now().UTC()
			rec := s.tokens[i]
			_ = s.saveLocked()
			return rec, true
		}
	}
	return TokenRecord{}, false
}

// Revoke removes the token issued to clientID. Returns false if no such
// token exists.
func (s *TokenStore) Revoke(clientID string) (bool, error) {
	s.mu.Lock()
	defer s.mu.Unlock()

	for i, rec := range s.tokens {
		if rec.ClientID == clientID {
			s.tokens = append(s.tokens[:i], s.tokens[i+1:]...)
			return true, s.saveLocked()
		}
	}
	return false, nil
}

// List returns all known token records (hashes only, never raw tokens) —
// used for the Tray "paired clients" view (HELPER_CONCEPT.md §10).
func (s *TokenStore) List() []TokenRecord {
	s.mu.RLock()
	defer s.mu.RUnlock()
	out := make([]TokenRecord, len(s.tokens))
	copy(out, s.tokens)
	return out
}

// Any reports whether at least one token has been issued (used for
// /api/v1/info's "paired" flag — true once any client has paired).
func (s *TokenStore) Any() bool {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return len(s.tokens) > 0
}

// HasOrigin reports whether any issued token was paired for the given
// origin. Used by corsMiddleware for CORS preflight (OPTIONS) requests to
// authenticated endpoints, which never carry the Authorization header that
// Validate needs — origin-pinning against the *specific* token is enforced
// by authMiddleware on the actual request.
func (s *TokenStore) HasOrigin(origin string) bool {
	s.mu.RLock()
	defer s.mu.RUnlock()
	for _, rec := range s.tokens {
		if rec.Origin == origin {
			return true
		}
	}
	return false
}

func (s *TokenStore) saveLocked() error {
	if s.path == "" {
		return nil
	}
	if err := os.MkdirAll(filepath.Dir(s.path), 0o700); err != nil {
		return fmt.Errorf("create token store directory: %w", err)
	}
	data, err := json.MarshalIndent(tokenFile{Tokens: s.tokens}, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(s.path, data, 0o600)
}

func hashToken(token string) string {
	sum := sha256.Sum256([]byte(token))
	return hex.EncodeToString(sum[:])
}
