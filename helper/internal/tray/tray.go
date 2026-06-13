// Package tray implements the Helper's system-tray UI (HELPER_CONCEPT.md
// §1/§4/§7/§10): a minimal systray menu (status, library path, pairing
// approval, paired-client revocation, autostart toggle, quit) plus the
// TrayApprover that backs POST /api/v1/pair's Allow/Deny popup.
package tray

import (
	"context"
	"fmt"
	"log/slog"
	"strings"
	"time"

	"fyne.io/systray"

	"github.com/N30Z/AnyLoader/helper/internal/auth"
	"github.com/N30Z/AnyLoader/helper/internal/downloads"
	"github.com/N30Z/AnyLoader/helper/internal/library"
	"github.com/N30Z/AnyLoader/helper/internal/platform"
	"github.com/N30Z/AnyLoader/helper/internal/server"
)

// refreshInterval bounds how often the dynamic menu items (library path,
// paired-client list, autostart checkbox) are refreshed from disk/config.
const refreshInterval = 3 * time.Second

// maxClientSlots bounds the number of "paired client" rows shown in the
// tray menu's revoke submenu.
const maxClientSlots = 10

// maxDownloadSlots bounds the number of active-download rows shown in the
// tray menu's "Downloads" submenu.
const maxDownloadSlots = 10

// Options configures a new Tray.
type Options struct {
	Version   string
	Platform  string
	Port      int
	ConfigDir string
	Config    *server.ConfigStore
	Tokens    *auth.TokenStore
	Downloads *downloads.Queue
	Logger    *slog.Logger

	// CheckForUpdates, if set, backs the "Check for updates…" menu item
	// (HELPER_CONCEPT.md §4/§9: "Ticker 6h + 'Jetzt prüfen'"). It should
	// perform an immediate update check (and, if found, apply it) and
	// return once done or ctx expires.
	CheckForUpdates func(ctx context.Context) error
}

// Tray owns the systray menu and its dynamic state.
type Tray struct {
	opts   Options
	cancel context.CancelFunc

	statusItem    *systray.MenuItem
	libraryItem   *systray.MenuItem
	changeItem    *systray.MenuItem
	autostartItem *systray.MenuItem
	clientsItem   *systray.MenuItem
	clientSlots   [maxClientSlots]*systray.MenuItem
	clientIDs     [maxClientSlots]string
	downloadsItem *systray.MenuItem
	downloadSlots [maxDownloadSlots]*systray.MenuItem
	logsItem      *systray.MenuItem
	updatesItem   *systray.MenuItem
	quitItem      *systray.MenuItem
}

// New constructs a Tray. Call Run to start the systray event loop.
func New(opts Options) *Tray {
	if opts.Logger == nil {
		opts.Logger = slog.Default()
	}
	return &Tray{opts: opts}
}

// Approver returns the auth.Approver backing POST /api/v1/pair's pairing
// popup (HELPER_CONCEPT.md §5/§15: blocks up to 60s, shows an Allow/Deny
// dialog on the Helper's machine).
func (t *Tray) Approver() auth.Approver {
	return TrayApprover{}
}

// Run starts the systray event loop on the calling goroutine and blocks
// until either the user clicks "Quit" or ctx is cancelled. cancel is called
// when the user clicks "Quit" so the caller can shut down the HTTP server.
func (t *Tray) Run(ctx context.Context, cancel context.CancelFunc) {
	t.cancel = cancel

	go func() {
		<-ctx.Done()
		systray.Quit()
	}()

	systray.Run(t.onReady, func() {})
}

