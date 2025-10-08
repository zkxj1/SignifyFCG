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

        # Tracking
        self.last_mention_id = self._get_last_mention_id()

        # Statistics
        self.mentions_collected = 0
        self.related_tweets_fetched = 0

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

    async def _fetch_related_tweets_recursive(
        self,
        embedded_urls: List[Dict],
        depth: int = 0,
        max_depth: int = 3,
        fetched_ids: Optional[Set[str]] = None
    ) -> List[Dict]:
        """
        Recursively fetch related tweets from embedded URLs (up to 3 levels deep)
        Returns list of tweet dicts with depth level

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

        related_tweets = []

        for url_entity in embedded_urls:
            url = url_entity.get('url') or url_entity.get('unwound_url')
            if not url:
                continue

            # Check if this is a tweet URL
            tweet_id = self._extract_tweet_id_from_url(url)
            if not tweet_id:
                continue

            # Skip if already fetched (prevents circular references)
            if tweet_id in fetched_ids:
                logger.debug(f"  {'  ' * depth}└─ Skipping duplicate (depth {depth + 1}): {tweet_id}")
                continue

            # Mark as fetched BEFORE API call
            fetched_ids.add(tweet_id)

            # Fetch the tweet
            tweet_data = await self._fetch_tweet_by_id(tweet_id)
            if not tweet_data:
                continue

            # Add depth level and URL
            tweet_data['depth'] = depth + 1
            related_tweets.append(tweet_data)

            logger.info(f"  {'  ' * depth}└─ Fetched related tweet (depth {depth + 1}): {tweet_id}")

            # Recursively fetch related tweets from this tweet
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
        """Poll X for new mentions using get_users_mentions (notifications timeline)"""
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
                # NORMAL MODE: Get mentions from notifications timeline
                params = {
                    'id': self.bot_user_id,
                    'max_results': 100,  # Get as many as possible (max 100 per request)
                    'tweet_fields': ['id', 'text', 'author_id', 'created_at', 'conversation_id',
                                   'referenced_tweets', 'attachments', 'entities'],
                    'expansions': ['author_id', 'referenced_tweets.id', 'referenced_tweets.id.author_id',
                                 'attachments.media_keys', 'referenced_tweets.id.attachments.media_keys'],
                    'user_fields': ['username', 'name'],
                    'media_fields': ['url', 'type', 'duration_ms', 'height', 'width', 'preview_image_url', 'variants']
                }

                # Smart polling: Use since_id if MongoDB has mentions, otherwise pull ALL
                if self.last_mention_id:
                    params['since_id'] = self.last_mention_id
                    logger.debug(f"Polling for mentions since ID: {self.last_mention_id}")
                else:
                    logger.info("First poll - pulling all available mentions from timeline")

                response = self.client.get_users_mentions(**params)

                if not response.data:
                    logger.info("No new mentions found")
                    return []

                mentions_data = response.data
                includes = response.includes if hasattr(response, 'includes') else {}

            logger.info(f"Found {len(mentions_data)} mention(s) from notifications timeline")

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

        except Exception as e:
            logger.error(f"Error polling mentions: {e}")
            return []

    async def create_pipeline_document(self, mention_data: Dict) -> bool:
        """
        Create a document in signify_fcg_pipeline with status='new'
        Stores mention tweet URL and original tweet URLs (up to 3 deep)
        """
        try:
            tweet = mention_data['tweet']
            author = mention_data['author']
            referenced_tweet = mention_data.get('referenced_tweet')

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

            # Build raw_tweet structure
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

        poll_interval = int(os.getenv('POLL_INTERVAL', '30'))

        while True:
            try:
                # Poll for new mentions
                mentions = await self.poll_mentions()

                # Create pipeline documents
                for mention_data in mentions:
                    await self.create_pipeline_document(mention_data)

                # TEST MODE: Exit after processing one mention
                if self.test_mode and mentions:
                    logger.info("🧪 TEST MODE: Processed test mention, exiting")
                    logger.info(f"📊 Statistics:")
                    logger.info(f"   Mentions collected: {self.mentions_collected}")
                    logger.info(f"   Related tweets fetched: {self.related_tweets_fetched}")
                    break

                # Log statistics
                if mentions:
                    logger.info(f"📊 Session statistics:")
                    logger.info(f"   Mentions collected: {self.mentions_collected}")
                    logger.info(f"   Related tweets fetched: {self.related_tweets_fetched}")

                # Wait before next poll
                await asyncio.sleep(poll_interval)

            except KeyboardInterrupt:
                logger.info("Received shutdown signal")
                break
            except Exception as e:
                logger.error(f"Error in main loop: {e}", exc_info=True)
                await asyncio.sleep(60)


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
