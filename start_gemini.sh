#!/bin/bash
# Start FCG Gemini Service
# Starts the Gemini fact-checking service on AWS production server

set -e

# Configuration
SSH_KEY="SignifyFCG.pem"
AWS_HOST="ubuntu@3.16.173.92"
REMOTE_PATH="/home/ubuntu/signify_fcg"

echo "============================================"
echo "STARTING FCG GEMINI SERVICE (AWS)"
echo "============================================"

# Check if already running on AWS
echo ""
echo "Checking if Gemini service is already running on AWS..."
if ssh -i "$SSH_KEY" "$AWS_HOST" 'ps aux | grep fcg_gemini_service | grep -v grep' 2>/dev/null; then
    echo "⚠️  Gemini service is already running on AWS!"
    echo ""
    read -p "Do you want to restart it? (y/n): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Stopping existing process..."
        ssh -i "$SSH_KEY" "$AWS_HOST" 'pkill -f fcg_gemini_service' 2>/dev/null || true
        sleep 2
    else
        echo "Keeping existing process running."
        exit 0
    fi
fi

# Start the service on AWS
echo ""
echo "Starting Gemini service on AWS..."
ssh -f -i "$SSH_KEY" "$AWS_HOST" "cd $REMOTE_PATH && venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1"
echo "Service started"

# Wait for startup
echo "Waiting for service to start..."
sleep 3

# Verify it's running
echo ""
echo "Verifying service started..."
if ssh -i "$SSH_KEY" "$AWS_HOST" 'ps aux | grep fcg_gemini_service | grep -v grep'; then
    echo ""
    echo "✅ Gemini service started successfully"

    # Show recent logs
    echo ""
    echo "Recent logs:"
    echo "----------------------------------------"
    ssh -i "$SSH_KEY" "$AWS_HOST" "tail -20 $REMOTE_PATH/gemini_service.log"
else
    echo ""
    echo "❌ ERROR: Gemini service failed to start"
    echo ""
    echo "Check logs for errors:"
    echo "ssh -i $SSH_KEY $AWS_HOST 'tail -50 $REMOTE_PATH/gemini_service.log'"
    exit 1
fi

echo ""
echo "============================================"
echo "GEMINI SERVICE STARTED ON AWS"
echo "============================================"
echo ""
echo "Monitor logs: ssh -i $SSH_KEY $AWS_HOST 'tail -f $REMOTE_PATH/gemini_service.log'"
