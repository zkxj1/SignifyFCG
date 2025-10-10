#!/usr/bin/env python3
"""
X Mention Bot - Minimal Mention Collector for Signify FCG
Responsibilities:
1. Scan X notifications for mentions of @SignifyNews
2. Recursively fetch related tweets (up to 3 levels deep)
3. Store in signify_fcg_pipeline with status='new'

NO verification, NO decision making, NO response posting
"""

import os
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
import tweepy
from pymongo import MongoClient, errors
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('x_mention_bot.log')
    ]
)
logger = logging.getLogger(__name__)


class XMentionBot:
    """Minimal X mention collection bot for Signify FCG"""

    def __init__(self):
        """Initialize X API client and MongoDB connection"""

        # X API credentials
        self.bearer_token = os.getenv('X_BEARER_TOKEN')
        self.api_key = os.getenv('X_API_KEY')
        self.api_secret = os.getenv('X_API_KEY_SECRET')
        self.access_token = os.getenv('X_ACCESS_TOKEN')
        self.access_token_secret = os.getenv('X_ACCESS_TOKEN_SECRET')

        # Bot configuration
        self.bot_username = os.getenv('X_BOT_USERNAME', 'SignifyNews')
        self.bot_user_id = None

        # Test mode - only retrieve specific mention
        self.test_mode = os.getenv('TEST_MODE', 'FALSE').upper() == 'TRUE'
        self.test_mention_id = os.getenv('TARGET_MENTION_ID', '')

        # Initialize X client
        self.client = self._initialize_x_client()

        # MongoDB connection
        mongodb_uri = os.getenv('MONGODB_URI')
        self.mongodb_client = MongoClient(mongodb_uri)
        self.db = self.mongodb_client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]

        # FCG Pipeline collection
        self.pipeline_collection = self.db['signify_fcg_pipeline']

        # Rate Limiting collection
        self.rate_limit_collection = self.db['user_rate_limits']
        # Create index for efficient lookups
        self.rate_limit_collection.create_index([
            ('user_id', 1),
            ('date', 1)
        ], unique=True)

        # Tracking
        self.last_mention_id = self._get_last_mention_id()

        # Statistics
        self.mentions_collected = 0
        self.related_tweets_fetched = 0
        self.rate_limited_users = 0

        # Rate limit tracking
        self.rate_limited_until = None
        self.consecutive_errors = 0

        logger.info(f"X Mention Bot initialized for @{self.bot_username}")
        logger.info(f"Bot User ID: {self.bot_user_id}")
        if self.test_mode:
            logger.info(f"🧪 TEST MODE: Target mention: {self.test_mention_id if self.test_mention_id else 'earliest unprocessed'}")
        else:
            logger.info(f"Last mention ID: {self.last_mention_id if self.last_mention_id else 'None (starting fresh)'}")

    def _initialize_x_client(self) -> tweepy.Client:
        """Initialize the X/Twitter API client"""
        try:
            client = tweepy.Client(
                bearer_token=self.bearer_token,
                consumer_key=self.api_key,
                consumer_secret=self.api_secret,
                access_token=self.access_token,
                access_token_secret=self.access_token_secret,
                wait_on_rate_limit=True
            )

            # Get bot user ID
            me = client.get_me()
            if me and me.data:
                self.bot_user_id = str(me.data.id)
                logger.info(f"Authenticated as @{me.data.username} (ID: {self.bot_user_id})")

            return client

        except Exception as e:
            logger.error(f"Failed to initialize X client: {e}")
            raise

    def _check_and_update_rate_limit(self, user_id: str, username: str) -> tuple[bool, int]:
        """
        Check if user has exceeded daily rate limit and update count.
        Returns: (is_within_limit, current_count)

        Whitelisted users (founders/admins) bypass rate limiting.
        """
        # Whitelist: Founders and admin accounts (unlimited testing)
        whitelisted_users = ['kotikj', 'SignifyNews']

        if username.lower() in [u.lower() for u in whitelisted_users]:
            logger.info(f"✅ Whitelisted user @{username} - bypassing rate limit")
            return True, 0

        try:
            # Get today's date (UTC)
            today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

            # Find or create rate limit document for user + date
            rate_doc = self.rate_limit_collection.find_one({
                'user_id': str(user_id),
                'date': today
            })

            if rate_doc:
                current_count = rate_doc.get('mention_count', 0)

                # Check if limit exceeded
                if current_count >= 10:
                    logger.warning(f"Rate limit exceeded for @{username} (ID: {user_id}): {current_count}/10 mentions today")
                    return False, current_count

                # Increment count
                self.rate_limit_collection.update_one(
                    {'_id': rate_doc['_id']},
                    {
                        '$inc': {'mention_count': 1},
                        '$set': {'updated_at': datetime.utcnow()}
                    }
                )
                logger.info(f"Rate limit updated for @{username}: {current_count + 1}/10 mentions today")
                return True, current_count + 1
            else:
                # Create new rate limit document
                self.rate_limit_collection.insert_one({
                    'user_id': str(user_id),
                    'username': username,
                    'date': today,
                    'mention_count': 1,
                    'created_at': datetime.utcnow(),
                    'updated_at': datetime.utcnow()
                })
                logger.info(f"Rate limit initialized for @{username}: 1/10 mentions today")
                return True, 1

        except Exception as e:
            logger.error(f"Error checking rate limit for user {user_id}: {e}")
            # On error, allow the mention (fail open)
            return True, 0

    def _create_rate_limit_exceeded_document(self, mention_data: Dict) -> bool:
        """
        Create a special pipeline document for rate limit exceeded response.
        """
        try:
            tweet = mention_data['tweet']
            author = mention_data['author']

            # Build mention tweet URL
            mention_author_username = author.username if author else 'unknown'
            mention_tweet_url = f"https://x.com/{mention_author_username}/status/{tweet.id}"

            # Create session_id
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            session_id = f"{tweet.id}_{timestamp}_rate_limited"

            # Create document with rate limit exceeded response
            document = {
                'session_id': session_id,
                'processing_status': 'rate_limited',  # Special status
                'mention_tweet_id': str(tweet.id),
                'mention_author_username': mention_author_username,
                'mention_author_id': str(tweet.author_id),
                'raw_tweet': {
                    'text': tweet.text,
                    'author_username': mention_author_username,
                    'mention_tweet_url': mention_tweet_url,
                    'created_at': tweet.created_at.isoformat() if hasattr(tweet, 'created_at') and tweet.created_at else None
                },
                'rate_limit_response': {
                    'message': f"@{mention_author_username} You have exceeded your daily verification limit (10 mentions per day). Please try again tomorrow.",
                    'exceeded_at': datetime.utcnow(),
                    'limit': 10
                },
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow()
            }

            # Insert into MongoDB
            self.pipeline_collection.insert_one(document)
            self.rate_limited_users += 1
            logger.info(f"⚠️ Created rate limit exceeded document for @{mention_author_username}: {session_id}")
            return True

        except Exception as e:
            logger.error(f"Error creating rate limit document: {e}")
            return False

    def _get_last_mention_id(self) -> Optional[str]:
        """
        Get the ID of the last processed mention from MongoDB.
        If MongoDB is empty, returns None (will pull all available mentions).
        If MongoDB has mentions, returns the highest mention_tweet_id (will pull only new mentions).
        """
        try:
            # Find the most recent mention we've captured (highest tweet ID)
            last_document = self.pipeline_collection.find_one(
                {'mention_tweet_id': {'$exists': True}},
                sort=[('mention_tweet_id', -1)]
            )

            if last_document and 'mention_tweet_id' in last_document:
                last_id = str(last_document['mention_tweet_id'])
                logger.info(f"📍 MongoDB has mentions - resuming from ID: {last_id}")
                logger.info(f"   Will pull only NEW mentions since this ID")
                return last_id
            else:
                logger.info(f"📍 MongoDB is empty - will pull ALL available mentions")
                return None

        except Exception as e:
            logger.warning(f"Could not retrieve last mention ID: {e}")
            return None

    def _extract_urls(self, tweet) -> List[Dict]:
        """Extract URLs from tweet entities"""
        urls = []
        seen_urls = set()

        if hasattr(tweet, 'entities') and tweet.entities:
            if 'urls' in tweet.entities:
                for url_entity in tweet.entities['urls']:
                    url = url_entity.get('expanded_url', url_entity.get('url'))

                    # Deduplicate by URL
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        urls.append({
                            'url': url,
                            'display_url': url_entity.get('display_url'),
                            'unwound_url': url_entity.get('unwound_url'),
                            'title': url_entity.get('title'),
                            'description': url_entity.get('description')
                        })
        return urls

    def _detect_media_types(self, tweet, includes: Dict) -> Dict:
        """
        Detect what types of media exist in a tweet.
        We don't extract URLs - yt-dlp will handle that.
        Just detect IF media exists and what types.
        """
        has_images = False
        has_videos = False
        media_count = 0

        if includes and 'media' in includes:
            if hasattr(tweet, 'attachments') and tweet.attachments:
                media_keys = tweet.attachments.get('media_keys', [])
                for media_key in media_keys:
                    for media in includes['media']:
                        if media.media_key == media_key:
                            media_count += 1
                            if media.type == 'photo':
                                has_images = True
                            elif media.type in ['video', 'animated_gif']:
                                has_videos = True

        return {
            'has_images': has_images,
            'has_videos': has_videos,
            'total_media_items': media_count
        }

    def _extract_media_data(self, tweet, includes: Dict, source_tweet_id: str, source_author: str) -> List[Dict]:
        """
        Extract complete media data (URLs, types, metadata) from a tweet.
        Returns array of media objects ready for Gemini multimodal analysis.

        Args:
            tweet: Tweet object with attachments
            includes: Response includes with media data
            source_tweet_id: ID of the tweet containing this media
            source_author: Username of tweet author

        Returns:
            List of media objects with structure:
            {
                'media_type': 'photo'|'video'|'animated_gif',
                'url': 'https://...',  # For photos
                'preview_image_url': 'https://...',  # For videos
                'duration_ms': 12000,  # For videos
                'source_tweet_id': '123',
                'source_author': 'username'
            }
        """
        media_items = []

        if not includes or 'media' not in includes:
            return media_items

        if not hasattr(tweet, 'attachments') or not tweet.attachments:
            return media_items

        media_keys = tweet.attachments.get('media_keys', [])
        for media_key in media_keys:
            for media in includes['media']:
                if media.media_key == media_key:
                    media_obj = {
                        'media_type': media.type,
                        'source_tweet_id': source_tweet_id,
                        'source_author': source_author
                    }

                    if media.type == 'photo':
                        # For images, extract direct URL
                        media_obj['url'] = media.url if hasattr(media, 'url') else None
                        media_obj['width'] = getattr(media, 'width', None)
                        media_obj['height'] = getattr(media, 'height', None)

                    elif media.type in ['video', 'animated_gif']:
                        # For videos, extract preview image and metadata
                        # (yt-dlp will download the actual video later)
                        media_obj['preview_image_url'] = getattr(media, 'preview_image_url', None)
                        media_obj['duration_ms'] = getattr(media, 'duration_ms', None)
                        media_obj['width'] = getattr(media, 'width', None)
                        media_obj['height'] = getattr(media, 'height', None)

                        # Also store best video variant URL for reference
                        if hasattr(media, 'variants'):
                            best_variant = None
                            for variant in media.variants:
                                if getattr(variant, 'content_type', '') == 'video/mp4':
                                    bit_rate = getattr(variant, 'bit_rate', 0)
                                    if not best_variant or bit_rate > best_variant.get('bit_rate', 0):
                                        best_variant = {'url': variant.url, 'bit_rate': bit_rate}
                            if best_variant:
                                media_obj['url'] = best_variant['url']

                    # Only add if we got a URL
                    if media_obj.get('url') or media_obj.get('preview_image_url'):
                        media_items.append(media_obj)

        return media_items

    def _build_external_links_array(self, embedded_urls: List[Dict]) -> List[Dict]:
        """Build standardized external links array with all URL fields"""
        return [
            {
                'url': url.get('url') if isinstance(url, dict) else url,  # The expanded URL (from _extract_urls)
                'expanded_url': url.get('url') if isinstance(url, dict) else url,  # Alias for Gemini prompt
                'display_url': url.get('display_url') if isinstance(url, dict) else None,
                'unwound_url': url.get('unwound_url') if isinstance(url, dict) else None,
                'title': url.get('title') if isinstance(url, dict) else None,
                'description': url.get('description') if isinstance(url, dict) else None
            }
            for url in embedded_urls
        ]

    def _extract_tweet_id_from_url(self, url: str) -> Optional[str]:
        """Extract tweet ID from X/Twitter URL"""
        import re
        # Match patterns like:
        # https://x.com/username/status/1234567890
        # https://twitter.com/username/status/1234567890
        pattern = r'(?:x\.com|twitter\.com)/(?:\w+/)?status/(\d+)'
        match = re.search(pattern, url)
        if match:
            return match.group(1)
        return None

    async def _fetch_tweet_by_id(self, tweet_id: str) -> Optional[Dict]:
        """
        Fetch a tweet by ID using X API
        Returns dict with: {tweet_id, text, author_username, tweet_url, media_urls, embedded_urls}
        """
        try:
            response = self.client.get_tweet(
                id=tweet_id,
                tweet_fields=['text', 'author_id', 'created_at', 'entities', 'attachments'],
                expansions=['author_id', 'attachments.media_keys'],
                media_fields=['url', 'type', 'variants']
            )

            if not response or not response.data:
                logger.warning(f"Could not fetch tweet {tweet_id}")
                return None

            tweet = response.data

            # Get author username
            author_username = 'unknown'
            if response.includes and 'users' in response.includes:
                for user in response.includes['users']:
                    if user.id == tweet.author_id:
                        author_username = user.username
                        break

            # Extract media URLs
            media_urls = []
            if response.includes and 'media' in response.includes:
                if hasattr(tweet, 'attachments') and tweet.attachments and 'media_keys' in tweet.attachments:
                    for media_key in tweet.attachments['media_keys']:
                        for media in response.includes['media']:
                            if media.media_key == media_key:
                                if media.type == 'photo':
                                    media_urls.append(media.url if hasattr(media, 'url') else None)
                                elif media.type in ['video', 'animated_gif']:
                                    if hasattr(media, 'variants'):
                                        best_variant = None
                                        for variant in media.variants:
                                            if getattr(variant, 'content_type', '') == 'video/mp4':
                                                bit_rate = getattr(variant, 'bit_rate', 0)
                                                if not best_variant or bit_rate > best_variant.get('bit_rate', 0):
                                                    best_variant = {'url': variant.url, 'bit_rate': bit_rate}
                                        if best_variant:
                                            media_urls.append(best_variant['url'])

            # Extract embedded URLs
            embedded_urls = self._extract_urls(tweet)

            return {
                'tweet_id': str(tweet.id),
                'tweet_url': f"https://x.com/{author_username}/status/{tweet.id}",
                'text': tweet.text if hasattr(tweet, 'text') else '',
                'author_username': author_username,
                'media_urls': [url for url in media_urls if url],
                'embedded_urls': embedded_urls,
                'created_at': tweet.created_at.isoformat() if hasattr(tweet, 'created_at') and tweet.created_at else None
            }

        except Exception as e:
            logger.error(f"Error fetching tweet {tweet_id}: {e}")
            return None

    async def _fetch_tweets_batch(self, tweet_ids: List[str]) -> List[Dict]:
        """
        Fetch multiple tweets in ONE API call (up to 100 tweets)
        This is MUCH more efficient than calling get_tweet() for each ID
        """
        if not tweet_ids:
            return []

        try:
            # Batch fetch (max 100 at a time)
            batch_size = 100
            all_tweets = []

            for i in range(0, len(tweet_ids), batch_size):
                batch_ids = tweet_ids[i:i + batch_size]

                response = self.client.get_tweets(
                    ids=batch_ids,
                    tweet_fields=['text', 'author_id', 'created_at', 'entities', 'attachments'],
                    expansions=['author_id', 'attachments.media_keys'],
                    media_fields=['url', 'type', 'variants'],
                    user_fields=['username']
                )

                if not response or not response.data:
                    continue

                # Process each tweet in the batch
                for tweet in response.data:
                    # Get author username
                    author_username = 'unknown'
                    if response.includes and 'users' in response.includes:
                        for user in response.includes['users']:
                            if user.id == tweet.author_id:
                                author_username = user.username
                                break

                    # Extract media URLs
                    media_urls = []
                    if response.includes and 'media' in response.includes:
                        if hasattr(tweet, 'attachments') and tweet.attachments and 'media_keys' in tweet.attachments:
                            for media_key in tweet.attachments['media_keys']:
                                for media in response.includes['media']:
                                    if media.media_key == media_key:
                                        if media.type == 'photo':
                                            media_urls.append(media.url if hasattr(media, 'url') else None)
                                        elif media.type in ['video', 'animated_gif']:
                                            if hasattr(media, 'variants'):
                                                best_variant = None
                                                for variant in media.variants:
                                                    if getattr(variant, 'content_type', '') == 'video/mp4':
                                                        bit_rate = getattr(variant, 'bit_rate', 0)
                                                        if not best_variant or bit_rate > best_variant.get('bit_rate', 0):
                                                            best_variant = {'url': variant.url, 'bit_rate': bit_rate}
                                                if best_variant:
                                                    media_urls.append(best_variant['url'])

                    # Extract embedded URLs
                    embedded_urls = self._extract_urls(tweet)

                    all_tweets.append({
                        'tweet_id': str(tweet.id),
                        'tweet_url': f"https://x.com/{author_username}/status/{tweet.id}",
                        'text': tweet.text if hasattr(tweet, 'text') else '',
                        'author_username': author_username,
                        'media_urls': [url for url in media_urls if url],
                        'embedded_urls': embedded_urls,
                        'created_at': tweet.created_at.isoformat() if hasattr(tweet, 'created_at') and tweet.created_at else None
                    })

            return all_tweets

        except Exception as e:
            logger.error(f"Error batch fetching tweets: {e}")
            return []

    async def _fetch_related_tweets_recursive(
        self,
        embedded_urls: List[Dict],
        depth: int = 0,
        max_depth: int = 3,
        fetched_ids: Optional[Set[str]] = None
    ) -> List[Dict]:
        """
        Recursively fetch related tweets from embedded URLs (up to 3 levels deep)
        NOW USES BATCH FETCHING - ONE API call per level instead of one per tweet!

        Args:
            embedded_urls: List of URL entities to check for tweet links
            depth: Current recursion depth (0-indexed, 0 = first level)
            max_depth: Maximum recursion depth (default 3)
            fetched_ids: Set of already-fetched tweet IDs to prevent duplicates
        """
        if depth >= max_depth:
            return []

        if fetched_ids is None:
            fetched_ids = set()

        # OPTIMIZATION: Collect all tweet IDs at this level first
        tweet_ids_to_fetch = []
        for url_entity in embedded_urls:
            url = url_entity.get('url') or url_entity.get('unwound_url')
            if not url:
                continue

            tweet_id = self._extract_tweet_id_from_url(url)
            if not tweet_id or tweet_id in fetched_ids:
                continue

            fetched_ids.add(tweet_id)
            tweet_ids_to_fetch.append(tweet_id)

        if not tweet_ids_to_fetch:
            return []

        # BATCH FETCH: Get all tweets at this level in ONE API call
        logger.info(f"  {'  ' * depth}└─ Batch fetching {len(tweet_ids_to_fetch)} related tweet(s) at depth {depth + 1}")
        tweets_data = await self._fetch_tweets_batch(tweet_ids_to_fetch)

        if not tweets_data:
            return []

        related_tweets = []
        for tweet_data in tweets_data:
            tweet_data['depth'] = depth + 1
            related_tweets.append(tweet_data)
            logger.info(f"  {'  ' * depth}  ├─ Fetched: {tweet_data['tweet_id']}")

            # Recursively fetch next level if there are embedded URLs
            if tweet_data.get('embedded_urls'):
                nested_tweets = await self._fetch_related_tweets_recursive(
                    tweet_data['embedded_urls'],
                    depth=depth + 1,
                    max_depth=max_depth,
                    fetched_ids=fetched_ids
                )
                related_tweets.extend(nested_tweets)

        return related_tweets

    async def poll_mentions(self) -> List[Dict]:
        """Poll X for new mentions using search_recent_tweets for better rate limits"""
        try:
            # TEST MODE: Fetch specific mention by ID
            if self.test_mode and self.test_mention_id:
                logger.info(f"🧪 TEST MODE: Fetching specific mention {self.test_mention_id}")
                response = self.client.get_tweet(
                    id=self.test_mention_id,
                    tweet_fields=['id', 'text', 'author_id', 'created_at', 'conversation_id',
                                'referenced_tweets', 'attachments', 'entities'],
                    expansions=['author_id', 'referenced_tweets.id', 'referenced_tweets.id.author_id',
                              'attachments.media_keys', 'referenced_tweets.id.attachments.media_keys'],
                    media_fields=['url', 'type', 'duration_ms', 'height', 'width', 'preview_image_url', 'variants'],
                    user_fields=['username', 'name']
                )

                if response.data:
                    mentions_data = [response.data]
                    includes = response.includes if hasattr(response, 'includes') else {}
                else:
                    return []
            else:
                # NORMAL MODE: Use search_recent_tweets for better rate limits (180-450 req/15min vs 75)
                # This is the BULLETPROOF approach from Signify_2_0
                query = f"@{self.bot_username} -is:retweet"

                # Build parameters for search
                params = {
                    'query': query,
                    'max_results': 10,  # Conservative to avoid rate limits
                    'tweet_fields': ['id', 'text', 'author_id', 'created_at', 'conversation_id',
                                   'referenced_tweets', 'attachments', 'entities'],
                    'expansions': [
                        'author_id',
                        'referenced_tweets.id',
                        'referenced_tweets.id.author_id',
                        'attachments.media_keys',
                        'referenced_tweets.id.attachments.media_keys'
                    ],
                    'user_fields': ['username', 'name'],
                    'media_fields': ['url', 'type', 'duration_ms', 'height', 'width', 'preview_image_url', 'variants']
                }

                # Smart polling: Use since_id if MongoDB has mentions, otherwise pull recent
                if self.last_mention_id:
                    params['since_id'] = self.last_mention_id
                    logger.debug(f"Searching for mentions since ID: {self.last_mention_id}")
                else:
                    logger.info("First poll - searching recent mentions (last 7 days)")

                response = self.client.search_recent_tweets(**params)

                if not response.data:
                    logger.info("No new mentions found")
                    return []

                mentions_data = response.data
                includes = response.includes if hasattr(response, 'includes') else {}

            logger.info(f"Found {len(mentions_data)} mention(s) from search API")

            # Process mentions
            processed_mentions = []
            skipped_self = 0

            for tweet in mentions_data:
                try:
                    # CRITICAL FIX: Skip tweets BY the bot (we want mentions OF the bot, not BY the bot)
                    if str(tweet.author_id) == str(self.bot_user_id):
                        logger.debug(f"Skipping self-mention {tweet.id} (author is bot)")
                        skipped_self += 1
                        continue

                    # Get author data
                    author = None
                    if includes and 'users' in includes:
                        for user in includes['users']:
                            if user.id == tweet.author_id:
                                author = user
                                break

                    # Get referenced tweet (if this is a reply)
                    referenced_tweet = None
                    if tweet.referenced_tweets and includes and 'tweets' in includes:
                        for ref in tweet.referenced_tweets:
                            if ref.type == 'replied_to':
                                for included_tweet in includes['tweets']:
                                    if included_tweet.id == ref.id:
                                        referenced_tweet = included_tweet
                                        break

                    # Get media items
                    media_items = []
                    if includes and 'media' in includes:
                        if hasattr(tweet, 'attachments') and tweet.attachments and 'media_keys' in tweet.attachments:
                            for media_key in tweet.attachments['media_keys']:
                                for media in includes['media']:
                                    if media.media_key == media_key:
                                        media_items.append(media)

                    processed_mentions.append({
                        'tweet': tweet,
                        'author': author,
                        'referenced_tweet': referenced_tweet,
                        'media': media_items,
                        'includes': includes  # Pass includes so we can look up referenced tweet authors
                    })

                except Exception as e:
                    logger.error(f"Error processing mention {tweet.id}: {e}")
                    continue

            # Update last mention ID (skip in test mode)
            if processed_mentions and not self.test_mode:
                self.last_mention_id = str(processed_mentions[0]['tweet'].id)

            # Log filtering stats
            if skipped_self > 0:
                logger.info(f"Filtered out {skipped_self} self-mentions (posts by @{self.bot_username})")

            if processed_mentions:
                logger.info(f"Processing {len(processed_mentions)} valid mention(s) from other users")

            return processed_mentions

        except tweepy.errors.TooManyRequests as e:
            # Handle rate limit specifically
            reset_time = int(e.response.headers.get('x-rate-limit-reset', 0))
            if reset_time:
                wait_time = max(reset_time - datetime.utcnow().timestamp(), 60)
                logger.warning(f"Rate limited on search API. Waiting {wait_time:.0f}s until reset")
            else:
                wait_time = 900  # Default 15 minutes if no reset header
                logger.warning(f"Rate limited on search API. Waiting {wait_time}s (default)")
            return []
        except Exception as e:
            logger.error(f"Error polling mentions: {e}")
            return []

    async def create_pipeline_document(self, mention_data: Dict) -> bool:
        """
        Create a document in signify_fcg_pipeline with status='new'
        Stores mention tweet URL and original tweet URLs (up to 3 deep)
        Includes rate limiting check (max 10 mentions per user per day)
        """
        try:
            tweet = mention_data['tweet']
            author = mention_data['author']
            referenced_tweet = mention_data.get('referenced_tweet')

            # Check rate limit for the mention author
            author_username = author.username if author else 'unknown'
            author_id = str(tweet.author_id)

            is_within_limit, current_count = self._check_and_update_rate_limit(author_id, author_username)

            # If rate limit exceeded, create special document and return
            if not is_within_limit:
                logger.warning(f"📛 Rate limit exceeded for @{author_username} - creating rate limit response")
                return self._create_rate_limit_exceeded_document(mention_data)

            # Build mention tweet URL
            mention_author_username = author.username if author else 'unknown'
            mention_tweet_url = f"https://x.com/{mention_author_username}/status/{tweet.id}"

            # Determine original tweet being fact-checked
            original_tweet_id = None
            original_tweet_text = None
            original_author_username = None
            original_tweet_urls = []  # Array of URLs (up to 3 deep)

            if tweet.referenced_tweets:
                # This is a reply - extract original tweet
                for ref in tweet.referenced_tweets:
                    if ref.type == 'replied_to':
                        original_tweet_id = str(ref.id)

                        # Get text and author from referenced_tweet if available
                        if referenced_tweet:
                            original_tweet_text = referenced_tweet.text if hasattr(referenced_tweet, 'text') else ''

                            # Find author username from includes
                            if hasattr(referenced_tweet, 'author_id'):
                                ref_author_username = 'unknown'
                                includes = mention_data.get('includes', {})
                                if includes and 'users' in includes:
                                    for user in includes['users']:
                                        if user.id == referenced_tweet.author_id:
                                            ref_author_username = user.username
                                            break
                                original_author_username = ref_author_username
                                original_tweet_urls.append(f"https://x.com/{ref_author_username}/status/{original_tweet_id}")
                        else:
                            original_tweet_text = f"[Referenced tweet {original_tweet_id}]"
                            original_author_username = "unknown"
                            original_tweet_urls.append(f"https://x.com/i/status/{original_tweet_id}")
                        break
            else:
                # Direct mention without parent - the mention IS the content
                original_tweet_id = str(tweet.id)
                original_tweet_text = tweet.text
                original_author_username = mention_author_username
                original_tweet_urls.append(mention_tweet_url)

            # DEDUPLICATION: Check if this mention already exists
            existing_doc = self.pipeline_collection.find_one({'mention_tweet_id': str(tweet.id)})
            if existing_doc:
                logger.info(f"Mention {tweet.id} already exists in pipeline. Skipping.")
                return False

            # Extract URLs from original tweet (for articles, external links, embedded tweets)
            embedded_urls = []
            if referenced_tweet:
                embedded_urls = self._extract_urls(referenced_tweet)
            elif not tweet.referenced_tweets:
                embedded_urls = self._extract_urls(tweet)

            # Recursively fetch related tweets (up to 3 levels deep)
            related_tweets = []
            if embedded_urls:
                logger.info(f"Checking for related tweets in {len(embedded_urls)} embedded URLs")
                # Exclude original tweet from related_tweets
                exclude_ids = {str(original_tweet_id)}
                related_tweets = await self._fetch_related_tweets_recursive(
                    embedded_urls,
                    depth=0,
                    max_depth=3,
                    fetched_ids=exclude_ids
                )

                if related_tweets:
                    # Add related tweet URLs to original_tweet_urls array
                    for rt in sorted(related_tweets, key=lambda x: x.get('depth', 0)):
                        if rt.get('tweet_url'):
                            original_tweet_urls.append(rt['tweet_url'])

                    self.related_tweets_fetched += len(related_tweets)
                    logger.info(f"  └─ Found {len(related_tweets)} related tweets (max depth: {max(t.get('depth', 0) for t in related_tweets)})")
                else:
                    logger.info(f"  └─ No related tweets found")

            # Create session_id
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            session_id = f"{tweet.id}_{timestamp}"

            # Extract media data from original tweet (images + videos)
            includes = mention_data.get('includes', {})
            all_media = []

            # Determine which tweet has the content to verify
            content_tweet = referenced_tweet if referenced_tweet else tweet if not tweet.referenced_tweets else None

            if content_tweet:
                # Extract complete media data (URLs, types, metadata)
                all_media = self._extract_media_data(
                    content_tweet,
                    includes,
                    source_tweet_id=original_tweet_id,
                    source_author=original_author_username
                )

                if all_media:
                    logger.info(f"  📸 Extracted {len(all_media)} media items from original tweet:")
                    for i, media in enumerate(all_media, 1):
                        media_type = media.get('media_type')
                        if media_type == 'photo':
                            logger.info(f"    {i}. Image: {media.get('url', 'N/A')[:80]}...")
                        elif media_type in ['video', 'animated_gif']:
                            duration = media.get('duration_ms', 0) / 1000 if media.get('duration_ms') else 0
                            logger.info(f"    {i}. Video ({duration:.1f}s): {media.get('preview_image_url', 'N/A')[:80]}...")

            # Detect media types for summary flags
            media_detection = {}
            if content_tweet:
                media_detection = self._detect_media_types(content_tweet, includes)
            else:
                media_detection = {'has_images': False, 'has_videos': False, 'total_media_items': 0}

            # Build external links array with source information
            external_links_with_source = []
            for link in self._build_external_links_array(embedded_urls):
                link_with_source = link.copy()
                link_with_source['source_tweet_id'] = original_tweet_id
                link_with_source['source_author'] = original_author_username
                external_links_with_source.append(link_with_source)

            # Build verification_content structure
            verification_content = {
                'mention_tweet': {
                    'text': tweet.text,
                    'author_username': mention_author_username,
                    'tweet_id': str(tweet.id),
                    'tweet_url': mention_tweet_url,
                    'created_at': tweet.created_at.isoformat() if hasattr(tweet, 'created_at') and tweet.created_at else None
                },
                'original_tweet': {
                    'text': original_tweet_text,
                    'author_username': original_author_username,
                    'tweet_id': original_tweet_id,
                    'tweet_url': f"https://x.com/{original_author_username}/status/{original_tweet_id}" if original_author_username != 'unknown' else f"https://x.com/i/status/{original_tweet_id}",
                    'created_at': referenced_tweet.created_at.isoformat() if referenced_tweet and hasattr(referenced_tweet, 'created_at') else None
                },
                'retweet_chain': related_tweets,
                'all_media': all_media,  # ✅ Complete media data for multimodal verification
                'all_external_links': external_links_with_source,  # ✅ Complete link data with expanded URLs
                'content_summary': {
                    'has_images': media_detection.get('has_images', False),
                    'has_videos': media_detection.get('has_videos', False),
                    'has_external_links': len(embedded_urls) > 0,
                    'has_retweet_chain': len(related_tweets) > 0,
                    'total_claims_sources': 1 + len(related_tweets),
                    'total_media_items': media_detection.get('total_media_items', 0)
                }
            }

            # Build raw_tweet structure (for backwards compatibility)
            raw_tweet = {
                'text': original_tweet_text,
                'author_username': original_author_username,
                'mention_tweet_url': mention_tweet_url,  # NEW: URL of mention
                'original_tweet_urls': original_tweet_urls,  # NEW: Array of URLs (up to 3 deep)
                'created_at': tweet.created_at.isoformat() if hasattr(tweet, 'created_at') and tweet.created_at else None,
                'embedded_urls': embedded_urls,
                'media_urls': [],  # Will be populated if media exists
            }

            # Create pipeline document
            document = {
                'session_id': session_id,
                'processing_status': 'new',  # FCG service will pick this up
                'mention_tweet_id': str(tweet.id),
                'original_tweet_id': original_tweet_id,
                'mention_author_username': mention_author_username,
                'original_author_username': original_author_username,
                'raw_tweet': raw_tweet,
                'verification_content': verification_content,  # NEW: Complete content structure for Gemini
                'related_tweets': related_tweets,  # Full tweet data for related tweets
                'tweet_id': original_tweet_id,  # For backwards compatibility
                'created_at': datetime.utcnow(),
                'updated_at': datetime.utcnow(),
                'locked': False,
                'locked_by': None,
                'locked_at': None
            }

            # Insert into MongoDB
            try:
                self.pipeline_collection.insert_one(document)
                self.mentions_collected += 1
                logger.info(f"✅ Created pipeline document: {session_id}")
                logger.info(f"   Mention URL: {mention_tweet_url}")
                logger.info(f"   Original URLs: {original_tweet_urls}")
                if related_tweets:
                    logger.info(f"   Related tweets: {len(related_tweets)} (depth 1-3)")
                return True
            except errors.DuplicateKeyError:
                logger.debug(f"Document already exists for mention {tweet.id}")
                return False

        except Exception as e:
            logger.error(f"Error creating pipeline document: {e}", exc_info=True)
            return False

    async def run(self):
        """Main loop: poll mentions and create pipeline documents"""
        logger.info("=" * 60)
        logger.info(f"X MENTION BOT STARTED - @{self.bot_username}")
        logger.info("Responsibilities:")
        logger.info("  1. Scan X notifications for mentions")
        logger.info("  2. Recursively fetch related tweets (up to 3 deep)")
        logger.info("  3. Store in signify_fcg_pipeline with status='new'")
        logger.info("  NO verification, NO decision making")
        logger.info("=" * 60)

        base_poll_interval = int(os.getenv('POLL_INTERVAL', '30'))
        current_poll_interval = base_poll_interval

        while True:
            try:
                # Check if we're rate limited
                if self.rate_limited_until:
                    wait_time = (self.rate_limited_until - datetime.utcnow()).total_seconds()
                    if wait_time > 0:
                        logger.info(f"⏳ Rate limited. Waiting {wait_time:.0f}s until reset")
                        await asyncio.sleep(wait_time + 5)  # Add 5s buffer
                        self.rate_limited_until = None
                        self.consecutive_errors = 0
                        current_poll_interval = base_poll_interval

                # Poll for new mentions
                mentions = await self.poll_mentions()

                # If we got mentions, reset error counter
                if mentions:
                    self.consecutive_errors = 0
                    current_poll_interval = base_poll_interval

                # Create pipeline documents
                for mention_data in mentions:
                    await self.create_pipeline_document(mention_data)

                # TEST MODE: Exit after processing one mention
                if self.test_mode and mentions:
                    logger.info("🧪 TEST MODE: Processed test mention, exiting")
                    logger.info(f"📊 Statistics:")
                    logger.info(f"   Mentions collected: {self.mentions_collected}")
                    logger.info(f"   Related tweets fetched: {self.related_tweets_fetched}")
                    logger.info(f"   Rate limited users: {self.rate_limited_users}")
                    break

                # Log statistics
                if mentions:
                    logger.info(f"📊 Session statistics:")
                    logger.info(f"   Mentions collected: {self.mentions_collected}")
                    logger.info(f"   Related tweets fetched: {self.related_tweets_fetched}")
                    logger.info(f"   Rate limited users: {self.rate_limited_users}")

                # Adaptive wait based on activity
                if not mentions and self.consecutive_errors == 0:
                    # No mentions found, gradually increase poll interval
                    current_poll_interval = min(current_poll_interval * 1.5, 300)  # Max 5 minutes
                    logger.debug(f"No mentions. Increasing poll interval to {current_poll_interval}s")

                # Wait before next poll
                await asyncio.sleep(current_poll_interval)

            except KeyboardInterrupt:
                logger.info("Received shutdown signal")
                break
            except tweepy.errors.TooManyRequests as e:
                # Handle rate limit at main loop level
                self.consecutive_errors += 1
                reset_time = int(e.response.headers.get('x-rate-limit-reset', 0))
                if reset_time:
                    self.rate_limited_until = datetime.fromtimestamp(reset_time)
                    wait_time = (self.rate_limited_until - datetime.utcnow()).total_seconds()
                    logger.warning(f"⚠️ Rate limited. Will resume at {self.rate_limited_until.strftime('%H:%M:%S')} ({wait_time:.0f}s)")
                else:
                    wait_time = min(900 * (2 ** self.consecutive_errors), 3600)  # Exponential backoff, max 1 hour
                    logger.warning(f"⚠️ Rate limited. Waiting {wait_time}s (exponential backoff)")
                    await asyncio.sleep(wait_time)
            except Exception as e:
                logger.error(f"Error in main loop: {e}", exc_info=True)
                self.consecutive_errors += 1
                wait_time = min(60 * (2 ** self.consecutive_errors), 600)  # Exponential backoff, max 10 minutes
                await asyncio.sleep(wait_time)


async def main():
    """Main entry point"""
    try:
        bot = XMentionBot()
        await bot.run()
    except KeyboardInterrupt:
        logger.info("X Mention Bot stopped by user")
    except Exception as e:
        logger.error(f"X Mention Bot crashed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    asyncio.run(main())
