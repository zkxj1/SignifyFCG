# Signify FCG - Fact Check Group Architecture

## 🚀 Quick Start

FCG (Fact Check Group) is a revolutionary simplification of Signify's fact-checking system, consolidating the entire verification workflow into a single AI-powered service.

### Installation

```bash
# Clone the repository
cd /Users/konstantinjanashvili/Signify/Signify_FCG

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp config/.env.example config/.env
# Edit config/.env with your API keys
```

### Configuration

Edit `config/.env`:
```bash
GEMINI_API_KEY=your_gemini_api_key_here
MONGODB_URI=mongodb+srv://username:password@cluster.mongodb.net/signify_fcg
```

### Run Tests

```bash
python tests/test_fcg_gemini.py
```

### Start Service

```bash
python services/fcg_gemini_service.py
```

## 📂 Project Structure

```
Signify_FCG/
├── services/                  # Core services
│   ├── base_fcg_service.py   # Base class for all FCG services
│   ├── fcg_gemini_service.py # Main FCG_GEMINI implementation
│   └── gemini_prompt_engine.py # Multi-step prompt orchestration
├── models/                    # Data models
│   └── fcg_schemas.py        # MongoDB schemas
├── config/                    # Configuration
│   ├── .env                  # Environment variables
│   └── deployment.yaml       # AWS deployment config
├── tests/                     # Test suite
│   └── test_fcg_gemini.py   # Unit tests
├── docs/                      # Documentation
│   └── FCG_ARCHITECTURE.md   # Architecture documentation
└── requirements.txt          # Python dependencies
```

## 🎯 Key Features

- **Single Service Architecture**: One service replaces 4 agents (AG1-4)
- **Multi-Step AI Verification**: Complete fact-checking in one API call
- **Web Search Grounding**: Real-time information via Google Search
- **60% Cost Reduction**: ~$0.02 per verification vs $0.06-0.08
- **66% Faster**: 15-30 seconds vs 60-90 seconds
- **Simplified MongoDB**: Single collection vs 4 collections
- **Atomic Operations**: Lock-based document claiming prevents race conditions
- **Notifications-Based Collection**: X Bot pulls from notifications timeline (not search)
- **Test Mode**: Isolated testing with specific mentions without publishing
- **One-Command Reset**: Clear pipeline and restart services instantly

### 🚀 Comprehensive Multi-Source Verification (v1.4.0)
- **Text Verification**: Verifies original tweet + mention context + additional information
- **Retweet Chains**: Follows and verifies retweet chains up to 3 levels deep
- **✨ Image Verification (NEW)**: Downloads images and uploads to Gemini for multimodal analysis
  - Extracts text and claims visible in images
  - Performs visual analysis for manipulation detection
  - Uploads images directly to Gemini API for AI-powered verification
- **✨ Video/Audio Verification (Enhanced)**: Downloads videos using yt-dlp and analyzes with Gemini
  - Supports Twitter videos, GIFs, and animated content
  - Extracts visual and audio claims from video content
  - Uploads videos to Gemini for multimodal verification
- **✨ External Link Verification (Fixed)**: Properly resolves t.co shortened URLs
  - Extracts expanded URLs from Twitter API (not t.co shortlinks)
  - Follows actual destination URLs for content extraction
  - Verifies claims from linked articles and websites
- **Core vs Duplicate Claims**: Identifies and verifies unique claims only once
- **Multi-Source Aggregation**: Collects data from mention + original + retweets + media + links
- **Production Mode Control**: Safe default prevents accidental Twitter posting (PRODUCTION_MODE=false)

## 🔧 How It Works

### Basic Flow
1. **X Bot** collects mentions and writes to MongoDB with comprehensive data
2. **FCG_GEMINI** claims documents and processes them:
   - Extracts claims from ALL sources (text, images, videos, links, retweets)
   - Identifies core claims and duplicates
   - Verifies unique claims using web search
   - Assesses credibility and authenticity
   - Formats response
3. **X Bot** publishes the response

All in ONE service, ONE API call, ONE MongoDB collection!

### Verification Scenarios (v1.2.0)

