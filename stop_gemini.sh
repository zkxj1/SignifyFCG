#!/bin/bash
# Stop FCG Gemini Service
# Stops the Gemini fact-checking service on AWS production server

set -e

# Configuration
SSH_KEY="SignifyFCG.pem"
AWS_HOST="ubuntu@3.16.173.92"

echo "============================================"
echo "STOPPING FCG GEMINI SERVICE (AWS)"
echo "============================================"

# Stop the service on AWS
echo ""
echo "Stopping Gemini service on AWS..."
ssh -i "$SSH_KEY" "$AWS_HOST" 'pkill -f fcg_gemini_service' 2>/dev/null || echo "Process not running"

# Wait a moment
sleep 2

# Verify it's stopped
echo ""
echo "Verifying service stopped..."
if ssh -i "$SSH_KEY" "$AWS_HOST" 'ps aux | grep fcg_gemini_service | grep -v grep' 2>/dev/null; then
    echo "⚠️  WARNING: Gemini service process still running!"
    exit 1
else
    echo "✅ Gemini service stopped successfully"
fi

echo ""
echo "============================================"
echo "GEMINI SERVICE STOPPED ON AWS"
echo "============================================"
