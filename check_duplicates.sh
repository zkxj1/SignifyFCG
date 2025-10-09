#!/bin/bash

echo "========================================"
echo "SIGNIFY FCG DUPLICATE PROCESS CHECK"
echo "========================================"
echo ""

# Check X Bot instances
XBOT_COUNT=$(ps aux | grep '[r]un_x_mention_bot.py' | wc -l)
echo "X Bot instances running: $XBOT_COUNT"
if [ $XBOT_COUNT -gt 1 ]; then
    echo "❌ WARNING: Multiple X Bot instances detected!"
    ps aux | grep '[r]un_x_mention_bot'
elif [ $XBOT_COUNT -eq 0 ]; then
    echo "⚠️ WARNING: No X Bot instances running!"
else
    echo "✅ OK: Only 1 X Bot instance"
fi
echo ""

# Check Gemini service instances
GEMINI_COUNT=$(ps aux | grep '[f]cg_gemini_service.py' | wc -l)
echo "Gemini service instances running: $GEMINI_COUNT"
if [ $GEMINI_COUNT -gt 1 ]; then
    echo "❌ WARNING: Multiple Gemini service instances detected!"
    ps aux | grep '[f]cg_gemini_service'
elif [ $GEMINI_COUNT -eq 0 ]; then
    echo "⚠️ WARNING: No Gemini service instances running!"
else
    echo "✅ OK: Only 1 Gemini service instance"
fi
echo ""

# Check systemd service status
echo "Systemd service status:"
GEMINI_STATUS=$(systemctl is-active signify-fcg-gemini.service)
XBOT_STATUS=$(systemctl is-active signify-fcg-xbot.service)
echo "  Gemini: $GEMINI_STATUS"
echo "  X Bot: $XBOT_STATUS"
echo ""

# Show PIDs of running services
echo "Current PIDs:"
ps aux | grep -E '[r]un_x_mention_bot|[f]cg_gemini_service' | awk '{print "  PID", $2":", $11, $12, $13}'