**Scenario 1 - Simple Text Tweet**
- Verification Target: Original tweet text + mention context
- Example: User tweets a claim, someone tags @SignifyNews
- Process: Extract and verify all claims from both tweets

**Scenario 2 - Tweet with Retweets**
- Verification Target: Retweet chain (up to 3 levels) + original + mention
- Example: Tweet A → retweeted by Tweet B → retweeted by Tweet C → @SignifyNews tagged
- Process: Follow chain back to original source, verify the root content

**Scenario 3 - Tweet with Images (v1.4.0 - ENHANCED)**
- Verification Target: Images + original tweet text + mention context
- Example: Tweet contains image with claims visible in the image
- Process:
  1. X Bot detects image presence and extracts image URL from Twitter API
  2. Gemini service downloads image from URL
  3. Image uploaded directly to Gemini API for multimodal analysis
  4. Gemini analyzes image content: extracts visible text, detects manipulation, verifies claims
  5. Response includes image-based verification

**Scenario 4 - Tweet with Video/Audio (v1.4.0 - ENHANCED)**
- Verification Target: Video/audio content + original tweet text + mention context
- Example: Tweet contains video making claims
- Process:
  1. X Bot detects video presence and stores tweet URL
  2. Gemini service downloads video using yt-dlp (universal downloader)
  3. Video uploaded directly to Gemini API for multimodal analysis
  4. Gemini analyzes audiovisual content: extracts speech, on-screen text, visual claims
  5. Detects manipulation, deepfakes, or context misrepresentation
  6. Response includes video-based verification

