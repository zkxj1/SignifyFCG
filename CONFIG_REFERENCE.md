# FCG Configuration Reference

Quick reference for all environment variables and configuration options.

---

## 🔑 Required API Keys

### Gemini API
```bash
GEMINI_API_KEY=your_gemini_api_key_here
```
**Purpose:** AI fact-checking and verification
**Get Key:** https://makersuite.google.com/app/apikey

### MongoDB
```bash
MONGODB_URI=mongodb+srv://username:password@cluster.mongodb.net/database
MONGODB_DATABASE=signify_fcg
```
**Purpose:** Document storage and pipeline management
**Setup:** MongoDB Atlas (signify_fcg database)

### X (Twitter) API
```bash
X_API_KEY=your_x_api_key
X_API_KEY_SECRET=your_x_api_secret
X_ACCESS_TOKEN=your_x_access_token
X_ACCESS_TOKEN_SECRET=your_x_access_token_secret
X_BEARER_TOKEN=your_x_bearer_token
X_BOT_USERNAME=SignifyNews
```
**Purpose:** Collect mentions and publish responses
**Get Keys:** https://developer.twitter.com/

### Google Search API
```bash
GOOGLE_SEARCH_API_KEY=your_google_search_api_key
GOOGLE_SEARCH_ENGINE_ID=your_search_engine_id
```
**Purpose:** Web search grounding for fact-checking
**Get Keys:** https://developers.google.com/custom-search

---

## ⚙️ Service Configuration

### Processing Settings
```bash
BATCH_SIZE=10                    # Documents to process per batch
POLL_INTERVAL=5                  # Seconds between polling cycles
LOCK_TIMEOUT_MINUTES=5           # Document lock timeout
MAX_CONCURRENT_DOCUMENTS=3       # Max parallel processing
```

### Feature Flags
```bash
ENABLE_CACHE=true               # Cache verification results
ENABLE_GRAPHICS=true            # Generate graphics data
ENABLE_WEB_SEARCH=true          # Enable web search grounding
```

### Logging
```bash
LOG_LEVEL=INFO                  # DEBUG, INFO, WARNING, ERROR
LOG_DIR=/home/ubuntu/signify_fcg/logs
```

### Health Check
```bash
HEALTH_CHECK_PORT=8080          # HTTP health endpoint port
```

### Rate Limiting
```bash
X_API_RATE_LIMIT=300           # Twitter API requests per 15 min
GEMINI_API_RATE_LIMIT=60       # Gemini API requests per minute
```

### Error Handling
```bash
MAX_RETRIES=3                   # Max retry attempts
RETRY_DELAY=5                   # Seconds between retries
```

---

## 🧪 Test Mode Configuration

### Basic Test Mode
```bash
TEST_MODE=false                 # Enable test mode
TARGET_MENTION_ID=              # Specific mention (blank = earliest)
```

**When `TEST_MODE=true`:**
- Collects ONE mention (specific or earliest)
- Processes it through Gemini
- Does NOT publish to Twitter
- Exits after one cycle

**Use Cases:**
- Testing specific problematic mentions
- Verifying system behavior
- Debugging without affecting production

---

## 🚀 Production Mode Configuration

### Production Publishing Control
```bash
PRODUCTION_MODE=false           # Control Twitter publishing
```

**Default: `false` (SAFE)**
- ✅ Collects mentions
- ✅ Generates responses
- ✅ Saves to MongoDB
- ❌ Does NOT post to Twitter
- ✅ Safe for dev/test/staging

**When `true` (PRODUCTION ONLY):**
- ✅ Collects mentions
- ✅ Generates responses
- ✅ Saves to MongoDB
- ✅ **Posts responses to Twitter**

**⚠️ WARNING:** Only set `PRODUCTION_MODE=true` in production environment!

---

## 📋 Configuration Modes

### Development Mode (Safe Default)
```bash
TEST_MODE=false
PRODUCTION_MODE=false
LOG_LEVEL=DEBUG
```
**Result:** Continuous collection, no Twitter posting, verbose logging

### Testing Mode (Specific Mention)
```bash
TEST_MODE=true
TARGET_MENTION_ID=1234567890
PRODUCTION_MODE=false
LOG_LEVEL=DEBUG
```
**Result:** One mention, no Twitter posting, verbose logging, exits after one cycle

### Staging Mode
```bash
TEST_MODE=false
PRODUCTION_MODE=false
LOG_LEVEL=INFO
```
**Result:** Full pipeline testing without Twitter posting

### Production Mode
```bash
TEST_MODE=false
PRODUCTION_MODE=true
LOG_LEVEL=INFO
```
**Result:** Full production operation with Twitter publishing

---

## 🔄 Mode Comparison Table

| Mode | TEST_MODE | PRODUCTION_MODE | Behavior |
|------|-----------|-----------------|----------|
| **Development** | `false` | `false` | Continuous, no Twitter posting |
| **Single Test** | `true` | `false` | One mention, no Twitter posting, exit |
| **Staging** | `false` | `false` | Full pipeline, no Twitter posting |
| **Production** | `false` | `true` | Full pipeline, Twitter publishing ✅ |

---

## 🛡️ Safety Features

### Default Safe Configuration
All production-critical settings default to safe values:
- `PRODUCTION_MODE=false` - No Twitter posting by default
- `TEST_MODE=false` - Normal operation
- `TARGET_MENTION_ID=` - Empty (process all)

### Gradual Enablement
Must explicitly enable production features:
1. ✅ Default: Everything works except Twitter posting
2. ⚠️ Explicit: Set `PRODUCTION_MODE=true` to publish
3. 🚀 Production: Full operation with publishing

---

## 📝 Quick Edit Commands

### View Current Config
```bash
cd /home/ubuntu/signify_fcg
cat config/.env | grep -E "(TEST_MODE|PRODUCTION_MODE|TARGET_MENTION_ID)"
```

### Edit Config
```bash
nano config/.env
```

### Apply Changes
```bash
# Restart X Bot
sudo systemctl restart signify-fcg-xbot

# Restart Gemini
sudo systemctl restart signify-fcg-gemini

# Restart both
sudo systemctl restart signify-fcg-gemini signify-fcg-xbot
```

### Verify Changes
```bash
# Check X Bot logs for mode
sudo journalctl -u signify-fcg-xbot -n 20 --no-pager | grep -E "(TEST|PRODUCTION)"
```

---

## 🎯 Common Scenarios

### "I want to test the system without posting to Twitter"
```bash
TEST_MODE=false
PRODUCTION_MODE=false
```

### "I want to test a specific mention"
```bash
TEST_MODE=true
TARGET_MENTION_ID=1234567890
PRODUCTION_MODE=false
```

### "I want to enable Twitter posting (production)"
```bash
TEST_MODE=false
PRODUCTION_MODE=true
```

### "I want to test the earliest mention in my timeline"
```bash
TEST_MODE=true
TARGET_MENTION_ID=
PRODUCTION_MODE=false
```

---

## 📞 Configuration Files

- **Main Config:** `/home/ubuntu/signify_fcg/config/.env`
- **Example:** `/home/ubuntu/signify_fcg/config/.env.example`
- **Local:** `/Users/konstantinjanashvili/Signify/Signify_FCG/config/.env`

---

**Version:** 1.2.0
**Last Updated:** October 8, 2025
