#!/bin/bash
# FCG Deployment Script
# Automates deployment of FCG_GEMINI service

set -e  # Exit on error

echo "========================================="
echo "     Signify FCG Deployment Script      "
echo "========================================="

# Configuration
SERVICE_NAME="signify-fcg-gemini"
PROJECT_DIR="/home/ubuntu/signify_fcg"
VENV_DIR="$PROJECT_DIR/venv"
SERVICE_FILE="/etc/systemd/system/${SERVICE_NAME}.service"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Functions
print_status() {
    echo -e "${GREEN}[✓]${NC} $1"
}

print_error() {
    echo -e "${RED}[✗]${NC} $1"
    exit 1
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

# Check if running as ubuntu user
if [ "$USER" != "ubuntu" ]; then
    print_warning "Not running as ubuntu user. Some operations may fail."
fi

# Step 1: Update system packages
echo ""
echo "Step 1: Updating system packages..."
sudo apt-get update -qq
sudo apt-get install -y python3.11 python3.11-venv python3-pip -qq
print_status "System packages updated"

# Step 2: Create project directory if it doesn't exist
echo ""
echo "Step 2: Setting up project directory..."
if [ ! -d "$PROJECT_DIR" ]; then
    sudo mkdir -p "$PROJECT_DIR"
    sudo chown ubuntu:ubuntu "$PROJECT_DIR"
    print_status "Created project directory: $PROJECT_DIR"
else
    print_status "Project directory exists: $PROJECT_DIR"
fi

# Step 3: Create Python virtual environment
echo ""
echo "Step 3: Setting up Python virtual environment..."
cd "$PROJECT_DIR"

if [ ! -d "$VENV_DIR" ]; then
    python3.11 -m venv "$VENV_DIR"
    print_status "Created virtual environment"
else
    print_status "Virtual environment exists"
fi

# Activate virtual environment
source "$VENV_DIR/bin/activate"

# Step 4: Install Python dependencies
echo ""
echo "Step 4: Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
print_status "Python dependencies installed"

# Step 5: Check for .env file
echo ""
echo "Step 5: Checking configuration..."
if [ ! -f "$PROJECT_DIR/config/.env" ]; then
    if [ -f "$PROJECT_DIR/config/.env.example" ]; then
        cp "$PROJECT_DIR/config/.env.example" "$PROJECT_DIR/config/.env"
        print_warning "Created .env from .env.example - PLEASE EDIT WITH YOUR API KEYS!"
    else
        print_error ".env file not found! Please create config/.env with your API keys"
    fi
else
    print_status "Configuration file exists"
fi

# Step 6: Test MongoDB connection
echo ""
echo "Step 6: Testing MongoDB connection..."
python3 -c "
from pymongo import MongoClient
import os
from dotenv import load_dotenv
load_dotenv('config/.env')
try:
    client = MongoClient(os.getenv('MONGODB_URI'), serverSelectionTimeoutMS=5000)
    client.server_info()
    print('MongoDB connection successful')
except Exception as e:
    print(f'MongoDB connection failed: {e}')
    exit(1)
" || print_error "MongoDB connection failed"
print_status "MongoDB connection verified"

# Step 7: Test Gemini API key
echo ""
echo "Step 7: Testing Gemini API key..."
python3 -c "
import os
from dotenv import load_dotenv
load_dotenv('config/.env')
if os.getenv('GEMINI_API_KEY'):
    print('Gemini API key found')
else:
    print('Gemini API key not found!')
    exit(1)
" || print_error "Gemini API key not configured"
print_status "Gemini API key verified"

# Step 8: Install systemd service
echo ""
echo "Step 8: Installing systemd service..."
if [ -f "$PROJECT_DIR/config/${SERVICE_NAME}.service" ]; then
    sudo cp "$PROJECT_DIR/config/${SERVICE_NAME}.service" "$SERVICE_FILE"
    sudo systemctl daemon-reload
    print_status "Systemd service installed"
else
    print_warning "Service file not found, skipping systemd setup"
fi

# Step 9: Start service
echo ""
echo "Step 9: Starting FCG service..."
if [ -f "$SERVICE_FILE" ]; then
    sudo systemctl enable "$SERVICE_NAME"
    sudo systemctl restart "$SERVICE_NAME"
    sleep 3

    if systemctl is-active --quiet "$SERVICE_NAME"; then
        print_status "FCG service started successfully"
    else
        print_error "Failed to start FCG service"
    fi
else
    print_warning "Starting service manually..."
    nohup python3 "$PROJECT_DIR/services/fcg_gemini_service.py" > "$PROJECT_DIR/fcg.log" 2>&1 &
    print_status "FCG service started in background"
fi

# Step 10: Display status
echo ""
echo "========================================="
echo "       Deployment Complete!              "
echo "========================================="
echo ""
echo "Service Status:"
if [ -f "$SERVICE_FILE" ]; then
    sudo systemctl status "$SERVICE_NAME" --no-pager | head -n 10
else
    ps aux | grep fcg_gemini | grep -v grep
fi

echo ""
echo "Useful Commands:"
echo "  View logs:    sudo journalctl -u $SERVICE_NAME -f"
echo "  Stop service: sudo systemctl stop $SERVICE_NAME"
echo "  Start service: sudo systemctl start $SERVICE_NAME"
echo "  Check status: sudo systemctl status $SERVICE_NAME"
echo ""
echo "MongoDB: Check collection at signify_fcg_pipeline"
echo ""

# Deactivate virtual environment
deactivate

print_status "Deployment completed successfully!"