func (t *Tray) onReady() {
	systray.SetIcon(iconData)
	systray.SetTitle("AnyLoader Helper")
	systray.SetTooltip(fmt.Sprintf("AnyLoader Helper v%s", t.opts.Version))

	systray.AddMenuItem(fmt.Sprintf("AnyLoader Helper v%s", t.opts.Version), "").Disable()
	t.statusItem = systray.AddMenuItem("", "")
	t.statusItem.Disable()

	systray.AddSeparator()

	t.libraryItem = systray.AddMenuItem("", "Click to open in Explorer/Finder")
	t.changeItem = systray.AddMenuItem("Change library folder…", "Opens the native folder picker")

	systray.AddSeparator()

	t.downloadsItem = systray.AddMenuItem("Downloads", "")
	for i := 0; i < maxDownloadSlots; i++ {
		item := t.downloadsItem.AddSubMenuItem("", "")
		item.Disable()
		item.Hide()
		t.downloadSlots[i] = item
	}

	systray.AddSeparator()

	t.autostartItem = systray.AddMenuItemCheckbox("Start at login", "Launch AnyLoader Helper automatically", t.opts.Config.AutostartEnabled())

	systray.AddSeparator()

	t.clientsItem = systray.AddMenuItem("Paired clients", "")
	for i := 0; i < maxClientSlots; i++ {
		item := t.clientsItem.AddSubMenuItem("", "Click to revoke")
		item.Hide()
		t.clientSlots[i] = item
	}

	systray.AddSeparator()

	t.logsItem = systray.AddMenuItem("Open logs/config folder", "")
	t.updatesItem = systray.AddMenuItem("Check for updates…", "Check for a newer AnyLoader Helper version")
	if t.opts.CheckForUpdates == nil {
		t.updatesItem.Disable()
	}

	systray.AddSeparator()

	t.quitItem = systray.AddMenuItem("Quit", "Stop AnyLoader Helper")

	t.refresh()

	for i := 0; i < maxClientSlots; i++ {
		go t.watchRevoke(i)
	}
	go t.watchLibrary()
	go t.watchChangeFolder()
	go t.watchAutostart()
	go t.watchLogs()
	go t.watchUpdates()
	go t.watchQuit()
	go t.refreshLoop()
}

func (t *Tray) refreshLoop() {
	ticker := time.NewTicker(refreshInterval)
	defer ticker.Stop()
	for range ticker.C {
		t.refresh()
	}
}

func (t *Tray) refresh() {
	path := t.opts.Config.LibraryPath()
	if path == "" {
		t.libraryItem.SetTitle("Library: not configured")
		t.libraryItem.Disable()
	} else {
		t.libraryItem.SetTitle("Library: " + path)
		t.libraryItem.Enable()
	}

	clients := t.opts.Tokens.List()
	t.statusItem.SetTitle(fmt.Sprintf("Listening on 127.0.0.1:%d · %d paired", t.opts.Port, len(clients)))
	t.clientsItem.SetTitle(fmt.Sprintf("Paired clients (%d)", len(clients)))

	for i := 0; i < maxClientSlots; i++ {
		if i < len(clients) {
			c := clients[i]
			t.clientIDs[i] = c.ClientID
			t.clientSlots[i].SetTitle(fmt.Sprintf("Revoke: %s (%s)", c.ClientName, c.Origin))
			t.clientSlots[i].Show()
		} else {
			t.clientIDs[i] = ""
			t.clientSlots[i].Hide()
		}
	}

	active := t.opts.Downloads.Snapshot().Active
	if len(active) == 0 {
		t.downloadsItem.SetTitle("Downloads")
		t.downloadsItem.Disable()
	} else {
		t.downloadsItem.SetTitle(fmt.Sprintf("Downloads (%d)", len(active)))
		t.downloadsItem.Enable()
	}

	for i := 0; i < maxDownloadSlots; i++ {
		if i < len(active) {
			t.downloadSlots[i].SetTitle(formatDownloadEntry(active[i]))
			t.downloadSlots[i].Show()
		} else {
			t.downloadSlots[i].Hide()
		}
	}
}

// formatDownloadEntry renders one GET /api/v1/downloads "active" entry as a
// tray menu line, e.g. "Wistoria: Wand and Sword S01E02 — 42.3% · 3.2 MB/s · ETA 1:23".
func formatDownloadEntry(e downloads.ActiveEntry) string {
	title := e.Title
	if e.Episode != "" {
		title = fmt.Sprintf("%s %s", title, e.Episode)
	}

	if e.Status != string(downloads.StatusDownloading) {
		return fmt.Sprintf("%s — %s", title, e.Status)
	}

	parts := []string{fmt.Sprintf("%.1f%%", e.Progress)}
	if e.SpeedBps > 0 {
		parts = append(parts, formatSpeed(e.SpeedBps))
	}
	if e.ETASeconds != nil {
		parts = append(parts, "ETA "+formatETA(*e.ETASeconds))
	}
	return fmt.Sprintf("%s — %s", title, strings.Join(parts, " · "))
}

// formatSpeed renders a bytes/second rate as e.g. "3.2 MB/s".
func formatSpeed(bps float64) string {
	const unit = 1024.0
	if bps < unit {
		return fmt.Sprintf("%.0f B/s", bps)
	}
	div, exp := unit, 0
	for n := bps / unit; n >= unit && exp < 4; n /= unit {
		div *= unit
		exp++
	}
	return fmt.Sprintf("%.1f %cB/s", bps/div, "KMGTP"[exp])
}

