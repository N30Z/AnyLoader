# AnyLoader Server Deployment - Quick Start

**TL;DR** - Get AnyLoader running on Linux with auto-start and auto-updates in 5 minutes.

> Just want a local instance (plus an optional Jellyfin/Emby/Plex)? Use the interactive `sudo ./install.sh` from the repo root — see README → Installation. This guide covers the full server setup with webhook auto-updates.

---

## 🚀 One-Command Setup

```bash
# Clone or navigate to AnyLoader repo
cd /path/to/AnyLoader

# Run the automated setup (must be root)
sudo bash setup-server.sh
```

The script will:
- ✅ Create `anyloader` user
- ✅ Copy files to `/opt/anyloader`
- ✅ Install Python dependencies
- ✅ Set up systemd services
- ✅ Create configuration files
- ✅ Generate GitHub webhook secret
- ✅ Start services (optional)

---

## 📋 What Gets Installed

| Component | Location | Port | Mode |
|-----------|----------|------|------|
| Local Instance | `/opt/anyloader` | 5000 | Single-user (default) |
| Server Instance | `/opt/anyloader` | 5001 | Multi-user (--serv) |
| Webhook Handler | `/opt/anyloader` | 5555 | Auto-update listener |

---

## 🔧 Common Commands

```bash
# Status check
anyloader-manage status

# View logs (live)
anyloader-manage logs all

# Restart all
anyloader-manage restart

# Manual update from GitHub
anyloader-manage update

# Help
anyloader-manage help
```

---

## 🔑 GitHub Webhook Setup (3 steps)

1. **Copy the webhook secret from setup output:**
   ```
   WEBHOOK_SECRET=abc123def456...
   ```

2. **Go to GitHub repo → Settings → Webhooks → Add webhook**
   - Payload URL: `https://your-server.com/webhook`
   - Content type: `application/json`
   - Secret: paste the webhook secret
   - Events: Push events only
   - ✓ Active

3. **Done!** Next push to `main` branch = automatic update

---

## 🌐 Access Your Instances

| Service | URL |
|---------|-----|
| Local (single-user) | `http://localhost:5000` |
| Server (multi-user) | `http://localhost:5001` |
| Webhook status | `http://localhost:5555/health` |

---

## 🔐 Server Mode Admin Account

```bash
# Created during setup, or:
sudo -u anyloader /opt/anyloader/.venv/bin/python \
  /opt/anyloader/app.py set-password admin --admin
```

Then log in at `http://localhost:5001/login`

---

## 📊 Monitor & Logs

```bash
# Real-time logs (all services)
journalctl -u "anyloader@*" -u webhook-handler -f

# Specific instance
journalctl -u anyloader@local -f
journalctl -u anyloader@server -f

# With timestamps
journalctl -u anyloader@* -f -o short-iso
```

---

## 🚨 Troubleshooting

### Services won't start?
```bash
systemctl status anyloader@local
journalctl -u anyloader@local -e
```

### Webhook not working?
```bash
journalctl -u webhook-handler -f
curl http://localhost:5555/health
```

### Check if ports are in use
```bash
sudo lsof -i :5000
sudo lsof -i :5001
sudo lsof -i :5555
```

### Restart everything
```bash
anyloader-manage restart
```

---

## 🔗 Reverse Proxy (Nginx)

Put this in your Nginx config for HTTPS access:

```nginx
upstream anyloader_local {
    server 127.0.0.1:5000;
}

upstream anyloader_server {
    server 127.0.0.1:5001;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://anyloader_local;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    location /server/ {
        proxy_pass http://anyloader_server/;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## ⚙️ Configuration Files

After setup, you can edit:

```bash
# Local instance settings
sudo nano /etc/anyloader/instance-local.conf

# Server instance settings
sudo nano /etc/anyloader/instance-server.conf

# Webhook secret
sudo nano /etc/anyloader/webhook.conf
```

Then restart:
```bash
anyloader-manage restart
```

---

## 🔄 Auto-Update Flow

```
You push to main branch
    ↓
GitHub sends webhook notification
    ↓
Webhook handler receives it
    ↓
Pulls latest code (git pull)
    ↓
Installs dependencies (pip install)
    ↓
Restarts instances
    ↓
✅ Done! Zero downtime update
```

No manual work needed!

---

## 📁 Important Directories

| Path | Purpose |
|------|---------|
| `/opt/anyloader` | Main app directory |
| `/etc/anyloader` | Configuration files |
| `/opt/anyloader/data` | User data (preferences, subscriptions, watch progress) |
| `/var/log` | System logs (via journalctl) |

---

## 🛠️ Advanced: Manual Commands

```bash
# Start/stop individual instances
sudo systemctl start anyloader@local
sudo systemctl stop anyloader@server
sudo systemctl restart webhook-handler

# Enable auto-start on reboot
sudo systemctl enable anyloader@local
sudo systemctl enable anyloader@server
sudo systemctl enable webhook-handler

# Check if auto-start is enabled
sudo systemctl is-enabled anyloader@local

# Disable auto-start
sudo systemctl disable anyloader@server
```

---

## 📖 Full Guide

For detailed information, see [DEPLOYMENT.md](DEPLOYMENT.md)

---

## ✅ Checklist

- [ ] Run `sudo bash setup-server.sh`
- [ ] Note the webhook secret
- [ ] Configure GitHub webhook
- [ ] Test: `curl http://localhost:5000/api/info`
- [ ] Create admin account: `set-password admin --admin`
- [ ] Enable auto-start: `anyloader-manage enable`
- [ ] Setup reverse proxy (Nginx/Apache)
- [ ] Test push to GitHub (should auto-update)

---

## 🆘 Need Help?

- Check logs: `anyloader-manage logs all`
- GitHub issues: https://github.com/N30Z/AnyLoader/issues
- Discord: https://discord.gg/5FvATPsPSa
