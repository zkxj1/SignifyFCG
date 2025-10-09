# SignifyFCG Database Schema

## Database: `signify_fcg`

MongoDB Atlas database for the Signify Fact-Checking Gateway (FCG) implementation.

## Collections

### 1. `signify_fcg_pipeline`

Main collection for the FCG processing pipeline. Stores documents from mention ingestion through fact-checking to publication.

#### Schema Structure

```javascript
{
  // Identifiers
  "_id": "ObjectId",                    // MongoDB auto-generated
  "session_id": "string",               // Unique session ID (indexed, unique)

  // Processing Status
  "processing_status": "string",        // Enum: "new", "processing", "completed", "error", "published"

  // Input Data (from X Bot)
  "mention_tweet_id": "string",         // Tweet ID that mentioned @SignifyNews
  "original_tweet_id": "string|null",   // Original tweet being fact-checked (null if not a reply)
  "tweet_id": "string|null",            // Primary tweet ID for fact-checking
  "mention_author_username": "string",  // Username who mentioned the bot
  "original_author_username": "string|null", // Original tweet author

  // Raw Tweet Data
  "raw_tweet": {
    "id": "string",
    "text": "string",
    "author_id": "string",
    "author_username": "string",
    "created_at": "ISO datetime string",
    "embedded_urls": ["string"],
    "entities": {},
    "attachments": {}
  },

  "related_tweets": [/* array of tweet objects */],

  // FCG Processing Output
  "stories": {
    "claims": [{
      "claim_id": "string",
      "claim_text": "string",
      "claim_type": "string",            // factual, statistical, quote, opinion
      "verification_status": "string",    // verified, false, misleading, unverifiable, mixed
      "confidence_score": "float",        // 0.0 - 1.0
      "credibility_score": "int",         // 0 - 100
      "sources": [/* source objects */],
      "red_flags": [/* red flag objects */],
      "context": "string|null"
    }],
    "total_claims_extracted": "int",
    "total_claims_verified": "int",
    "processing_metadata": {}
  },

  "assessment": {
    "factuality_score": "int",           // 0-100
    "credibility_score": "int",          // 0-100
    "red_flag_count": "int",
    "primary_verdict": "string",         // Verified, False, Misleading, Unverifiable
    "brief_summary": "string",           // Max 260 chars for X/Twitter
    "detailed_assessment": "string",     // Full neutral assessment
    "confidence_level": "string",        // high, medium, low
    "graphic_data": {},                  // Optional: for visual generation
    "key_findings": ["string"]
  },

  // Timestamps (flat structure)
  "created_at": "ISODate",               // When document was created
  "updated_at": "ISODate",               // Last update time
  "processed_at": "ISODate|null",        // When fact-checking completed
  "published_at": "ISODate|null",        // When response was published

  // Publishing Information
  "published_tweet_id": "string|null",   // ID of published response tweet

  // Error Tracking
  "error_message": "string|null",
  "error_details": {},
  "error_tracking": {
    "has_errors": "boolean",
    "error_count": "int",
    "errors": [{
      "timestamp": "ISODate",
      "service": "string",
      "error": "string"
    }]
  },

  // Locking Mechanism (for concurrent processing)
  "locked": "boolean",
  "locked_by": "string|null",            // Service instance ID
  "locked_at": "ISODate|null"
}
```

#### Indexes

1. **session_id** (unique): Fast lookup by session ID
2. **processing_status**: Query documents by status
3. **mention_tweet_id**: Find documents by mention tweet
4. **original_tweet_id**: Find documents by original tweet
5. **tweet_id**: Find documents by primary tweet being fact-checked
6. **created_at** (descending): Chronological ordering
7. **updated_at** (descending): Recently updated documents
8. **locked + processing_status** (compound): Document claiming for concurrent processing
9. **published_tweet_id**: Track published responses

### 2. `fcg_gemini_cache`

Cache collection for Gemini API responses to reduce costs and improve performance.

#### Schema Structure

```javascript
{
  "_id": "ObjectId",
  "cache_key": "string",                // Hash of request parameters
  "request_data": {},                   // Original request
  "response_data": {},                  // Cached response
  "created_at": "ISODate",
  "expires_at": "ISODate",
  "hit_count": "int"                    // Number of cache hits
}
```

### 3. `fcg_error_logs`

Dedicated collection for error logging and monitoring.

#### Schema Structure

```javascript
{
  "_id": "ObjectId",
  "timestamp": "ISODate",
  "service": "string",                  // FCG_GEMINI, FCG_XBOT, etc.
  "session_id": "string|null",
  "error_type": "string",
  "error_message": "string",
  "stack_trace": "string",
  "context": {}
}
```

### 4. `system_logs`

System-level logs for database initialization and maintenance.

#### Schema Structure

```javascript
{
  "_id": "ObjectId",
  "type": "string",                     // initialization, maintenance, etc.
  "created_at": "ISODate",
  "status": "string",
  "message": "string"
}
```

## Processing Status Workflow

```
NEW → PROCESSING → COMPLETED → PUBLISHED
              ↓
            ERROR
```

- **NEW**: Document created by X Bot, awaiting fact-checking
- **PROCESSING**: Being processed by FCG Gemini service
- **COMPLETED**: Fact-checking complete, ready for publishing
- **PUBLISHED**: Response posted to X/Twitter
- **ERROR**: Processing failed (with error details)

## Verification Status Values

- **verified**: Claim is accurate and verified
- **false**: Claim is demonstrably false
- **misleading**: Claim contains misleading information
- **unverifiable**: Cannot verify with available sources
- **mixed**: Contains both verified and false elements

## Confidence Levels

- **high**: 80-100% confidence in assessment
- **medium**: 50-79% confidence
- **low**: <50% confidence

## Document Locking

The locking mechanism prevents duplicate processing in multi-instance deployments:

1. Service attempts to claim document atomically
2. Sets `locked=true`, `locked_by=instance_id`, `locked_at=timestamp`
3. Processes document
4. Releases lock on completion/error
5. Stuck locks (>5 minutes) are auto-released

## Migration Notes

### Timestamp Structure Change

**Old (nested):**
```javascript
{
  "timestamps": {
    "created_at": "ISODate",
    "processed_at": "ISODate",
    "published_at": "ISODate"
  }
}
```

**New (flat):**
```javascript
{
  "created_at": "ISODate",
  "updated_at": "ISODate",
  "processed_at": "ISODate",
  "published_at": "ISODate"
}
```

The `from_dict()` method in `fcg_schemas.py` supports both formats for backward compatibility.

## Database Configuration

- **Host**: MongoDB Atlas
- **Cluster**: signifynews.quaboim.mongodb.net
- **Database**: signify_fcg
- **User**: kj_db_user (read/write access)

## Setup

Run `setup_database.py` to initialize:
- Create collections
- Create indexes
- Insert initialization documents

```bash
python3 setup_database.py
```

## Monitoring

Query examples for monitoring:

```javascript
// Documents awaiting processing
db.signify_fcg_pipeline.find({processing_status: "new"}).count()

// Stuck locks (over 5 minutes old)
db.signify_fcg_pipeline.find({
  locked: true,
  locked_at: {$lt: new Date(Date.now() - 5*60*1000)}
})

// Error rate
db.signify_fcg_pipeline.find({
  processing_status: "error",
  created_at: {$gte: new Date(Date.now() - 24*60*60*1000)}
}).count()

// Recently published
db.signify_fcg_pipeline.find({
  processing_status: "published",
  published_at: {$gte: new Date(Date.now() - 60*60*1000)}
})
```
