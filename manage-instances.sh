#!/bin/bash
# Management script for AnyLoader instances
# Usage: ./manage-instances.sh [command] [instance]
# Commands: start, stop, restart, status, logs, update

set -e

WEBHOOK_SERVICE="webhook-handler"

if [ -d /etc/anyloader ] && [ ! -x /etc/anyloader ]; then
    echo "Warning: /etc/anyloader is not readable for $(id -un) — instances/installer state cannot be read." >&2
    echo "         Fix: sudo chmod 755 /etc/anyloader   (or run this command with sudo)" >&2
fi

# Instances: whatever has a config in /etc/anyloader (install.sh -> local; setup-server.sh -> local+server).
INSTANCES=()
for _f in /etc/anyloader/instance-*.conf; do
    [ -e "$_f" ] || continue
    _n="${_f##*/instance-}"
    INSTANCES+=("anyloader@${_n%.conf}")
done
[ ${#INSTANCES[@]} -eq 0 ] && INSTANCES=("anyloader@local" "anyloader@server")

# The webhook handler only exists after setup-server.sh.
HAS_WEBHOOK=0
[ -f "/etc/systemd/system/$WEBHOOK_SERVICE.service" ] && HAS_WEBHOOK=1

# Written by install.sh: repo path, install dir, media server info (all optional).
INSTALLER_STATE=/etc/anyloader/installer.state
if [ -r "$INSTALLER_STATE" ]; then
    # shellcheck disable=SC1090
    . "$INSTALLER_STATE"
fi

# Colors for output
RED=$'\033[0;31m'
GREEN=$'\033[0;32m'
YELLOW=$'\033[1;33m'
BLUE=$'\033[0;34m'
NC=$'\033[0m' # No Color

print_header() {
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

print_info() {
    echo -e "${YELLOW}ℹ️  $1${NC}"
}

# Get target instances
get_target_instances() {
    local target="$1"
    if [ -z "$target" ]; then
        echo "${INSTANCES[@]}"
    else
        if [[ " ${INSTANCES[@]} " =~ " $target " ]]; then
            echo "$target"
        else
            print_error "Unknown instance: $target"
            print_info "Available instances: ${INSTANCES[@]}"
            exit 1
        fi
    fi
}

# Commands
cmd_start() {
    local targets=$(get_target_instances "$1")
    print_header "Starting AnyLoader instances"
    for instance in $targets; do
        echo "Starting $instance..."
        sudo systemctl start "$instance"
        print_success "$instance started"
    done
}

cmd_stop() {
    local targets=$(get_target_instances "$1")
    print_header "Stopping AnyLoader instances"
    for instance in $targets; do
        echo "Stopping $instance..."
        sudo systemctl stop "$instance"
        print_success "$instance stopped"
    done
}

cmd_restart() {
    local targets=$(get_target_instances "$1")
    print_header "Restarting AnyLoader instances"
    for instance in $targets; do
        echo "Restarting $instance..."
        sudo systemctl restart "$instance"
        print_success "$instance restarted"
    done
}

# Media server installed by install.sh (Jellyfin/Emby/Plex), if any.
media_status() {
    [ -n "${MEDIA_SERVER:-}" ] && [ "$MEDIA_SERVER" != "none" ] || return 0
    echo -e "\n${YELLOW}Media server (${MEDIA_SERVER}, ${MEDIA_MODE:-?}):${NC}"
    local up=0
    if [ "${MEDIA_MODE:-}" = "docker" ]; then
        docker ps --filter "name=^${MEDIA_SERVER}$" --filter status=running -q 2>/dev/null | grep -q . && up=1
    elif [ -n "${MS_SERVICE:-}" ]; then
        systemctl is-active --quiet "$MS_SERVICE" && up=1
    fi
    if [ "$up" = 1 ]; then echo -e "  ${GREEN}●${NC} $MEDIA_SERVER (running) — ${MEDIA_URL_PUBLIC:-}"
    else echo -e "  ${RED}●${NC} $MEDIA_SERVER (stopped)"; fi
}

cmd_status() {
    print_header "AnyLoader Services Status"

    echo -e "\n${YELLOW}Instances:${NC}"
    for instance in "${INSTANCES[@]}"; do
        if systemctl is-active --quiet "$instance"; then
            echo -e "  ${GREEN}●${NC} $instance (running)"
        else
            echo -e "  ${RED}●${NC} $instance (stopped)"
        fi
    done

    if [ "$HAS_WEBHOOK" = 1 ]; then
        echo -e "\n${YELLOW}Webhook Handler:${NC}"
        if systemctl is-active --quiet "$WEBHOOK_SERVICE"; then
            echo -e "  ${GREEN}●${NC} $WEBHOOK_SERVICE (running)"
        else
            echo -e "  ${RED}●${NC} $WEBHOOK_SERVICE (stopped)"
        fi
    fi

    media_status

    echo -e "\n${YELLOW}Detailed Status:${NC}"
    if [ "$HAS_WEBHOOK" = 1 ]; then
        sudo systemctl status "${INSTANCES[@]}" "$WEBHOOK_SERVICE" --no-pager || true
    else
        sudo systemctl status "${INSTANCES[@]}" --no-pager || true
    fi
}

cmd_logs() {
    local target="${1:-all}"
    print_header "Recent Logs"

    if [ "$target" = "all" ]; then
        if [ "$HAS_WEBHOOK" = 1 ]; then
            sudo journalctl -u "anyloader@*" -u "$WEBHOOK_SERVICE" -n 50 -f
        else
            sudo journalctl -u "anyloader@*" -n 50 -f
        fi
    elif [ "$target" = "media" ] && [ -n "${MEDIA_SERVER:-}" ] && [ "$MEDIA_SERVER" != "none" ]; then
        if [ "${MEDIA_MODE:-}" = "docker" ]; then sudo docker logs -f --tail 50 "$MEDIA_SERVER"
        else sudo journalctl -u "$MS_SERVICE" -n 50 -f; fi
    elif [[ " ${INSTANCES[@]} " =~ " $target " ]]; then
        sudo journalctl -u "$target" -n 50 -f
    elif [ "$target" = "webhook" ] && [ "$HAS_WEBHOOK" = 1 ]; then
        sudo journalctl -u "$WEBHOOK_SERVICE" -n 50 -f
    else
        print_error "Unknown service: $target"
        print_info "Usage: $0 logs [all|media|webhook|${INSTANCES[*]}]"
        exit 1
    fi
}

cmd_update() {
    print_header "Manual Update & Restart"
    local app_dir="${INSTALL_DIR:-/opt/anyloader}"

    if [ -d "$app_dir/.git" ]; then
        # setup-server.sh layout: /opt/anyloader is itself a git checkout
        print_info "Pulling latest changes..."
        cd "$app_dir"
        sudo -u anyloader git pull origin main
        print_info "Installing dependencies..."
        sudo -u anyloader .venv/bin/pip install -r requirements.txt
        print_success "Code updated"
        cmd_restart
    elif [ -n "${REPO_DIR:-}" ] && [ -d "$REPO_DIR/.git" ]; then
        # install.sh layout: code is copied from the cloned repo
        print_info "Pulling latest changes in $REPO_DIR..."
        local owner; owner="$(stat -c %U "$REPO_DIR")"
        if [ "$owner" = "root" ]; then git -C "$REPO_DIR" pull --ff-only
        else sudo -u "$owner" git -C "$REPO_DIR" pull --ff-only; fi
        print_info "Re-running installer (keeps data, port and download folder)..."
        sudo bash "$REPO_DIR/install.sh" --yes \
            --install-dir "$app_dir" --port "${PORT:-80}" --download-dir "${DOWNLOAD_DIR:-/srv/media/anyloader}"
        print_success "Updated"
    else
        print_error "Cannot update: no git checkout found."
        print_info "Run 'git pull' in your AnyLoader clone and re-run: sudo ./install.sh"
        exit 1
    fi
}

# Called by anyloader-update.service (root) after the app requested an update from the web UI.
# Progress is written to $UPDATE_DIR/status.json, which the app reads (GET /api/update/status).
cmd_update_run() {
    local dir="${ANYLOADER_UPDATE_DIR:-/var/lib/anyloader-update}"
    rm -f "$dir/request/trigger"
    _write_update_status() {
        python3 - "$dir/status.json" "$1" "$2" <<'PY'
import json, sys, time, os
p, state, msg = sys.argv[1:4]
tmp = p + ".tmp"
open(tmp, "w").write(json.dumps({"state": state, "message": msg, "updated_at": time.time()}))
os.chmod(tmp, 0o644)
os.replace(tmp, p)
PY
    }
    _write_update_status running "Update gestartet"
    # Separate process so `set -e` inside cmd_update really aborts on the first failure.
    if bash "$0" update > "$dir/update.log" 2>&1; then
        _write_update_status done "Update abgeschlossen"
    else
        _write_update_status failed "Update fehlgeschlagen: $(tail -n 3 "$dir/update.log" | tr '\n' ' ' | cut -c1-300)"
        exit 1
    fi
}

cmd_enable() {
    print_header "Enable Auto-Start on Boot"
    for instance in "${INSTANCES[@]}"; do
        echo "Enabling $instance..."
        sudo systemctl enable "$instance"
        print_success "$instance enabled"
    done

    if [ "$HAS_WEBHOOK" = 1 ]; then
        echo "Enabling $WEBHOOK_SERVICE..."
        sudo systemctl enable "$WEBHOOK_SERVICE"
        print_success "$WEBHOOK_SERVICE enabled"
    fi
}

cmd_disable() {
    print_header "Disable Auto-Start on Boot"
    for instance in "${INSTANCES[@]}"; do
        echo "Disabling $instance..."
        sudo systemctl disable "$instance"
        print_success "$instance disabled"
    done

    if [ "$HAS_WEBHOOK" = 1 ]; then
        echo "Disabling $WEBHOOK_SERVICE..."
        sudo systemctl disable "$WEBHOOK_SERVICE"
        print_success "$WEBHOOK_SERVICE disabled"
    fi
}

cmd_help() {
    cat << EOF
${BLUE}AnyLoader Instance Manager${NC}

${YELLOW}Usage:${NC}
    $0 [command] [options]

${YELLOW}Commands:${NC}
    start [instance]      Start instances (or specific instance)
    stop [instance]       Stop instances (or specific instance)
    restart [instance]    Restart instances (or specific instance)
    status                Show status of all services
    logs [service]        Stream logs (default: all; 'media' = media server from install.sh)
    update                Manual update and restart
    enable                Enable auto-start on boot
    disable               Disable auto-start on boot
    help                  Show this help message

${YELLOW}Examples:${NC}
    $0 status                    # Show all services status
    $0 restart anyloader@local   # Restart only local instance
    $0 logs webhook              # View webhook handler logs
    $0 update                    # Pull latest code and restart
    $0 enable                    # Enable auto-start on boot

${YELLOW}Available Instances:${NC}
    ${INSTANCES[@]}

${YELLOW}Service Locations:${NC}
    Config: /etc/anyloader/
    App: /opt/anyloader/
    Logs: journalctl -u anyloader@*

EOF
}

# Main
case "${1:-help}" in
    start)
        cmd_start "$2"
        ;;
    stop)
        cmd_stop "$2"
        ;;
    restart)
        cmd_restart "$2"
        ;;
    status)
        cmd_status
        ;;
    logs)
        cmd_logs "$2"
        ;;
    update)
        cmd_update
        ;;
    update-run)
        cmd_update_run
        ;;
    enable)
        cmd_enable
        ;;
    disable)
        cmd_disable
        ;;
    help)
        cmd_help
        ;;
    *)
        print_error "Unknown command: $1"
        cmd_help
        exit 1
        ;;
esac
