# Future Deduplication Strategy

## Current State (Implemented)

### Basic Tweet-Level Deduplication
- **Status**: ✅ Implemented
- **Logic**: Same tweet ID will not be verified twice
- **Implementation**: Check in `x_mention_bot.py` line 469-473
- **Rate Limiting**: Max 10 mentions per user per day

## Evolution Roadmap

The deduplication system will evolve through three distinct levels, each building upon the previous:

### Level 1: Tweet-Level (Current) ✅
- Prevents duplicate verification of the same tweet ID
- User rate limiting (10/day)

### Level 2: Story-Level (Next Phase) 🔄
Deduplicates the same media/content shared multiple times

### Level 3: Claim-Level (Advanced) 🔮
Deduplicates semantic claims across different sources

---

## Level 2: Story-Level Deduplication

### Overview
Story duplication occurs when the **same media or content** is shared by different people or in different contexts. While these are technically different tweets, they reference identical source material.

### Examples of Story Duplication

1. **Retweets**
   - Original tweet by @NewsOrg
   - Retweeted by @User1, @User2, @User3
   - **Same story**: All point to the same original tweet

2. **Same Article, Different Sharers**
   - NY Times article shared by @Politician
   - Same article shared by @Journalist
   - Same article shared by @CitizenA
   - **Same story**: All link to same article URL

3. **Viral Video Re-posts**
   - Viral video uploaded by @OriginalPoster
   - Same video re-uploaded by @User1
   - Same video embedded by @User2
   - **Same story**: All show the same video content

4. **Screenshot Sharing**
   - Screenshot of a tweet shared by multiple users
   - Same headline screenshot from different sources
   - **Same story**: Identical visual content

### Story-Level Deduplication Logic

#### Detection Methods

1. **URL Fingerprinting**
   ```python
   # Normalize and fingerprint URLs
   def normalize_url(url):
       # Remove tracking parameters
       # Standardize protocol (http/https)
       # Remove www/mobile variants
       # Hash normalized URL
       return fingerprint
   ```

2. **Media Fingerprinting**
   ```python
   # Hash media content
   def fingerprint_media(media_url):
       # Download media
       # Generate perceptual hash (for images/videos)
       # Store hash + metadata
       return media_fingerprint
   ```

3. **Tweet Chain Detection**
   ```python
   # Detect if tweet is a retweet/quote of existing tweet
   def is_retweet_chain(tweet):
       # Check referenced_tweets
       # Check for quoted/retweeted status
       # Trace back to original
       return original_tweet_id
   ```

#### Implementation Strategy

```python
class StoryDeduplicator:
    """
    Detects when multiple tweets reference the same underlying story/media
    """

    def check_story_duplicate(self, tweet_data):
        """
        Returns: (is_duplicate, original_session_id, fingerprint)
        """
        # 1. Extract story fingerprints
        fingerprints = self._extract_story_fingerprints(tweet_data)

        # 2. Check database for existing stories
        for fingerprint in fingerprints:
            existing = self.story_collection.find_one({
                'fingerprint': fingerprint,
                'processing_status': 'completed'
            })

            if existing:
                return (True, existing['session_id'], fingerprint)

        # 3. No duplicate found
        return (False, None, None)

    def _extract_story_fingerprints(self, tweet_data):
        """
        Extract all possible story identifiers from tweet
        """
        fingerprints = []

        # URL fingerprints
        for url in tweet_data.get('embedded_urls', []):
            normalized = normalize_url(url)
            fingerprints.append({
                'type': 'url',
                'value': normalized
            })

        # Media fingerprints
        for media in tweet_data.get('media_urls', []):
            media_hash = fingerprint_media(media)
            fingerprints.append({
                'type': 'media',
                'value': media_hash
            })

        # Tweet chain fingerprints
        if tweet_data.get('referenced_tweets'):
            original_id = extract_original_tweet_id(tweet_data)
            fingerprints.append({
                'type': 'tweet_chain',
                'value': original_id
            })

        return fingerprints
```

#### Response Strategy for Story Duplicates

**Critical Distinction**: Story duplicates **WILL** receive a response, but **NO NEW VERIFICATION** is performed.

```python
if is_story_duplicate:
    # BYPASS verification (save cost)
    # REUSE existing assessment
    # PUBLISH response to new mention

    logger.info(f"Story duplicate detected - reusing assessment from {original_session_id}")
    logger.info(f"Publishing response WITHOUT re-verification (cost savings)")

    reused_assessment = get_assessment(original_session_id)
    publish_response(mention_tweet_id, reused_assessment)
```

**User Experience**:
- User A mentions a NYT article → Full verification performed
- User B mentions same article 2 hours later → Instant response with existing assessment
- User C mentions same article next day → Instant response with existing assessment

---

## Level 3: Claim-Level Deduplication

### Overview
Claim duplication occurs when the **same factual assertion** is made across different media or contexts. This is the most complex level because claims can be phrased differently, appear in different contexts, and require semantic understanding.

### Examples of Claim Duplication

