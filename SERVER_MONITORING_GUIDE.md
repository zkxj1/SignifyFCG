# Server Monitoring Guide - Signify FCG

## 🔍 How Did We Get 3 Instances?

### What Happened

**The duplicate instances were started manually on Oct 8:**

```bash
# Someone likely ran these commands manually:
cd /home/ubuntu/signify_fcg
python run_x_mention_bot.py &              # Started PID 74911
source venv/bin/activate && python run_x_mention_bot.py  # Started PID 76577
```

**These processes:**
- Were started BEFORE systemd services were configured
- Ran in the background (`&` detaches them)
- Were NEVER killed when systemd services were created
- Continued running alongside the systemd service
- Resulted in 3x the expected API calls

### Why This Is Dangerous

1. **Resource Waste**: Multiple instances consuming memory, CPU, API quota
2. **Rate Limiting**: Each instance makes API calls → exceeds limits
3. **Database Conflicts**: Multiple processes writing to same collection
4. **Hidden Processes**: Running in background without visibility
5. **Zombie Processes**: Persist after SSH disconnection

---

## 📊 How to Monitor Your Server

### 1. Check All Running Python Processes

```bash
# Show all Python processes with start times
ps -eo pid,lstart,cmd | grep python | grep -v grep

# More detailed view
ps aux | grep python | grep -v grep
```

**Expected Output (Correct State):**
```
89714 Oct  9 03:05 /home/ubuntu/signify_fcg/venv/bin/python /home/ubuntu/signify_fcg/services/fcg_gemini_service.py
89721 Oct  9 03:05 /home/ubuntu/signify_fcg/venv/bin/python3 /home/ubuntu/signify_fcg/run_x_mention_bot.py
```

**Bad Output (Multiple Instances):**
```
74911 Oct  8 15:44 python run_x_mention_bot.py    # OLD INSTANCE ❌
76577 Oct  8 18:22 python run_x_mention_bot.py    # OLD INSTANCE ❌
89721 Oct  9 03:05 python3 run_x_mention_bot.py   # SYSTEMD SERVICE ✅
```

---

### 2. Check Systemd Services

```bash
# Check status of both FCG services
sudo systemctl status signify-fcg-gemini.service
sudo systemctl status signify-fcg-xbot.service

# Quick status check
sudo systemctl is-active signify-fcg-gemini.service
sudo systemctl is-active signify-fcg-xbot.service

# List all enabled services
systemctl list-units --type=service --state=running | grep signify
```

**Expected Output:**
```
● signify-fcg-gemini.service - Signify FCG Gemini Service
   Active: active (running) since Thu 2025-10-09 03:05:04 UTC
   Main PID: 89714

● signify-fcg-xbot.service - Signify FCG X Mention Bot Service
   Active: active (running) since Thu 2025-10-09 03:05:04 UTC
   Main PID: 89721
```

---

### 3. Find Duplicate Processes by Script Name

```bash
# Count X Bot instances
ps aux | grep '[r]un_x_mention_bot.py' | wc -l
# Should return: 1

# Count Gemini service instances
ps aux | grep '[f]cg_gemini_service.py' | wc -l
# Should return: 1

# Show all X Bot processes
ps aux | grep '[r]un_x_mention_bot'

# Show all Gemini processes
ps aux | grep '[f]cg_gemini_service'
```

---

### 4. Check for Background/Orphaned Processes

```bash
# Find processes owned by ubuntu user
ps aux | grep ubuntu | grep python

# Find processes in specific directory
lsof +D /home/ubuntu/signify_fcg | grep python

# Check for processes without controlling terminal (background)
ps -eo pid,tty,cmd | grep python | grep '?'
```

---

### 5. Real-Time Process Monitoring

```bash
# Interactive process viewer (like Task Manager)
htop

# Filter for Python processes in htop:
# Press F4, type "python", Enter

# Watch processes in real-time
watch -n 2 'ps aux | grep python | grep -v grep'

# Monitor systemd services
watch -n 5 'systemctl status signify-fcg-*.service'
```

---

### 6. Check Resource Usage

```bash
# Memory usage by process
ps aux --sort=-%mem | head -20

# CPU usage by process
ps aux --sort=-%cpu | head -20

# Detailed resource usage for specific process
top -p 89714  # Replace with actual PID

# Overall system resources
free -h  # Memory
df -h    # Disk
uptime   # Load average
```

---

## 🚨 Automated Monitoring Scripts

### Script 1: Check for Duplicate Services

Create: `/home/ubuntu/signify_fcg/scripts/check_duplicates.sh`

```bash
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
else
    echo "✅ OK: Only 1 Gemini service instance"
fi
echo ""

# Check systemd service status
echo "Systemd service status:"
systemctl is-active signify-fcg-gemini.service
systemctl is-active signify-fcg-xbot.service
echo ""

# Show PIDs of running services
echo "Current PIDs:"
ps aux | grep -E '[r]un_x_mention_bot|[f]cg_gemini_service' | awk '{print $2, $11, $12, $13}'
```

