#!/usr/bin/env python3
"""
GitHub Webhook Handler for AnyLoader Auto-Updates

Listens for GitHub push events and automatically:
1. Pulls the latest code
2. Installs/updates dependencies
3. Restarts AnyLoader instances

Usage:
    python webhook-handler.py --port 5555 --secret your-github-webhook-secret

Setup on GitHub:
    1. Go to repo Settings → Webhooks
    2. Add webhook: https://your-server.com/webhook
    3. Content type: application/json
    4. Events: push to main branch only
    5. Secret: [use the --secret value]
"""

import os
import sys
import json
import hmac
import hashlib
import subprocess
import logging
from pathlib import Path
from datetime import datetime
from flask import Flask, request, jsonify
import threading

# Configuration
APP_DIR = Path("/opt/anyloader")
REPO_URL = "https://github.com/N30Z/AnyLoader.git"
INSTANCES = ["anyloader@local", "anyloader@server"]
LOG_FILE = Path("/var/log/anyloader-webhook.log")

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout),
    ],
)
logger = logging.getLogger(__name__)

app = Flask(__name__)


def verify_github_signature(payload_body, signature_header, secret):
    """Verify GitHub webhook signature."""
    if not signature_header:
        return False

    hash_algorithm, hash_value = signature_header.split("=", 1)
    if hash_algorithm != "sha256":
        return False

    expected_hash = hmac.new(
        secret.encode(), payload_body, hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(hash_value, expected_hash)


def run_command(cmd, cwd=None, check=True):
    """Run a shell command and return output."""
    logger.info(f"Running: {' '.join(cmd)}")
    result = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, check=False
    )

    if result.stdout:
        logger.info(f"stdout: {result.stdout}")
    if result.stderr:
        logger.warning(f"stderr: {result.stderr}")

    if check and result.returncode != 0:
        raise RuntimeError(f"Command failed with exit code {result.returncode}")

    return result


def update_app():
    """Pull latest code and update dependencies."""
    try:
        logger.info("=" * 60)
        logger.info("Starting AnyLoader update...")
        logger.info("=" * 60)

        # Pull latest code
        logger.info("Pulling latest changes from GitHub...")
        run_command(["git", "pull", "origin", "main"], cwd=APP_DIR)

        # Update Python dependencies
        logger.info("Installing/updating Python dependencies...")
        venv_python = APP_DIR / ".venv" / "bin" / "python"
        run_command([str(venv_python), "-m", "pip", "install", "-r", "requirements.txt"], cwd=APP_DIR)

        logger.info("✅ Update completed successfully")
        return True

    except Exception as e:
        logger.error(f"❌ Update failed: {e}")
        return False


def restart_instances():
    """Restart all AnyLoader systemd instances."""
    try:
        logger.info("Restarting AnyLoader instances...")

        for instance in INSTANCES:
            logger.info(f"  Restarting {instance}...")
            run_command(["systemctl", "restart", instance])
            logger.info(f"  ✅ {instance} restarted")

        logger.info("✅ All instances restarted successfully")
        return True

    except Exception as e:
        logger.error(f"❌ Restart failed: {e}")
        return False


def handle_update():
    """Update and restart in a background thread."""
    thread = threading.Thread(target=lambda: update_app() and restart_instances())
    thread.daemon = True
    thread.start()


@app.route("/webhook", methods=["POST"])
def webhook():
    """GitHub webhook endpoint."""
    signature = request.headers.get("X-Hub-Signature-256")
    payload_body = request.get_data()

    # Verify signature
    if not verify_github_signature(payload_body, signature, app.config["WEBHOOK_SECRET"]):
        logger.warning("❌ Invalid webhook signature")
        return jsonify({"error": "Invalid signature"}), 401

    # Parse payload
    try:
        data = json.loads(payload_body)
    except json.JSONDecodeError:
        logger.warning("❌ Invalid JSON payload")
        return jsonify({"error": "Invalid JSON"}), 400

    # Check if it's a push to main
    if data.get("ref") != "refs/heads/main":
        logger.info(f"Ignoring push to {data.get('ref')}")
        return jsonify({"message": "Not a main branch push"}), 200

    # Check if there are commits
    if not data.get("commits"):
        logger.info("Ignoring push with no commits")
        return jsonify({"message": "No commits"}), 200

    # Extract info
    repo_name = data.get("repository", {}).get("name", "unknown")
    pusher = data.get("pusher", {}).get("name", "unknown")
    num_commits = len(data.get("commits", []))

    logger.info(f"📦 Webhook received from {repo_name}")
    logger.info(f"   Pusher: {pusher}")
    logger.info(f"   Commits: {num_commits}")

    # Trigger update in background
    handle_update()

    return jsonify({"message": "Update triggered"}), 200


@app.route("/health", methods=["GET"])
def health():
    """Health check endpoint."""
    return jsonify({"status": "ok", "timestamp": datetime.now().isoformat()}), 200


@app.route("/status", methods=["GET"])
def status():
    """Get status of AnyLoader instances."""
    instances_status = {}

    for instance in INSTANCES:
        result = run_command(
            ["systemctl", "is-active", instance],
            check=False,
        )
        instances_status[instance] = {
            "active": result.returncode == 0,
            "status": result.stdout.strip(),
        }

    return jsonify({"instances": instances_status}), 200


def main():
    import argparse

    parser = argparse.ArgumentParser(description="GitHub Webhook Handler for AnyLoader")
    parser.add_argument("--port", type=int, default=5555, help="Port to listen on")
    parser.add_argument("--secret", required=True, help="GitHub webhook secret")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")

    args = parser.parse_args()

    app.config["WEBHOOK_SECRET"] = args.secret

    logger.info("=" * 60)
    logger.info("🚀 AnyLoader Webhook Handler starting")
    logger.info(f"   Listening on {args.host}:{args.port}")
    logger.info(f"   Webhook endpoint: /webhook")
    logger.info(f"   Health check: /health")
    logger.info(f"   Status endpoint: /status")
    logger.info("=" * 60)

    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
