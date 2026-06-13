package auth

import (
	"context"
	"errors"
	"path/filepath"
	"testing"
	"time"
)

func TestValidOrigin(t *testing.T) {
	cases := []struct {
		origin string
		want   bool
	}{
		{"https://anyloader.example", true},
		{"https://anyloader.gamingduces.de", true},
		{"http://localhost", true},
		{"http://localhost:3000", true},
		{"http://127.0.0.1", true},
		{"http://127.0.0.1:8080", true},
		{"http://192.168.179.59:4001", true},
		{"http://192.168.1.50:5000", true},
		{"http://10.0.0.5:5000", true},
		{"http://172.16.5.5:5000", true},
		{"http://[::1]:5000", true},
		{"http://myserver.local:5000", true},
		{"http://evil.example", false},
		{"http://example.com:80", false},
		{"http://8.8.8.8:5000", false},
		{"ftp://localhost", false},
		{"", false},
		{"not a url", false},
	}

	for _, c := range cases {
		if got := ValidOrigin(c.origin); got != c.want {
			t.Errorf("ValidOrigin(%q) = %v, want %v", c.origin, got, c.want)
		}
	}
}

type fakeApprover struct {
	approved bool
	err      error
}

func (f fakeApprover) RequestApproval(ctx context.Context, req PairingRequest) (bool, error) {
	return f.approved, f.err
}

type blockingApprover struct{}

func (blockingApprover) RequestApproval(ctx context.Context, req PairingRequest) (bool, error) {
	<-ctx.Done()
	return false, ctx.Err()
}

func newTestManager(t *testing.T, approver Approver) (*Manager, *TokenStore) {
	store, err := NewTokenStore(filepath.Join(t.TempDir(), "tokens.json"))
	if err != nil {
		t.Fatalf("NewTokenStore: %v", err)
	}
	return NewManager(store, approver), store
}

func TestPair_Approved(t *testing.T) {
	mgr, store := newTestManager(t, fakeApprover{approved: true})

	token, clientID, err := mgr.Pair(context.Background(), "https://anyloader.example", "AnyLoader Web")
	if err != nil {
		t.Fatalf("Pair: %v", err)
	}
	if token == "" {
		t.Error("Pair returned empty token")
	}
	if clientID == "" {
		t.Error("Pair returned empty clientID")
	}
	if _, ok := store.Validate(token); !ok {
		t.Error("issued token does not validate")
	}
	if !store.Any() {
		t.Error("store.Any() false after successful pairing")
	}
}

func TestPair_Rejected(t *testing.T) {
	mgr, store := newTestManager(t, fakeApprover{approved: false})

	_, _, err := mgr.Pair(context.Background(), "https://anyloader.example", "AnyLoader Web")
	if !errors.Is(err, ErrPairingRejected) {
		t.Errorf("err = %v, want ErrPairingRejected", err)
	}
	if store.Any() {
		t.Error("store.Any() true after rejected pairing")
	}
}

func TestPair_InvalidOrigin(t *testing.T) {
	mgr, _ := newTestManager(t, fakeApprover{approved: true})

	_, _, err := mgr.Pair(context.Background(), "http://evil.example", "AnyLoader Web")
	if !errors.Is(err, ErrInvalidOrigin) {
		t.Errorf("err = %v, want ErrInvalidOrigin", err)
	}
}

func TestPair_Timeout(t *testing.T) {
	mgr, _ := newTestManager(t, blockingApprover{})

	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()

	_, _, err := mgr.Pair(ctx, "https://anyloader.example", "AnyLoader Web")
	if !errors.Is(err, ErrPairingTimeout) {
		t.Errorf("err = %v, want ErrPairingTimeout", err)
	}
}

func TestPair_RateLimit(t *testing.T) {
	mgr, _ := newTestManager(t, fakeApprover{approved: true})

	for i := 0; i < pairingRateLimit; i++ {
		if _, _, err := mgr.Pair(context.Background(), "https://anyloader.example", "Client"); err != nil {
			t.Fatalf("Pair #%d: %v", i+1, err)
		}
	}

	_, _, err := mgr.Pair(context.Background(), "https://anyloader.example", "Client")
	if !errors.Is(err, ErrRateLimited) {
		t.Errorf("err = %v, want ErrRateLimited", err)
	}
}