**Usage:**
```bash
chmod +x /home/ubuntu/signify_fcg/scripts/check_duplicates.sh
/home/ubuntu/signify_fcg/scripts/check_duplicates.sh
```

---

### Script 2: Kill Duplicate Processes (Safe)

Create: `/home/ubuntu/signify_fcg/scripts/kill_duplicates.sh`

```bash
#!/bin/bash

echo "========================================"
echo "KILL DUPLICATE PROCESSES (Keep Systemd)"
echo "========================================"
echo ""

# Get systemd service PIDs
GEMINI_PID=$(systemctl show -p MainPID signify-fcg-gemini.service | cut -d= -f2)
XBOT_PID=$(systemctl show -p MainPID signify-fcg-xbot.service | cut -d= -f2)

echo "Systemd service PIDs (will KEEP these):"
echo "  Gemini: $GEMINI_PID"
echo "  X Bot: $XBOT_PID"
echo ""

# Find all X Bot processes
echo "Finding X Bot processes..."
ps aux | grep '[r]un_x_mention_bot.py' | while read line; do
    PID=$(echo $line | awk '{print $2}')
    if [ "$PID" != "$XBOT_PID" ]; then
        echo "  ❌ Killing duplicate X Bot: PID $PID"
        sudo kill -9 $PID
    else
        echo "  ✅ Keeping systemd X Bot: PID $PID"
    fi
done

# Find all Gemini processes
echo ""
echo "Finding Gemini service processes..."
ps aux | grep '[f]cg_gemini_service.py' | while read line; do
    PID=$(echo $line | awk '{print $2}')
    if [ "$PID" != "$GEMINI_PID" ]; then
        echo "  ❌ Killing duplicate Gemini: PID $PID"
        sudo kill -9 $PID
    else
        echo "  ✅ Keeping systemd Gemini: PID $PID"
    fi
done

echo ""
echo "Cleanup complete!"
```

**Usage:**
```bash
chmod +x /home/ubuntu/signify_fcg/scripts/kill_duplicates.sh
sudo /home/ubuntu/signify_fcg/scripts/kill_duplicates.sh
```

---

### Script 3: Service Health Check

Create: `/home/ubuntu/signify_fcg/scripts/health_check.sh`

```bash
#!/bin/bash

echo "========================================"
echo "SIGNIFY FCG HEALTH CHECK"
echo "========================================"
echo ""

# Check service status
echo "1. Systemd Services:"
sudo systemctl is-active signify-fcg-gemini.service --quiet && echo "  ✅ Gemini: Running" || echo "  ❌ Gemini: Stopped"
sudo systemctl is-active signify-fcg-xbot.service --quiet && echo "  ✅ X Bot: Running" || echo "  ❌ X Bot: Stopped"
echo ""

# Check for duplicates
echo "2. Duplicate Process Check:"
XBOT_COUNT=$(ps aux | grep '[r]un_x_mention_bot.py' | wc -l)
GEMINI_COUNT=$(ps aux | grep '[f]cg_gemini_service.py' | wc -l)
[ $XBOT_COUNT -eq 1 ] && echo "  ✅ X Bot: 1 instance" || echo "  ❌ X Bot: $XBOT_COUNT instances"
[ $GEMINI_COUNT -eq 1 ] && echo "  ✅ Gemini: 1 instance" || echo "  ❌ Gemini: $GEMINI_COUNT instances"
echo ""

# Check MongoDB connection
echo "3. MongoDB Connection:"
python3 /home/ubuntu/signify_fcg/check_recent_processing.py 2>&1 | grep -q "Total documents" && echo "  ✅ MongoDB: Connected" || echo "  ❌ MongoDB: Connection failed"
echo ""

# Check resource usage
echo "4. Resource Usage:"
FREE_MEM=$(free -m | awk 'NR==2{printf "  Memory: %.1f%% used\n", $3*100/$2 }')
echo "$FREE_MEM"
CPU_LOAD=$(uptime | awk -F'load average:' '{print $2}' | awk '{print "  CPU Load: "$1}')
echo "$CPU_LOAD"
echo ""

# Check recent errors in logs
echo "5. Recent Errors (last 10 minutes):"
ERROR_COUNT=$(sudo journalctl -u signify-fcg-*.service --since '10 minutes ago' | grep -i error | wc -l)
if [ $ERROR_COUNT -eq 0 ]; then
    echo "  ✅ No errors found"
else
    echo "  ⚠️ $ERROR_COUNT errors found"
fi
```

