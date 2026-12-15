#!/bin/bash
# Automated setup script for AnyLoader server deployment
# Run this as root: sudo bash setup-server.sh

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

print_header() {
    echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}═══════════════════════════════════════════════════════════${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
    exit 1
}

print_info() {
    echo -e "${YELLOW}ℹ️  $1${NC}"
}

# Check if running as root
if [ "$EUID" -ne 0 ]; then
    print_error "This script must be run as root (sudo bash setup-server.sh)"
fi

# Get current working directory (repo root)
REPO_DIR="$PWD"
if [ ! -f "$REPO_DIR/app.py" ]; then
    print_error "app.py not found in $REPO_DIR. Run this script from the AnyLoader repo root."
fi

print_header "🚀 AnyLoader Server Setup"

# Step 1: Create user
print_header "Step 1: Create AnyLoader user"
if id "anyloader" &>/dev/null; then
    print_info "User 'anyloader' already exists"
else
    print_info "Creating user 'anyloader'..."
    useradd -r -s /bin/bash -d /opt/anyloader -m anyloader
    print_success "User created"
fi

# Step 2: Copy files
print_header "Step 2: Set up application files"
print_info "Copying to /opt/anyloader..."
if [ -d /opt/anyloader ] && [ -f /opt/anyloader/app.py ]; then
    print_info "/opt/anyloader already exists, updating..."
    cp -r "$REPO_DIR"/* /opt/anyloader/
else
    print_info "Creating /opt/anyloader..."
    mkdir -p /opt/anyloader
    cp -r "$REPO_DIR"/* /opt/anyloader/
fi

chown -R anyloader:anyloader /opt/anyloader
print_success "Application files ready"

# Step 3: Virtual environment and dependencies
print_header "Step 3: Set up Python environment"
print_info "Creating virtual environment..."
sudo -u anyloader python3 -m venv /opt/anyloader/.venv 2>/dev/null || python3 -m venv /opt/anyloader/.venv
chown -R anyloader:anyloader /opt/anyloader/.venv

print_info "Installing dependencies..."
sudo -u anyloader /opt/anyloader/.venv/bin/pip install -q -r /opt/anyloader/requirements.txt
sudo -u anyloader /opt/anyloader/.venv/bin/pip install -q flask  # For webhook handler

print_info "Installing Camoufox (if available)..."
sudo -u anyloader /opt/anyloader/.venv/bin/pip install -q camoufox 2>/dev/null || true
sudo -u anyloader /opt/anyloader/.venv/bin/camoufox fetch 2>/dev/null || print_info "Camoufox fetch skipped (optional)"

print_success "Dependencies installed"

# Step 4: Systemd services
print_header "Step 4: Install systemd services"
print_info "Copying service files..."
cp "$REPO_DIR/anyloader@.service" /etc/systemd/system/
cp "$REPO_DIR/webhook-handler.service" /etc/systemd/system/
chmod 644 /etc/systemd/system/anyloader@.service
chmod 644 /etc/systemd/system/webhook-handler.service

systemctl daemon-reload
print_success "Systemd services installed"

# Step 5: Configuration
print_header "Step 5: Create configuration"
mkdir -p /etc/anyloader
chown anyloader:anyloader /etc/anyloader
chmod 750 /etc/anyloader

# Copy instance configs
cp "$REPO_DIR/instance-local.conf" /etc/anyloader/
cp "$REPO_DIR/instance-server.conf" /etc/anyloader/
chown anyloader:anyloader /etc/anyloader/instance-*.conf
chmod 640 /etc/anyloader/instance-*.conf

# Generate webhook secret
WEBHOOK_SECRET=$(openssl rand -hex 32)
cat > /etc/anyloader/webhook.conf << EOF
# GitHub Webhook Secret - Keep this safe!
# Generated: $(date)
WEBHOOK_SECRET=$WEBHOOK_SECRET
EOF
chown anyloader:anyloader /etc/anyloader/webhook.conf
chmod 640 /etc/anyloader/webhook.conf

print_success "Configuration created"
echo ""
echo -e "${GREEN}IMPORTANT - GitHub Webhook Secret:${NC}"
echo -e "${YELLOW}$WEBHOOK_SECRET${NC}"
echo -e "${GREEN}Save this value for GitHub webhook configuration${NC}"
echo ""

# Step 6: Management script
print_header "Step 6: Install management script"
cp "$REPO_DIR/manage-instances.sh" /usr/local/bin/anyloader-manage
chmod 755 /usr/local/bin/anyloader-manage
print_success "Management script installed"

# Step 7: Initial bootstrap (optional)
print_header "Step 7: Bootstrap server mode"
read -p "Create admin account for server mode? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    print_info "Creating admin account..."
    sudo -u anyloader /opt/anyloader/.venv/bin/python /opt/anyloader/app.py set-password admin --admin
    print_success "Admin account created"
else
    print_info "Skipping admin account creation"
    echo "You can create it later with:"
    echo "  sudo -u anyloader /opt/anyloader/.venv/bin/python /opt/anyloader/app.py set-password admin --admin"
fi

# Step 8: Enable services
print_header "Step 8: Enable auto-start"
read -p "Enable services to start automatically on boot? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    anyloader-manage enable
    print_success "Auto-start enabled"
else
    print_info "You can enable later with: anyloader-manage enable"
fi

# Step 9: Start services
print_header "Step 9: Start services"
read -p "Start services now? (y/n) " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    anyloader-manage start
    sleep 2
    anyloader-manage status
    print_success "Services started"
else
    print_info "You can start later with: anyloader-manage start"
fi

# Final summary
print_header "✅ Setup Complete!"
echo ""
echo -e "${GREEN}AnyLoader is ready for deployment!${NC}"
echo ""
echo -e "${YELLOW}Next steps:${NC}"
echo "1. Test the instances:"
echo "   curl http://localhost:5000/api/info   # Local mode"
echo "   curl http://localhost:5001/api/info   # Server mode"
echo ""
echo "2. Configure GitHub webhook:"
echo "   - Repo Settings → Webhooks → Add webhook"
echo "   - URL: https://your-server.com/webhook"
echo "   - Secret: $WEBHOOK_SECRET"
echo ""
echo "3. Configure reverse proxy (Nginx/Apache) for HTTPS"
echo "   - See DEPLOYMENT.md for example config"
echo ""
echo -e "${YELLOW}Useful commands:${NC}"
echo "  anyloader-manage status              # Check service status"
echo "  anyloader-manage logs all            # View live logs"
echo "  anyloader-manage restart             # Restart all instances"
echo "  anyloader-manage update              # Manual update from GitHub"
echo "  anyloader-manage help                # Show all commands"
echo ""
echo -e "${YELLOW}Configuration files:${NC}"
echo "  /opt/anyloader/                      # Application directory"
echo "  /etc/anyloader/                      # Configuration directory"
echo "  /etc/systemd/system/anyloader*.service"
echo ""
echo "Full guide: cat DEPLOYMENT.md"
echo ""
