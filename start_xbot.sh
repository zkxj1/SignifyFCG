#!/bin/bash
# Start FCG X Bot Service
# Starts the X Mention Bot on AWS production server

set -e

# Configuration
SSH_KEY="SignifyFCG.pem"
AWS_HOST="ubuntu@3.16.173.92"
REMOTE_PATH="/home/ubuntu/signify_fcg"

echo "============================================"
echo "STARTING FCG X BOT SERVICE"
echo "============================================"

# Check if already running
echo ""
echo "Checking if X Bot is already running..."
if ssh -i "$SSH_KEY" "$AWS_HOST" 'ps aux | grep run_x_mention_bot | grep -v grep' 2>/dev/null; then
    echo "⚠️  X Bot is already running!"
    echo ""
    read -p "Do you want to restart it? (y/n): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        echo "Stopping existing process..."
        ssh -i "$SSH_KEY" "$AWS_HOST" 'pkill -f run_x_mention_bot' 2>/dev/null || true
        sleep 2
    else
        echo "Keeping existing process running."
        exit 0
    fi
fi

# Start the service
echo ""
echo "Starting X Bot service..."
ssh -i "$SSH_KEY" "$AWS_HOST" \
    "cd $REMOTE_PATH && nohup venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 &"

# Wait for startup
echo "Waiting for service to start..."
sleep 3

# Verify it's running
echo ""
echo "Verifying service started..."
if ssh -i "$SSH_KEY" "$AWS_HOST" 'ps aux | grep run_x_mention_bot | grep -v grep'; then
    echo ""
    echo "✅ X Bot service started successfully"

    # Show recent logs
    echo ""
    echo "Recent logs:"
    echo "----------------------------------------"
    ssh -i "$SSH_KEY" "$AWS_HOST" "tail -20 $REMOTE_PATH/xbot.log"
else
    echo ""
    echo "❌ ERROR: X Bot failed to start"
    echo ""
    echo "Check logs for errors:"
    echo "ssh -i $SSH_KEY $AWS_HOST 'tail -50 $REMOTE_PATH/xbot.log'"
    exit 1
fi

echo ""
echo "============================================"
echo "X BOT STARTED"
echo "============================================"
echo ""
echo "Monitor logs: ssh -i $SSH_KEY $AWS_HOST 'tail -f $REMOTE_PATH/xbot.log'"
