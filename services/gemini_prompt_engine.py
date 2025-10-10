#!/usr/bin/env python3
"""
Gemini Multi-Step Prompt Engine
Handles the complete fact-checking workflow in a single API call
"""

import os
import json
import hashlib
import logging
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
try:
    # Try new SDK format
    from google import genai
    from google.genai import types
except ImportError:
    # Fallback to older SDK format
    import google.generativeai as genai
    types = None

logger = logging.getLogger(__name__)


class GeminiPromptEngine:
    """
    Multi-step prompt engine for Gemini 2.5 Flash.
    Processes claim extraction, verification, assessment, and formatting
    in a single structured conversation.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        model_name: str = "gemini-2.5-flash",
        enable_cache: bool = True
    ):
        """
        Initialize Gemini prompt engine.

        Args:
            api_key: Gemini API key
            model_name: Model to use
            enable_cache: Whether to cache responses
        """
        self.api_key = api_key or os.getenv('GEMINI_API_KEY')
        if not self.api_key:
            raise ValueError("Gemini API key required (set GEMINI_API_KEY env var)")

        # Initialize Gemini client
        os.environ['GOOGLE_API_KEY'] = self.api_key

        if types:  # New SDK format
            self.client = genai.Client()
            self.model_name = model_name
            # Configure Google Search grounding (basic version)
            # Note: google_search_retrieval requires Vertex AI
            # Using google_search for Gemini API with paid account
            self.grounding_tool = types.Tool(
                google_search=types.GoogleSearch()
            )
        else:  # Older SDK format
            genai.configure(api_key=self.api_key)
            self.client = None
            self.model_name = model_name
            self.grounding_tool = None

        self.enable_cache = enable_cache
        self.cache = None

        logger.info(f"Initialized GeminiPromptEngine with {model_name}")

    def build_multi_step_prompt(
        self,
        verification_content: Dict[str, Any],
        mention_author: str,
        original_author: str
    ) -> str:
        """
        Build the comprehensive multi-step prompt for Gemini with support for
        multiple content types: text, images, videos, external links, and retweet chains.

        Args:
            verification_content: Comprehensive content structure from X Bot containing:
                - mention_tweet: The tweet tagging @SignifyNews
                - original_tweet: The tweet being replied to (if any)
                - retweet_chain: Chain of retweets up to 3 levels deep
                - all_media: All images, videos, audio from all tweets
                - all_external_links: All external links from all tweets
                - content_summary: Flags for content types present
            mention_author: Username who mentioned @SignifyNews
            original_author: Author of the original tweet

        Returns:
            Complete multi-step prompt string
        """
        content_summary = verification_content.get('content_summary', {})

        # Build comprehensive content section
        content_section = "## CONTENT TO VERIFY:\n\n"

        # 1. Mention Tweet Context
        mention_tweet = verification_content.get('mention_tweet', {})
        if mention_tweet:
            content_section += f"""### MENTION TWEET (User Request):
- Author: @{mention_tweet.get('author_username', mention_author)}
- Text: "{mention_tweet.get('text', '')}"
- Purpose: User asking for fact-check verification
- Additional Context: Any specific concerns or questions from the user

"""

        # 2. Original Tweet (Primary Verification Target)
        original_tweet = verification_content.get('original_tweet', {})
        if original_tweet:
            content_section += f"""### ORIGINAL TWEET (Primary Target):
- Author: @{original_tweet.get('author_username', original_author)}
- Text: "{original_tweet.get('text', '')}"
- Created: {original_tweet.get('created_at', 'unknown')}
- **This is the main content to verify**

"""

        # 3. Retweet Chain (if exists)
        retweet_chain = verification_content.get('retweet_chain', [])
        if retweet_chain:
            content_section += f"### RETWEET CHAIN ({len(retweet_chain)} levels deep):\n"
            content_section += "**IMPORTANT**: For retweet chains, trace back to the ORIGINAL source and verify that content.\n\n"
            for i, tweet in enumerate(retweet_chain, 1):
                content_section += f"""**Level {i} Tweet**:
- Author: @{tweet.get('author_username', 'unknown')}
- Text: "{tweet.get('text', '')}"
- Created: {tweet.get('created_at', 'unknown')}

"""

        # 4. Media Content (Images, Videos, Audio)
        all_media = verification_content.get('all_media', [])
        if all_media:
            content_section += f"\n### MEDIA CONTENT ({len(all_media)} items):\n"
            content_section += "**CRITICAL**: The following media files have been uploaded to you:\n"
            content_section += "- **ANALYZE THE ACTUAL IMAGES/VIDEOS** submitted with this request\n"
            content_section += "- Extract ALL visible text, claims, and assertions from the media\n"
            content_section += "- For videos: Extract speech, captions, on-screen text\n"
            content_section += "- Check for signs of manipulation, deepfakes, AI generation\n"
            content_section += "- Verify media authenticity using reverse image search\n"
            content_section += "- For videos/audio: Extract transcript and verify claims\n"
            content_section += "- Check for signs of manipulation, AI generation, or falsification\n\n"

            for i, media in enumerate(all_media, 1):
                media_type = media.get('media_type', 'unknown')
                content_section += f"""**Media {i}** ({media_type}):
