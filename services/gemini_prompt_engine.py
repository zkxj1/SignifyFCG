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
            # Configure Google Search grounding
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
        tweet_text: str,
        related_tweets: List[Dict],
        mention_author: str,
        original_author: str
    ) -> str:
        """
        Build the comprehensive multi-step prompt for Gemini.

        Args:
            tweet_text: Main tweet text to verify
            related_tweets: List of related tweets
            mention_author: Username who mentioned @SignifyNews
            original_author: Author of the original tweet

        Returns:
            Complete multi-step prompt string
        """
        # Format related tweets if any
        related_tweets_text = ""
        if related_tweets:
            related_tweets_text = "\n\n## RELATED TWEETS:\n"
            for i, tweet in enumerate(related_tweets, 1):
                related_tweets_text += f"""
### Related Tweet {i} (Depth {tweet.get('depth', 1)}):
- Author: @{tweet.get('author_username', 'unknown')}
- Text: {tweet.get('text', '')}
- Created: {tweet.get('created_at', 'unknown')}
"""

        prompt = f"""You are Signify's advanced fact-checking AI system. You will process this social media content through a comprehensive verification workflow using Google Search grounding to find current, authoritative sources.

## CONTEXT:
- User @{mention_author} has asked us to verify content from @{original_author}
- You have access to Google Search to find real-time information
- Your response must be neutral, professional, and evidence-based

## ORIGINAL CONTENT TO VERIFY:
"{tweet_text}"
{related_tweets_text}

## YOUR MULTI-STEP VERIFICATION WORKFLOW:

### STEP 1: CLAIM EXTRACTION AND CATEGORIZATION
Extract ALL verifiable claims from the content above. For each claim:
1. Identify the exact claim text
2. Categorize the claim type:
   - factual: Statements of fact that can be verified
   - statistical: Numerical claims, percentages, data
   - quote: Attributed statements to specific people
   - prediction: Claims about future events
   - opinion: Subjective statements (note but don't verify)
   - prescriptive: Recommendations or calls to action
3. Assign priority (1-10) based on:
   - Centrality to main argument (higher priority)
   - Potential impact if false (higher priority)
   - Verifiability (higher if easily verifiable)
4. Note any context needed for verification

### STEP 2: SYSTEMATIC VERIFICATION (USE GOOGLE SEARCH)
For each claim with priority >= 6:

#### A. Source Discovery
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

2. **Credibility Score** (0-10):
   - Based on highest tier source found
   - Tier 1 source = 9-10
   - Tier 2 source = 8-9
   - Tier 3 source = 7-8
   - Tier 4 source = 5-6
   - Tier 5 or no sources = 0-5

3. **Red Flag Count**: Total manipulation patterns detected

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
Format: "@{mention_author} @{original_author} [emoji] [Verdict] | [score]/100 | Cred [X]/10 | [X] 🚩"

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
        "claim_type": "factual|statistical|quote|prediction|opinion|prescriptive",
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
        "red_flags": [
          {{
            "type": "claim_level|source_level",
            "category": "sensationalism|conspiracy|urgency|false_authority|emotional|cherry_picking|context_weaponization|time_shifting",
            "pattern": "specific pattern detected",
            "severity": "low|medium|high"
          }}
        ],
        "context": "Additional context if needed"
      }}
    ],
    "total_claims_extracted": number,
    "total_claims_verified": number,
    "processing_metadata": {{
      "search_queries_performed": number,
      "sources_analyzed": number,
      "verification_methods": ["SIFT", "Admiralty", "CRAAP"]
    }}
  }},
  "assessment": {{
    "factuality_score": 0-100,
    "credibility_score": 0-10,
    "red_flag_count": number,
    "primary_verdict": "Verified|False|Misleading|Unverifiable|Mixed",
    "brief_summary": "@{mention_author} @{original_author} [emoji] [verdict] | [score]/100 | Cred [X]/10 | [X] 🚩",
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
1. Use Google Search grounding to find current, authoritative sources - do NOT rely solely on training data
2. Return ONLY valid JSON with no additional text or markdown
3. Be thorough but concise in assessments
4. Maintain neutral, professional tone throughout
5. Cite real sources with actual URLs (don't hallucinate)
6. If unable to verify, mark as "unverifiable" with explanation
7. Focus on facts, not opinions or speculation
8. Consider cultural context and potential biases
9. Brief summary MUST be ≤260 characters
10. Process ALL claims, even low priority ones (just spend less effort on them)

Begin your comprehensive fact-checking analysis now."""

        return prompt

    async def process_content(
        self,
        tweet_text: str,
        related_tweets: List[Dict] = None,
        mention_author: str = "user",
        original_author: str = "author"
    ) -> Dict[str, Any]:
        """
        Process content through multi-step verification.

        Args:
            tweet_text: Main content to verify
            related_tweets: Related tweet context
            mention_author: User who requested verification
            original_author: Original content author

        Returns:
            Structured verification result
        """
        related_tweets = related_tweets or []

        # Check cache if enabled
        if self.enable_cache:
            cache_key = self._generate_cache_key(tweet_text, related_tweets)
            cached_result = self._check_cache(cache_key)
            if cached_result:
                logger.info("Cache hit - returning cached result")
                return cached_result

        # Build multi-step prompt
        prompt = self.build_multi_step_prompt(
            tweet_text,
            related_tweets,
            mention_author,
            original_author
        )

        try:
            if self.client and types:  # New SDK format
                # Create message with Google Search grounding
                response = await self.client.aio.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        tools=[self.grounding_tool],
                        response_modalities=["TEXT"],
                        temperature=0.3,  # Lower temperature for consistency
                        top_p=0.95,
                        top_k=40,
                        max_output_tokens=8192
                    )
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

            # Parse response
            result = self._parse_response(response.text)

            # Cache result if enabled
            if self.enable_cache and result:
                self._cache_result(cache_key, result)

            return result

        except Exception as e:
            logger.error(f"Gemini API error: {e}")
            raise

    def _parse_response(self, response_text: str) -> Dict[str, Any]:
        """
        Parse Gemini's JSON response.

        Args:
            response_text: Raw response from Gemini

        Returns:
            Parsed JSON dict
        """
        try:
            # Clean response
            cleaned = response_text.strip()

            # Remove markdown code blocks if present
            if cleaned.startswith('```json'):
                cleaned = cleaned[7:]
            if cleaned.startswith('```'):
                cleaned = cleaned[3:]
            if cleaned.endswith('```'):
                cleaned = cleaned[:-3]

            # Parse JSON
            result = json.loads(cleaned)

            # Validate structure
            if 'stories' not in result or 'assessment' not in result:
                raise ValueError("Invalid response structure - missing stories or assessment")

            return result

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Gemini response as JSON: {e}")
            logger.debug(f"Raw response: {response_text[:500]}...")
            raise
        except Exception as e:
            logger.error(f"Error parsing response: {e}")
            raise

    def _generate_cache_key(self, tweet_text: str, related_tweets: List[Dict]) -> str:
        """Generate cache key for content"""
        content = tweet_text
        for tweet in related_tweets:
            content += tweet.get('text', '')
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