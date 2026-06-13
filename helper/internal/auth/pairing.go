package auth

import (
	"bufio"
	"context"
	"errors"
	"fmt"
	"net"
	"net/url"
	"os"
	"strings"
	"sync"
	"time"
)

// PairingTimeout is the maximum time POST /api/v1/pair blocks waiting for a
// tray allow/deny decision (HELPER_CONCEPT.md §5).
const PairingTimeout = 60 * time.Second

// pairingRateLimit and pairingRateWindow bound the number of pairing
// requests (and thus tray popups) per window (HELPER_CONCEPT.md §10).
const (
	pairingRateLimit  = 10
	pairingRateWindow = time.Minute
)

// Sentinel errors mapped to the error envelope codes from
// HELPER_CONCEPT.md §5 (unauthorized, forbidden_origin, invalid_request,
// not_found, conflict, internal_error, pairing_rejected, pairing_timeout).
var (
	ErrInvalidOrigin   = errors.New("invalid_request: origin must be https:// or http://localhost|127.0.0.1")
	ErrRateLimited     = errors.New("invalid_request: too many pairing requests")
	ErrPairingRejected = errors.New("pairing_rejected")
	ErrPairingTimeout  = errors.New("pairing_timeout")
)

// PairingRequest describes an incoming POST /api/v1/pair body.
type PairingRequest struct {
	Origin     string
	ClientName string
}

// Approver decides whether a pairing request is allowed. Phase 1 uses
// CLIApprover; Phase 2 replaces it with a tray allow/deny popup.
type Approver interface {
	RequestApproval(ctx context.Context, req PairingRequest) (bool, error)
}

// Manager handles the pairing flow: origin validation, rate limiting,
// blocking on Approver, and token issuance on approval.
type Manager struct {
	tokens   *TokenStore
	approver Approver
	limiter  *rateLimiter
}

// NewManager constructs a pairing Manager backed by the given token store
// and approval mechanism.
func NewManager(tokens *TokenStore, approver Approver) *Manager {
	return &Manager{
		tokens:   tokens,
		approver: approver,
		limiter:  newRateLimiter(pairingRateLimit, pairingRateWindow),
	}
}

// Pair validates origin, applies the pairing rate limit, blocks on the
// Approver (capped at PairingTimeout), and issues a token on approval.
func (m *Manager) Pair(ctx context.Context, origin, clientName string) (token string, clientID string, err error) {
	if !ValidOrigin(origin) {
		return "", "", ErrInvalidOrigin
	}

	if !m.limiter.Allow() {
		return "", "", ErrRateLimited
	}

	pairCtx, cancel := context.WithTimeout(ctx, PairingTimeout)
	defer cancel()

	approved, err := m.approver.RequestApproval(pairCtx, PairingRequest{Origin: origin, ClientName: clientName})
	if err != nil {
		if errors.Is(err, context.DeadlineExceeded) {
			return "", "", ErrPairingTimeout
		}
		return "", "", err
	}
	if !approved {
		return "", "", ErrPairingRejected
	}

	tok, rec, err := m.tokens.Issue(origin, clientName)
	if err != nil {
		return "", "", err
	}
	return tok, rec.ClientID, nil
}

// ValidOrigin reports whether origin is an acceptable pairing/CORS origin:
//   - any https:// origin, or
//   - http://localhost|127.0.0.1 with any port (Local-Mode support), or
//   - http:// with a host that is a loopback/private/link-local IP, or a
//     ".local" mDNS name — the common self-hosted-on-LAN case where
//     AnyLoader is reachable at e.g. http://192.168.1.50:5000 without a
//     reverse proxy/TLS in front of it.
//
// The tray Allow/Deny popup remains the actual security gate for pairing
// (HELPER_CONCEPT.md §5/§10); this check only bounds *which* origins can
// trigger that popup at all, ruling out public internet origins reached over
// plain HTTP.
func ValidOrigin(origin string) bool {
	u, err := url.Parse(origin)
	if err != nil {
		return false
	}
	if u.Scheme == "https" {
		return u.Host != ""
	}
	if u.Scheme == "http" {
		host := u.Hostname()
		if host == "localhost" || strings.HasSuffix(host, ".local") {
			return true
		}
		if ip := net.ParseIP(host); ip != nil {
			return ip.IsLoopback() || ip.IsPrivate() || ip.IsLinkLocalUnicast()
		}
		return false
	}
	return false
}

// rateLimiter is a simple sliding-window counter shared across all pairing
// requests, regardless of origin (HELPER_CONCEPT.md §10: "Rate-Limit
// (10/Min) verhindert Popup-Flooding").
type rateLimiter struct {
	mu     sync.Mutex
	events []time.Time
	limit  int
	window time.Duration
}

func newRateLimiter(limit int, window time.Duration) *rateLimiter {
	return &rateLimiter{limit: limit, window: window}
}

func (r *rateLimiter) Allow() bool {
	now := time.Now()
	r.mu.Lock()
	defer r.mu.Unlock()

	cutoff := now.Add(-r.window)
	kept := r.events[:0]
	for _, t := range r.events {
		if t.After(cutoff) {
			kept = append(kept, t)
		}
	}
	r.events = kept

	if len(r.events) >= r.limit {
		return false
	}
	r.events = append(r.events, now)
	return true
}

// CLIApprover is the Phase 1 stand-in for the Phase 2 tray allow/deny popup:
// it prints the pairing request to stdout and reads a y/n answer from stdin.
type CLIApprover struct{}

// RequestApproval implements Approver.
func (CLIApprover) RequestApproval(ctx context.Context, req PairingRequest) (bool, error) {
	fmt.Printf("\nPairing request from %s (%s)\nAllow? [y/N]: ", req.Origin, req.ClientName)

	resultCh := make(chan bool, 1)
	go func() {
		reader := bufio.NewReader(os.Stdin)
		line, _ := reader.ReadString('\n')
		line = strings.TrimSpace(strings.ToLower(line))
		resultCh <- line == "y" || line == "yes"
	}()

	select {
	case <-ctx.Done():
		return false, ctx.Err()
	case approved := <-resultCh:
		return approved, nil
	}
}