- Source Tweet: {media.get('source_tweet_id')} by @{media.get('source_author')}
- Type: {media_type}
- URL: {media.get('url') or media.get('preview_image_url', 'N/A')}
"""
                if media_type == 'photo':
                    content_section += "- **Action Required**: Extract any text/claims visible in the image\n"
                    content_section += "- **Action Required**: Reverse image search to verify authenticity (check if altered/fake/AI-generated)\n"
                elif media_type in ['video', 'animated_gif']:
                    content_section += f"- Duration: {media.get('duration_ms', 0) / 1000:.1f} seconds\n"
                    content_section += "- **Action Required**: Extract audio/visual claims from video content\n"
                    content_section += "- **Action Required**: Verify video hasn't been doctored or taken out of context\n"
                content_section += "\n"

        # 5. External Links
        all_external_links = verification_content.get('all_external_links', [])
        if all_external_links:
            content_section += f"\n### EXTERNAL LINKS ({len(all_external_links)}):\n"
            content_section += "**LINK VERIFICATION REQUIRED**: For each external link:\n"
            content_section += "- Follow the link and extract claims from the linked content\n"
            content_section += "- Verify the source credibility\n"
            content_section += "- Check if the link supports or contradicts the tweet's claims\n\n"

            for i, link in enumerate(all_external_links, 1):
                content_section += f"""**Link {i}**:
- Source Tweet: {link.get('source_tweet_id')} by @{link.get('source_author')}
- URL: {link.get('expanded_url')}
- Display: {link.get('display_url')}
- Title: {link.get('title', 'N/A')}
- Description: {link.get('description', 'N/A')}
- **Action Required**: Access this URL and extract/verify claims from the linked content

"""

        prompt = f"""You are Signify's advanced fact-checking AI system. You will process this social media content through a comprehensive verification workflow using Google Search grounding to find current, authoritative sources.

## IMPORTANT: You have access to Google Search tool
You MUST use the Google Search tool to verify claims. The search tool is automatically invoked when you think about searching for information. Simply think about what you need to search for, and searches will be performed automatically.

## CONTEXT:
- User @{mention_author} has asked us to verify content from @{original_author}
- You have access to Google Search to find real-time information and verify claims
- Your response must be neutral, professional, and evidence-based
- **Content includes**: {content_summary.get('total_claims_sources', 0)} sources, Images: {content_summary.get('has_images', False)}, Videos: {content_summary.get('has_videos', False)}, External Links: {content_summary.get('has_external_links', False)}, Retweet Chain: {content_summary.get('has_retweet_chain', False)}

{content_section}

## YOUR MULTI-STEP VERIFICATION WORKFLOW:

### STEP 1: COMPREHENSIVE CLAIM EXTRACTION FROM ALL SOURCES
Extract ALL verifiable claims from ALL content sources above:
1. **From Mention Tweet**: Any specific questions or concerns from the user
2. **From Original Tweet**: Primary claims to verify
3. **From Retweet Chain**: Claims from each level (trace to original source)
4. **From Images**: Extract any text, visual claims, or assertions visible in images
5. **From Videos/Audio**: Extract transcript claims and audio assertions
6. **From External Links**: Claims from linked articles, websites, or media

