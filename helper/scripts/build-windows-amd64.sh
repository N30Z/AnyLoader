#!/usr/bin/env bash
# Builds an unsigned AnyLoader Helper binary for Windows/amd64 and zips it
# under helper/builds/ for manual testing (see helper/builds/README.md).
# Mirrors the windows/amd64 leg of .github/workflows/helper-release.yml.
#
# Usage: helper/scripts/build-windows-amd64.sh [version]
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# Default to a version that increases with every commit, so successive dev
# builds are distinguishable and compare as "newer" under
# internal/updater/version.go's compareVersions (which parses each
# dot-separated component with strconv.Atoi, treating non-numeric components
# as 0 — so the commit count must be its own numeric component, with the
# human-readable "-dev+<sha>" suffix on the following, ignored component).
VERSION="${1:-0.0.$(git rev-list --count HEAD).0-dev+$(git rev-parse --short HEAD)}"
DIST="dist/windows-amd64"
OUT="builds/AnyLoaderHelper-windows-amd64.zip"

rm -rf "$DIST"
mkdir -p "$DIST"

GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build \
  -ldflags "-s -w -H=windowsgui -X main.Version=$VERSION" \
  -o "$DIST/AnyLoaderHelper.exe" ./cmd/anyloader-helper

rm -f "$OUT"
(cd "$DIST" && zip -q "../../$OUT" AnyLoaderHelper.exe)

echo "Built $OUT (version $VERSION)"
