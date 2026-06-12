package downloads

import (
	"sync"
	"time"
)

// EventType distinguishes the two WS push-frame shapes from
// HELPER_CONCEPT.md §5.
type EventType string

const (
	EventProgress EventType = "progress"
	EventStatus   EventType = "status"
)

// Event is one WS push frame (GET /api/v1/downloads/ws).
type Event struct {
	Type       EventType `json:"type"`
	ID         string    `json:"id"`
	Progress   float64   `json:"progress,omitempty"`
	SpeedBps   float64   `json:"speed_bps,omitempty"`
	ETASeconds *int      `json:"eta_seconds,omitempty"`
	Status     Status    `json:"status,omitempty"`
	FilePath   string    `json:"file_path,omitempty"`
}

// progressDebounce is the minimum interval between "progress" events for the
// same download id (HELPER_CONCEPT.md §8: "debounced (~250ms)").
const progressDebounce = 250 * time.Millisecond

// EventBus fans out download progress/status events to WS subscribers, with
// debounced "progress" events per download id. "status" events are never
// debounced.
type EventBus struct {
	mu   sync.Mutex
	subs map[chan Event]struct{}

	lastProgress map[string]time.Time
}

// NewEventBus creates an empty event bus.
func NewEventBus() *EventBus {
	return &EventBus{
		subs:         make(map[chan Event]struct{}),
		lastProgress: make(map[string]time.Time),
	}
}

// Subscribe registers a new WS connection. The returned channel receives
// events until cancel is called; cancel must be called exactly once.
func (b *EventBus) Subscribe() (<-chan Event, func()) {
	ch := make(chan Event, 32)

	b.mu.Lock()
	b.subs[ch] = struct{}{}
	b.mu.Unlock()

	cancel := func() {
		b.mu.Lock()
		delete(b.subs, ch)
		b.mu.Unlock()
	}
	return ch, cancel
}

// Publish broadcasts ev to all subscribers, dropping debounced "progress"
// events and dropping frames for subscribers whose buffer is full (slow
// consumers fall back to polling GET /api/v1/downloads per HELPER_CONCEPT.md
// §5).
func (b *EventBus) Publish(ev Event) {
	if ev.Type == EventProgress {
		now := time.Now()
		b.mu.Lock()
		last, ok := b.lastProgress[ev.ID]
		if ok && now.Sub(last) < progressDebounce {
			b.mu.Unlock()
			return
		}
		b.lastProgress[ev.ID] = now
		b.mu.Unlock()
	} else {
		b.mu.Lock()
		delete(b.lastProgress, ev.ID)
		b.mu.Unlock()
	}

	b.mu.Lock()
	defer b.mu.Unlock()
	for ch := range b.subs {
		select {
		case ch <- ev:
		default:
		}
	}
}
