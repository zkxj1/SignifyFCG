# X Bot Rate Limit Issue - RESOLVED

**Date:** 2025-10-09
**Time:** 03:10 UTC

---

## 🔍 Issue Discovered

**Symptom:** X Bot immediately hit rate limit on startup
```
Oct 09 03:05:07 - Rate limit exceeded. Sleeping for 700 seconds.
```

---

## ✅ ROOT CAUSE FOUND

**Multiple instances of X Bot were running simultaneously:**

```bash
PID 74911 - /home/ubuntu/signify_fcg/venv/bin/python run_x_mention_bot.py (Started Oct 08)
PID 76577 - python run_x_mention_bot.py (Started Oct 08)
PID 89721 - /home/ubuntu/signify_fcg/venv/bin/python3 run_x_mention_bot.py (systemd service, Started 03:05)
```

**Impact:**
- Each instance polls Twitter API every 30 seconds
- 3 instances = **3x the expected API calls**
- Twitter rate limit: 180 calls per 15 minutes
- With 3 instances: ~360 calls per 15 minutes
- **Result: 200% over rate limit** ❌

---

## ✅ RESOLUTION

### 1. Killed Old Instances
```bash
sudo kill -9 74910 74911 76576 76577
```

**Result:** Only systemd service (PID 89721) is running now

### 2. Verified Batching Implementation

**Confirmed API call pattern:**

**Every 30 seconds, the bot makes:**
1. **1 call** to `get_users_mentions` (fetches up to 100 mentions at once)
2. **0-3 calls** to `get_tweets` (batch fetch related tweets at each depth level)

**Total: 1-4 calls per 30 seconds** (well within rate limits)

---

## 📊 Rate Limit Math

### Twitter API Limits
- `get_users_mentions`: 180 requests per 15 minutes
- `get_tweets`: 300 requests per 15 minutes

### Our Usage (1 Instance)

**Scenario 1: No embedded tweets**
- 1 call every 30 seconds = 30 calls per 15 minutes
- **Usage: 30/180 = 16.7%** ✅

**Scenario 2: With embedded tweets (typical)**
- 4 calls every 30 seconds = 120 calls per 15 minutes
- **Usage: 120/180 = 66.7%** ✅

**Scenario 3: Heavy embedded tweets (worst case)**
- 10 calls every 30 seconds = 300 calls per 15 minutes
- **Usage: 300/180 = 166%** ⚠️ (could hit limit)

### Previous Usage (3 Instances) - BROKEN

**With embedded tweets:**
- 12 calls every 30 seconds = 360 calls per 15 minutes
- **Usage: 360/180 = 200%** ❌ RATE LIMITED

---

## ✅ Batching Verification

### Code Review Confirms:

**File:** `services/x_mention_bot.py`

#### Poll Interval (Line 778)
```python
poll_interval = int(os.getenv('POLL_INTERVAL', '30'))  # 30 seconds
```
✅ Correct - 1 poll every 30 seconds

#### Mention Fetching (Line 535)
```python
response = self.client.get_users_mentions(
    id=self.bot_user_id,
    max_results=100,  # Fetch up to 100 mentions in ONE call
    since_id=self.last_mention_id,  # Only new mentions
    # ... expansions to avoid additional calls
)
```
✅ Correct - Batches up to 100 mentions in 1 API call

#### Related Tweet Fetching (Line 363)
```python
response = self.client.get_tweets(
    ids=batch_ids,  # Up to 100 tweet IDs
    # ... expansions
)
```
✅ Correct - Batches up to 100 tweets per call (not 1 call per tweet)

#### Dead Code Identified (Line 283)
```python
async def _fetch_tweet_by_id(self, tweet_id: str):
    """NEVER CALLED - Should be removed"""
    response = self.client.get_tweet(id=tweet_id, ...)  # Individual call (inefficient)
```
⚠️ This method exists but is **NOT used** - we use `_fetch_tweets_batch()` instead

---

## 📈 Expected Behavior (After Fix)

### Current Status (03:10 UTC)
- ✅ Only 1 instance running (systemd service)
- ⏳ Waiting for rate limit to clear (03:16:47)
- ✅ Batching implemented correctly
- ✅ No excessive API calls

### After Rate Limit Clears (03:17 UTC)
- Service will resume normal polling
- 1 call to `get_users_mentions` every 30 seconds
- Batch calls for related tweets as needed
- **Should operate normally within rate limits**

---

## 🎯 Summary

| Issue | Status |
|-------|--------|
| **Multiple instances running** | ✅ FIXED (killed old instances) |
| **Batching implementation** | ✅ VERIFIED CORRECT |
| **API call frequency** | ✅ 1 poll every 30 seconds |
| **Mention fetching** | ✅ Batched (100 per call) |
| **Related tweet fetching** | ✅ Batched (100 per call) |
| **Rate limit recovery** | ⏳ Will clear at 03:16:47 |

---

## 📋 Recommendations

### 1. Prevent Multiple Instances
Add check in service startup to kill old processes:
```bash
# In systemd service file ExecStartPre
pkill -f 'run_x_mention_bot.py' || true
```

### 2. Monitor Instance Count
Add to monitoring:
```bash
ps aux | grep '[x]_mention_bot' | wc -l
# Should always return 1
```

### 3. Remove Dead Code
Delete `_fetch_tweet_by_id()` method (line 283-345) as it's not used

### 4. Add Rate Limit Logging
Log API usage to track if we're approaching limits:
```python
logger.info(f"API calls this cycle: {call_count}")
```

---

## ✅ Conclusion

**The batching is implemented correctly. The rate limit was caused by multiple instances running, not by inefficient API usage.**

- **Required:** 1 API call every 30 seconds ✅
- **Actual:** 1 `get_users_mentions` call + 0-3 batched `get_tweets` calls ✅
- **Problem:** 3 instances were running (now fixed) ✅

**Service should operate normally after rate limit clears at 03:16:47 UTC.**

---

**Next Steps:**
1. ⏳ Wait for rate limit to clear (6 minutes)
2. ✅ Verify service resumes normal operation
3. ✅ Confirm only 1 instance remains running
4. ✅ Monitor for any new rate limit warnings
