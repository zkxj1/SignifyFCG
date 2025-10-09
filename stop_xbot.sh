#!/bin/bash
# Stop FCG X Bot Service
# Stops the X Mention Bot on AWS production server

set -e

# Configuration
SSH_KEY="SignifyFCG.pem"
AWS_HOST="ubuntu@3.16.173.92"

echo "============================================"
echo "STOPPING FCG X BOT SERVICE (AWS)"
echo "============================================"

# Stop the service on AWS
echo ""
echo "Stopping X Bot service on AWS..."
ssh -i "$SSH_KEY" "$AWS_HOST" 'pkill -f run_x_mention_bot' 2>/dev/null || echo "Process not running"

# Wait a moment
sleep 2

# Verify it's stopped
echo ""
echo "Verifying service stopped..."
if ssh -i "$SSH_KEY" "$AWS_HOST" 'ps aux | grep run_x_mention_bot | grep -v grep' 2>/dev/null; then
    echo "⚠️  WARNING: X Bot process still running!"
    exit 1
else
    echo "✅ X Bot service stopped successfully"
fi

echo ""
echo "============================================"
echo "X BOT STOPPED ON AWS"
echo "============================================"
