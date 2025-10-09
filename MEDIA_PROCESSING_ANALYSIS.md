# Media Processing Issue - Analysis & Fix Plan

## 🔍 Problem Statement

**Claims are only being extracted from text. Media (images, videos) in tweets are not being processed by Gemini.**

**Example Session:** `1975955364857499682_20251009_031647`
- Original tweet contains video: `https://x.com/EricLDaugh/status/1973003991035367757/video/1`
- **Media URLs in document:** 0 (empty)
- **Claims extracted:** Only from text, nothing from video content

---

## 🐛 Root Cause Analysis

### Issue 1: X Bot Extracts Media But Doesn't Save It

**File:** `services/x_mention_bot.py`

**Lines 577-583** - Media IS extracted from Twitter API:
```python
# Get media items
media_items = []
if includes and 'media' in includes:
    if hasattr(tweet, 'attachments') and tweet.attachments and 'media_keys' in tweet.attachments:
        for media_key in tweet.attachments['media_keys']:
            for media in includes['media']:
                if media.media_key == media_key:
                    media_items.append(media)
```

**Line 589** - Media is stored in mention_data:
```python
processed_mentions.append({
    'tweet': tweet,
    'author': author,
    'referenced_tweet': referenced_tweet,
    'media': media_items,  # ✅ Media is here!
    'includes': includes
})
```

**Line 728** - BUT media_urls is hardcoded as empty:
```python
raw_tweet = {
    'text': original_tweet_text,
    'author_username': original_author_username,
    'mention_tweet_url': mention_tweet_url,
    'original_tweet_urls': original_tweet_urls,
    'created_at': tweet.created_at.isoformat(),
    'embedded_urls': embedded_urls,
    'media_urls': [],  # ❌ HARDCODED EMPTY - Media never saved!
}
```

**Result:** Media extracted from API but thrown away before saving to MongoDB.

---

### Issue 2: Referenced Tweet Media Never Extracted

When a user mentions @SignifyNews in a reply, they're asking to fact-check the **original tweet** they replied to (the referenced_tweet).

**Current behavior:**
- Mention tweet media IS extracted (but not saved)
- Referenced tweet media NOT extracted at all

**Example:**
```
User: "@SignifyNews check this!" (mentions)
  └─ Replying to: Original tweet with VIDEO (this is what needs fact-checking)
```

