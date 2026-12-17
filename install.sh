#!/usr/bin/env bash
# AnyLoader interactive installer (Linux, systemd).
#
#   sudo ./install.sh                       # interactive
#   sudo ./install.sh --yes --media-server jellyfin   # unattended with defaults
#   ./install.sh --dry-run --yes            # show what would happen, change nothing
#
# Installs AnyLoader as the systemd instance anyloader@local, prepares the download folder
# with the right permissions and optionally installs + pre-configures a media server
# (Jellyfin, Emby or Plex) that reads the download folder.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export REPO_DIR

# ── defaults / flags ─────────────────────────────────────────────────────────
DRY_RUN=0; ASSUME_YES=0; NO_START=0
INSTALL_DIR="/opt/anyloader"; PORT=""; DOWNLOAD_DIR=""
SVC_USER="anyloader"; MEDIA_GROUP="media"
MEDIA_SERVER=""; MEDIA_MODE=""; MEDIA_ADMIN_USER=""; MEDIA_ADMIN_PASS=""
PLEX_CLAIM_TOKEN=""; MEDIA_SUMMARY=""; MEDIA_PORT=""; LOG_FILE="/var/log/anyloader-install.log"

usage() {
    cat <<USAGE
Usage: install.sh [options]
  --yes, -y                 Non-interactive, accept defaults
  --dry-run                 Print actions only, change nothing (works without root)
  --install-dir DIR         Where AnyLoader is installed        (default: $INSTALL_DIR)
  --download-dir DIR        Download folder / media library root (default: /srv/media/anyloader)
  --port N                  AnyLoader port                       (default: 80)
  --media-server NAME       none | plex | jellyfin | emby   (interactive default: plex; with --yes: none)
  --media-mode MODE         auto | docker | native               (default: auto)
  --media-admin USER        Admin user for Jellyfin/Emby         (default: admin)
  --media-password PASS     Admin password (default: generated and printed at the end)
  --plex-claim TOKEN        Plex claim token from https://plex.tv/claim
  --no-start                Install and enable, but do not start the service
  -h, --help                This help
USAGE
}

while [ $# -gt 0 ]; do
    case "$1" in
        -y|--yes) ASSUME_YES=1 ;;
        --dry-run) DRY_RUN=1 ;;
        --no-start) NO_START=1 ;;
        --install-dir) INSTALL_DIR=${2:?}; shift ;;
        --download-dir) DOWNLOAD_DIR=${2:?}; shift ;;
        --port) PORT=${2:?}; shift ;;
        --media-server) MEDIA_SERVER=${2:?}; shift ;;
        --media-mode) MEDIA_MODE=${2:?}; shift ;;
        --media-admin) MEDIA_ADMIN_USER=${2:?}; shift ;;
        --media-password) MEDIA_ADMIN_PASS=${2:?}; shift ;;
        --plex-claim) PLEX_CLAIM_TOKEN=${2:?}; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

case "${MEDIA_SERVER:-none}" in none|jellyfin|emby|plex|"") ;; *) echo "Invalid --media-server: $MEDIA_SERVER" >&2; exit 2 ;; esac
case "${MEDIA_MODE:-auto}" in auto|docker|native|"") ;; *) echo "Invalid --media-mode: $MEDIA_MODE" >&2; exit 2 ;; esac
export DRY_RUN ASSUME_YES NO_START

# shellcheck source=installer/lib.sh
source "$REPO_DIR/installer/lib.sh"
# shellcheck source=installer/permissions.sh
source "$REPO_DIR/installer/permissions.sh"
# shellcheck source=installer/anyloader.sh
source "$REPO_DIR/installer/anyloader.sh"
# shellcheck source=installer/media/common.sh
source "$REPO_DIR/installer/media/common.sh"