1. **Text vs Video**
   - Tweet: "The unemployment rate dropped to 3.5%"
   - Video: News anchor discussing 3.5% unemployment rate
   - **Same claim**: Unemployment rate statistic

2. **Different Phrasing**
   - Tweet A: "Biden announced student loan forgiveness"
   - Tweet B: "President cancels student debt"
   - Video: News segment on loan forgiveness
   - **Same claim**: Presidential action on student loans

3. **Embedded in Different Stories**
   - Article A: "Climate report shows 1.5°C warming" (focused on climate)
   - Tweet: "Scientists warn of 1.5 degree temperature rise" (focused on science)
   - Video: "Global temps up 1.5°C" (focused on global impact)
   - **Same claim**: 1.5°C temperature statistic

### Claim-Level Deduplication Logic

#### Detection Methods

1. **Claim Extraction** (Already done by Gemini)
   - Extract claims from stories (AG1/AG2 output)
   - Normalize claim text
   - Identify claim type (factual, statistical, quote, etc.)

2. **Claim Fingerprinting**
   ```python
   def fingerprint_claim(claim):
       """
       Create semantic fingerprint of claim
       """
       # Use Gemini to normalize claim
       # Extract key entities (dates, numbers, names, locations)
       # Create structured fingerprint
       return {
           'claim_type': 'statistical',
           'subject': 'unemployment_rate',
           'value': '3.5%',
           'time_context': '2024-10',
           'semantic_hash': hash_of_normalized_claim
       }
   ```

3. **Similarity Matching**
   ```python
   def find_similar_claims(new_claim_fingerprint):
       """
       Find previously verified claims that match semantically
       """
       # Search by claim type + subject + value
       # Use embedding similarity for fuzzy matching
       # Time-decay: recent claims weighted higher
       return list_of_matching_claims
   ```

#### Implementation Strategy

**The Critical Decision**: Should we reverify or reuse?

```python
class ClaimDeduplicator:
    """
    Detects when claims overlap across different stories
    """

    async def check_claim_duplication(self, extracted_claims):
        """
        For each claim, decide: reverify or reuse?
        """
        decisions = []

        for claim in extracted_claims:
            # Fingerprint the claim
            fingerprint = self.fingerprint_claim(claim)

            # Search for similar previously verified claims
            similar_claims = self.find_similar_claims(fingerprint)

            if similar_claims:
                # GEMINI DECIDES: reverify or reuse?
                decision = await self.gemini_decide_reverification(
                    new_claim=claim,
                    existing_claims=similar_claims,
                    context_differences=self._analyze_context_difference(claim, similar_claims)
                )

                decisions.append(decision)
            else:
                decisions.append({
                    'action': 'verify',
                    'reason': 'new_claim'
                })

        return decisions

    async def gemini_decide_reverification(self, new_claim, existing_claims, context_differences):
        """
        Let Gemini decide if the claim needs reverification based on context
        """
        prompt = f"""
        NEW CLAIM: {new_claim}

        PREVIOUSLY VERIFIED CLAIMS:
        {existing_claims}

        CONTEXT DIFFERENCES:
        {context_differences}

        DECISION REQUIRED:
        Should we:
        A) REUSE existing verification (claim is identical in meaningful ways)
        B) REVERIFY (context changes the claim's meaning or verifiability)

        Consider:
        - Has the underlying fact changed over time?
        - Does context alter the claim's meaning?
        - Are there new sources or evidence available?
        - Is the claim's core intent different?

        Return: {{
            "action": "reuse" | "reverify",
            "confidence": 0.0-1.0,
            "reasoning": "explanation"
        }}
        """

        response = await self.gemini_engine.generate(prompt)
        return response
```

#### Context-Dependent Reverification

**Examples where CONTEXT matters**:

1. **Same claim, different intent**
   - Tweet A: "Biden said 'inflation is transitory'" [criticizing prediction]
   - Tweet B: "Biden said 'inflation is transitory'" [defending decision]
   - **Decision**: REUSE verification (quote is same), but assessment context may differ

2. **Time-sensitive claims**
   - Month 1: "COVID cases are dropping"
   - Month 3: "COVID cases are dropping"
   - **Decision**: REVERIFY (data has changed)

3. **Source credibility matters**
   - Claim from government source
   - Same claim from anonymous Twitter account
   - **Decision**: REVERIFY (credibility context differs)

---

## Implementation Considerations

### Why We're NOT Implementing Story/Claim Deduplication Yet

1. **Credibility Inheritance Complexity**
   - If Tweet A (from verified journalist) gets high credibility score
   - And Tweet B (from random account) shares same story
   - Should Tweet B inherit credibility? Or does source matter?
   - **Unsolved**: How to handle credibility in deduplication

2. **Red Flag Warning Propagation**
   - Original tweet has red flags for misleading framing
   - Duplicate tweet has neutral framing of same story
   - Should red flags carry over? Or evaluate independently?
   - **Unsolved**: Red flag inheritance rules

3. **User Experience**
   - How do we explain "reused assessment" to users?
   - Do they need to know it's a duplicate?
   - Could create confusion or trust issues
   - **Unsolved**: Communication strategy

