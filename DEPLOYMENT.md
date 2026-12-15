# AnyLoader Server Deployment Guide

This guide explains how to set up AnyLoader on a Linux server with:
- ✅ Automatic start on boot
- ✅ Auto-restart on crash
- ✅ GitHub webhook-based auto-updates
- ✅ Two instances: local mode (single-user) and server mode (multi-user)
- ✅ Centralized logging via journalctl
- ✅ Easy management commands

---

## Prerequisites

- Linux/Ubuntu server
- Python 3.11+
- Git
- `ffmpeg` (optional but recommended)
- `sudo` access

---

## Step 1: Create AnyLoader User

```bash
# Create a dedicated user for AnyLoader
sudo useradd -r -s /bin/bash -d /opt/anyloader -m anyloader

# Add to necessary groups (if using privileged ports)
sudo usermod -a -G www-data anyloader
```

---

## Step 2: Clone & Setup AnyLoader

```bash
# Clone repository
sudo -u anyloader git clone https://github.com/N30Z/AnyLoader.git /opt/anyloader

cd /opt/anyloader

# Create virtual environment
sudo -u anyloader python3 -m venv .venv

# Install dependencies
sudo -u anyloader .venv/bin/pip install -r requirements.txt
sudo -u anyloader .venv/bin/pip install flask  # For webhook handler

# Fetch Camoufox (if needed for site modules)
sudo -u anyloader .venv/bin/camoufox fetch

# Ensure proper permissions
sudo chown -R anyloader:anyloader /opt/anyloader
```

---

## Step 3: Copy System Files

### Copy Systemd Services

```bash
# Copy instance service template
sudo cp anyloader@.service /etc/systemd/system/

# Copy webhook service
sudo cp webhook-handler.service /etc/systemd/system/

# Reload systemd
sudo systemctl daemon-reload
```

### Create Configuration Directory

```bash
sudo mkdir -p /etc/anyloader
sudo chown anyloader:anyloader /etc/anyloader
sudo chmod 750 /etc/anyloader
```

### Copy Instance Configurations

```bash
# Local instance (single-user, port 5000)
sudo cp instance-local.conf /etc/anyloader/
sudo chown anyloader:anyloader /etc/anyloader/instance-local.conf
sudo chmod 640 /etc/anyloader/instance-local.conf

# Server instance (multi-user, port 5001)
sudo cp instance-server.conf /etc/anyloader/
sudo chown anyloader:anyloader /etc/anyloader/instance-server.conf
sudo chmod 640 /etc/anyloader/instance-server.conf

# Webhook configuration
sudo cat > /etc/anyloader/webhook.conf << 'EOF'
# GitHub Webhook Secret
# Generate a random secret: openssl rand -hex 32
WEBHOOK_SECRET=your-secret-here
EOF

sudo chown anyloader:anyloader /etc/anyloader/webhook.conf
sudo chmod 640 /etc/anyloader/webhook.conf
```

### Generate Webhook Secret

```bash
# Generate a random secret for GitHub webhook validation
WEBHOOK_SECRET=$(openssl rand -hex 32)

# Update the config file
sudo sed -i "s/your-secret-here/$WEBHOOK_SECRET/" /etc/anyloader/webhook.conf

echo "Webhook Secret: $WEBHOOK_SECRET"
echo "Save this for GitHub webhook configuration"
```

### Copy Management Script

```bash
sudo cp manage-instances.sh /usr/local/bin/anyloader-manage
sudo chmod 755 /usr/local/bin/anyloader-manage
```

---

## Step 4: Configure Bootstrap (Server Mode)

Create the first admin account for server mode:

```bash
cd /opt/anyloader

# Create admin account (interactive password prompt)
sudo -u anyloader .venv/bin/python app.py set-password admin --admin

# Or non-interactively:
sudo -u anyloader .venv/bin/python app.py set-password admin -p "your-password" --admin
```

---

## Step 5: Test Instances

### Start Services

```bash
# Start local instance
sudo systemctl start anyloader@local

# Start server instance
sudo systemctl start anyloader@server

# Start webhook handler
sudo systemctl start webhook-handler
```

### Verify Services

```bash
# Check status
anyloader-manage status

# View logs
anyloader-manage logs all

# Test local instance
curl http://localhost:5000/api/info

# Test server instance
curl http://localhost:5001/api/info

# Test webhook handler
curl http://localhost:5555/health
```

---

## Step 6: Enable Auto-Start

```bash
# Enable all services to start automatically on boot
anyloader-manage enable

# Verify they're enabled
sudo systemctl list-unit-files | grep anyloader
```

---

## Step 7: Configure GitHub Webhook

### On GitHub:

1. Go to your repository → **Settings** → **Webhooks**
2. Click **Add webhook**
3. Fill in:
   - **Payload URL**: `https://your-server.com/webhook`
   - **Content type**: `application/json`
   - **Secret**: Use the `WEBHOOK_SECRET` from Step 3
   - **Events**: Select "Push events" (main branch only)
   - **Active**: ✓ Checked