# ── root / logging / preflight ───────────────────────────────────────────────
if [ "$DRY_RUN" = 0 ]; then
    if [ "$EUID" -ne 0 ]; then
        command -v sudo >/dev/null 2>&1 || die "Bitte als root ausführen (sudo ./install.sh)."
        info "Root-Rechte nötig – starte neu mit sudo"
        exec sudo -E bash "$0" "$@"
    fi
    [ "$(uname -s)" = Linux ] || die "Der Installer unterstützt nur Linux."
    command -v systemctl >/dev/null 2>&1 || die "systemd (systemctl) nicht gefunden."
    [ -t 0 ] || [ "$ASSUME_YES" = 1 ] || die "Keine interaktive Eingabe – mit --yes unbeaufsichtigt ausführen."
    mkdir -p "$(dirname "$LOG_FILE")"
    exec > >(tee -a "$LOG_FILE") 2>&1
fi
[ -f "$REPO_DIR/app.py" ] || die "app.py nicht gefunden – install.sh muss im AnyLoader-Repo liegen."

detect_pm
header "AnyLoader Installer"
[ "$DRY_RUN" = 1 ] && info "DRY-RUN: es werden keine Änderungen vorgenommen"
[ -n "${PM:-}" ] || warn "Kein apt/dnf/pacman gefunden – Systempakete müssen manuell installiert sein."

# ── questions ────────────────────────────────────────────────────────────────
[ -n "$PORT" ] || PORT=80
if port_in_use "$PORT" && ! { [ "$DRY_RUN" = 0 ] && systemctl is-active --quiet anyloader@local 2>/dev/null; }; then
    NEWP=$(next_free_port "$PORT"); warn "Port $PORT ist belegt – Vorschlag: $NEWP"; PORT=$NEWP
