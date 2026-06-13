package server

import (
	"sync"

	"github.com/N30Z/AnyLoader/helper/internal/config"
)

// ConfigStore wraps a *config.Config with a mutex so HTTP handlers can read
// and update the library path / update-source-origin concurrently, saving
// config.json on every change.
type ConfigStore struct {
	mu  sync.Mutex
	cfg *config.Config
}

// NewConfigStore wraps cfg.
func NewConfigStore(cfg *config.Config) *ConfigStore {
	return &ConfigStore{cfg: cfg}
}

// LibraryPath returns the currently configured library root ("" if unset).
func (c *ConfigStore) LibraryPath() string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.cfg.LibraryPath
}

// SetLibraryPath persists a new library root.
func (c *ConfigStore) SetLibraryPath(path string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.cfg.LibraryPath = path
	return c.cfg.Save()
}

// Port returns the configured listen port.
func (c *ConfigStore) Port() int {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.cfg.Port
}

// SetPort persists a new listen port (used when the default port is
// unavailable and a fallback was bound instead, HELPER_CONCEPT.md §6).
func (c *ConfigStore) SetPort(port int) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.cfg.Port = port
	return c.cfg.Save()
}

// UpdateSourceOrigin returns the origin of the most recent successful
// pairing, used as the source for Helper self-updates (HELPER_CONCEPT.md §9).
// Returns "" if the Helper has never been paired.
func (c *ConfigStore) UpdateSourceOrigin() string {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.cfg.UpdateSourceOrigin
}

// SetUpdateSourceOrigin records the origin of the most recent successful
// pairing as the source for Helper self-updates (HELPER_CONCEPT.md §9).
func (c *ConfigStore) SetUpdateSourceOrigin(origin string) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.cfg.UpdateSourceOrigin = origin
	return c.cfg.Save()
}

// AutostartEnabled reports whether the Helper is configured to launch at
// login (HELPER_CONCEPT.md §1/§7).
func (c *ConfigStore) AutostartEnabled() bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	return c.cfg.AutostartEnabled
}

// SetAutostartEnabled persists the autostart preference. It does not itself
// register/unregister the OS autostart entry — callers should also invoke
// platform.SetAutostart.
func (c *ConfigStore) SetAutostartEnabled(enabled bool) error {
	c.mu.Lock()
	defer c.mu.Unlock()
	c.cfg.AutostartEnabled = enabled
	return c.cfg.Save()
}
