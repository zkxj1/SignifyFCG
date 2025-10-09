# Rate Limiting System

## Overview

The Signify FCG system implements rate limiting to prevent abuse and ensure fair usage of verification resources. Each user is limited to **10 mentions per day**.

## How It Works

### 1. Rate Limit Tracking

- Rate limits are tracked in the `user_rate_limits` collection in MongoDB
- Each document tracks a user's mention count for a specific date (UTC)
- The collection has a compound unique index on `(user_id, date)` for efficient lookups

### 2. Rate Limit Check Process

When a mention is received from user @username:

1. **Check Current Count**: System checks how many mentions the user has made today
2. **Within Limit (< 10)**:
   - Mention is processed normally
   - Count is incremented
   - Verification proceeds
3. **Limit Exceeded (≥ 10)**:
   - Special "rate_limited" document is created
   - User receives a rate limit message
   - No verification is performed

### 3. Rate Limit Response

When a user exceeds their limit, a document is created with:
- `processing_status: 'rate_limited'`
- Response message: "@username You have exceeded your daily verification limit (10 mentions per day). Please try again tomorrow."

### 4. Daily Reset

- Rate limits reset at midnight UTC
- Each day is tracked separately
- Historical rate limit data is preserved for analytics

## Database Schema

### user_rate_limits Collection

```javascript
{
    "_id": ObjectId,
    "user_id": "123456789",           // X/Twitter user ID
    "username": "example_user",       // X/Twitter username
    "date": ISODate("2024-01-08"),   // UTC date (midnight)
    "mention_count": 7,               // Current count for the day
    "created_at": ISODate,           // First mention of the day
    "updated_at": ISODate            // Last mention timestamp
}
```

### Rate Limited Pipeline Document

```javascript
{
    "session_id": "tweet_id_timestamp_rate_limited",
    "processing_status": "rate_limited",
    "mention_tweet_id": "1234567890",
    "mention_author_username": "example_user",
    "mention_author_id": "123456789",
    "raw_tweet": {
        "text": "@SignifyNews verify this...",
        "author_username": "example_user",
        "mention_tweet_url": "https://x.com/example_user/status/1234567890",
        "created_at": ISODate
    },
    "rate_limit_response": {
        "message": "@example_user You have exceeded your daily verification limit (10 mentions per day). Please try again tomorrow.",
        "exceeded_at": ISODate,
        "limit": 10
    },
    "created_at": ISODate,
    "updated_at": ISODate
}
```

## Configuration

- **Daily Limit**: 10 mentions per user per day
- **Reset Time**: Midnight UTC
- **Fail-Safe**: If rate limit check fails, mention is allowed (fail open)

## Testing

Use the `test_rate_limiting.py` script to test the rate limiting functionality:

```bash
python test_rate_limiting.py
```

This will:
1. Simulate 12 mentions from a test user
2. Show how the first 10 are allowed
3. Demonstrate that mentions 11+ are rate limited
4. Display the rate limit status

## Future Enhancements

### Story-Level Deduplication
- Same media shared multiple times (retweets, same article)
- Would bypass verification but still provide assessment
- Reduces redundant verification costs

### Claim-Level Deduplication
- Same claims from different sources
- Claims would be fingerprinted
- Gemini decides whether to reverify or reuse existing assessment

### Considerations for Advanced Deduplication
- Impact on credibility inheritance
- Red flag warning propagation
- Context-dependent claim verification

## Statistics

The X Mention Bot tracks and reports:
- `mentions_collected`: Successfully processed mentions
- `related_tweets_fetched`: Related tweets found and fetched
- `rate_limited_users`: Users who exceeded their daily limit