fi
ask PORT "Port für AnyLoader" "$PORT"
[[ "$PORT" =~ ^[0-9]+$ ]] || die "Ungültiger Port: $PORT"
ask INSTALL_DIR "Installationsordner" "$INSTALL_DIR"
[ -n "$DOWNLOAD_DIR" ] || DOWNLOAD_DIR="/srv/media/anyloader"
ask DOWNLOAD_DIR "Download-Ordner (hier landen Series/ und Movies/)" "$DOWNLOAD_DIR"
case "$DOWNLOAD_DIR" in /*) ;; *) die "Download-Ordner muss ein absoluter Pfad sein." ;; esac
case "$INSTALL_DIR" in /*) ;; *) die "Installationsordner muss ein absoluter Pfad sein." ;; esac
[[ "$INSTALL_DIR" =~ ^[A-Za-z0-9_./-]+$ ]] || die "Installationsordner darf nur A-Z a-z 0-9 _ . / - enthalten."

STATE_FILE=/etc/anyloader/installer.state
KEEP_MEDIA_STATE=0
if [ -z "$MEDIA_SERVER" ] && [ "$ASSUME_YES" = 1 ] && [ -r "$STATE_FILE" ]; then
    KEEP_MEDIA_STATE=1   # e.g. `anyloader-manage update`: do not forget the installed media server
fi
[ -n "$MEDIA_SERVER" ] || MEDIA_SERVER=none
if [ "$ASSUME_YES" = 0 ]; then
    choose MEDIA_SERVER "Medienserver installieren? (optional – Empfehlung: plex; 'none' überspringt)" plex plex jellyfin emby none
fi
if [ "$MEDIA_SERVER" != none ]; then
    [ -n "$MEDIA_MODE" ] || MEDIA_MODE=auto
    if [ "$ASSUME_YES" = 0 ] && [ "$MEDIA_MODE" = auto ]; then
        dflt=native; docker_usable && dflt=docker
        choose MEDIA_MODE "Installationsart für $MEDIA_SERVER (Docker erkannt: $(docker_usable && echo ja || echo nein))" "$dflt" docker native
    fi
    if [ "$MEDIA_SERVER" != plex ]; then
        [ -n "$MEDIA_ADMIN_USER" ] || MEDIA_ADMIN_USER=admin
        ask MEDIA_ADMIN_USER "Admin-Benutzername für $MEDIA_SERVER" "$MEDIA_ADMIN_USER"
        if [ -z "$MEDIA_ADMIN_PASS" ]; then MEDIA_ADMIN_PASS=$(gen_password); GENERATED_PASS=1; fi
    fi
    # Plex claim token is asked later, right before Plex starts (it is only valid ~4 minutes).
fi
export PLEX_CLAIM_TOKEN

echo
info "Zusammenfassung: Port $PORT · $INSTALL_DIR · Downloads $DOWNLOAD_DIR · Medienserver ${MEDIA_SERVER}${MEDIA_MODE:+ ($MEDIA_MODE)}"
ask_yn "Installation starten?" y || die "Abgebrochen."

# ── install ──────────────────────────────────────────────────────────────────
al_install_system_deps
al_create_user
perm_setup_group
perm_prepare_download_dir
al_copy_files
al_setup_venv
al_write_config
al_install_service
al_install_updater
media_install
[ "$MEDIA_SERVER" = none ] && perm_attach_existing_servers

# ── state for anyloader-manage ───────────────────────────────────────────────
if [ "$DRY_RUN" = 0 ]; then
    if [ "$KEEP_MEDIA_STATE" = 1 ]; then
        MEDIA_SERVER=$( . "$STATE_FILE"; echo "${MEDIA_SERVER:-none}" )
        MEDIA_MODE=$( . "$STATE_FILE"; echo "${MEDIA_MODE:-}" )
        MS_SERVICE=$( . "$STATE_FILE"; echo "${MS_SERVICE:-}" )
        MEDIA_URL_PUBLIC=$( . "$STATE_FILE"; echo "${MEDIA_URL_PUBLIC:-}" )
    fi
    {
        echo "# Written by install.sh — read by anyloader-manage"
        printf 'REPO_DIR=%q\nINSTALL_DIR=%q\nPORT=%q\nDOWNLOAD_DIR=%q\n' "$REPO_DIR" "$INSTALL_DIR" "$PORT" "$DOWNLOAD_DIR"
        printf 'MEDIA_SERVER=%q\nMEDIA_MODE=%q\nMS_SERVICE=%q\nMEDIA_URL_PUBLIC=%q\n' \
            "$MEDIA_SERVER" "${MEDIA_MODE:-}" "${MS_SERVICE:-}" "${MEDIA_URL_PUBLIC:-}"
    } > /etc/anyloader/installer.state
    chmod 644 /etc/anyloader/installer.state
fi

# ── summary ──────────────────────────────────────────────────────────────────
header "Fertig"
ok "AnyLoader:  http://localhost:$PORT   (Dienst: anyloader@local)"
ok "Downloads:  $DOWNLOAD_DIR/{Series,Movies}"
[ -n "$MEDIA_SUMMARY" ] && ok "$MEDIA_SUMMARY"
if [ "${GENERATED_PASS:-0}" = 1 ] && [ "$MEDIA_SERVER" != none ]; then
    info "Medienserver-Login: $MEDIA_ADMIN_USER / $MEDIA_ADMIN_PASS   (bitte notieren und ändern)"
fi
echo
printf '%s┌─ Verwaltung: anyloader-manage ───────────────────────────────┐%s\n' "$C_BLUE" "$C_NC"
cat <<'MGR'
   anyloader-manage status          Status (AnyLoader + Medienserver)
   anyloader-manage logs [all|media]  Live-Logs
   anyloader-manage restart         Neustart
   anyloader-manage update          git pull + Neuinstallation (Daten bleiben)
   anyloader-manage enable|disable  Autostart an/aus
MGR
printf '%s└──────────────────────────────────────────────────────────────┘%s\n' "$C_BLUE" "$C_NC"
[ "$DRY_RUN" = 0 ] && info "Installationslog: $LOG_FILE"
exit 0
