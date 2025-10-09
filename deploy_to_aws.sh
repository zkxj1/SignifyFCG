#!/bin/bash
# Deploy Signify FCG to AWS
# Syncs code and restarts services

set -e  # Exit on error

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
AWS_HOST="ubuntu@3.16.173.92"
SSH_KEY="SignifyFCG.pem"
REMOTE_PATH="/home/ubuntu/signify_fcg"

# Get script directory
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
cd "$SCRIPT_DIR"

echo -e "${BLUE}=========================================${NC}"
echo -e "${BLUE}   Signify FCG Deployment to AWS${NC}"
echo -e "${BLUE}   Version: 1.3.0 (Rate Limiting)${NC}"
echo -e "${BLUE}=========================================${NC}"
echo ""

# Check if SSH key exists
if [ ! -f "$SSH_KEY" ]; then
    echo -e "${RED}❌ Error: SSH key $SSH_KEY not found${NC}"
    echo "   Current directory: $(pwd)"
    exit 1
fi

# Test SSH connection
echo -e "${BLUE}Step 1: Testing AWS connection...${NC}"
if ! ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no -o ConnectTimeout=5 "$AWS_HOST" "echo '✅ Connection successful'" 2>/dev/null; then
    echo -e "${RED}❌ Error: Cannot connect to AWS server${NC}"
    exit 1
fi
echo ""

# Create backup on remote server
echo -e "${BLUE}Step 2: Creating backup on AWS...${NC}"
ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no "$AWS_HOST" bash << 'ENDSSH'
cd /home/ubuntu
BACKUP_NAME="signify_fcg_backup_$(date +%Y%m%d_%H%M%S)"
if [ -d signify_fcg ]; then
    echo "  Creating backup: $BACKUP_NAME"
    cp -r signify_fcg "$BACKUP_NAME"
    echo "  ✅ Backup created"
else
    echo "  ℹ️  No existing installation found"
fi
ENDSSH
echo ""

# Sync files to AWS
echo -e "${BLUE}Step 3: Syncing code to AWS...${NC}"
echo "  Uploading files..."

# Exclude unnecessary files
rsync -avz --progress \
    -e "ssh -i $SSH_KEY -o StrictHostKeyChecking=no" \
    --exclude '.git' \
    --exclude '.env' \
    --exclude '__pycache__' \
    --exclude '*.pyc' \
    --exclude 'venv' \
    --exclude '.DS_Store' \
    --exclude 'archive' \
    --exclude '*.log' \
    --exclude 'test_*.py' \
    --exclude 'verify_*.py' \
    ./ "$AWS_HOST:$REMOTE_PATH/"

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ Code synced successfully${NC}"
else
    echo -e "${RED}❌ Failed to sync code${NC}"
    exit 1
fi
echo ""

# Make scripts executable
echo -e "${BLUE}Step 4: Setting permissions...${NC}"
ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no "$AWS_HOST" bash << 'ENDSSH'
cd /home/ubuntu/signify_fcg
chmod +x *.sh
chmod +x services/*.py
chmod +x *.py
echo "  ✅ Permissions set"
ENDSSH
echo ""

# Install dependencies and restart services
echo -e "${BLUE}Step 5: Installing dependencies and restarting services...${NC}"
ssh -i "$SSH_KEY" -o StrictHostKeyChecking=no "$AWS_HOST" bash << 'ENDSSH'
cd /home/ubuntu/signify_fcg

# Colors for remote output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# Activate virtual environment
if [ -d "venv" ]; then
    source venv/bin/activate
    echo -e "${YELLOW}  Installing/updating dependencies...${NC}"
    pip install -r requirements.txt -q
    echo -e "${GREEN}  ✅ Dependencies updated${NC}"
else
    echo -e "${RED}  ❌ Virtual environment not found${NC}"
    exit 1
fi

echo ""
echo -e "${YELLOW}  Restarting services...${NC}"

# Restart X Mention Bot (the one with rate limiting)
if sudo systemctl list-units --full --all | grep -q "signify-fcg-xbot"; then
    echo "    • Restarting X Mention Bot..."
    sudo systemctl restart signify-fcg-xbot
else
    echo "    • X Mention Bot service not found"
fi

# Restart FCG Gemini
if sudo systemctl list-units --full --all | grep -q "signify-fcg-gemini"; then
    echo "    • Restarting FCG Gemini..."
    sudo systemctl restart signify-fcg-gemini
else
    echo "    • FCG Gemini service not found"
fi

# Wait for services to start
sleep 5

echo ""
echo -e "${YELLOW}  Checking service status...${NC}"

# Check X Bot
if sudo systemctl is-active --quiet signify-fcg-xbot; then
    echo -e "    ${GREEN}✅ X Mention Bot: Running${NC}"
    sudo journalctl -u signify-fcg-xbot -n 3 --no-pager | tail -1
else
    echo -e "    ${RED}❌ X Mention Bot: Not running${NC}"
fi

# Check Gemini
if sudo systemctl is-active --quiet signify-fcg-gemini; then
    echo -e "    ${GREEN}✅ FCG Gemini: Running${NC}"
    sudo journalctl -u signify-fcg-gemini -n 3 --no-pager | tail -1
else
    echo -e "    ${RED}❌ FCG Gemini: Not running${NC}"
fi

ENDSSH

EXIT_CODE=$?
echo ""

if [ $EXIT_CODE -eq 0 ]; then
    echo -e "${GREEN}=========================================${NC}"
    echo -e "${GREEN}✅ Deployment Successful!${NC}"
    echo -e "${GREEN}=========================================${NC}"
    echo ""
    echo "Version 1.3.0 Features:"
    echo "  • Rate limiting: 10 mentions per user per day"
    echo "  • Automatic rate limit responses"
    echo "  • MongoDB tracking in user_rate_limits collection"
    echo ""
    echo "Services Updated:"
    echo "  • X Mention Bot (with rate limiting)"
    echo "  • FCG Gemini"
    echo ""
    echo "Useful Commands:"
    echo "  • View X Bot logs: ssh -i $SSH_KEY $AWS_HOST 'sudo journalctl -u signify-fcg-xbot -f'"
    echo "  • Check status: ssh -i $SSH_KEY $AWS_HOST 'sudo systemctl status signify-fcg-xbot'"
    echo "  • View rate limits: ssh -i $SSH_KEY $AWS_HOST 'cd $REMOTE_PATH && source venv/bin/activate && python3 verify_rate_limiting.py'"
    echo ""
else
    echo -e "${RED}=========================================${NC}"
    echo -e "${RED}❌ Deployment Failed${NC}"
    echo -e "${RED}=========================================${NC}"
    echo ""
    echo "Check the output above for errors."
    echo "Backup is available on server as: signify_fcg_backup_*"
    exit $EXIT_CODE
fi
