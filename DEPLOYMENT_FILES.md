# AnyLoader Server Deployment Files

Complete setup for running AnyLoader on Linux/Ubuntu with auto-start, auto-update, and health monitoring.

---

## 📦 Included Files

### Systemd Services
- **`anyloader@.service`** - Template service for flexible instance management
  - Supports multiple instances: `anyloader@local`, `anyloader@server`
  - Auto-restart on crash
  - Logging to journalctl
  - Security hardening (PrivateTmp, NoNewPrivileges)

- **`webhook-handler.service`** - GitHub webhook listener for auto-updates
  - Listens on port 5555 for GitHub push notifications
  - Automatically pulls latest code and restarts instances
  - Full logging via journalctl

### Configuration Files
- **`instance-local.conf`** - Settings for local/single-user instance
  - Port: 5000
  - Mode: Single-user (default)
  - Copy to: `/etc/anyloader/instance-local.conf`

- **`instance-server.conf`** - Settings for server/multi-user instance
  - Port: 5001
  - Mode: Multi-user with authentication (--serv)
  - Copy to: `/etc/anyloader/instance-server.conf`

- **`webhook.conf`** (auto-generated) - GitHub webhook secret
  - Copy to: `/etc/anyloader/webhook.conf`
  - Generated during setup with random secret

### Scripts
- **`setup-server.sh`** - Fully automated installation script
  - Creates `anyloader` system user
  - Sets up Python virtual environment
  - Installs dependencies
  - Configures systemd services
  - Generates webhook secret
  - Prompts for optional admin account creation
  - **Usage:** `sudo bash setup-server.sh`

- **`manage-instances.sh`** - Daily management commands
  - Start/stop/restart instances
  - View logs (live streaming)
  - Check status
  - Manual updates
  - Enable/disable auto-start
  - **Installed as:** `/usr/local/bin/anyloader-manage`
  - **Usage:** `anyloader-manage [command]`

- **`webhook-handler.py`** - GitHub webhook listener
  - Flask app listening for GitHub push events
  - Verifies HMAC-SHA256 signatures
  - Pulls latest code from GitHub
  - Updates dependencies
  - Restarts instances
  - Includes health check and status endpoints
  - **Installed at:** `/opt/anyloader/webhook-handler.py`

- **`test-webhook.sh`** - Webhook testing and debugging
  - Tests webhook handler connectivity
  - Verifies signature generation
  - Tests service status endpoint
  - Simulates GitHub push payload
  - **Usage:** `./test-webhook.sh [secret] [host]`

### Documentation
- **`DEPLOYMENT.md`** - Complete deployment guide
  - Step-by-step installation instructions
  - Configuration details
  - Reverse proxy setup (Nginx/Apache)
  - Monitoring and maintenance
  - Troubleshooting guide
  - SSL/TLS certificate setup
  - Backup strategy

- **`DEPLOYMENT_QUICK_START.md`** - Quick reference guide
  - TL;DR for quick setup
  - Common commands
  - GitHub webhook setup
  - Troubleshooting quick fixes
  - Configuration file locations

- **`DEPLOYMENT_FILES.md`** - This file
  - Overview of all deployment files
  - Installation summary
  - Directory structure

---

## 🚀 Quick Installation

### 1. Run Automated Setup
```bash
cd /path/to/AnyLoader
sudo bash setup-server.sh
```

This single command:
- ✅ Creates system user
- ✅ Copies files to `/opt/anyloader`
- ✅ Installs Python dependencies
- ✅ Sets up systemd services
- ✅ Generates webhook secret
- ✅ Creates configuration files
- ✅ Optionally creates admin account
- ✅ Starts services

### 2. Configure GitHub Webhook
```
GitHub Repo → Settings → Webhooks → Add webhook
- Payload URL: https://your-server.com/webhook
- Content type: application/json
- Secret: [use secret from setup]
- Events: Push events
```

### 3. Done! 🎉
Push to main branch = automatic update + restart

---

## 📋 Directory Structure After Setup

```
/opt/anyloader/               # Main application
├── app.py
├── cli.py
├── requirements.txt
├── webhook-handler.py        # Webhook listener
├── manage-instances.sh        # (optional copy here)
├── .venv/                     # Virtual environment
├── core/
├── sites/
├── extractors/
├── web/
├── data/                      # User data (subscriptions, preferences)
│   ├── preferences.json
│   ├── watch_progress.json
│   ├── subscriptions.json
│   └── users.json            # Server mode accounts
└── ...

/etc/anyloader/               # Configuration
├── instance-local.conf       # Local instance settings
├── instance-server.conf      # Server instance settings
└── webhook.conf              # GitHub webhook secret

/usr/local/bin/
└── anyloader-manage          # Management script (symlink)

/etc/systemd/system/
├── anyloader@.service        # Instance template
└── webhook-handler.service   # Webhook listener
```

---

## 🎮 Command Reference

### Check Status
```bash
anyloader-manage status              # All services
systemctl status anyloader@local     # One instance
```

### View Logs
```bash
anyloader-manage logs all            # All services (live)
anyloader-manage logs anyloader@local # One service
journalctl -u anyloader@* -f         # Raw journalctl
```

### Control Services
```bash
anyloader-manage start                # Start all
anyloader-manage stop                 # Stop all
anyloader-manage restart              # Restart all
anyloader-manage restart anyloader@local  # Restart one
```

### Auto-Update
```bash
anyloader-manage update               # Manual update from GitHub
# Or: automatic on each push to main via GitHub webhook
```