// formatETA renders a remaining-time estimate in seconds as "m:ss" or
// "h:mm:ss".
func formatETA(seconds int) string {
	d := time.Duration(seconds) * time.Second
	h := int(d.Hours())
	m := int(d.Minutes()) % 60
	s := int(d.Seconds()) % 60
	if h > 0 {
		return fmt.Sprintf("%d:%02d:%02d", h, m, s)
	}
	return fmt.Sprintf("%d:%02d", m, s)
}

func (t *Tray) watchLibrary() {
	for range t.libraryItem.ClickedCh {
		path := t.opts.Config.LibraryPath()
		if path == "" {
			continue
		}
		if err := platform.OpenFolder(path); err != nil {
			t.opts.Logger.Warn("open library folder", "error", err)
		}
	}
}

func (t *Tray) watchChangeFolder() {
	for range t.changeItem.ClickedCh {
		ctx, cancel := context.WithTimeout(context.Background(), 120*time.Second)
		path, err := platform.PickFolder(ctx)
		cancel()
		if err != nil {
			if err != platform.ErrPickCancelled {
				t.opts.Logger.Warn("pick library folder", "error", err)
			}
			continue
		}

		if err := library.ValidateLibraryPath(path); err != nil {
			t.opts.Logger.Warn("invalid library folder", "path", path, "error", err)
			continue
		}
		if err := t.opts.Config.SetLibraryPath(path); err != nil {
			t.opts.Logger.Warn("save library folder", "error", err)
			continue
		}
		t.refresh()
	}
}

func (t *Tray) watchAutostart() {
	for range t.autostartItem.ClickedCh {
		enabled := !t.autostartItem.Checked()
		if err := platform.SetAutostart(enabled); err != nil {
			t.opts.Logger.Warn("set autostart", "enabled", enabled, "error", err)
			continue
		}
		if err := t.opts.Config.SetAutostartEnabled(enabled); err != nil {
			t.opts.Logger.Warn("persist autostart", "error", err)
			continue
		}
		if enabled {
			t.autostartItem.Check()
		} else {
			t.autostartItem.Uncheck()
		}
	}
}

func (t *Tray) watchRevoke(i int) {
	for range t.clientSlots[i].ClickedCh {
		clientID := t.clientIDs[i]
		if clientID == "" {
			continue
		}
		if _, err := t.opts.Tokens.Revoke(clientID); err != nil {
			t.opts.Logger.Warn("revoke token", "client_id", clientID, "error", err)
			continue
		}
		t.refresh()
	}
}

func (t *Tray) watchLogs() {
	for range t.logsItem.ClickedCh {
		if t.opts.ConfigDir == "" {
			continue
		}
		if err := platform.OpenFolder(t.opts.ConfigDir); err != nil {
			t.opts.Logger.Warn("open config folder", "error", err)
		}
	}
}

// checkForUpdatesTimeout bounds a manual "Check for updates…" click — covers
// the manifest fetch plus, if a newer version is found, the full
// download+swap+restart+health-check cycle (HELPER_CONCEPT.md §9). Must
// exceed updater.New's http.Client.Timeout (release zips now bundle ffmpeg,
// tens of MB) with headroom for the swap/restart/health-check.
const checkForUpdatesTimeout = 6 * time.Minute

func (t *Tray) watchUpdates() {
	for range t.updatesItem.ClickedCh {
		t.updatesItem.Disable()
		t.updatesItem.SetTitle("Checking for updates…")

		ctx, cancel := context.WithTimeout(context.Background(), checkForUpdatesTimeout)
		err := t.opts.CheckForUpdates(ctx)
		cancel()

		t.updatesItem.SetTitle("Check for updates…")
		t.updatesItem.Enable()

		title := "AnyLoader Helper - Update Check"
		message := "You're running the latest version."
		if err != nil {
			message = fmt.Sprintf("Update check failed:\n\n%s", err)
		}
		if err := platform.InfoDialog(context.Background(), title, message); err != nil {
			t.opts.Logger.Warn("show update check result", "error", err)
		}
	}
}

func (t *Tray) watchQuit() {
	<-t.quitItem.ClickedCh
	if t.cancel != nil {
		t.cancel()
	}
	systray.Quit()
}