4. **Cost vs Benefit**
   - Story deduplication saves significant API costs
   - Claim deduplication is more nuanced (may not save much)
   - Need to measure actual duplicate rates first
   - **Unknown**: ROI of complex deduplication

### Database Schema for Future Implementation

#### story_fingerprints Collection
```javascript
{
    "_id": ObjectId,
    "fingerprint": "sha256_hash_of_normalized_content",
    "fingerprint_type": "url" | "media" | "tweet_chain",
    "original_session_id": "first_session_to_verify_this_story",
    "original_tweet_id": "123456789",
    "source_url": "https://...",
    "first_seen": ISODate,
    "verification_status": "completed" | "processing",
    "duplicate_count": 5,  // How many duplicates found
    "last_duplicate": ISODate
}
```

#### claim_fingerprints Collection
```javascript
{
    "_id": ObjectId,
    "claim_fingerprint": {
        "claim_type": "statistical",
        "subject": "unemployment_rate",
        "value": "3.5%",
        "time_context": "2024-10",
        "semantic_hash": "hash_value"
    },
    "original_claim_text": "Unemployment dropped to 3.5%",
    "original_session_id": "session_where_first_verified",
    "verification_status": "verified" | "false" | "misleading",
    "credibility_score": 85,
    "sources": [...],
    "first_verified": ISODate,
    "last_verified": ISODate,
    "reverification_count": 3,
    "context_variations": [
        {
            "session_id": "different_context_session",
            "context_diff": "different framing",
            "reverified": true,
            "outcome": "same_verdict"
        }
    ]
}
```

---

## Implementation Phases

### Phase 1: Basic Story Deduplication (Next)
- **Timeline**: After rate limiting is stable
- **Focus**: URL and tweet chain deduplication
- **Goal**: Reduce redundant verification of retweets and shared articles
- **Complexity**: Low
- **Expected Impact**: 30-50% reduction in verification costs

### Phase 2: Media Fingerprinting
- **Timeline**: After Phase 1 proves stable
- **Focus**: Image and video deduplication
- **Goal**: Catch viral media re-shares
- **Complexity**: Medium
- **Expected Impact**: Additional 10-20% cost reduction

### Phase 3: Claim-Level Deduplication
- **Timeline**: After Phases 1-2 data analysis
- **Focus**: Semantic claim matching
- **Goal**: Intelligently reuse claim verifications
- **Complexity**: High
- **Expected Impact**: Unknown, requires measurement
- **Prerequisite**: Solve credibility inheritance and red flag propagation

---

## Monitoring & Analytics

Track these metrics to inform implementation decisions:

1. **Duplicate Rates**
   - % of mentions that are story duplicates
   - % of mentions that are claim duplicates
   - % of duplicates within 24h vs 7d vs 30d

2. **Cost Savings Potential**
   - API calls saved by story deduplication
   - Verification time saved
   - Response time improvement for duplicates

3. **Quality Metrics**
   - User satisfaction with reused assessments
   - False positive duplicate detection rate
   - Cases where reverification changed outcome

4. **Credibility Patterns**
   - How often do duplicates have different credibility contexts?
   - Should source credibility override story credibility?
   - Do red flags apply universally or contextually?

---

## Decision Tree for Implementation

```
New Mention Received
    ├─> Check Tweet-Level Duplicate
    │   └─> DUPLICATE? → Skip (already in DB)
    │
    ├─> Check User Rate Limit
    │   └─> EXCEEDED? → Rate limit response
    │
    ├─> [FUTURE] Check Story-Level Duplicate
    │   ├─> DUPLICATE?
    │   │   ├─> Reuse assessment
    │   │   ├─> Post response
    │   │   └─> Track duplicate (analytics)
    │   └─> NOT DUPLICATE → Continue
    │
    ├─> [FUTURE] Extract Claims (Gemini)
    │
    ├─> [FUTURE] Check Claim-Level Duplicates
    │   ├─> FOR EACH CLAIM:
    │   │   ├─> Similar claim found?
    │   │   │   ├─> Gemini: reverify or reuse?
    │   │   │   ├─> REUSE → Use existing verification
    │   │   │   └─> REVERIFY → Full verification
    │   │   └─> New claim → Full verification
    │
    └─> Generate Final Assessment → Post Response
```

---

## Success Criteria for Future Implementation

Story-level deduplication ready when:
- ✅ Tweet-level deduplication stable (1 month)
- ✅ Rate limiting working as expected
- ✅ Cost analysis shows >20% potential savings
- ✅ Credibility inheritance strategy defined
- ✅ User communication strategy approved

Claim-level deduplication ready when:
- ✅ Story-level deduplication stable (3 months)
- ✅ Duplicate claim rate measured >15%
- ✅ Gemini decision-making accuracy >85%
- ✅ Red flag propagation rules defined
- ✅ Context-sensitivity algorithm validated

---

**Document Status**: Planning Phase
**Last Updated**: 2025-10-08
**Next Review**: After 30 days of rate limiting data
