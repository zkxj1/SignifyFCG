#!/bin/bash
# FCG Run All Services Script
# Starts both FCG Gemini and X Bot services

set -e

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
}

print_warning() {
    echo -e "${YELLOW}[!]${NC} $1"
}

# Trap to handle cleanup on exit
cleanup() {
    echo ""
    print_warning "Shutting down services..."

    # Kill both services if they're running
    if [ ! -z "$GEMINI_PID" ]; then
        kill $GEMINI_PID 2>/dev/null || true
        print_status "FCG Gemini stopped"
    fi

    if [ ! -z "$XBOT_PID" ]; then
        kill $XBOT_PID 2>/dev/null || true
        print_status "FCG X Bot stopped"
    fi

    exit 0
}

trap cleanup INT TERM

# Header
echo "========================================="
echo "     Signify FCG Services Manager       "
echo "========================================="
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    print_error "Python 3 is not installed"
    exit 1
fi

# Check environment file
if [ ! -f "config/.env" ]; then
    print_error "config/.env file not found"
    print_warning "Copy config/.env.example to config/.env and configure it"
    exit 1
fi

# Create logs directory if it doesn't exist
mkdir -p logs
print_status "Logs directory ready"

# Check for virtual environment
if [ ! -d "venv" ]; then
    print_warning "Virtual environment not found. Creating..."
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    print_status "Virtual environment created"
else
    source venv/bin/activate
    print_status "Virtual environment activated"
fi

# Parse arguments
if [ "$1" == "gemini" ]; then
    print_status "Starting FCG Gemini only..."
    python3 run_fcg_gemini.py
elif [ "$1" == "xbot" ]; then
    print_status "Starting FCG X Bot only..."
    python3 run_fcg_xbot.py
elif [ "$1" == "test" ]; then
    print_status "Running tests..."
    python3 tests/test_fcg_gemini.py
else
    # Start both services
    print_status "Starting FCG Gemini Service..."
    python3 run_fcg_gemini.py &
    GEMINI_PID=$!

    # Wait a moment for Gemini to initialize
    sleep 3

    # Check if Gemini is still running
    if ! ps -p $GEMINI_PID > /dev/null; then
        print_error "FCG Gemini failed to start"
        exit 1
    fi

    print_status "FCG Gemini running (PID: $GEMINI_PID)"

    print_status "Starting FCG X Bot..."
    python3 run_fcg_xbot.py &
    XBOT_PID=$!

    # Wait a moment for X Bot to initialize
    sleep 2

    # Check if X Bot is still running
    if ! ps -p $XBOT_PID > /dev/null; then
        print_error "FCG X Bot failed to start"
        kill $GEMINI_PID
        exit 1
    fi

    print_status "FCG X Bot running (PID: $XBOT_PID)"

    echo ""
    echo "========================================="
    echo "  All services started successfully!    "
    echo "========================================="
    echo ""
    echo "Health check: http://localhost:8080/health"
    echo "Logs: tail -f logs/*.log"
    echo ""
    echo "Press Ctrl+C to stop all services"
    echo ""

    # Wait for both processes
    wait $GEMINI_PID $XBOT_PID
fi