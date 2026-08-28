# Windows Development → Linux Production

Quick guide for deploying from Windows to your Linux production server.

---

## 📍 Your Setup

- **Development**: Windows (local development, testing)
- **Production**: Linux/Ubuntu server (2 instances: local + server mode)
- **Auto-Update**: GitHub webhook triggers updates on push to `main`

---

## 🖥️ On Your Windows Machine

### Development Workflow

```bash
# Clone the repo
git clone https://github.com/N30Z/AnyLoader.git
cd AnyLoader

# Run locally in single-user mode
python app.py

# Or run server mode locally
python app.py --serv

# Make changes, test, commit
git add .
git commit -m "Your changes"
git push origin main  # ← Triggers auto-update on Linux server!
```

### Requirements on Windows

```bash
# Install Python 3.11+
# Create venv locally (optional)
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
camoufox fetch  # If needed for site modules

# Run the app
python app.py
```

No special setup needed on Windows!

---

## 🐧 On Your Linux Production Server

### One-Time Setup

```bash
# SSH to your server
ssh user@your-server.com

# Clone repo or navigate to it
cd /path/to/AnyLoader

# Run the automated setup (copy the files from your Windows clone first)
sudo bash setup-server.sh

# Follow the prompts:
# - Creates 'anyloader' user
# - Sets up systemd services
# - Generates webhook secret
# - Optionally creates admin account
# - Starts the services
```

### After That, It's Automatic! ✨

Every time you push to `main` on GitHub:
```
1. GitHub sends webhook
2. Server pulls latest code
3. Dependencies are updated
4. Instances restart
5. Zero downtime!
```

No manual deployment steps needed.

---

## 🔑 Getting Webhook Secret

The setup script generates it:

```bash
# During setup, note the webhook secret:
IMPORTANT - GitHub Webhook Secret:
abc123def456...789xyz

# Or retrieve it later:
cat /etc/anyloader/webhook.conf
```

---

## 🔗 GitHub Webhook Setup (One Time)

1. Go to **GitHub repo** → **Settings** → **Webhooks**
2. Click **Add webhook**
3. Fill in:
   - **Payload URL**: `https://your-server-domain/webhook`
   - **Content type**: `application/json`
   - **Secret**: Paste the secret from setup
   - **Events**: Select "Push events"
   - **Active**: ✓ Checked
4. Click **Add webhook**

Done! Your production server now auto-updates on every push to `main`.

---

## 📱 File Synchronization

You don't need to manually copy files! Just:

1. **Push to GitHub** from your Windows machine
2. **Webhook pulls** on Linux server automatically
3. **Services restart** with new code

Example workflow:

```bash
# On Windows
cd C:\Projects\AnyLoader
git add .
git commit -m "Fix episode sources picker"
git push origin main

# On Linux server (automatic!)
# → Webhook receives notification
# → git pull origin main
# → pip install -r requirements.txt
# → systemctl restart anyloader@*
```

---

## 📊 Deployment Files Location

All deployment files in the repo:

```
AnyLoader/
├── setup-server.sh               # Run on Linux: sudo bash setup-server.sh
├── manage-instances.sh           # Management script
├── webhook-handler.py            # Webhook listener
├── webhook-handler.service       # Systemd service
├── anyloader@.service            # Systemd template
├── instance-local.conf           # Local instance config
├── instance-server.conf          # Server instance config
├── test-webhook.sh               # Test webhook functionality
├── DEPLOYMENT.md                 # Full guide
├── DEPLOYMENT_QUICK_START.md     # Quick reference
└── DEPLOYMENT_FILES.md           # File descriptions
```

---

## 🎯 Typical Development Cycle

### 1. Local Development (Windows)

```bash
cd C:\Projects\AnyLoader

# Test your changes locally
python app.py

# Make changes to code...
# Test locally...
# Commit when ready
git add .
git commit -m "Add new feature"
```

### 2. Push to GitHub

```bash
git push origin main
```

### 3. Auto-Deploy to Linux (Automatic!)

```
⏱️ A few seconds later...
✅ Webhook received
✅ Code pulled
✅ Dependencies updated
✅ Services restarted
✅ Zero downtime!
```

### 4. Verify on Production

```bash
# SSH into your server
ssh user@your-server.com

# Check status
anyloader-manage status

# View logs
anyloader-manage logs all

# Test the API
curl http://localhost:5000/api/info
```

---

## 🆘 Troubleshooting

### "Webhook not working after push"

```bash
# SSH to server and check webhook handler logs
ssh user@your-server.com
journalctl -u webhook-handler -f

# Test webhook manually
./test-webhook.sh $(cat /etc/anyloader/webhook.conf | grep WEBHOOK_SECRET | cut -d= -f2)
```

### "Services not updated"

```bash
# Check instances status
anyloader-manage status

# View logs
anyloader-manage logs all

# Force manual update
anyloader-manage update
```

### "GitHub webhook keeps failing"

```bash
# Go to repo Settings → Webhooks → Click your webhook
# Check the "Recent Deliveries" tab
# Click on failed delivery to see error message
# Fix accordingly (secret mismatch, network, etc)
```

---

## 📞 Useful Commands

On your **Windows** machine:
```bash
git push origin main      # Trigger auto-deploy
git log --oneline         # Check commit history
git status                # See what changed
```

On your **Linux** server:
```bash
anyloader-manage status   # Check if services are running
anyloader-manage logs     # View live logs
anyloader-manage update   # Manual update if needed
journalctl -u webhook-handler -f  # Watch webhook handler
```

---

## 🔄 Update Flow

```
Windows: git push origin main
   ↓
GitHub: Receives code push
   ↓
GitHub: Sends webhook POST to your server
   ↓
Linux: Webhook handler receives notification
   ↓
Linux: git pull origin main
   ↓
Linux: pip install -r requirements.txt
   ↓
Linux: systemctl restart anyloader@local anyloader@server
   ↓
Users: Seamless, no downtime!
```

---

## 🎓 Learning Resources

- **Full Deployment Guide**: [DEPLOYMENT.md](DEPLOYMENT.md)
- **Quick Reference**: [DEPLOYMENT_QUICK_START.md](DEPLOYMENT_QUICK_START.md)
- **File Descriptions**: [DEPLOYMENT_FILES.md](DEPLOYMENT_FILES.md)

---

## ✅ Quick Checklist

- [ ] **Windows**: Clone repo, develop locally
- [ ] **Linux Setup**: `sudo bash setup-server.sh`
- [ ] **GitHub Webhook**: Configure in repo settings
- [ ] **Verify**: `curl http://localhost:5000/api/info` (on server)
- [ ] **Test**: `git push origin main` and watch logs
- [ ] **Monitor**: `anyloader-manage logs all` (on server)

---

## 🚀 You're All Set!

No more `screen` sessions or manual restarts!

**From now on:**
1. Develop on Windows
2. Push to GitHub
3. Linux server auto-updates and restarts

Completely hands-off after initial setup. 🎉

