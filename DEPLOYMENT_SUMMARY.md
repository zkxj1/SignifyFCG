# FCG Deployment Summary - Version 1.3.0

**Last Updated:** October 8, 2025
**Status:** ✅ Deployed to AWS (3.16.173.92)
**Version:** 1.3.0 (Rate Limiting Active)

---

## 🚀 Current Deployment Status

### Services Running on AWS

| Service | Status | Mode | Notes |
|---------|--------|------|-------|
| **FCG Gemini** | ✅ Running | Production | Processing documents with multi-source verification |
| **FCG X Bot** | ✅ Running | NON-PRODUCTION | Collecting mentions, NOT publishing to Twitter |

### Current Configuration

```bash
# AWS: /home/ubuntu/signify_fcg/config/.env
TEST_MODE=false              # Normal operation (continuous)
TARGET_MENTION_ID=           # Empty (collect all mentions)
PRODUCTION_MODE=false        # SAFE: NOT publishing to Twitter
```

---

## 🎯 What's New in Version 1.3.0

### Rate Limiting System ⭐ NEW

**User Rate Limiting** to prevent abuse and ensure fair usage:

1. **10 Mentions Per User Per Day**: Each user limited to 10 verification requests
2. **Automatic Responses**: Users exceeding limit receive friendly notification
3. **Daily Reset**: Limits reset at midnight UTC
4. **MongoDB Tracking**: `user_rate_limits` collection tracks usage per user per day
5. **Graceful Handling**: Rate limit exceeded users still get a response (no silent failures)

### Comprehensive Multi-Source Verification (v1.2.0)

The system verifies content from **all available sources**:

1. **Text**: Original tweet + mention context
2. **Retweet Chains**: Follows up to 3 levels deep
3. **Images**: Extracts claims + notes for reverse image search
4. **Videos/Audio**: Extracts transcripts and verifies content
5. **External Links**: Follows and verifies linked content
6. **Smart Deduplication**: Identifies core claims and verifies unique claims only once

### Production Mode Control

**NEW**: `PRODUCTION_MODE` environment variable provides safe default behavior:

- **`PRODUCTION_MODE=false`** (default):
  - ✅ Collects mentions from Twitter
  - ✅ Generates fact-check responses
  - ✅ Saves everything to MongoDB
  - ❌ Does NOT post responses to Twitter
  - ✅ Safe for testing and development

- **`PRODUCTION_MODE=true`** (production):
  - ✅ Collects mentions from Twitter
  - ✅ Generates fact-check responses
  - ✅ Saves everything to MongoDB
  - ✅ **Posts responses to Twitter**

---

## 📊 Current Pipeline Flow

```
Twitter Mentions
    ↓
FCG X Bot (collect)
    ↓
MongoDB (verification_content)
    • mention_tweet
    • original_tweet
    • retweet_chain (up to 3 levels)
    • all_media (images, videos, audio)
    • all_external_links
    ↓
FCG Gemini (process)
    • Multi-source claim extraction
    • Core vs duplicate identification
    • Comprehensive verification
    • Response generation
    ↓
MongoDB (completed)
    ↓
FCG X Bot (publish)
    • IF PRODUCTION_MODE=true: Post to Twitter ✅
    • IF PRODUCTION_MODE=false: Log only (safe) ⚠️
```

---

## 🔧 Quick Commands

### Check Service Status
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92
sudo systemctl status signify-fcg-gemini
sudo systemctl status signify-fcg-xbot
```

### View Recent Logs
```bash
# Gemini logs
sudo journalctl -u signify-fcg-gemini -n 50 --no-pager

# X Bot logs
sudo journalctl -u signify-fcg-xbot -n 50 --no-pager
```

### Check MongoDB Documents
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92
cd /home/ubuntu/signify_fcg
source venv/bin/activate
python3 << 'EOF'
from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv('config/.env')
client = MongoClient(os.getenv('MONGODB_URI'))
db = client['signify_fcg']
collection = db['signify_fcg_pipeline']

print(f"Total: {collection.count_documents({})}")
print(f"New: {collection.count_documents({'processing_status': 'new'})}")
print(f"Processing: {collection.count_documents({'processing_status': 'processing'})}")
print(f"Completed: {collection.count_documents({'processing_status': 'completed'})}")
print(f"Published: {collection.count_documents({'processing_status': 'published'})}")
EOF
```

### Reset Pipeline
```bash
# From local machine
./reset_pipeline_remote.sh
```

