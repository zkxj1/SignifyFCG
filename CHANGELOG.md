# Changelog

All notable changes to the Signify FCG project will be documented in this file.

## [1.3.0] - 2025-10-08

### Added
- **Rate Limiting System**: User-based rate limiting to prevent abuse
  - Maximum 10 mentions per user per day
  - Automatic rate limit exceeded responses
  - `user_rate_limits` MongoDB collection for tracking
  - Daily reset at midnight UTC
  - Graceful handling with friendly user notifications
  - Fail-open design (allows through on error)

- **Documentation**:
  - `docs/RATE_LIMITING.md`: Complete rate limiting documentation
  - `docs/FUTURE_DEDUPLICATION.md`: Comprehensive plan for story-level and claim-level deduplication
  - `deploy_to_aws.sh`: Automated AWS deployment script

### Changed
- **X Mention Bot** (`services/x_mention_bot.py`):
  - Added rate limit checking before processing mentions
  - Creates special `rate_limited` documents for exceeded users
  - Tracks statistics for rate limited users
  - Updated service file to point to new bot location

- **Systemd Service**:
  - Updated `signify-fcg-xbot.service` to run `run_x_mention_bot.py`
  - Fixed security hardening issues causing 203/EXEC errors
  - Changed `MemoryLimit` to `MemoryMax` (systemd deprecation)

### Fixed
- FCG Gemini port 8080 conflict handling
- Service deployment and restart procedures

---

## [1.2.0] - 2025-10-08

### Added
- **Comprehensive Multi-Source Verification**: Complete rewrite of verification pipeline
  - Collects and verifies content from mention tweet + original tweet + context
  - Follows retweet chains up to 3 levels deep
  - Extracts and verifies claims from images (with reverse image search notes)
  - Extracts and verifies claims from videos and audio
  - Follows and verifies external links and their content
  - Identifies core claims vs duplicate claims across sources
  - Verifies each unique claim only once for efficiency

- **Production Mode Control**: New `PRODUCTION_MODE` environment variable
  - `PRODUCTION_MODE=false` (default): Process mentions but do NOT publish to Twitter
  - `PRODUCTION_MODE=true`: Full production mode with Twitter publishing
  - Safe default prevents accidental posting during development/testing
  - Response text logged when not publishing

- **Enhanced Data Collection (fcg_xbot.py)**:
  - Comprehensive media collection (photos, videos, audio with URLs and metadata)
  - External link extraction with titles and descriptions
  - Recursive retweet chain following (up to 3 levels)
  - `verification_content` structure aggregates all sources
  - Content summary flags (has_images, has_videos, has_external_links, etc.)

- **Enhanced Gemini Prompt Engine**:
  - Multi-source claim extraction from all content types
  - Core vs duplicate claim identification logic
  - Priority-based verification (core claims first)
  - Media verification instructions (reverse image search, video authenticity)
  - External link content extraction and verification
  - Enhanced JSON output with claim_source, is_core, is_duplicate fields
  - Media verification and link verification result fields

### Changed
- **X Bot Document Structure**: Added `verification_content` field with comprehensive data
  - `mention_tweet`: User's verification request
  - `original_tweet`: Primary content to verify
  - `retweet_chain`: Up to 3 levels of retweets
  - `all_media`: All images/videos/audio from all sources
  - `all_external_links`: All external URLs from all sources
  - `content_summary`: Metadata about content types present

- **Gemini Verification Workflow**: Now processes multiple content types
  - Step 1: Extract claims from ALL sources (text, images, videos, links, retweets)
  - Step 1.5: Identify core claims and deduplicate across sources
  - Step 2: Verify only unique claims (skip duplicates)
  - Step 3: Apply verification results to all duplicate instances

- **FCG Gemini Service**: Updated to use `verification_content` structure
  - Backward compatible with legacy documents
  - Logs content summary (sources, media items, external links)

- **X Bot Publishing Behavior**: Now controlled by `PRODUCTION_MODE` environment variable
  - Default `PRODUCTION_MODE=false` prevents accidental Twitter posting
  - Must explicitly set `PRODUCTION_MODE=true` to publish to Twitter
  - Safe for development, testing, and staging environments

### Fixed
- AttributeError when accessing verification_content from Pydantic model
- Proper handling of document dict conversion

### Documentation
- Updated README.md with multi-source verification capabilities
- Updated PRODUCTION_READY.md with new features
- Updated CHANGELOG.md with version 1.2.0

## [1.1.0] - 2025-01-08

### Added
- **X Bot Test Mode**: Environment-based testing for specific mentions
  - `TEST_MODE` environment variable to enable test mode
  - `TARGET_MENTION_ID` to specify mention (blank = earliest mention)
  - Test mode collects mention without publishing to Twitter
  - Exits after one cycle for isolated testing

- **Pipeline Reset Script**: One-command pipeline cleanup
  - `reset_pipeline_remote.sh` for local execution
  - `reset_pipeline.sh` for AWS server execution
  - Clears MongoDB collection
  - Restarts both services
  - No confirmation required for automation

- **Atomic Database Operations**: Enhanced data consistency
  - Lock ownership verification on document updates
  - Prevents race conditions when locks timeout
  - Applied to both success and error paths
  - Warns when document was released/reclaimed

### Changed
- **X Bot Collection Method**: Switched from search to notifications API
  - Now uses `get_users_mentions` instead of `search_recent_tweets`
  - Checks database for duplicates instead of time-based filtering
  - Processes ALL mentions, not just recent ones
  - Better reliability and no time window limitations

- **Environment Variables**:
  - Added `TEST_MODE` (default: false)
  - Added `TARGET_MENTION_ID` (default: empty)

### Fixed
- X API authentication in test suite to match fcg_xbot implementation
- Document claiming race condition vulnerability
- Health endpoint timeout issues during processing

### Documentation
- Updated README.md with test mode and reset script usage
- Updated PRODUCTION_READY.md with new features
- Added comprehensive monitoring commands
- Updated .env.example with new test mode parameters

## [1.0.0] - 2025-01-07

### Initial Release
- Complete FCG architecture replacing AG1-4 pipeline
- Single-service fact-checking with Gemini AI
- MongoDB integration with simplified schema
- X Bot for mention collection and response publishing
- Web search grounding via Google Custom Search
- Health monitoring endpoint
- Systemd service configuration
- Docker containerization support
- Comprehensive test suite
- AWS deployment scripts
- Full documentation

### Performance
- 60% cost reduction ($0.02-0.03 vs $0.06-0.08 per verification)
- 66% faster processing (15-30s vs 60-90s)
- 75% code complexity reduction (1 service vs 4 agents)
- Single API call for complete verification

---

## Version History

- **1.2.0** (Oct 8, 2025): Multi-source verification, image/video/audio support, retweet chains, external links, claim deduplication
- **1.1.0** (Jan 8, 2025): Test mode, reset script, atomic operations, notifications API
- **1.0.0** (Jan 7, 2025): Initial production-ready release
