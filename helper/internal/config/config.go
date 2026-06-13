// Package config loads and persists the Helper's config.json, stored under
// os.UserConfigDir()/AnyLoaderHelper per HELPER_CONCEPT.md §7.
package config

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
)

// DefaultPort is the Helper's preferred listen port (HELPER_CONCEPT.md §6).
const DefaultPort = 53211

// Config mirrors the config.json shape from HELPER_CONCEPT.md §7.
type Config struct {
	LibraryPath        string `json:"library_path"`
	Port               int    `json:"port"`
	AutostartEnabled   bool   `json:"autostart_enabled"`
	FirstRunComplete   bool   `json:"first_run_complete"`
	UpdateChannel      string `json:"update_channel"`
	UpdateSourceOrigin string `json:"update_source_origin,omitempty"`
}

// Default returns the configuration used when no config.json exists yet.
func Default() *Config {
	return &Config{
		Port:          DefaultPort,
		UpdateChannel: "stable",
	}
}

// Dir returns the Helper's per-user config directory, creating it if
// necessary: "%AppData%\AnyLoaderHelper" (Roaming) on Windows,
// "~/Library/Application Support/AnyLoaderHelper" on macOS, and the XDG
// config dir on Linux. This is also where helper.log lives.
func Dir() (string, error) {
	base, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	dir := filepath.Join(base, "AnyLoaderHelper")
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return "", err
	}
	return dir, nil
}

func path() (string, error) {
	dir, err := Dir()
	if err != nil {
		return "", err
	}
	return filepath.Join(dir, "config.json"), nil
}

// Load reads config.json, returning Default() if it does not exist yet.
func Load() (*Config, error) {
	p, err := path()
	if err != nil {
		return nil, err
	}

	data, err := os.ReadFile(p)
	if errors.Is(err, os.ErrNotExist) {
		return Default(), nil
	}
	if err != nil {
		return nil, err
	}

	cfg := Default()
	if err := json.Unmarshal(data, cfg); err != nil {
		return nil, err
	}
	if cfg.Port == 0 {
		cfg.Port = DefaultPort
	}
	return cfg, nil
}

// Save writes config.json (pretty-printed, 0600).
func (c *Config) Save() error {
	p, err := path()
	if err != nil {
		return err
	}

	data, err := json.MarshalIndent(c, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(p, data, 0o600)
}