Currently, we extract media from the mention (user's request) but NOT from the original tweet being fact-checked.

---

### Issue 3: No verification_content Structure

**File:** `services/fcg_gemini_service.py` (Lines 110-130)

Current fallback creates empty media:
```python
verification_content = {
    'mention_tweet': {...},
    'original_tweet': {'text': tweet_text, ...},
    'retweet_chain': related_tweets,
    'all_media': [],  # ❌ Always empty
    'all_external_links': [],
    'content_summary': {
        'has_images': False,  # ❌ Always false
        'has_videos': False,   # ❌ Always false
        ...
    }
}
```

**Result:** Gemini service never receives media information.

---

### Issue 4: Gemini Only Processes Text

**File:** `services/gemini_prompt_engine.py`

**Lines 858-861** - Current API call:
```python
response = await self.client.aio.models.generate_content(
    model=self.model_name,
    contents=prompt,  # ❌ TEXT ONLY
    config=types.GenerateContentConfig(...)
)
```

**What's needed for multimodal:**
```python
# For images/videos, contents should be a list of Parts:
contents=[
    types.Part.from_text(prompt),
    types.Part.from_bytes(image_data, mime_type='image/jpeg'),
    types.Part.from_uri(video_url, mime_type='video/mp4')
]
```

**Result:** Even if media URLs were provided, they wouldn't be submitted to Gemini.

---

## 📊 Complete Data Flow (Current vs. Required)

### Current Flow (Broken)

```
Twitter API Response
  └─ media_items extracted (lines 577-583)
       └─ Stored in mention_data['media'] (line 589)
            └─ ❌ LOST - Never saved to raw_tweet (line 728: media_urls=[])
                 └─ MongoDB document has no media
                      └─ Gemini service receives no media
                           └─ Only text processed
```

### Required Flow (Fixed)

```
Twitter API Response
  ├─ Mention tweet media extracted
  └─ Referenced tweet media extracted (ORIGINAL being fact-checked)
       ├─ Extract media URLs + metadata (type, dimensions, duration)
       ├─ Build all_media array with full details
       └─ Save to MongoDB in verification_content structure
            └─ Gemini service receives verification_content with all_media
                 ├─ Download image/video files
                 ├─ Build multimodal content array:
                 │   └─ [Part.from_text(), Part.from_bytes(image), Part.from_uri(video)]
                 └─ Submit to Gemini API with multimodal content
                      └─ Gemini analyzes text + images + videos
                           └─ Extract claims from ALL content types
```

---

## 🔧 Required Changes

### Change 1: X Bot - Extract Referenced Tweet Media

**File:** `services/x_mention_bot.py` (Line ~654)

**Add after getting referenced_tweet text:**

```python
# Extract media from referenced tweet (the content being fact-checked)
referenced_media = []
if referenced_tweet:
    includes = mention_data.get('includes', {})
    if includes and 'media' in includes:
        if hasattr(referenced_tweet, 'attachments') and referenced_tweet.attachments:
            media_keys = referenced_tweet.attachments.get('media_keys', [])
            for media_key in media_keys:
                for media in includes['media']:
                    if media.media_key == media_key:
                        referenced_media.append({
                            'type': media.type,  # 'photo', 'video', 'animated_gif'
                            'url': media.url if hasattr(media, 'url') else None,
                            'preview_url': getattr(media, 'preview_image_url', None),
                            'duration_ms': getattr(media, 'duration_ms', None),
                            'width': getattr(media, 'width', None),
                            'height': getattr(media, 'height', None),
                            'variants': self._extract_video_variants(media) if media.type in ['video', 'animated_gif'] else []
                        })
```

---

### Change 2: X Bot - Build verification_content Structure

**File:** `services/x_mention_bot.py` (Line ~740)

**Add before creating document:**

```python
# Build comprehensive verification_content structure
verification_content = {
    'mention_tweet': {
        'text': tweet.text,
        'author_username': mention_author_username,
        'tweet_id': str(tweet.id)
    },
    'original_tweet': {
        'text': original_tweet_text,
        'author_username': original_author_username,
        'tweet_id': original_tweet_id,
        'created_at': referenced_tweet.created_at.isoformat() if referenced_tweet and hasattr(referenced_tweet, 'created_at') else None
    },
    'retweet_chain': related_tweets,
    'all_media': self._build_all_media_array(referenced_media, original_tweet_id, original_author_username),
    'all_external_links': self._build_external_links_array(embedded_urls),
    'content_summary': {
        'has_images': any(m['type'] == 'photo' for m in referenced_media),
        'has_videos': any(m['type'] in ['video', 'animated_gif'] for m in referenced_media),
        'has_external_links': len(embedded_urls) > 0,
        'has_retweet_chain': len(related_tweets) > 0,
        'total_claims_sources': 1 + len(related_tweets),
        'total_media_items': len(referenced_media)
    }
}

# Add to document
document = {
    ...
    'verification_content': verification_content,  # NEW
    ...
}
```

---

### Change 3: X Bot - Helper Methods for Media Processing

**File:** `services/x_mention_bot.py`

**Add new methods:**

```python
def _extract_video_variants(self, media) -> List[Dict]:
    """Extract video variants with quality info"""
    variants = []
    if hasattr(media, 'variants'):
        for variant in media.variants:
            if getattr(variant, 'content_type', '').startswith('video/'):
                variants.append({
                    'url': variant.url,
                    'content_type': variant.content_type,
                    'bit_rate': getattr(variant, 'bit_rate', 0)
                })
    return sorted(variants, key=lambda x: x['bit_rate'], reverse=True)

def _build_all_media_array(self, media_items: List[Dict], source_tweet_id: str, source_author: str) -> List[Dict]:
    """Build standardized all_media array for Gemini processing"""
    all_media = []
    for media in media_items:
        media_obj = {
            'media_type': media['type'],
            'source_tweet_id': source_tweet_id,
            'source_author': source_author,
            'url': media.get('url'),
            'preview_image_url': media.get('preview_url'),
            'width': media.get('width'),
            'height': media.get('height')
        }

        if media['type'] in ['video', 'animated_gif']:
            media_obj['duration_ms'] = media.get('duration_ms')
            media_obj['variants'] = media.get('variants', [])
            # Use best quality variant
            if media_obj['variants']:
                media_obj['url'] = media_obj['variants'][0]['url']

        all_media.append(media_obj)

    return all_media

def _build_external_links_array(self, embedded_urls: List[Dict]) -> List[Dict]:
    """Build standardized external links array"""
    return [
        {
            'url': url.get('url') if isinstance(url, dict) else url,
            'display_url': url.get('display_url') if isinstance(url, dict) else None,
            'title': url.get('title') if isinstance(url, dict) else None,
            'description': url.get('description') if isinstance(url, dict) else None
        }
        for url in embedded_urls
    ]
```

---

### Change 4: Gemini Service - Download Media Files

**File:** `services/fcg_gemini_service.py`

**Add new method:**

```python
async def _download_media(self, media_url: str, media_type: str) -> Optional[bytes]:
    """Download media file from URL"""
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(media_url) as response:
                if response.status == 200:
                    return await response.read()
                else:
                    logger.error(f"Failed to download media: {response.status}")
                    return None
    except Exception as e:
        logger.error(f"Error downloading media from {media_url}: {e}")
        return None
```

---

### Change 5: Gemini Engine - Multimodal API Request

**File:** `services/gemini_prompt_engine.py`

**Update _make_grounding_request() method:**

```python
async def _make_grounding_request(
    self,
    prompt: str,
    verification_content: Dict[str, Any] = None,
    dynamic_threshold: float = 0.3,
    attempt: int = 1
) -> Any:
    """Make a Gemini API request with Google Search grounding and multimodal support."""

    logger.info(f"🔍 Grounding request attempt {attempt} (basic google_search grounding)")

    # Build multimodal content if media present
    content_parts = [types.Part.from_text(prompt)]

    if verification_content:
        all_media = verification_content.get('all_media', [])

        for media in all_media:
            media_type = media.get('media_type')
            media_url = media.get('url')

            if not media_url:
                continue

            # Download media
            media_bytes = await self._download_media(media_url)
            if not media_bytes:
                continue

            # Add to content
            if media_type == 'photo':
                content_parts.append(
                    types.Part.from_bytes(
                        data=media_bytes,
                        mime_type='image/jpeg'
                    )
                )
                logger.info(f"  📷 Added image to analysis: {len(media_bytes)} bytes")

            elif media_type in ['video', 'animated_gif']:
                # For videos, use file upload API
                uploaded_file = await self.client.aio.files.upload(
                    file=media_bytes,
                    mime_type='video/mp4'
                )
                content_parts.append(types.Part.from_uri(uploaded_file.uri))
                logger.info(f"  🎥 Added video to analysis: {media.get('duration_ms', 0)/1000:.1f}s")

    # Use basic Google Search grounding
    grounding_tool = types.Tool(
        google_search=types.GoogleSearch()
    )

    # Make API request with multimodal content
    response = await self.client.aio.models.generate_content(
        model=self.model_name,
        contents=content_parts,  # ✅ TEXT + IMAGES + VIDEOS
        config=types.GenerateContentConfig(
            tools=[grounding_tool],
            response_modalities=["TEXT"],
            temperature=0.3,
            top_p=0.95,
            top_k=40,
            max_output_tokens=8192
        )
    )

    return response

async def _download_media(self, url: str) -> Optional[bytes]:
    """Download media file from URL"""
    try:
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as response:
                if response.status == 200:
                    return await response.read()
                return None
    except Exception as e:
        logger.error(f"Error downloading media: {e}")
        return None
```

---

### Change 6: Update Prompt to Emphasize Media Analysis

**File:** `services/gemini_prompt_engine.py` (Line ~140-161)

**Current prompt mentions media but doesn't submit it. Update to:**

```python
if all_media:
    content_section += f"\n### MEDIA CONTENT ({len(all_media)} items):\n"
    content_section += "**CRITICAL**: The following media files have been uploaded to you:\n"
    content_section += "- **ANALYZE THE ACTUAL IMAGES/VIDEOS** submitted with this request\n"
    content_section += "- Extract ALL visible text, claims, and assertions from the media\n"
    content_section += "- For videos: Extract speech, captions, on-screen text\n"
    content_section += "- Check for signs of manipulation, deepfakes, AI generation\n"
    content_section += "- Verify media authenticity using reverse image search\n\n"
```

---

## 📋 Implementation Checklist

### Phase 1: X Bot Media Extraction ✅
- [ ] Extract referenced tweet media (not just mention media)
- [ ] Add `_extract_video_variants()` helper method
- [ ] Add `_build_all_media_array()` helper method
- [ ] Add `_build_external_links_array()` helper method
- [ ] Build complete `verification_content` structure
- [ ] Save `verification_content` to MongoDB document

### Phase 2: Gemini Service Media Download ✅
- [ ] Add `_download_media()` method to fcg_gemini_service.py
- [ ] Add aiohttp dependency to requirements.txt
- [ ] Test media download with Twitter CDN URLs

### Phase 3: Gemini Engine Multimodal ✅
- [ ] Update `_make_grounding_request()` to accept verification_content
- [ ] Add `_download_media()` method to gemini_prompt_engine.py
- [ ] Build multimodal content_parts array
- [ ] Use `Part.from_bytes()` for images
- [ ] Use file upload API for videos
- [ ] Update prompt to emphasize media analysis

### Phase 4: Testing ✅
- [ ] Test with image-only tweet
- [ ] Test with video-only tweet
- [ ] Test with text + image + video
- [ ] Test with multiple images
- [ ] Verify claims extracted from media content
- [ ] Check grounding still works with multimodal

### Phase 5: Monitoring ✅
- [ ] Add media processing stats to service statistics
- [ ] Log media download successes/failures
- [ ] Track multimodal API costs
- [ ] Monitor media file sizes

---

## 🎯 Expected Outcome

**Before (Current):**
```json
{
  "session_id": "1975955364857499682_20251009_031647",
  "raw_tweet": {
    "text": "🚨 BREAKING: SecWar Pete Hegseth...",
    "media_urls": []  // ❌ Empty
  },
  "claims": [
    "SecWar Pete Hegseth NUKES fat generals..."  // Only text
  ]
}
```

**After (Fixed):**
```json
{
  "session_id": "1975955364857499682_20251009_031647",
  "verification_content": {
    "all_media": [
      {
        "media_type": "video",
        "url": "https://video.twimg.com/...",
        "duration_ms": 45000,
        "source_tweet_id": "1973003991035367757"
      }
    ],
    "content_summary": {
      "has_videos": true,
      "total_media_items": 1
    }
  },
  "claims": [
    "SecWar Pete Hegseth NUKES fat generals...",  // From text
    "Pentagon announces new twice-yearly PT test", // From video speech
    "Video shows Pete Hegseth speaking at podium" // From video visual
  ]
}
```

---

## 📈 Impact

**Media Processing Rate:**
- Current: 0% (all media ignored)
- Expected: 95%+ (download failures may occur)

**Claim Extraction:**
- Current: Text only
- Expected: Text + images + videos + audio

**API Cost:**
- Image processing: ~2x text-only cost
- Video processing: ~5-10x text-only cost (depends on duration)
- Worth it for comprehensive fact-checking

---

## ⚠️ Considerations

1. **Download Timeouts**: Twitter media CDN may be slow
   - Solution: 30-second timeout, fallback to text-only if fails

2. **File Size Limits**: Gemini has upload limits
   - Images: 20MB per image
   - Videos: Check API docs for limits

3. **Video Processing Time**: Videos take longer to analyze
   - May need to increase processing timeout

4. **API Costs**: Multimodal requests cost more
   - Monitor costs closely
   - Consider image/video limits per user

5. **Twitter CDN Access**: May need authentication
   - Test if public URLs work
   - May need to proxy through our server

---

**This is a critical missing feature. Without media processing, we can't fact-check visual misinformation, which is a large portion of viral content.**
