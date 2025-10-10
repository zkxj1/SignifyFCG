# Claude Code Instructions - Signify FCG

## MCP Configuration

ALWAYS connect to the following MCP servers when starting Claude Code sessions:

### 1. Context7 MCP Server
- **Purpose**: API documentation and library research
- **Status**: Auto-configured
- **Usage**: Always use Context7 when researching APIs
- **Configuration Command**:
  ```bash
  claude mcp add context7 -- npx -y @upstash/context7-mcp --api-key ctx7sk-e3164198-6168-458e-a555-eb263fa8cb68
  ```

### 2. MongoDB MCP Server
- **Purpose**: Direct MongoDB database access for Signify FCG
- **Status**: Configured and connected
- **Connection**: MongoDB Atlas cluster (signify_fcg database)
- **Configuration Command**:
  ```bash
  claude mcp add-json mongodb '{"command":"npx","args":["mongo-mcp","mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority"]}'
  ```

### Verification
To verify all MCP connections are active, run:
```bash
claude mcp list
```

Expected output should show both servers connected:
- context7: ✓ Connected
- mongodb: ✓ Connected

This ensures consistent access to both Context7 and MongoDB MCP functionality for all Claude Code operations.

## Project-Specific Guidelines

- Use MongoDB MCP to update values in the database
- Use Context7 for researching social media platform APIs (Twitter, Facebook, Instagram, etc.)
- This project contains FCG (Fact-Checking Gateway) services for Gemini and XBot integration
- **ALWAYS check README.md** before making infrastructure or deployment changes

## Multimodal Media Processing Architecture (v1.4.0)

### Image Processing (NEW - v1.4.0)
**Correct Approach (Direct Download):**
1. X Bot extracts image URLs from Twitter API media attachments
2. Stores complete image metadata in `verification_content.all_media` array:
   ```python
   {
       'media_type': 'photo',
       'url': 'https://pbs.twimg.com/media/...',
       'width': 1200,
       'height': 675,
       'source_tweet_id': '123456',
       'source_author': 'username'
   }
   ```
3. Gemini service downloads images using aiohttp from direct URLs
4. Images uploaded to Gemini API for multimodal analysis
5. Temporary image files deleted after upload

**Implementation:**
- `services/x_mention_bot.py`:
  - `_extract_media_data()`: Extracts complete media metadata
  - `_detect_media_types()`: Detects media presence flags
- `services/gemini_prompt_engine.py`:
  - `_download_image_from_url()`: Downloads images via aiohttp
  - `_make_grounding_request()`: Processes `all_media` array and uploads to Gemini

### Video Processing (ENHANCED - v1.4.0)
**Correct Approach (yt-dlp):**
1. X Bot detects IF video exists (has_videos: true/false)
2. Stores complete video metadata in `verification_content.all_media` array:
   ```python
   {
       'media_type': 'video',
       'preview_image_url': 'https://pbs.twimg.com/...',
       'duration_ms': 12000,
       'width': 1920,
       'height': 1080,
       'source_tweet_id': '123456',
       'source_author': 'username'
   }
   ```
3. Gemini service constructs tweet URL from source info
4. Downloads video using yt-dlp (handles all Twitter video formats)
5. Video uploaded to Gemini for multimodal analysis
6. Temporary video file deleted after upload

**Do NOT:**
- Extract video URLs from Twitter API responses (fragile, breaks easily)
- Attempt complex media variant extraction from Twitter API
- Store video URLs in MongoDB (unnecessary - yt-dlp handles resolution)

**yt-dlp Benefits:**
- Universal downloader (1000+ platforms: Twitter, YouTube, TikTok, Instagram)
- Robust and maintained by community
- Simple tweet URL → video file conversion
- Proven approach from Signify 2.0

**Implementation:**
- `services/x_mention_bot.py`: `_extract_media_data()` method
- `services/gemini_prompt_engine.py`:
  - `_download_video_from_tweet()`: yt-dlp video download
  - `_make_grounding_request()`: Multimodal content builder
- `requirements.txt`: `yt-dlp>=2024.0.0`, `aiohttp>=3.9.0`

### URL Resolution (FIXED - v1.4.0)
**t.co Shortened URL Resolution:**
1. X Bot extracts `expanded_url` from Twitter API (NOT t.co shortlink)
2. Stores both `url` and `expanded_url` fields for compatibility
3. Includes `unwound_url` if available (final destination)
4. Gemini receives actual destination URL for verification

**External Links Structure:**
```python
'all_external_links': [
    {
        'url': 'https://actualwebsite.com/article',
        'expanded_url': 'https://actualwebsite.com/article',  # NOT t.co!
        'display_url': 'actualwebsite.com/article',
        'unwound_url': 'https://realurl.com/page',
        'title': 'Article Title',
        'description': 'Preview text',
        'source_tweet_id': '123456',
        'source_author': 'username'
    }
]
```

**Implementation:**
- `services/x_mention_bot.py`:
  - `_extract_urls()`: Gets `expanded_url` from Twitter API
  - `_build_external_links_array()`: Stores both `url` and `expanded_url`
- Fix: Field name mismatch resolved (prompt expected `expanded_url`)

## Service Management

**AWS Production Server:**
- IP: `3.16.173.92`
- SSH Key: `SignifyFCG.pem` (in project root)
- Project Dir: `/home/ubuntu/signify_fcg`

**Quick Commands:**

Stop Services:
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'pkill -f run_x_mention_bot'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'pkill -f fcg_gemini_service'
```

Start Services:
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'cd /home/ubuntu/signify_fcg && nohup venv/bin/python3 run_x_mention_bot.py > xbot.log 2>&1 &'
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'cd /home/ubuntu/signify_fcg && nohup venv/bin/python3 services/fcg_gemini_service.py > gemini_service.log 2>&1 &'
```

Check Status:
```bash
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 'ps aux | grep -E "run_x_mention_bot|fcg_gemini_service" | grep -v grep'
```

**See README.md for complete service management documentation.**

## Response Style

- **Always explain your reasoning**: Before taking any action, explain your thought process and reasoning step-by-step
- **Show your analysis**: When examining code or data, explicitly describe what you're looking for and what you find
- **Describe your approach**: When solving problems, outline your strategy before implementing it
- **Be verbose about decisions**: Explain why you chose a particular approach over alternatives
- **Check existing documentation**: Review README.md and related docs before making changes
- **Reference Signify 2.0**: Check `/Users/konstantinjanashvili/Signify/Signify_2_0` for proven patterns
