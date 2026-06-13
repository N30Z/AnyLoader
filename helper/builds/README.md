# AnyLoader Helper — build artifacts

Unsigned development builds of the AnyLoader Helper (docs/HELPER_CONCEPT.md),
built from this branch. These are **not** the signed Inno Setup / pkg
installers described in HELPER_CONCEPT.md §13 — just the bare per-platform
binaries, zipped for manual testing.

## Windows

- `AnyLoaderHelper-windows-amd64.zip` — Windows 10/11, x86-64
- `AnyLoaderHelper-windows-arm64.zip` — Windows 11, ARM64

Each zip also bundles `ffmpeg.exe` (BtbN LGPL static build for the matching
arch), used for HLS remuxing — `internal/downloads.FindFFmpeg` finds it next
to `AnyLoaderHelper.exe`, so keep both files in the same folder when
unzipping.

Unzip and run `AnyLoaderHelper.exe`. It is a GUI binary (no console window):
a tray icon appears in the notification area with Status, Library, Paired
clients, Start-at-login, and Quit. Config/tokens are stored under
`%LOCALAPPDATA%\AnyLoaderHelper\`.

Unsigned — Windows SmartScreen will warn on first run ("More info" → "Run
anyway"). Authenticode signing is tracked separately (§13).

If no working ffmpeg is found (bundled or in `PATH`), the Helper falls back
to `winget install Gyan.FFmpeg` on first HLS download (requires winget).

## macOS

Not built here: `github.com/sqweek/dialog`'s macOS backend requires cgo +
the Cocoa SDK/Clang toolchain, which is unavailable in this Linux build
container. A macOS build needs to be produced on a macOS host (or via a
proper cross-toolchain) and notarized per §2/§13 before distribution.

The `darwin-universal` release zip bundles `ffmpeg` + `libs/*.dylib` (via
Homebrew + `dylibbundler` on an Apple Silicon runner) alongside the Helper
binary — arm64-only. On Intel Macs `FindFFmpeg` falls back to `PATH`, then to
`brew install ffmpeg` if Homebrew is installed.

## Source

Built from commit-tracked source under `helper/`. Run `go build
./cmd/anyloader-helper` (optionally `GOOS=windows GOARCH=amd64`, with
`-H=windowsgui` to suppress the console window) to reproduce.