**Usage:**
```bash
chmod +x /home/ubuntu/signify_fcg/scripts/health_check.sh
/home/ubuntu/signify_fcg/scripts/health_check.sh
```

---

## 🔧 Preventive Measures

### 1. Update Systemd Services to Kill Old Processes

Add to both systemd service files:

**File:** `/etc/systemd/system/signify-fcg-xbot.service`

```ini
[Service]
Type=simple
WorkingDirectory=/home/ubuntu/signify_fcg
Environment="PATH=/home/ubuntu/signify_fcg/venv/bin:/usr/bin:/bin"
# Kill any existing processes before starting
ExecStartPre=/bin/bash -c 'pkill -f "run_x_mention_bot.py" || true'
ExecStart=/home/ubuntu/signify_fcg/venv/bin/python3 /home/ubuntu/signify_fcg/run_x_mention_bot.py
Restart=always
```

**File:** `/etc/systemd/system/signify-fcg-gemini.service`

```ini
[Service]
Type=simple
WorkingDirectory=/home/ubuntu/signify_fcg
Environment="PATH=/home/ubuntu/signify_fcg/venv/bin:/usr/bin:/bin"
# Kill any existing processes before starting
ExecStartPre=/bin/bash -c 'pkill -f "fcg_gemini_service.py" || true'
ExecStart=/home/ubuntu/signify_fcg/venv/bin/python /home/ubuntu/signify_fcg/services/fcg_gemini_service.py
Restart=always
```

**Apply changes:**
```bash
sudo systemctl daemon-reload
sudo systemctl restart signify-fcg-gemini.service
sudo systemctl restart signify-fcg-xbot.service
```

---

### 2. Create Cron Job for Monitoring

Add to crontab:

```bash
# Edit crontab
crontab -e

# Add this line (check every 10 minutes)
*/10 * * * * /home/ubuntu/signify_fcg/scripts/check_duplicates.sh >> /home/ubuntu/signify_fcg/logs/duplicate_check.log 2>&1
```

---

### 3. Set Up Alerts (Optional)

Create: `/home/ubuntu/signify_fcg/scripts/alert_duplicates.sh`

```bash
#!/bin/bash

# Check for duplicates
XBOT_COUNT=$(ps aux | grep '[r]un_x_mention_bot.py' | wc -l)
GEMINI_COUNT=$(ps aux | grep '[f]cg_gemini_service.py' | wc -l)

# Send alert if duplicates found
if [ $XBOT_COUNT -gt 1 ] || [ $GEMINI_COUNT -gt 1 ]; then
    # Log to file
    echo "[$(date)] ALERT: Duplicate processes detected. X Bot: $XBOT_COUNT, Gemini: $GEMINI_COUNT" >> /home/ubuntu/signify_fcg/logs/alerts.log

    # Automatically kill duplicates
    /home/ubuntu/signify_fcg/scripts/kill_duplicates.sh
fi
```

---

## 📋 Daily Monitoring Checklist

**Run these commands daily:**

```bash
# 1. Quick health check
/home/ubuntu/signify_fcg/scripts/health_check.sh

# 2. Check for duplicates
/home/ubuntu/signify_fcg/scripts/check_duplicates.sh

# 3. View recent logs
sudo journalctl -u signify-fcg-gemini.service --since '1 hour ago' | tail -50
sudo journalctl -u signify-fcg-xbot.service --since '1 hour ago' | tail -50

# 4. Check database activity
python3 /home/ubuntu/signify_fcg/check_recent_processing.py

# 5. Monitor system resources
htop  # Press q to quit
```

---

## 🚀 Quick Reference Commands

```bash
# Check what's running
ps aux | grep '[p]ython.*signify_fcg'

# Count instances
ps aux | grep '[r]un_x_mention_bot.py' | wc -l
ps aux | grep '[f]cg_gemini_service.py' | wc -l

# Service status
sudo systemctl status signify-fcg-*.service

# Kill all non-systemd Python processes
sudo pkill -f 'run_x_mention_bot.py'
sudo pkill -f 'fcg_gemini_service.py'
# Then restart systemd services
sudo systemctl restart signify-fcg-xbot.service
sudo systemctl restart signify-fcg-gemini.service

# View logs in real-time
sudo journalctl -u signify-fcg-xbot.service -f
sudo journalctl -u signify-fcg-gemini.service -f

# Check resource usage
htop
free -h
df -h
```

---

## ✅ Best Practices

1. **ALWAYS use systemd** to manage services (never run manually)
2. **Check for duplicates** before starting services
3. **Monitor regularly** using health check scripts
4. **Review logs** for errors and warnings
5. **Set up alerts** for duplicate processes
6. **Use cron jobs** for automated monitoring
7. **Document changes** when modifying services

---

**The duplicate instances likely came from manual testing on Oct 8 that were never cleaned up. Following this monitoring guide will prevent this issue in the future.**