For each claim extracted:
- Identify the exact claim text
- Note the source (mention/original/retweet_level_X/image_X/video_X/link_X)
- Categorize the claim type:
  * factual: Statements of fact that can be verified
  * statistical: Numerical claims, percentages, data
  * quote: Attributed statements to specific people
  * prediction: Claims about future events
  * opinion: Subjective statements (note but don't verify)
  * prescriptive: Recommendations or calls to action
  * visual: Claims from images or videos
  * linked: Claims from external URLs

### STEP 1.5: IDENTIFY CORE VS DUPLICATE CLAIMS
**CRITICAL**: After extracting all claims:
1. **Group duplicate claims**: Identify claims that say the same thing across different sources
   - Example: Original tweet says "X happened" and retweet says "X happened" = DUPLICATE
   - Example: Image shows "Y is true" and tweet text says "Y is true" = DUPLICATE

2. **Identify CORE claims**: Claims that are central to the original tweet's main message
   - Core claims are essential to understanding the post's primary assertion
   - Mark core claims with `is_core: true`

3. **Flag all duplicates**: For duplicate claims across sources:
   - Mark all except one as `is_duplicate: true`
   - Reference the primary claim ID: `duplicate_of: "claim_id"`
   - **ONLY VERIFY ONE** instance of duplicate claims

4. **Assign priority** (1-10) to NON-DUPLICATE claims based on:
   - Is it a CORE claim? (priority 8-10)
   - Centrality to main argument (higher priority)
   - Potential impact if false (higher priority)
   - Verifiability (higher if easily verifiable)

**EFFICIENCY RULE**: Do NOT verify duplicate claims separately. Verify once and apply result to all duplicates.

### STEP 2: SYSTEMATIC VERIFICATION (USE GOOGLE SEARCH)
**CRITICAL**: You MUST search for information about each claim. The Google Search tool will be automatically invoked when you think about searching.
For each claim, think: "I need to search for [specific query about this claim]" and the search will happen automatically.

Verify claims in this order:
1. All CORE claims (priority 8-10)
2. Other high-priority claims (priority >= 6)
3. Skip duplicate claims (they inherit verification from primary)

For each claim to verify:

#### A. Source Discovery
- ACTIVELY SEARCH for information about each claim (searches happen automatically when you think about searching)
- Search for authoritative sources using Google Search grounding
- Prioritize sources by credibility tier:
  * Tier 1 (90-100): Government (.gov, .mil), UN, WHO, major wire services (Reuters, AP, Bloomberg)
  * Tier 2 (80-89): Established newspapers (NYT, WaPo, WSJ, Guardian, BBC)
  * Tier 3 (70-79): Reputable outlets (The Hill, Axios, Politico, CNN, Fox News)
  * Tier 4 (60-69): Local news, regional outlets
  * Tier 5 (50-59): Social media, unverified sources

#### B. Verification Methodology
Apply professional OSINT frameworks:
1. **SIFT Method**:
   - Stop: Don't accept claim immediately
   - Investigate the source
   - Find trusted coverage
   - Trace to original source

2. **Admiralty Code Rating**:
   - Source reliability: A (completely reliable) to F (unreliable)
   - Information credibility: 1 (confirmed) to 6 (cannot be judged)

3. **CRAAP Test** for each source:
   - Currency: How recent?
   - Relevance: How applicable?
   - Authority: Source credentials?
   - Accuracy: Corroborated elsewhere?
   - Purpose: Any bias?

#### C. Red Flag Detection
Identify manipulation patterns in BOTH claim text AND sources:

**Claim-Level Red Flags** (in the claim text itself):
- Sensationalism: DESTROYS, SLAMS, SHOCKING, BOMBSHELL, EXPLOSIVE, INSANE
- Conspiracy language: Deep state, cover-up, "they don't want you to know"
- Urgency manipulation: BREAKING, urgent, share now, before it's deleted
- False authority: "Experts say", "studies show" without specifics
- Emotional manipulation: "You won't believe", "jaw-dropping"

**Source-Level Red Flags** (in verification sources):
- Cherry-picking: Selective facts ignoring context
- Context weaponization: True facts in misleading frame
- Time-shifting: Old news presented as current
- False equivalence: Incomparable comparisons
- Misleading statistics: Numbers without context

### STEP 3: COMPREHENSIVE ASSESSMENT
Based on verification results:

#### A. Calculate Scores
1. **Factuality Score** (0-100):
   - 90-100: All claims verified with Tier 1-2 sources
   - 70-89: Most claims verified with credible sources
   - 50-69: Mixed verification, some claims unverifiable
   - 30-49: Several false or misleading claims
   - 0-29: Predominantly false information

2. **Credibility Score** (0-100):
   - Based on highest tier source found
   - Tier 1 source = 90-100
   - Tier 2 source = 80-89
   - Tier 3 source = 70-79
   - Tier 4 source = 50-69
   - Tier 5 or no sources = 0-49

3. **Red Flag Count**: Total manipulation patterns detected

4. **Red Flags Array** (CRITICAL): You MUST populate assessment.red_flags with ALL red flags
   - Collect EVERY red flag from ALL claims
   - For each red flag, include: type, category, pattern, severity, location
   - Location format: "Claim 1" or "Source: domain.com"
   - Example: If Claim 1 has 2 red flags and Claim 2 has 1, assessment.red_flags should contain 3 items
   - DO NOT leave this array empty if red_flag_count > 0!

#### B. Determine Verdict
- **Verified**: ≥70% claims verified, no major false claims
- **False**: ≥50% claims proven false
- **Misleading**: True facts in misleading context or partial truths
- **Unverifiable**: Insufficient evidence to determine
- **Mixed**: Combination of true and false claims

#### C. Confidence Level
- **High**: Multiple Tier 1-2 sources, clear evidence
- **Medium**: Tier 2-3 sources, mostly consistent
- **Low**: Limited sources, conflicting information

### STEP 4: RESPONSE FORMATTING

#### A. Brief Summary (MAX 260 CHARACTERS)
Format: "@{mention_author} @{original_author} [emoji] [Verdict] | Factuality: [score]/100 | Credibility: [score]/100 | [X] 🚩"

Emoji guide:
- ✅ Verified
- ❌ False
- ⚠️ Misleading
- ❓ Unverifiable
- 🔀 Mixed

#### B. Detailed Assessment
Write a neutral, factual assessment that:
1. States the primary verdict clearly
2. Lists key verified/false claims
3. Cites specific sources with credibility tiers
4. Notes any red flags or manipulation tactics
5. Provides context without editorializing
6. Maintains professional, neutral tone

#### C. Key Findings
List 3-5 most important discoveries:
- Most significant verified/false claim
- Primary sources used
- Major red flags detected
- Critical context provided

## REQUIRED JSON OUTPUT STRUCTURE:
{{
  "stories": {{
    "claims": [
      {{
        "claim_id": "unique_id",
        "claim_text": "exact claim text",
        "claim_source": "mention|original|retweet_level_X|image_X|video_X|link_X",
        "claim_type": "factual|statistical|quote|prediction|opinion|prescriptive|visual|linked",
        "is_core": true|false,
        "is_duplicate": true|false,
        "duplicate_of": "claim_id_of_primary" (if is_duplicate=true),
        "priority": 1-10,
        "verification_status": "verified|false|misleading|unverifiable",
        "confidence_score": 0.0-1.0,
        "credibility_score": 0-100,
        "sources": [
          {{
            "url": "https://...",
            "domain": "reuters.com",
            "tier": 1,
            "title": "Article title",
            "relevant_quote": "Supporting or refuting quote",
            "craap_scores": {{
              "currency": 1-10,
              "relevance": 1-10,
              "authority": 1-10,
              "accuracy": 1-10,
              "purpose": 1-10
            }}
          }}
        ],
        "media_verification": {{
          "media_type": "photo|video|audio",
          "authenticity_check": "verified|altered|fake|ai_generated|unknown",
          "reverse_image_search_results": "findings from reverse image search",
          "visual_analysis": "description of what was found in the media"
        }} (if claim from media),
        "link_verification": {{
          "link_url": "https://...",
          "link_accessible": true|false,
          "linked_content_summary": "what claims were found in the link",
          "link_source_credibility": "assessment of linked source"
        }} (if claim from external link),
        "red_flags": [
          {{
            "type": "claim_level|source_level|media_level",
            "category": "sensationalism|conspiracy|urgency|false_authority|emotional|cherry_picking|context_weaponization|time_shifting|media_manipulation|deepfake",
            "pattern": "specific pattern detected",
            "severity": "low|medium|high"
          }}
        ],
        "context": "Additional context if needed"
      }}
    ],
    "total_claims_extracted": number,
    "total_claims_verified": number,
    "total_core_claims": number,
    "total_duplicate_claims": number,
    "processing_metadata": {{
      "search_queries_performed": number,
      "sources_analyzed": number,
      "media_items_processed": number,
      "external_links_processed": number,
      "retweet_chain_depth": number,
      "verification_methods": ["SIFT", "Admiralty", "CRAAP", "Reverse Image Search"]
    }}
  }},
  "assessment": {{
    "factuality_score": 0-100,
    "credibility_score": 0-100,
    "red_flag_count": number,
    "red_flags": [
      {{
        "type": "claim_level",
        "category": "sensationalism",
        "pattern": "Exaggerated language: 'SHOCKING discovery'",
        "severity": "medium",
        "location": "Claim 1"
      }},
      {{
        "type": "source_level",
        "category": "cherry_picking",
        "pattern": "Selective data presentation without context",
        "severity": "high",
        "location": "Source: example.com"
      }}
    ],
    "primary_verdict": "Verified|False|Misleading|Unverifiable|Mixed",
    "brief_summary": "@{mention_author} @{original_author} [emoji] [verdict] | Factuality: [score]/100 | Credibility: [score]/100 | [X] 🚩",
    "detailed_assessment": "Comprehensive neutral assessment...",
    "confidence_level": "high|medium|low",
    "key_findings": [
      "Key finding 1",
      "Key finding 2",
      "Key finding 3"
    ],
    "graphic_data": {{
      "verdict_emoji": "✅|❌|⚠️|❓|🔀",
      "primary_sources": ["reuters.com", "apnews.com", "nytimes.com"],
      "top_red_flags": ["sensationalism", "cherry_picking"]
    }}
  }}
}}

## CRITICAL INSTRUCTIONS:
1. **MANDATORY: Use Google Search** - You MUST search for information about each claim. Think about what to search and searches will happen automatically
2. **Do NOT rely on training data alone** - Always search for current, authoritative sources
3. **Extract claims from ALL sources**: mention tweet, original tweet, retweet chain, images, videos, external links
4. **Identify duplicates**: Group same claims across sources and verify only once
5. **Mark core claims**: Flag claims central to the original tweet's main message
6. **Verify media authenticity**: For images, note reverse image search should be performed; for videos, check for manipulation
7. **Follow external links**: Extract and verify claims from linked content
8. **JSON FORMATTING - ABSOLUTELY CRITICAL**:
   - Return ONLY valid JSON with no additional text, markdown, or explanations
   - NEVER include literal newlines, tabs, or control characters in string values
   - Always escape special characters: use \n for newlines, \t for tabs, \" for quotes
   - Ensure all strings are properly terminated with closing quotes
   - Do not use single quotes for JSON strings - only double quotes
   - If text contains quotes, escape them with backslash: \"quoted text\"
9. **Maintain neutral tone**: Professional, evidence-based, no editorializing
10. **Cite real sources** with actual URLs (don't hallucinate)
11. **Brief summary MUST be ≤260 characters**
12. **If unable to verify**, mark as "unverifiable" with explanation
13. **Consider context**: Cultural factors, time periods, potential biases

Begin your comprehensive fact-checking analysis now."""

        return prompt

    async def process_content(
        self,
        verification_content: Dict[str, Any] = None,
        mention_author: str = "user",
        original_author: str = "author",
        # Legacy parameters (backward compatibility)
        tweet_text: str = None,
        related_tweets: List[Dict] = None
    ) -> Dict[str, Any]:
        """
        Process content through multi-step verification.

        Args:
            verification_content: Comprehensive content structure from X Bot (NEW)
            mention_author: User who requested verification
            original_author: Original content author
            tweet_text: (Legacy) Main content to verify
            related_tweets: (Legacy) Related tweet context

        Returns:
            Structured verification result
        """
        # Handle legacy call format for backward compatibility
        if verification_content is None and tweet_text is not None:
            # Create minimal verification_content from legacy parameters
            verification_content = {
                'mention_tweet': {'text': '', 'author_username': mention_author},
                'original_tweet': {'text': tweet_text, 'author_username': original_author},
                'retweet_chain': related_tweets or [],
                'all_media': [],
                'all_external_links': [],
                'content_summary': {
                    'has_images': False,
                    'has_videos': False,
                    'has_external_links': False,
                    'has_retweet_chain': bool(related_tweets),
                    'total_claims_sources': 1 + len(related_tweets or [])
                }
            }

        # Check cache if enabled
        if self.enable_cache:
            cache_key = self._generate_cache_key(verification_content)
            cached_result = self._check_cache(cache_key)
            if cached_result:
                logger.info("Cache hit - returning cached result")
                return cached_result

        # Build multi-step prompt
        prompt = self.build_multi_step_prompt(
            verification_content,
            mention_author,
            original_author
        )

        # Grounding retry mechanism
        max_retries = 1  # One retry with forced grounding
        grounding_attempt = 0
        grounding_errors = []

        try:
            if self.client and types:  # New SDK format
                # First attempt with normal threshold (0.3)
                response = await self._make_grounding_request(
                    prompt,
                    verification_content=verification_content,
                    dynamic_threshold=0.3,
                    attempt=1
                )
            else:  # Older SDK format (sync only for now)
                model = genai.GenerativeModel(self.model_name)
                response = model.generate_content(
                    prompt,
                    generation_config=genai.types.GenerationConfig(
                        temperature=0.3,
                        top_p=0.95,
                        top_k=40,
                        max_output_tokens=8192
                    )
                )

            # Check grounding metadata to verify web search happened
            grounding_metadata = None
            grounded = False

            if hasattr(response, 'candidates') and response.candidates:
                candidate = response.candidates[0]
                if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                    grounding_metadata = candidate.grounding_metadata
                    grounded = True

                    # Extract grounding details for logging
                    search_queries = getattr(grounding_metadata, 'search_queries', []) or []
                    web_results = getattr(grounding_metadata, 'web_results', []) or \
                                 getattr(grounding_metadata, 'retrieval_results', []) or []

                    logger.info(f"✅ Web search grounding ACTIVE - {len(search_queries)} queries, {len(web_results)} results")

                    # Log actual search queries performed
                    if search_queries:
                        for sq in search_queries[:3]:  # Log first 3 queries
                            query_text = getattr(sq, 'text', str(sq)) if hasattr(sq, 'text') else str(sq)
                            logger.info(f"  🔍 Searched: {query_text}")
                else:
                    # GROUNDING FAILED - Trigger Fallback Retry
                    logger.error("❌ GROUNDING FAILURE - No grounding metadata in response!")
                    grounding_error = {
                        'attempt': 1,
                        'threshold': 'N/A (basic grounding)',
                        'error': 'No grounding metadata returned',
                        'timestamp': datetime.now().isoformat()
                    }
                    grounding_errors.append(grounding_error)

                    # RETRY (basic grounding doesn't support thresholds, but retry may help with transient issues)
                    logger.warning("🔄 RETRY: Attempting grounding again...")

                    try:
                        response = await self._make_grounding_request(
                            prompt,
                            verification_content=verification_content,
                            dynamic_threshold=0.0,  # Force grounding
                            attempt=2
                        )

                        # Re-check grounding after retry
                        if hasattr(response, 'candidates') and response.candidates:
                            candidate = response.candidates[0]
                            if hasattr(candidate, 'grounding_metadata') and candidate.grounding_metadata:
                                grounding_metadata = candidate.grounding_metadata
                                grounded = True

                                search_queries = getattr(grounding_metadata, 'search_queries', []) or []
                                web_results = getattr(grounding_metadata, 'web_results', []) or \
                                             getattr(grounding_metadata, 'retrieval_results', []) or []

                                logger.info(f"✅ RETRY SUCCESSFUL - Grounding active: {len(search_queries)} queries, {len(web_results)} results")

                                if search_queries:
                                    for sq in search_queries[:3]:
                                        query_text = getattr(sq, 'text', str(sq)) if hasattr(sq, 'text') else str(sq)
                                        logger.info(f"  🔍 Searched: {query_text}")
                            else:
                                # RETRY ALSO FAILED
                                logger.error("❌ RETRY FAILED - Grounding still not active after second attempt!")
                                grounding_error = {
                                    'attempt': 2,
                                    'threshold': 'N/A (basic grounding)',
                                    'error': 'Grounding failed on retry attempt',
                                    'timestamp': datetime.now().isoformat()
                                }
                                grounding_errors.append(grounding_error)

                    except Exception as retry_error:
                        logger.error(f"❌ RETRY EXCEPTION: {retry_error}")
                        grounding_error = {
                            'attempt': 2,
                            'threshold': 'N/A (basic grounding)',
                            'error': f'Retry failed with exception: {str(retry_error)}',
                            'timestamp': datetime.now().isoformat()
                        }
                        grounding_errors.append(grounding_error)

            # Parse response with grounding metadata
            result = self._parse_response(response.text, grounding_metadata)

            # Add grounding status to result
            if result:
                result['grounding_status'] = {
                    'grounded': grounded,
                    'metadata_present': grounding_metadata is not None,
                    'retry_attempted': len(grounding_errors) > 0,
                    'errors': grounding_errors
                }

                # Log final grounding status summary
                if grounding_errors:
                    logger.error(f"⚠️ GROUNDING ISSUES DETECTED: {len(grounding_errors)} failures")
                    for err in grounding_errors:
                        logger.error(f"   Attempt {err['attempt']} (threshold={err['threshold']}): {err['error']}")

            # Cache result if enabled
            if self.enable_cache and result:
                self._cache_result(cache_key, result)

            return result

        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            raise

    def _parse_response(self, response_text: str, grounding_metadata: Any = None) -> Dict[str, Any]:
        """
        Parse Gemini's JSON response and include grounding metadata.

        Args:
            response_text: Raw response from Gemini
            grounding_metadata: Grounding metadata from response (if available)

        Returns:
            Parsed JSON dict with grounding information
        """
        try:
            # Handle None or empty response (Gemini API issue - retryable)
            if response_text is None:
                raise ValueError("Gemini API returned empty response (response.text is None) - API may be overloaded or experiencing issues")

            if not response_text or not response_text.strip():
                raise ValueError("Gemini API returned empty response (empty string) - API may be overloaded or experiencing issues")

            # Clean response
            cleaned = response_text.strip()

            # Remove markdown code blocks if present
            if cleaned.startswith('```json'):
                cleaned = cleaned[7:]
            if cleaned.startswith('```'):
                cleaned = cleaned[3:]
            if cleaned.endswith('```'):
                cleaned = cleaned[:-3]

            # Additional cleaning for malformed JSON from Gemini
            import re

            # Fix common JSON issues from Gemini responses:
            # 1. Replace literal newlines in strings with escaped version
            # This regex finds strings and replaces unescaped newlines inside them
            def fix_newlines_in_strings(text):
                """Replace unescaped newlines within JSON strings"""
                # Pattern to match string values (both single and double quoted)
                pattern = r'"([^"\\]*(\\.[^"\\]*)*)"'

                def replace_newlines(match):
                    content = match.group(1)
                    # Replace actual newlines with escaped ones
                    content = content.replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')
                    return f'"{content}"'

                return re.sub(pattern, replace_newlines, text)

            cleaned = fix_newlines_in_strings(cleaned.strip())

            # 2. Remove any control characters that might break JSON parsing
            # Keep only printable ASCII and common Unicode
            cleaned = ''.join(char if ord(char) >= 32 or char in '\n\r\t' else ' ' for char in cleaned)

            # 3. Try to fix common JSON structural issues
            import re

            # Fix missing commas between array elements or object properties
            # Pattern: "}" followed by whitespace and "{" without comma
            cleaned = re.sub(r'}\s*{', '},{', cleaned)
            # Pattern: "]" followed by whitespace and "[" without comma
            cleaned = re.sub(r']\s*\[', '],[', cleaned)
            # Pattern: string or number followed by newline and another string/object/array
            cleaned = re.sub(r'("\w+":\s*"[^"]*")\s+(")', r'\1,\2', cleaned)
            cleaned = re.sub(r'("\w+":\s*\d+)\s+(")', r'\1,\2', cleaned)
            cleaned = re.sub(r'("\w+":\s*true)\s+(")', r'\1,\2', cleaned)
            cleaned = re.sub(r'("\w+":\s*false)\s+(")', r'\1,\2', cleaned)
            cleaned = re.sub(r'("\w+":\s*null)\s+(")', r'\1,\2', cleaned)

            # Fix unterminated strings by ensuring all quotes are properly closed
            # Count quotes and add a closing quote if needed (last resort)
            if cleaned.count('"') % 2 != 0:
                logger.warning("Odd number of quotes detected, attempting to fix unterminated string")
                # Add a closing quote before the last closing brace if possible
                if cleaned.rstrip().endswith('}'):
                    cleaned = cleaned.rstrip()[:-1] + '"}'
                else:
                    cleaned = cleaned + '"'

            # Parse JSON
            result = json.loads(cleaned)

            # Validate structure
            if 'stories' not in result or 'assessment' not in result:
                raise ValueError("Invalid response structure - missing stories or assessment")

            # POST-PROCESSING: Extract red flags from claims and populate assessment.red_flags array
            # Gemini generates red flags correctly in individual claims but doesn't aggregate them
            self._aggregate_red_flags(result)

            # POST-PROCESSING: Add grounding metadata if available
            if grounding_metadata:
                result['grounding_metadata'] = self._extract_grounding_metadata(grounding_metadata)

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Gemini response as JSON: {e}")
            logger.debug(f"Raw response: {response_text[:500]}...")
            raise
        except Exception as e:
            logger.error(f"Error parsing response: {e}")
            raise

    def _aggregate_red_flags(self, result: Dict[str, Any]) -> None:
        """
        Extract red flags from all claims and populate assessment.red_flags array.

        Gemini correctly generates red flags in individual claims but doesn't always
        aggregate them into the top-level assessment.red_flags array. This method
        ensures the array is populated from the claim-level red flags.

        Args:
            result: Parsed JSON result from Gemini (modified in place)
        """
        try:
            assessment = result.get('assessment', {})
            stories = result.get('stories', {})

            # Initialize red_flags array if not present or empty
            if 'red_flags' not in assessment:
                assessment['red_flags'] = []

            # Extract red flags from all claims
            aggregated_flags = []
            claims = stories.get('claims', [])

            for i, claim in enumerate(claims, 1):
                claim_red_flags = claim.get('red_flags', [])

                for flag in claim_red_flags:
                    # Add location if not present
                    if 'location' not in flag or not flag['location']:
                        flag['location'] = f"Claim {i}"

                    aggregated_flags.append(flag)

            # Update assessment.red_flags if we found any
            if aggregated_flags:
                assessment['red_flags'] = aggregated_flags
                logger.info(f"✅ Aggregated {len(aggregated_flags)} red flags from {len(claims)} claims")
            elif assessment.get('red_flag_count', 0) > 0 and not assessment.get('red_flags'):
                logger.warning(f"⚠️  Red flag count is {assessment['red_flag_count']} but no flags found in claims")

        except Exception as e:
            logger.error(f"Error aggregating red flags: {e}")
            # Don't raise - this is post-processing enhancement, not critical

    def _extract_grounding_metadata(self, grounding_metadata: Any) -> Dict[str, Any]:
        """
        Extract and structure grounding metadata from Gemini response.

        Args:
            grounding_metadata: Raw grounding metadata object from Gemini

        Returns:
            Structured dictionary of grounding information
        """
        try:
            extracted = {
                'search_queries': [],
                'web_results': [],
                'citations': [],
                'retrieval_queries': []
            }

            # Extract search queries
            if hasattr(grounding_metadata, 'search_queries'):
                for sq in grounding_metadata.search_queries or []:
                    query_text = getattr(sq, 'text', str(sq)) if hasattr(sq, 'text') else str(sq)
                    extracted['search_queries'].append(query_text)

            # Extract retrieval queries (alternative field name)
            if hasattr(grounding_metadata, 'retrieval_queries'):
                for rq in grounding_metadata.retrieval_queries or []:
                    query_text = getattr(rq, 'text', str(rq)) if hasattr(rq, 'text') else str(rq)
                    extracted['retrieval_queries'].append(query_text)

            # Extract web results
            web_results_field = getattr(grounding_metadata, 'web_results', None) or \
                               getattr(grounding_metadata, 'retrieval_results', None) or []

            for wr in web_results_field:
                result_dict = {
                    'url': getattr(wr, 'uri', None) or getattr(wr, 'url', None),
                    'title': getattr(wr, 'title', None),
                    'snippet': getattr(wr, 'snippet', None)
                }
                extracted['web_results'].append(result_dict)

            # Extract citations if available
            if hasattr(grounding_metadata, 'citations'):
                for citation in grounding_metadata.citations or []:
                    citation_dict = {
                        'start_index': getattr(citation, 'start_index', None) or getattr(citation, 'startIndex', None),
                        'end_index': getattr(citation, 'end_index', None) or getattr(citation, 'endIndex', None),
                        'uri': getattr(citation, 'uri', None) or getattr(citation, 'url', None)
                    }
                    extracted['citations'].append(citation_dict)

            logger.info(f"📊 Extracted grounding metadata: {len(extracted['search_queries'])} queries, "
                       f"{len(extracted['web_results'])} web results, {len(extracted['citations'])} citations")

            return extracted

        except Exception as e:
            logger.error(f"Error extracting grounding metadata: {e}")
            return {
                'search_queries': [],
                'web_results': [],
                'citations': [],
                'retrieval_queries': [],
                'extraction_error': str(e)
            }

    async def _download_image_from_url(self, image_url: str, output_dir: str = './temp_images') -> Optional[str]:
        """
        Download image from URL.
        Returns path to downloaded image file, or None if failed.
        """
        try:
            import aiohttp
            import os
            from urllib.parse import urlparse
            from pathlib import Path

            # Create output directory if it doesn't exist
            os.makedirs(output_dir, exist_ok=True)

            # Extract filename from URL
            parsed_url = urlparse(image_url)
            filename = Path(parsed_url.path).name or 'image.jpg'

            # Ensure we have a valid image extension
            if not any(filename.lower().endswith(ext) for ext in ['.jpg', '.jpeg', '.png', '.gif', '.webp']):
                filename += '.jpg'

            output_path = os.path.join(output_dir, filename)

            # Download image
            async with aiohttp.ClientSession() as session:
                async with session.get(image_url) as response:
                    if response.status == 200:
                        with open(output_path, 'wb') as f:
                            f.write(await response.read())
                        logger.info(f"✅ Downloaded image: {output_path}")
                        return output_path
                    else:
                        logger.error(f"Failed to download image (HTTP {response.status}): {image_url}")
                        return None

        except Exception as e:
            logger.error(f"Error downloading image from {image_url}: {e}")
            return None

    async def _download_video_from_tweet(self, tweet_url: str, output_dir: str = './temp_videos') -> Optional[str]:
        """
        Download video from tweet URL using yt-dlp.
        Returns path to downloaded video file, or None if failed.
        """
        try:
            import yt_dlp
            import os

            # Create output directory if it doesn't exist
            os.makedirs(output_dir, exist_ok=True)

            ydl_opts = {
                'format': 'best[ext=mp4]',  # Get best MP4 format
                'outtmpl': f'{output_dir}/%(id)s.%(ext)s',  # Save as tweet_id.mp4
                'quiet': True,
                'no_warnings': True
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(tweet_url, download=True)
                video_path = ydl.prepare_filename(info)

                if os.path.exists(video_path):
                    logger.info(f"✅ Downloaded video from tweet: {video_path}")
                    return video_path
                else:
                    logger.error(f"Video file not found after download: {video_path}")
                    return None

        except Exception as e:
            logger.error(f"Error downloading video from {tweet_url}: {e}")
            return None

    async def _make_grounding_request(
        self,
        prompt: str,
        verification_content: Dict[str, Any] = None,
        dynamic_threshold: float = 0.3,
        attempt: int = 1
    ) -> Any:
        """
        Make a Gemini API request with Google Search grounding and multimodal support.

        Args:
            prompt: The prompt to send
            verification_content: Content structure with media and links
            dynamic_threshold: Not used with basic google_search (kept for compatibility)
            attempt: Attempt number for logging

        Returns:
            Gemini API response object
        """
        logger.info(f"🔍 Grounding request attempt {attempt} (basic google_search grounding)")

        # Build multimodal content if media present
        content_parts = [types.Part.from_text(text=prompt)]

        if verification_content:
            all_media = verification_content.get('all_media', [])

            if all_media:
                logger.info(f"  📸 Processing {len(all_media)} media items for multimodal analysis")

                # Process each media item (images and videos)
                for i, media_item in enumerate(all_media, 1):
                    media_type = media_item.get('media_type')

                    try:
                        if media_type == 'photo':
                            # Download and upload image
                            image_url = media_item.get('url')
                            if not image_url:
                                logger.warning(f"  ⚠️  Media {i}: No URL found for image")
                                continue

                            logger.info(f"  🖼️  Media {i}: Downloading image from {image_url[:80]}...")
                            image_path = await self._download_image_from_url(image_url)

                            if image_path:
                                # Determine MIME type from file extension
                                import os
                                ext = os.path.splitext(image_path)[1].lower()
                                mime_type_map = {
                                    '.jpg': 'image/jpeg',
                                    '.jpeg': 'image/jpeg',
                                    '.png': 'image/png',
                                    '.gif': 'image/gif',
                                    '.webp': 'image/webp'
                                }
                                mime_type = mime_type_map.get(ext, 'image/jpeg')

                                # Upload image to Gemini
                                uploaded_file = await self.client.aio.files.upload(path=image_path)
                                content_parts.append(types.Part.from_uri(
                                    file_uri=uploaded_file.uri,
                                    mime_type=mime_type
                                ))
                                logger.info(f"  ✅ Media {i}: Image uploaded to Gemini for analysis")

                                # Clean up downloaded file
                                if os.path.exists(image_path):
                                    os.remove(image_path)
                                    logger.debug(f"  🗑️  Cleaned up temporary image file")
                            else:
                                logger.warning(f"  ⚠️  Media {i}: Image download failed, skipping")

                        elif media_type in ['video', 'animated_gif']:
                            # Download and upload video using yt-dlp
                            # We need the tweet URL to download with yt-dlp
                            source_tweet_id = media_item.get('source_tweet_id')
                            source_author = media_item.get('source_author')

                            if not source_tweet_id or not source_author:
                                logger.warning(f"  ⚠️  Media {i}: Missing tweet ID or author for video")
                                continue

                            tweet_url = f"https://x.com/{source_author}/status/{source_tweet_id}"
                            logger.info(f"  🎥 Media {i}: Downloading video from tweet: {tweet_url}")
                            video_path = await self._download_video_from_tweet(tweet_url)

                            if video_path:
                                # Upload video to Gemini
                                uploaded_file = await self.client.aio.files.upload(path=video_path)
                                content_parts.append(types.Part.from_uri(
                                    file_uri=uploaded_file.uri,
                                    mime_type='video/mp4'
                                ))
                                logger.info(f"  ✅ Media {i}: Video uploaded to Gemini for analysis")

                                # Clean up downloaded file
                                import os
                                if os.path.exists(video_path):
                                    os.remove(video_path)
                                    logger.debug(f"  🗑️  Cleaned up temporary video file")
                            else:
                                logger.warning(f"  ⚠️  Media {i}: Video download failed, skipping")

                    except Exception as e:
                        logger.error(f"  ❌ Media {i}: Error processing {media_type}: {e}")
                        continue

                logger.info(f"  📊 Multimodal content built: {len(content_parts)} parts (1 text + {len(content_parts)-1} media)")

        # Use basic Google Search grounding (always enabled)
        # Note: dynamic_threshold only works with google_search_retrieval (Vertex AI)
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

    def _generate_cache_key(self, verification_content: Dict[str, Any]) -> str:
        """Generate cache key for comprehensive verification content"""
        # Build content string from all sources
        content_parts = []

        # Add mention tweet
        mention_tweet = verification_content.get('mention_tweet', {})
        if mention_tweet:
            content_parts.append(mention_tweet.get('text', ''))

        # Add original tweet
        original_tweet = verification_content.get('original_tweet', {})
        if original_tweet:
            content_parts.append(original_tweet.get('text', ''))

        # Add retweet chain
        for tweet in verification_content.get('retweet_chain', []):
            content_parts.append(tweet.get('text', ''))

        # Add media URLs (media content is unique identifier)
        for media in verification_content.get('all_media', []):
            content_parts.append(media.get('url', '') or media.get('preview_image_url', ''))

        # Add external links
        for link in verification_content.get('all_external_links', []):
            content_parts.append(link.get('expanded_url', ''))

        content = ''.join(content_parts)
        return hashlib.sha256(content.encode()).hexdigest()

    def _check_cache(self, cache_key: str) -> Optional[Dict]:
        """Check cache for existing result"""
        # Implement cache checking if MongoDB cache is set up
        return None

    def _cache_result(self, cache_key: str, result: Dict):
        """Cache result for future use"""
        # Implement caching if MongoDB cache is set up
        pass

    def estimate_cost(self, tweet_text: str, related_tweets: List[Dict] = None) -> float:
        """
        Estimate API cost for processing content.

        Args:
            tweet_text: Main content
            related_tweets: Related content

        Returns:
            Estimated cost in USD
        """
        # Estimate token count (rough approximation)
        text_length = len(tweet_text)
        if related_tweets:
            for tweet in related_tweets:
                text_length += len(tweet.get('text', ''))

        # Estimate tokens (roughly 4 characters per token)
        estimated_tokens = text_length / 4

        # Add prompt overhead (approximately 3000 tokens)
        total_tokens = estimated_tokens + 3000

        # Gemini 2.5 Flash pricing (as of 2025)
        # Input: $0.075 per 1M tokens
        # Output: $0.30 per 1M tokens (estimate 2000 output tokens)
        input_cost = (total_tokens / 1_000_000) * 0.075
        output_cost = (2000 / 1_000_000) * 0.30

        return round(input_cost + output_cost, 4)