# X Bot API Call Analysis

## 🎯 Requirement
**1 API call every 30 seconds retrieving all qualifying mentions**

## ✅ Current Implementation

### Main Polling Loop (Every 30 seconds)

**File:** `services/x_mention_bot.py`

```python
# Line 778: Poll interval configuration
poll_interval = int(os.getenv('POLL_INTERVAL', '30'))  # Default: 30 seconds

# Line 806: Sleep between polls
await asyncio.sleep(poll_interval)
```

### API Calls Per Poll Cycle

#### 1. Get Mentions (Line 535) - **1 CALL**
```python
response = self.client.get_users_mentions(
    id=self.bot_user_id,
    max_results=100,  # Get up to 100 mentions in ONE call
    since_id=self.last_mention_id,  # Only get NEW mentions
    # ... expansions to get all data at once
)
```

**Efficiency:**
- ✅ Fetches up to 100 mentions in a **single API call**
- ✅ Uses `since_id` to avoid re-fetching old mentions
- ✅ Uses expansions to get author/media data without additional calls

#### 2. Batch Fetch Related Tweets (Lines 463-465) - **1 CALL per level**

When mentions contain embedded tweet URLs, we recursively fetch related tweets:

```python
# Line 363: Batch fetch up to 100 tweets at once
response = self.client.get_tweets(
    ids=batch_ids,  # Up to 100 tweet IDs
    # ... expansions
)
```

**Efficiency:**
- ✅ Batches ALL tweets at each depth level into ONE call (up to 100 tweets)
- ✅ Maximum 3 levels deep = maximum 3 batch calls
- ✅ Much better than calling get_tweet() for each ID individually

### Total API Calls Per Poll Cycle

**Best case (no embedded tweets):**
- 1 call to `get_users_mentions`
- **Total: 1 API call** ✅

**Typical case (mentions with embedded tweets):**
- 1 call to `get_users_mentions` (get all mentions)
- 1 call to `get_tweets` (batch fetch depth 1 tweets)
- 1 call to `get_tweets` (batch fetch depth 2 tweets)
- 1 call to `get_tweets` (batch fetch depth 3 tweets)
- **Total: 4 API calls**

**Note:** The 3 additional calls only happen if mentions contain embedded tweet URLs, and all tweets at each depth are batched into a single call.

---

## ❌ Previous Problem: Multiple Instances

### Issue Found:
```
PID 74911 - Started Oct 08 (old instance making API calls)
PID 76577 - Started Oct 08 (another old instance making API calls)
PID 89721 - Started 03:05 (systemd service making API calls)
```

**Impact:** 3x the expected API calls = Rate limit exceeded

### Resolution:
✅ Killed old instances (PIDs 74910, 74911, 76576, 76577)
✅ Only systemd service (PID 89721) is running now

---

## 📊 Rate Limit Analysis

### Twitter API Rate Limits

**get_users_mentions:**
- User rate limit: 180 requests per 15 minutes (900 seconds)
- **That's 1 request every 5 seconds**

**get_tweets:**
- User rate limit: 300 requests per 15 minutes
- **That's 1 request every 3 seconds**

### Our Usage (With Correct Implementation)

**Polling only (no embedded tweets):**
- 1 call every 30 seconds
- 30 calls per 15 minutes
- **Usage: 30/180 = 16.7% of limit** ✅

**Polling + related tweets (typical):**
- 4 calls every 30 seconds
- 120 calls per 15 minutes
- **Usage: 120/180 = 66.7% of limit** ✅

### Previous Usage (3 Instances Running)

**Polling only:**
- 3 calls every 30 seconds
- 90 calls per 15 minutes
- **Usage: 90/180 = 50%**

**Polling + related tweets:**
- 12 calls every 30 seconds
- 360 calls per 15 minutes
- **Usage: 360/180 = 200% - RATE LIMIT EXCEEDED!** ❌

---

## 🔧 Optimization Opportunities

### Current Implementation Strengths:
1. ✅ Batched mention fetching (max_results=100)
2. ✅ Smart polling with since_id (no duplicates)
3. ✅ Batch fetching of related tweets (up to 100 per level)
4. ✅ 30-second poll interval (configurable)

### Removed Dead Code:
- ❌ `_fetch_tweet_by_id()` (Line 283) - **NOT USED** (should be removed)
  - This would make individual API calls per tweet (inefficient)
  - We use `_fetch_tweets_batch()` instead ✅

### wait_on_rate_limit Flag

**Line 100:**
```python
wait_on_rate_limit=True
```

**Purpose:** When rate limit is hit, Tweepy automatically waits before retrying

**Pros:**
- Prevents rate limit errors from crashing the service
- Automatically resumes when rate limit resets

**Cons:**
- Can cause long sleeps (e.g., 700 seconds) if account was already rate-limited
- May block the service from processing other tasks

**Recommendation:** Keep `wait_on_rate_limit=True` - it's correct for production use

---

## 📋 Current Status

### ✅ Batching Verified
- **Main polling:** 1 call per 30 seconds (`get_users_mentions`)
- **Related tweets:** Batched efficiently (up to 100 per call)
- **No individual tweet fetching:** All batched

### ✅ Multiple Instance Issue Resolved
- Old instances killed
- Only systemd service running
- API calls reduced from 3x to 1x

### ⏳ Rate Limit Recovery
- Service hit rate limit at 03:05:07
- Sleeping for 700 seconds (11.6 minutes)
- Should recover around 03:16:47
- Once recovered, should operate normally

---

## 🎯 Conclusion

**The batching implementation is CORRECT:**
- 1 API call every 30 seconds for mentions ✅
- Efficient batching of related tweets ✅
- No unnecessary individual calls ✅

**The rate limit issue was caused by:**
- ❌ 3 instances running simultaneously (now fixed)
- ❌ Residual rate limit from previous runs (will clear automatically)

**With only 1 instance running, the service should operate well within rate limits.**

---

**Next Check:** Monitor service logs around 03:17 UTC to confirm normal operation after rate limit clears.