### Maintenance
```bash
anyloader-manage enable               # Enable auto-start on boot
anyloader-manage disable              # Disable auto-start
anyloader-manage help                 # Show all commands
```

---

## 🧪 Testing

### Test Webhook Handler
```bash
# Verify it's running
curl http://localhost:5555/health

# Check service status
curl http://localhost:5555/status

# Full webhook test
./test-webhook.sh your-webhook-secret localhost:5555
```

### Test Instances
```bash
# Local instance
curl http://localhost:5000/api/info

# Server instance
curl http://localhost:5001/api/info
```

---

## 🔐 Security Features

1. **Webhook Signature Verification**
   - HMAC-SHA256 signature validation
   - Secret stored in restricted config file
   - Rejects forged requests

2. **Systemd Hardening**
   - Dedicated system user (`anyloader`)
   - PrivateTmp isolation
   - NoNewPrivileges flag
   - Read-only /usr and /boot

3. **Access Control**
   - Config files readable only by `anyloader` user (640 permissions)
   - System user has no login shell
   - Sudo used only for systemd operations

4. **Auto-Update Safety**
   - Pulls only from main branch
   - Verifies HTTPS connection
   - Logs all updates
   - Automatic rollback on dependency install failure

---

## 📊 Monitoring

### System Logs
```bash
# All AnyLoader services
journalctl -u "anyloader@*" -u webhook-handler -f

# With timestamps and colors
journalctl -u anyloader@* -f -o short-iso

# Errors only
journalctl -u anyloader@* -p err -n 20
```

### Service Health
```bash
# Check if services are running
systemctl is-active anyloader@local
systemctl is-active anyloader@server
systemctl is-active webhook-handler

# Check if enabled at boot
systemctl is-enabled anyloader@local
```

### Performance Monitoring
```bash
# Memory usage
ps aux | grep python | grep anyloader

# Disk usage
du -sh /opt/anyloader
du -sh /opt/anyloader/data

# Network connections
sudo lsof -p $(pgrep -f "app.py") -i
```

---

## 🆘 Common Issues

### Services won't start
```bash
# Check detailed error
systemctl status anyloader@local -l
journalctl -u anyloader@local -e

# Test manually
cd /opt/anyloader
sudo -u anyloader .venv/bin/python app.py
```

### Port already in use
```bash
# Check what's using the port
sudo lsof -i :5000
sudo lsof -i :5001
sudo lsof -i :5555

# Kill the process or change port in config
```

### Webhook not working
```bash
# Check handler is running
systemctl status webhook-handler

# View webhook logs
journalctl -u webhook-handler -f

# Test endpoint
curl http://localhost:5555/health
./test-webhook.sh your-secret
```

### Updates not applying
```bash
# Check webhook handler logs
journalctl -u webhook-handler -n 50

# Manually trigger update
anyloader-manage update

# Check GitHub webhook delivery log in repo settings
```

---

## 📝 Environment Variables

For instance configuration, edit `/etc/anyloader/instance-*.conf`:

```bash
# Available variables
ANYLOADER_PORT=5000           # Port to listen on
ANYLOADER_ARGS=--serv         # Command line arguments
LOG_LEVEL=INFO                # Logging level
```

For webhook handler, edit `/etc/anyloader/webhook.conf`:

```bash
WEBHOOK_SECRET=your-secret    # GitHub webhook secret
```

---

## 🔄 Automatic Updates Flow

```
1. Developer pushes to main branch
   ↓
2. GitHub sends webhook notification (HTTPS POST)
   ↓
3. Webhook handler receives at /webhook
   ↓
4. Verifies HMAC-SHA256 signature
   ↓
5. Background thread:
   - Pulls latest code: git pull origin main
   - Installs dependencies: pip install -r requirements.txt
   - Restarts instances: systemctl restart anyloader@*
   ↓
6. Services stay online during update ✨
```

No manual intervention needed!

---

## 📚 Documentation Links

- [DEPLOYMENT.md](DEPLOYMENT.md) - Full detailed guide
- [DEPLOYMENT_QUICK_START.md](DEPLOYMENT_QUICK_START.md) - Quick reference
- Main README: [README.md](README.md)

---

## ✅ Setup Checklist

- [ ] Run `sudo bash setup-server.sh`
- [ ] Note webhook secret from setup
- [ ] Configure GitHub webhook in repo settings
- [ ] Test instances: `curl localhost:5000/api/info`
- [ ] Create admin account (if not done in setup)
- [ ] Enable auto-start: `anyloader-manage enable`
- [ ] Configure reverse proxy (Nginx/Apache)
- [ ] Test push to GitHub (watch logs: `anyloader-manage logs`)
- [ ] Setup HTTPS/SSL certificates
- [ ] Configure backups

---

## 🎯 Next Steps

1. **Setup**: Follow [DEPLOYMENT_QUICK_START.md](DEPLOYMENT_QUICK_START.md)
2. **Webhook**: Configure GitHub webhook
3. **Reverse Proxy**: Setup Nginx/Apache with HTTPS
4. **Monitoring**: Set up log aggregation (optional)
5. **Backup**: Schedule automated backups of `/opt/anyloader/data`

---

## 📞 Support

- **GitHub Issues**: https://github.com/N30Z/AnyLoader/issues
- **Discord**: https://discord.gg/5FvATPsPSa
- **Logs**: `journalctl -u "anyloader@*" -f`

