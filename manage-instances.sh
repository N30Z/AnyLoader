#!/bin/bash
# Management script for AnyLoader instances
# Usage: ./manage-instances.sh [command] [instance]
# Commands: start, stop, restart, status, logs, update

set -e

INSTANCES=("anyloader@local" "anyloader@server")
WEBHOOK_SERVICE="webhook-handler"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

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

    echo -e "\n${YELLOW}Webhook Handler:${NC}"
    if systemctl is-active --quiet "$WEBHOOK_SERVICE"; then
        echo -e "  ${GREEN}●${NC} $WEBHOOK_SERVICE (running)"
    else
        echo -e "  ${RED}●${NC} $WEBHOOK_SERVICE (stopped)"
    fi

    echo -e "\n${YELLOW}Detailed Status:${NC}"
    sudo systemctl status "${INSTANCES[@]}" "$WEBHOOK_SERVICE" || true
}

cmd_logs() {
    local target="${1:-all}"
    print_header "Recent Logs"

    if [ "$target" = "all" ]; then
        sudo journalctl -u "anyloader@*" -u "$WEBHOOK_SERVICE" -n 50 -f
    elif [[ " ${INSTANCES[@]} " =~ " $target " ]]; then
        sudo journalctl -u "$target" -n 50 -f
    elif [ "$target" = "webhook" ]; then
        sudo journalctl -u "$WEBHOOK_SERVICE" -n 50 -f
    else
        print_error "Unknown service: $target"
        print_info "Usage: $0 logs [all|webhook|anyloader@local|anyloader@server]"
        exit 1
    fi
}

cmd_update() {
    print_header "Manual Update & Restart"
    print_info "Pulling latest changes..."

    cd /opt/anyloader
    sudo -u anyloader git pull origin main

    print_info "Installing dependencies..."
    sudo -u anyloader .venv/bin/pip install -r requirements.txt

    print_success "Code updated"

    cmd_restart
}

cmd_enable() {
    print_header "Enable Auto-Start on Boot"
    for instance in "${INSTANCES[@]}"; do
        echo "Enabling $instance..."
        sudo systemctl enable "$instance"
        print_success "$instance enabled"
    done

    echo "Enabling $WEBHOOK_SERVICE..."
    sudo systemctl enable "$WEBHOOK_SERVICE"
    print_success "$WEBHOOK_SERVICE enabled"
}

cmd_disable() {
    print_header "Disable Auto-Start on Boot"
    for instance in "${INSTANCES[@]}"; do
        echo "Disabling $instance..."
        sudo systemctl disable "$instance"
        print_success "$instance disabled"
    done

    echo "Disabling $WEBHOOK_SERVICE..."
    sudo systemctl disable "$WEBHOOK_SERVICE"
    print_success "$WEBHOOK_SERVICE disabled"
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
    logs [service]        Stream logs (default: all)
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