---

## 🔐 Enable Production Mode (Twitter Publishing)

**⚠️ WARNING:** This will enable actual posting to Twitter. Only do this in production.

```bash
# SSH to AWS
ssh -i SignifyFCG.pem ubuntu@3.16.173.92

# Edit .env
cd /home/ubuntu/signify_fcg
nano config/.env

# Change this line:
PRODUCTION_MODE=false

# To:
PRODUCTION_MODE=true

# Save and restart X Bot
sudo systemctl restart signify-fcg-xbot

# Verify
sudo journalctl -u signify-fcg-xbot -n 5 --no-pager | grep PRODUCTION
# Should see: "🚀 PRODUCTION MODE: Will publish responses to Twitter"
```

---

## 🧪 Test Mode (For Testing Specific Mentions)

To test a specific mention without affecting production:

```bash
# Edit .env
TEST_MODE=true
TARGET_MENTION_ID=1234567890  # Or leave blank for earliest mention
PRODUCTION_MODE=false          # Keep false for testing

# Restart service
sudo systemctl restart signify-fcg-xbot

# It will:
# - Collect the specific mention (or earliest if blank)
# - Process it through Gemini
# - NOT publish to Twitter
# - Exit after one cycle
```

---

## 📈 Verification Capabilities

The system now handles:

### Scenario 1: Simple Text Tweet
- Verifies: Original tweet + mention context
- Example: "@SignifyNews can you verify this claim?"

### Scenario 2: Tweet with Retweets
- Verifies: Entire retweet chain (up to 3 levels) + original + mention
- Example: Tweet A → RT by B → RT by C → @SignifyNews

### Scenario 3: Tweet with Images
- Verifies: Image content + tweet text + mention
- Includes: Reverse image search notes, claim extraction from images

### Scenario 4: Tweet with Video/Audio
- Verifies: Video/audio content + tweet text + mention
- Includes: Transcript extraction, authenticity checks

### Scenario 5: Tweet with External Links
- Verifies: Linked content + tweet text + mention
- Includes: Following links, extracting claims from websites

### Core vs Duplicate Claims
- Identifies when the same claim appears in multiple places
- Verifies each unique claim only once
- Applies results to all duplicates
- Prioritizes "core" claims (central to the message)

---

## 📊 Rate Limiting Monitoring

### Check Rate Limit Status

```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92
cd /home/ubuntu/signify_fcg
source venv/bin/activate

# Check rate limit collection
python3 << 'EOF'
from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv('config/.env')
client = MongoClient(os.getenv('MONGODB_URI'))
db = client['signify_fcg']

# Rate limit stats
rate_limits = db['user_rate_limits'].find()
print("Rate Limit Status:")
for rl in rate_limits:
    print(f"  @{rl['username']}: {rl['mention_count']}/10 (Date: {rl['date']})")

# Rate limited documents
rate_limited = db['signify_fcg_pipeline'].count_documents({'processing_status': 'rate_limited'})
print(f"\nRate limited responses: {rate_limited}")

client.close()
EOF
```

### View Rate Limited Users in Logs

```bash
sudo journalctl -u signify-fcg-xbot -f | grep -i "rate"
```

## 🎯 Next Steps

1. **Monitor Rate Limiting** (NEW)
   - Track user_rate_limits collection for abuse patterns
   - Monitor rate_limited documents in pipeline
   - Adjust limit (10/day) if needed based on usage

2. **Monitor Current Deployment** (PRODUCTION_MODE=false)
   - Watch for any errors in logs
   - Verify fact-checks are being generated correctly
   - Check MongoDB for completed documents

3. **Test Sample Responses**
   - Review generated responses in MongoDB
   - Ensure quality meets standards
   - Verify multi-source verification is working

4. **Enable Production Mode** (when ready)
   - Set `PRODUCTION_MODE=true`
   - Monitor first few published responses
   - Scale up gradually

---

## 📞 Support

**Server:** 3.16.173.92 (US-East-2, Ohio)
**SSH:** `ssh -i SignifyFCG.pem ubuntu@3.16.173.92`
**Logs:** `/home/ubuntu/signify_fcg/logs/`
**Services:** `signify-fcg-gemini`, `signify-fcg-xbot`

---

**Version 1.3.0** - Rate limiting (10/user/day) + Multi-source verification
**Safe Default:** PRODUCTION_MODE=false (no Twitter posting)
**Rate Limiting:** Active - 10 mentions per user per day
