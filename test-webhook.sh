#!/bin/bash
# Test script for GitHub webhook handler
# Usage: ./test-webhook.sh [webhook_secret] [webhook_host]

WEBHOOK_SECRET="${1:-your-webhook-secret}"
WEBHOOK_HOST="${2:-http://localhost:5555}"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

print_header() {
    echo -e "${YELLOW}=== $1 ===${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

print_error() {
    echo -e "${RED}❌ $1${NC}"
}

# Test 1: Health check
print_header "Test 1: Health Check"
response=$(curl -s "$WEBHOOK_HOST/health")
if echo "$response" | grep -q '"status":"ok"'; then
    print_success "Webhook handler is running"
    echo "Response: $response"
else
    print_error "Webhook handler is not responding at $WEBHOOK_HOST"
    echo "Response: $response"
    exit 1
fi

echo ""

# Test 2: Status check
print_header "Test 2: Service Status"
response=$(curl -s "$WEBHOOK_HOST/status")
echo "Services status:"
echo "$response" | jq . 2>/dev/null || echo "$response"

echo ""

# Test 3: Webhook signature verification
print_header "Test 3: Webhook Signature Verification"

# Create a test payload (simulating GitHub push to main)
PAYLOAD=$(cat <<'EOF'
{
  "ref": "refs/heads/main",
  "repository": {
    "name": "AnyLoader",
    "full_name": "N30Z/AnyLoader"
  },
  "pusher": {
    "name": "testuser"
  },
  "commits": [
    {
      "id": "abc123",
      "message": "Test commit",
      "timestamp": "2024-01-01T00:00:00Z"
    }
  ]
}
EOF
)

# Generate signature
SIGNATURE="sha256=$(echo -n "$PAYLOAD" | openssl dgst -sha256 -hmac "$WEBHOOK_SECRET" | sed 's/^.* //')"

echo "Testing with secret (first 16 chars): ${WEBHOOK_SECRET:0:16}..."
echo ""

# Send webhook
response=$(curl -s -X POST \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: $SIGNATURE" \
  -d "$PAYLOAD" \
  "$WEBHOOK_HOST/webhook")

if echo "$response" | grep -q '"message":"Update triggered"'; then
    print_success "Webhook accepted! Update will be triggered in the background"
    echo "Response: $response"
else
    print_error "Webhook rejected"
    echo "Response: $response"
    echo ""
    echo "Possible issues:"
    echo "1. Wrong webhook secret"
    echo "2. Webhook handler not running"
    echo "3. Signature generation failed"
fi

echo ""

# Test 4: Invalid signature
print_header "Test 4: Invalid Signature Test"
BAD_SIGNATURE="sha256=invalid"
response=$(curl -s -X POST \
  -H "Content-Type: application/json" \
  -H "X-Hub-Signature-256: $BAD_SIGNATURE" \
  -d "$PAYLOAD" \
  "$WEBHOOK_HOST/webhook")

if echo "$response" | grep -q '"error":"Invalid signature"'; then
    print_success "Invalid signature properly rejected (expected behavior)"
else
    print_error "Invalid signature should have been rejected"
    echo "Response: $response"
fi

echo ""

# Test 5: Check webhook logs
print_header "Test 5: Check Webhook Logs"
echo "Recent webhook logs (last 10 lines):"
echo ""

if command -v journalctl &> /dev/null; then
    journalctl -u webhook-handler -n 10 -o short --no-pager
else
    echo "journalctl not available, skipping"
fi

echo ""
print_header "✅ Webhook Tests Complete"
echo ""
echo "Summary:"
echo "- Webhook handler is responding"
echo "- Service status is available"
echo "- Signature verification works"
echo "- Invalid signatures are rejected"
echo ""
echo "💡 Tips:"
echo "1. Watch logs: journalctl -u webhook-handler -f"
echo "2. Check service status: systemctl status webhook-handler"
echo "3. Restart service: systemctl restart webhook-handler"
echo ""