4. Click **Add webhook**

### Test Webhook:

```bash
# GitHub will send a test payload. Check the webhook delivery log on GitHub.
# View webhook handler logs:
anyloader-manage logs webhook
```

---

## Step 8: Setup Reverse Proxy (Optional but Recommended)

### Nginx Configuration

```bash
sudo cat > /etc/nginx/sites-available/anyloader << 'EOF'
upstream anyloader_local {
    server 127.0.0.1:5000;
}

upstream anyloader_server {
    server 127.0.0.1:5001;
}

server {
    listen 80;
    server_name your-domain.com www.your-domain.com;

    # Redirect to HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com www.your-domain.com;

    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;

    # Local instance (single-user)
    location / {
        proxy_pass http://anyloader_local;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_connect_timeout 300s;
    }

    # Server instance (multi-user) on separate path
    location /server/ {
        proxy_pass http://anyloader_server/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_connect_timeout 300s;
    }
}
EOF

# Enable the site
sudo ln -s /etc/nginx/sites-available/anyloader /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

---

## Usage

### Common Commands

```bash
# Check status of all services
anyloader-manage status

# View live logs (all services)
anyloader-manage logs all

# View logs for specific instance
anyloader-manage logs anyloader@local
anyloader-manage logs anyloader@server
anyloader-manage logs webhook

# Restart a specific instance
anyloader-manage restart anyloader@local

# Manual update (pulls from GitHub and restarts)
anyloader-manage update

# Enable auto-start on boot
anyloader-manage enable

# Disable auto-start on boot
anyloader-manage disable

# See all available commands
anyloader-manage help
```

---

## Auto-Update Flow

1. **Push to GitHub** → `git push origin main`
2. **GitHub sends webhook** → Webhook handler receives notification
3. **Handler pulls code** → `git pull origin main`
4. **Installs dependencies** → `pip install -r requirements.txt`
5. **Restarts instances** → Both local and server instances restart
6. **Services stay running** → Systemd auto-restarts if they crash

No manual intervention needed! ✨

---

## Monitoring & Maintenance

### View Live Logs

```bash
# All AnyLoader services
journalctl -u "anyloader@*" -u webhook-handler -f

# Specific instance
journalctl -u anyloader@local -f
journalctl -u anyloader@server -f

# With timestamps and colors
journalctl -u anyloader@local -f --no-pager -o short-iso
```

### Check Disk Space

```bash
# Monitor download directory usage
du -sh /var/lib/anyloader/downloads
df -h /var/lib/anyloader

# Clean old downloads if needed
find /var/lib/anyloader/downloads -type f -mtime +30 -delete
```

### SSL Certificates (Let's Encrypt)

```bash
# Initial setup
sudo certbot certonly --nginx -d your-domain.com -d www.your-domain.com

# Auto-renewal (usually automatic)
sudo certbot renew --dry-run

# Check certificate expiration
certbot certificates
```

---

## Troubleshooting

### Services Won't Start

```bash
# Check detailed error
systemctl status anyloader@local
journalctl -u anyloader@local -e

# Check if ports are in use
sudo lsof -i :5000
sudo lsof -i :5001

# Try starting manually
sudo -u anyloader /opt/anyloader/.venv/bin/python /opt/anyloader/app.py
```

### Webhook Not Triggering Updates

```bash
# Check webhook handler is running
systemctl status webhook-handler

# View webhook logs
journalctl -u webhook-handler -f

# Test webhook endpoint manually
curl http://localhost:5555/health

# Verify GitHub webhook delivery in repo settings
```

### High Memory Usage

```bash
# Check memory usage per process
ps aux | grep anyloader

# Restart all instances
anyloader-manage restart

# Check for memory leaks in logs
journalctl -u anyloader@* -p err
```

---

## Security Notes

1. **Webhook Secret**: Keep it secure, rotate periodically
2. **File Permissions**: Config files are readable only by `anyloader` user
3. **Database**: Server mode stores user passwords as bcrypt hashes
4. **HTTPS**: Always use HTTPS in production
5. **Firewall**: Only expose necessary ports (80, 443)
6. **Updates**: All updates are verified via GitHub's HTTPS

---

## Backup Strategy

```bash
# Backup user data (subscriptions, preferences, watch progress)
sudo -u anyloader tar -czf anyloader-data-$(date +%Y%m%d).tar.gz /opt/anyloader/data/

# Backup system configuration
sudo tar -czf anyloader-config-$(date +%Y%m%d).tar.gz /etc/anyloader/

# Store backups safely
sudo cp anyloader-*.tar.gz /backup/anyloader/
```

---

## Support

For issues, check:
- Service logs: `journalctl -u anyloader@*`
- GitHub issues: https://github.com/N30Z/AnyLoader/issues
- Discord: https://discord.gg/5FvATPsPSa