**Scenario 5 - Tweet with External Links (v1.4.0 - FIXED)**
- Verification Target: Linked content + original tweet text + mention context
- Example: Tweet links to article or website (e.g., https://t.co/xyz123)
- Process:
  1. X Bot extracts `expanded_url` from Twitter API (resolves t.co shortlinks automatically)
  2. Stores actual destination URL (e.g., https://actualwebsite.com/article)
  3. Gemini receives full expanded URL for analysis
  4. Gemini follows link, extracts claims from linked content
  5. Verifies claims and assesses source credibility
- **Fix (v1.4.0)**: Now properly resolves t.co URLs to their actual destinations

**Core vs Duplicate Claims**
- If the same claim appears in multiple sources (e.g., tweet text and image both say "X happened"), it's identified as duplicate
- Only ONE verification is performed for duplicate claims
- Core claims (central to the main message) are prioritized for verification

## 📊 Performance

| Metric | Legacy System | FCG | Improvement |
|--------|--------------|-----|-------------|
| Services | 4 | 1 | 75% reduction |
| Processing Time | 60-90s | 15-30s | 66% faster |
| Cost per Document | $0.06-0.08 | $0.02-0.03 | 60% cheaper |
| Code Complexity | High | Low | Much simpler |

## 🚀 Infrastructure & Deployment

### AWS Production Server

**Server Details:**
- **IP Address**: `3.16.173.92`
- **Hostname**: `ec2-3-16-173-92.us-east-2.compute.amazonaws.com`
- **Region**: US-East-2 (Ohio)
- **Instance Type**: t3.medium
- **OS**: Ubuntu 22.04 LTS
- **User**: `ubuntu`
- **SSH Key**: `SignifyFCG.pem` (located in project root)

**SSH Connection:**
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92
```

**Project Directories:**
- **FCG Project**: `/home/ubuntu/signify_fcg`
- **Virtual Environment**: `/home/ubuntu/signify_fcg/venv`
- **Configuration**: `/home/ubuntu/signify_fcg/config/.env`
- **Logs**: `/home/ubuntu/signify_fcg/*.log`

**Running Services:**

| Service | Description | Systemd Service | Process Name | Script | Log File |
|---------|-------------|-----------------|--------------|--------|----------|
| **X Mention Bot** | Collects mentions from Twitter | `signify-fcg-xbot.service` | `run_x_mention_bot` | `run_x_mention_bot.py` | `xbot.log` |
| **FCG Gemini Service** | Processes fact-checking with Gemini AI | `signify-fcg-gemini.service` | `fcg_gemini_service` | `services/fcg_gemini_service.py` | `gemini_service.log` |

**Service Names Reference:**
- **Systemd Services**: `signify-fcg-xbot.service`, `signify-fcg-gemini.service`
- **Process Names** (for `ps` / `pkill`): `run_x_mention_bot`, `fcg_gemini_service`
- **Log Files**: `xbot.log`, `gemini_service.log`

---

## 🔧 Service Management

### Deploy Code to AWS

**From Local Machine:**
```bash
# Deploy all code
rsync -avz --progress -e "ssh -i SignifyFCG.pem" \
  --exclude 'venv/' \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '.git/' \
  --exclude '*.log' \
  /Users/konstantinjanashvili/Signify/Signify_FCG/ \
  ubuntu@3.16.173.92:/home/ubuntu/signify_fcg/

# Deploy single file (e.g., gemini_prompt_engine.py)
rsync -avz -e "ssh -i SignifyFCG.pem" \
  services/gemini_prompt_engine.py \
  ubuntu@3.16.173.92:/home/ubuntu/signify_fcg/services/
```

**Install New Dependencies:**
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'cd /home/ubuntu/signify_fcg && source venv/bin/activate && pip install -r requirements.txt'
```

---

### Check Service Status

**Check if services are running:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'ps aux | grep -E "run_x_mention_bot|fcg_gemini_service" | grep -v grep'

# On AWS server
ps aux | grep -E "run_x_mention_bot|fcg_gemini_service" | grep -v grep
```

**Check service logs:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'tail -50 /home/ubuntu/signify_fcg/xbot.log'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'tail -50 /home/ubuntu/signify_fcg/gemini_service.log'

# On AWS server
tail -50 /home/ubuntu/signify_fcg/xbot.log
tail -50 /home/ubuntu/signify_fcg/gemini_service.log

# Follow logs in real-time
tail -f /home/ubuntu/signify_fcg/xbot.log
tail -f /home/ubuntu/signify_fcg/gemini_service.log
```

---

### Stop Services

**Stop X Bot:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'pkill -f run_x_mention_bot'

# On AWS server
pkill -f run_x_mention_bot
```

**Stop FCG Gemini Service:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'pkill -f fcg_gemini_service'

# On AWS server
pkill -f fcg_gemini_service
```

**Stop ALL Services:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'pkill -f "run_x_mention_bot|fcg_gemini_service"'

# On AWS server
pkill -f run_x_mention_bot
pkill -f fcg_gemini_service
```

**Verify services stopped:**
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'ps aux | grep -E "run_x_mention_bot|fcg_gemini_service" | grep -v grep || echo "All services stopped"'
```

---

### Start Services

**Start X Bot:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'cd /home/ubuntu/signify_fcg && nohup /home/ubuntu/signify_fcg/venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 &'

# On AWS server
cd /home/ubuntu/signify_fcg
nohup /home/ubuntu/signify_fcg/venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 &
```

**Start FCG Gemini Service:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'cd /home/ubuntu/signify_fcg && nohup /home/ubuntu/signify_fcg/venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &'

# On AWS server
cd /home/ubuntu/signify_fcg
nohup /home/ubuntu/signify_fcg/venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &
```

**Start ALL Services:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'cd /home/ubuntu/signify_fcg && \
  nohup venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 & \
  nohup venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &'
```

**Verify services started:**
```bash
# Wait a few seconds, then check
sleep 5
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'ps aux | grep -E "run_x_mention_bot|fcg_gemini_service" | grep -v grep'
```

---

### Restart Services

**Restart X Bot:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'pkill -f run_x_mention_bot ; sleep 2 ; cd /home/ubuntu/signify_fcg && nohup venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 &'
```

**Restart FCG Gemini Service:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'pkill -f fcg_gemini_service ; sleep 2 ; cd /home/ubuntu/signify_fcg && nohup venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &'
```

**Restart ALL Services:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'pkill -f "run_x_mention_bot|fcg_gemini_service" ; sleep 2 ; cd /home/ubuntu/signify_fcg && \
  nohup venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 & \
  nohup venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &'
```

---

### Complete Deployment Workflow

**Full deployment with restart:**
```bash
# 1. Deploy code
rsync -avz --progress -e "ssh -i SignifyFCG.pem" \
  --exclude 'venv/' --exclude '__pycache__/' --exclude '*.pyc' --exclude '.git/' --exclude '*.log' \
  /Users/konstantinjanashvili/Signify/Signify_FCG/ \
  ubuntu@3.16.173.92:/home/ubuntu/signify_fcg/

# 2. Stop services
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'pkill -f "run_x_mention_bot|fcg_gemini_service"'

# 3. Install dependencies (if requirements.txt changed)
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'cd /home/ubuntu/signify_fcg && source venv/bin/activate && pip install -r requirements.txt'

# 4. Start services
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'cd /home/ubuntu/signify_fcg && \
  nohup venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 & \
  nohup venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &'

# 5. Verify
sleep 5
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'ps aux | grep -E "run_x_mention_bot|fcg_gemini_service" | grep -v grep'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'tail -20 /home/ubuntu/signify_fcg/xbot.log'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'tail -20 /home/ubuntu/signify_fcg/gemini_service.log'
```

---

### Systemd Service Management (Alternative)

If services are set up as systemd services, use these commands:

**Check Service Status:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl status signify-fcg-xbot.service'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl status signify-fcg-gemini.service'

# On AWS server
sudo systemctl status signify-fcg-xbot.service
sudo systemctl status signify-fcg-gemini.service
```

**Start Services:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl start signify-fcg-xbot.service'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl start signify-fcg-gemini.service'

# On AWS server
sudo systemctl start signify-fcg-xbot.service
sudo systemctl start signify-fcg-gemini.service
```

**Stop Services:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl stop signify-fcg-xbot.service'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl stop signify-fcg-gemini.service'

# On AWS server
sudo systemctl stop signify-fcg-xbot.service
sudo systemctl stop signify-fcg-gemini.service
```

**Restart Services:**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl restart signify-fcg-xbot.service'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo systemctl restart signify-fcg-gemini.service'

# On AWS server
sudo systemctl restart signify-fcg-xbot.service
sudo systemctl restart signify-fcg-gemini.service
```

**View Logs (systemd journal):**
```bash
# From local machine
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo journalctl -u signify-fcg-xbot.service -f'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'sudo journalctl -u signify-fcg-gemini.service -f'

# On AWS server
sudo journalctl -u signify-fcg-xbot.service -f
sudo journalctl -u signify-fcg-gemini.service -f

# View last 100 lines
sudo journalctl -u signify-fcg-xbot.service -n 100
sudo journalctl -u signify-fcg-gemini.service -n 100
```

**Enable Services (Auto-start on Boot):**
```bash
# On AWS server
sudo systemctl enable signify-fcg-xbot.service
sudo systemctl enable signify-fcg-gemini.service
```

**Disable Auto-start:**
```bash
# On AWS server
sudo systemctl disable signify-fcg-xbot.service
sudo systemctl disable signify-fcg-gemini.service
```

---

### Troubleshooting

**Services won't start:**
```bash
# Check for Python errors
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'cd /home/ubuntu/signify_fcg && venv/bin/python3 run_x_mention_bot.py'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'cd /home/ubuntu/signify_fcg && venv/bin/python3 services/fcg_gemini_service.py'
```

**Environment variables not loading:**
```bash
# Verify .env file exists and is readable
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'ls -la /home/ubuntu/signify_fcg/config/.env'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'head -5 /home/ubuntu/signify_fcg/config/.env'
```

**Check MongoDB connection:**
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  'cd /home/ubuntu/signify_fcg && venv/bin/python3 -c "from pymongo import MongoClient; from dotenv import load_dotenv; import os; load_dotenv(\"config/.env\"); client = MongoClient(os.getenv(\"MONGODB_URI\")); print(\"✅ MongoDB connected:\", client.server_info()[\"version\"])"'
```

**Clear old log files:**
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'rm /home/ubuntu/signify_fcg/*.log'
```

---

### Database Management

**Clear MongoDB Pipeline:**
```bash
# From local machine (Python)
python3 -c "
from pymongo import MongoClient
client = MongoClient('mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority')
db = client['signify_fcg']
collection = db['signify_fcg_pipeline']
count = collection.count_documents({})
print(f'Documents before: {count}')
result = collection.delete_many({})
print(f'✅ Deleted {result.deleted_count} documents')
"
```

**Check Pipeline Status:**
```bash
python3 -c "
from pymongo import MongoClient
client = MongoClient('mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority')
db = client['signify_fcg']
collection = db['signify_fcg_pipeline']
print(f'Total: {collection.count_documents({})}')
print(f'New: {collection.count_documents({\"processing_status\": \"new\"})}')
print(f'Processing: {collection.count_documents({\"processing_status\": \"processing\"})}')
print(f'Completed: {collection.count_documents({\"processing_status\": \"completed\"})}')
"
```

---

### Docker (Alternative)

```bash
docker build -t signify-fcg .
docker run -d --env-file config/.env signify-fcg
```

## 🧪 Testing

### Configuration Test
Run the comprehensive configuration test suite:

```bash
python3 test_configuration.py
```

This verifies:
- ✅ All environment variables set
- ✅ MongoDB connection working
- ✅ X API authentication successful
- ✅ Gemini API configured
- ✅ Google Search API functional
- ✅ All files present

### X Bot Test Mode

Test mode allows collecting a specific mention without publishing responses:

**Environment Variables (config/.env):**
```bash
TEST_MODE=true                    # Enable test mode
TARGET_MENTION_ID=1234567890      # Specific mention ID (optional)
```

**Behavior:**
- `TEST_MODE=true` + `TARGET_MENTION_ID=123`: Collects specific mention 123
- `TEST_MODE=true` + `TARGET_MENTION_ID=` (blank): Collects earliest available mention
- `TEST_MODE=false`: Normal operation (continuous collection)

**Usage:**
```bash
# Edit config/.env to enable test mode
nano config/.env

# Run X Bot manually
python3 run_fcg_xbot.py
```

### X Bot Production Mode

Production mode controls whether completed assessments are published to Twitter:

**Environment Variables (config/.env):**
```bash
PRODUCTION_MODE=false             # Safe default: do NOT publish to Twitter
PRODUCTION_MODE=true              # Publish responses to Twitter
```

**Behavior:**
- `PRODUCTION_MODE=false` (default): Processes mentions and generates responses, but does NOT post to Twitter
  - Documents are marked as "published" in database
  - Response text is logged but not tweeted
  - Safe for testing and development
- `PRODUCTION_MODE=true`: Full production mode - posts responses to Twitter
  - Documents are published as replies to mentions
  - Actual tweets are posted to the @SignifyNews account

**Usage:**
```bash
# Default (safe) - process but don't publish
PRODUCTION_MODE=false

# Enable publishing to Twitter (production only)
PRODUCTION_MODE=true
```

**Safety Note:** The default `PRODUCTION_MODE=false` prevents accidental posting to Twitter during development/testing.

### Unit Tests
```bash
# Run all tests
python tests/test_fcg_gemini.py

# Test specific component
python -m pytest tests/test_fcg_gemini.py::test_gemini_prompt_engine
```

## 🔄 Pipeline Management

### Reset Pipeline Script

Quickly clear MongoDB and restart services:

**From Local Machine (Recommended):**
```bash
./reset_pipeline_remote.sh
```

**What it does:**
1. Connects to AWS via SSH
2. Clears all documents from MongoDB `signify_fcg_pipeline`
3. Restarts FCG Gemini service
4. Restarts FCG X Bot service
5. Verifies services are running

**No confirmation required** - runs immediately for automation.

**On AWS Server:**
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92
cd /home/ubuntu/signify_fcg
./reset_pipeline.sh
```

## 📈 Monitoring

Check service health:
```bash
curl http://3.16.173.92:8080/health
```

View logs:
```bash
# On AWS server
sudo journalctl -u signify-fcg-gemini -f
sudo journalctl -u signify-fcg-xbot -f

# Or from log files
tail -f logs/fcg_gemini.log
tail -f logs/fcg_xbot.log
```

Check MongoDB documents:
```bash
# From local or AWS
python3 << EOF
from pymongo import MongoClient
import os
from dotenv import load_dotenv
load_dotenv('config/.env')

client = MongoClient(os.getenv('MONGODB_URI'))
db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]
collection = db['signify_fcg_pipeline']

print(f"Total documents: {collection.count_documents({})}")
print(f"New: {collection.count_documents({'processing_status': 'new'})}")
print(f"Processing: {collection.count_documents({'processing_status': 'processing'})}")
print(f"Completed: {collection.count_documents({'processing_status': 'completed'})}")
print(f"Published: {collection.count_documents({'processing_status': 'published'})}")
EOF
```

## 🔮 Future Expansion

The FCG architecture is designed for multi-model expansion:

```
FCG_GEMINI (current) → FCG_CLAUDE → FCG_OPENAI → Consensus Engine
```

To add a new model, simply:
1. Extend `BaseFCGService`
2. Implement model-specific prompt engine
3. Deploy as parallel service

## 📚 Documentation

### Core Documentation
- [Architecture Overview](docs/FCG_ARCHITECTURE.md)
- [Production Ready Guide](PRODUCTION_READY.md) - Complete deployment checklist
- [Deployment Summary](DEPLOYMENT_SUMMARY.md) - Current deployment status and quick commands
- [Configuration Reference](CONFIG_REFERENCE.md) - All environment variables and modes
- [Changelog](CHANGELOG.md) - Version history and changes

### Quick References
- **Getting Started:** See "Quick Start" section above
- **Testing:** See "X Bot Test Mode" and "X Bot Production Mode" sections
- **Deployment:** See `DEPLOYMENT_SUMMARY.md` for current status
- **Configuration:** See `CONFIG_REFERENCE.md` for all options

## 🤝 Contributing

1. Create feature branch
2. Make changes
3. Run tests
4. Submit pull request

## 📝 License

Proprietary - Signify 2.0

## 🆘 Support

For issues or questions:
- Check documentation in `docs/`
- Review test cases in `tests/`
- Contact the development team

---

**Version:** 1.4.0
**Status:** Production Ready (Full Multimodal Verification Active)
**Last Updated:** October 9, 2025

## 📝 Version History

### v1.4.0 (October 9, 2025) - MULTIMODAL VERIFICATION
- ✅ **Image Verification (NEW)**: Full image download and upload to Gemini
  - Downloads images from Twitter API URLs
  - Uploads images directly to Gemini for multimodal analysis
  - Gemini extracts text, detects manipulation, verifies image-based claims
- ✅ **Video Verification (ENHANCED)**: Complete video analysis pipeline
  - Downloads videos using yt-dlp from tweet URLs
  - Uploads videos to Gemini for audiovisual analysis
  - Supports Twitter videos, GIFs, and animated content
- ✅ **t.co URL Resolution (FIXED)**: Properly resolves shortened URLs
  - Extracts `expanded_url` from Twitter API (not t.co shortlinks)
  - Stores actual destination URLs for Gemini verification
  - Fixed field name mismatch preventing URL access
- ✅ **Media Extraction Architecture**: Complete media data pipeline
  - New `_extract_media_data()` method in X Bot
  - Populates `verification_content.all_media` array with full metadata
  - Includes source attribution for all media items

### v1.3.0 (October 9, 2025)
- ✅ Added video fact-checking support using yt-dlp (partial)
- ✅ Simplified media detection in X Bot
- ✅ Comprehensive service management documentation
- ✅ Complete infrastructure and deployment guide

### v1.2.0 (October 8, 2025)
- Multi-source verification (text, images, videos, links, retweets)
- Production mode control
- Test mode for isolated testing

### v1.0.0 (Initial Release)
- Single-service architecture replacing 4-agent system
- Gemini multi-step verification
- Web search grounding