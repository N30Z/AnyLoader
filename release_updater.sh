#!/bin/bash
set -e

REPO="N30Z/AnyLoader"
TMP_DIR=$(mktemp -d)

# Neuestes Release herunterladen (ALLE Assets)
gh release download latest \
    --repo "$REPO" \
    --dir "$TMP_DIR" \
    --clobber \
    --pattern "*"

# Manifest ersetzen
install -D -m 644 \
    "$TMP_DIR/manifest.json" \
    "data/helper_releases/manifest.json"

# Windows AMD64
install -D -m 644 \
    "$TMP_DIR/AnyLoaderHelper-"*-windows-amd64.zip \
    "data/helper_releases/windows-amd64/$(basename "$TMP_DIR"/AnyLoaderHelper-*-windows-amd64.zip)"

# Windows ARM64
install -D -m 644 \
    "$TMP_DIR/AnyLoaderHelper-"*-windows-arm64.zip \
    "data/helper_releases/windows-arm64/$(basename "$TMP_DIR"/AnyLoaderHelper-*-windows-arm64.zip)"

# macOS Universal
install -D -m 644 \
    "$TMP_DIR/AnyLoaderHelper-"*-darwin-universal.zip \
    "data/helper_releases/darwin-universal/$(basename "$TMP_DIR"/AnyLoaderHelper-*-darwin-universal.zip)"

rm -rf "$TMP_DIR"

echo "Helper-Release erfolgreich aktualisiert."