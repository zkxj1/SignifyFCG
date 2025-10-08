#!/usr/bin/env python3
"""
FCG X Bot Service
Simplified X (Twitter) bot for the FCG architecture
Handles mention collection and response publishing
"""

import os
import sys
import json
import logging
import asyncio
import tweepy
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne
from pymongo.errors import DuplicateKeyError

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from models.fcg_schemas import FCGDocument, ProcessingStatus, COLLECTION_NAME

# Load environment variables
env_path = Path(__file__).parent.parent / 'config' / '.env'
load_dotenv(env_path)

# Configure logging
logging.basicConfig(
    level=getattr(logging, os.getenv('LOG_LEVEL', 'INFO')),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class FCGXBot:
    """
    Simplified X Bot for FCG architecture.
    Monitors mentions and publishes responses.
    """

    def __init__(self):
        """Initialize FCG X Bot with API credentials and MongoDB connection.

        Reads environment variables:
        - TEST_MODE=true: Runs in test mode (collects one mention and exits)
        - TARGET_MENTION_ID: Specific mention ID to collect (if empty, gets earliest mention)
        - PUBLISH_MODE=true: Publishes responses to Twitter (default: false)
        """
        # X API credentials
        self.api_key = os.getenv('X_API_KEY')
        self.api_key_secret = os.getenv('X_API_KEY_SECRET')
        self.access_token = os.getenv('X_ACCESS_TOKEN')
        self.access_token_secret = os.getenv('X_ACCESS_TOKEN_SECRET')
        self.bearer_token = os.getenv('X_BEARER_TOKEN')
        self.bot_username = os.getenv('X_BOT_USERNAME', 'SignifyNews')

        # MongoDB connection
        self.mongodb_uri = os.getenv('MONGODB_URI')
        self.mongodb_database = os.getenv('MONGODB_DATABASE', 'signify_fcg')
        self.client = MongoClient(self.mongodb_uri)
        self.db = self.client[self.mongodb_database]
        self.collection = self.db[COLLECTION_NAME]

        # Initialize X API clients
        self._init_x_api()

        # Configuration
        self.poll_interval = int(os.getenv('POLL_INTERVAL', '5'))
        self.batch_size = int(os.getenv('BATCH_SIZE', '10'))

        # Test mode configuration from environment variables
        test_mode_str = os.getenv('TEST_MODE', 'false').lower()
        self.test_mode = test_mode_str in ('true', '1', 'yes')
        self.target_mention_id = os.getenv('TARGET_MENTION_ID', '').strip()

        # Publish mode configuration (controls whether to publish to Twitter)
        publish_mode_str = os.getenv('PUBLISH_MODE', 'false').lower()
        self.publish_mode = publish_mode_str in ('true', '1', 'yes')

        # Statistics
        self.mentions_collected = 0
        self.responses_published = 0
        self.errors_encountered = 0

        # Track last seen mention ID to avoid re-fetching
        # Initialize from MongoDB to sync with database state
        self.last_mention_id = self._get_last_mention_id_from_db()

        if self.test_mode:
            logger.info(f"🧪 FCG X Bot initialized in TEST MODE for @{self.bot_username}")
            if self.target_mention_id:
                logger.info(f"🧪 Target: Specific mention ID {self.target_mention_id}")
            else:
                logger.info(f"🧪 Target: Earliest available mention")
        else:
            logger.info(f"FCG X Bot initialized for @{self.bot_username}")

        if self.publish_mode:
            logger.info(f"🚀 PUBLISH MODE: Will publish responses to Twitter")
        else:
            logger.warning(f"⚠️  PUBLISH MODE OFF: Responses will NOT be published to Twitter")

    def _init_x_api(self):
        """Initialize X API v2 client using tweepy."""
        try:
            # OAuth 1.0a authentication for v1.1 endpoints
            auth = tweepy.OAuthHandler(self.api_key, self.api_key_secret)
            auth.set_access_token(self.access_token, self.access_token_secret)
            self.api_v1 = tweepy.API(auth, wait_on_rate_limit=True)

            # OAuth 2.0 Bearer Token for v2 endpoints
            self.client_v2 = tweepy.Client(
                bearer_token=self.bearer_token,
                consumer_key=self.api_key,
                consumer_secret=self.api_key_secret,
                access_token=self.access_token,
                access_token_secret=self.access_token_secret,
                wait_on_rate_limit=True
            )

            # Get bot user ID
            me = self.client_v2.get_me()
            self.bot_user_id = me.data.id if me.data else None

            logger.info(f"X API initialized successfully for user ID: {self.bot_user_id}")
        except Exception as e:
            logger.error(f"Failed to initialize X API: {e}")
            raise

    async def collect_mentions(self):
        """
        Collect new mentions of @SignifyNews from notifications and store in MongoDB.
        Only processes mentions that are not already in the database.

        In test mode (TEST_MODE=true):
        - If TARGET_MENTION_ID is set: Fetches that specific mention
        - If TARGET_MENTION_ID is blank: Fetches the earliest available mention
        """
        try:
            # Test mode: Get specific tweet or earliest mention
            if self.test_mode:
                if self.target_mention_id:
                    # Fetch specific mention by ID
                    logger.info(f"🧪 TEST MODE: Fetching specific mention {self.target_mention_id}")
                    try:
                        tweet_response = self.client_v2.get_tweet(
                            id=self.target_mention_id,
                            tweet_fields=['id', 'text', 'author_id', 'created_at',
                                         'conversation_id', 'referenced_tweets', 'entities'],
                            expansions=['referenced_tweets.id', 'author_id'],
                            user_fields=['username', 'name']
                        )

                        if tweet_response.data:
                            # Wrap single tweet in list format
                            tweets = type('obj', (object,), {
                                'data': [tweet_response.data],
                                'includes': tweet_response.includes if hasattr(tweet_response, 'includes') else {}
                            })()
                            logger.info(f"✅ Found target mention: {tweet_response.data.id}")
                        else:
                            logger.warning(f"❌ Target mention {self.target_mention_id} not found")
                            return 0
                    except Exception as e:
                        logger.error(f"Error fetching target mention {self.target_mention_id}: {e}")
                        return 0
                else:
                    # Fetch earliest mention (oldest first)
                    logger.info(f"🧪 TEST MODE: Fetching earliest available mention")
                    try:
                        # Get mentions, sorted by oldest first (note: Twitter returns newest first by default)
                        all_mentions = self.client_v2.get_users_mentions(
                            id=self.bot_user_id,
                            max_results=100,  # Get more to find oldest
                            tweet_fields=['id', 'text', 'author_id', 'created_at',
                                         'conversation_id', 'referenced_tweets', 'entities'],
                            expansions=['referenced_tweets.id', 'author_id'],
                            user_fields=['username', 'name']
                        )

                        if not all_mentions.data:
                            logger.warning("❌ No mentions found")
                            return 0

                        # Sort by created_at to get the earliest (oldest) mention
                        sorted_mentions = sorted(all_mentions.data, key=lambda t: t.created_at)
                        earliest_mention = sorted_mentions[0]

                        # Wrap in same format
                        tweets = type('obj', (object,), {
                            'data': [earliest_mention],
                            'includes': all_mentions.includes if hasattr(all_mentions, 'includes') else {}
                        })()
                        logger.info(f"✅ Found earliest mention: {earliest_mention.id} (created: {earliest_mention.created_at})")
                    except Exception as e:
                        logger.error(f"Error fetching earliest mention: {e}")
                        return 0
            else:
                # Normal mode: Use get_users_mentions for notifications timeline (not limited to 7 days)
                # This gets mention tweets + authors + referenced tweets + media ALL IN ONE API CALL
                params = {
                    'id': self.bot_user_id,
                    'max_results': self.batch_size,
                    'tweet_fields': ['id', 'text', 'author_id', 'created_at', 'conversation_id',
                                   'referenced_tweets', 'attachments', 'entities'],
                    'expansions': ['author_id', 'referenced_tweets.id', 'referenced_tweets.id.author_id',
                                 'attachments.media_keys', 'referenced_tweets.id.attachments.media_keys'],
                    'user_fields': ['username', 'name'],
                    'media_fields': ['url', 'type', 'duration_ms', 'height', 'width', 'preview_image_url', 'variants']
                }

                # Add since_id if we've seen mentions before
                if self.last_mention_id:
                    params['since_id'] = self.last_mention_id

                tweets = self.client_v2.get_users_mentions(**params)

            if not tweets.data:
                logger.info("No new mentions found")
                return 0

            if self.test_mode:
                logger.info(f"🧪 TEST MODE: Processing 1 mention")
            else:
                logger.info(f"Found {len(tweets.data)} mentions in notifications, checking against database...")

            # Update last_mention_id to the most recent mention
            if tweets.data and not self.test_mode:
                # Twitter returns newest first, so first tweet is the most recent
                newest_id = str(tweets.data[0].id)
                if not self.last_mention_id or int(newest_id) > int(self.last_mention_id):
                    self.last_mention_id = newest_id
                    logger.debug(f"Updated last_mention_id to {self.last_mention_id}")

            # Process each mention
            new_mentions = 0
            skipped_duplicate = 0

            for tweet in tweets.data:
                try:
                    # Skip if already processed (check database)
                    if self._is_duplicate(tweet.id):
                        logger.debug(f"Skipping mention {tweet.id} - already in database")
                        skipped_duplicate += 1
                        continue

                    # Get original tweet data from includes (no additional API calls!)
                    # Signify_2_0 pattern: expansions fetch everything in one call
                    original_tweet_id = None
                    original_tweet_data = None

                    if tweet.referenced_tweets:
                        for ref in tweet.referenced_tweets:
                            if ref.type == 'replied_to':
                                original_tweet_id = ref.id
                                # Extract referenced tweet from includes (already fetched!)
                                if tweets.includes and 'tweets' in tweets.includes:
                                    for included_tweet in tweets.includes['tweets']:
                                        if str(included_tweet.id) == str(ref.id):
                                            # Convert to dict format
                                            original_tweet_data = {
                                                'id': str(included_tweet.id),
                                                'text': included_tweet.text if hasattr(included_tweet, 'text') else '',
                                                'author_id': str(included_tweet.author_id) if hasattr(included_tweet, 'author_id') else None,
                                                'author_username': None,  # Will be enriched below
                                                'created_at': included_tweet.created_at.isoformat() if hasattr(included_tweet, 'created_at') and included_tweet.created_at else None,
                                                'entities': included_tweet.entities if hasattr(included_tweet, 'entities') else None,
                                                'attachments': included_tweet.attachments if hasattr(included_tweet, 'attachments') else None
                                            }
                                            break
                                break

                    # Create FCG document using batched data (no additional API calls!)
                    document = self._create_fcg_document(
                        mention_tweet=tweet,
                        original_tweet_id=original_tweet_id,
                        original_tweet_data=original_tweet_data,
                        users=tweets.includes.get('users', []) if tweets.includes else [],
                        media_items=tweets.includes.get('media', []) if tweets.includes else []
                    )

                    # Insert into MongoDB
                    self.collection.insert_one(document)
                    new_mentions += 1
                    self.mentions_collected += 1

                    logger.info(f"Collected mention {tweet.id} -> session {document['session_id']}")

                except DuplicateKeyError:
                    logger.debug(f"Mention {tweet.id} already processed")
                except Exception as e:
                    logger.error(f"Error processing mention {tweet.id}: {e}")
                    self.errors_encountered += 1

            # Log summary
            if skipped_duplicate > 0:
                logger.info(f"Skipped {skipped_duplicate} duplicates")

            if new_mentions > 0:
                logger.info(f"✅ Collected {new_mentions} new mentions")

            return new_mentions

        except Exception as e:
            logger.error(f"Error collecting mentions: {e}")
            self.errors_encountered += 1
            return 0

    def _get_last_mention_id_from_db(self) -> Optional[str]:
        """
        Get the most recent mention_tweet_id from MongoDB.
        Returns None if database is empty.
        This syncs the bot with the database state - if DB is cleared, bot starts fresh.
        """
        try:
            # Find the document with the highest mention_tweet_id
            latest_doc = self.collection.find_one(
                {'mention_tweet_id': {'$exists': True}},
                sort=[('mention_tweet_id', -1)]  # Sort descending to get highest ID
            )

            if latest_doc and 'mention_tweet_id' in latest_doc:
                last_id = str(latest_doc['mention_tweet_id'])
                logger.info(f"Initialized last_mention_id from database: {last_id}")
                return last_id
            else:
                logger.info("No mentions in database, starting fresh")
                return None
        except Exception as e:
            logger.error(f"Error getting last mention ID from database: {e}")
            return None

    def _is_duplicate(self, tweet_id: str) -> bool:
        """Check if tweet has already been processed."""
        return self.collection.find_one({'mention_tweet_id': str(tweet_id)}) is not None

    def _follow_retweet_chain(self, tweet_data: Dict[str, Any], max_depth: int = 3, current_depth: int = 0) -> List[Dict[str, Any]]:
        """
        Follow retweet chain up to max_depth levels deep.
        Returns list of tweet data dictionaries in order: [original, retweet1, retweet2, ...]
        """
        chain = []

        if current_depth >= max_depth:
            return chain

        # Check for referenced tweets (retweeted, quoted)
        referenced_tweets = tweet_data.get('referenced_tweets', [])

        for ref in referenced_tweets:
            if ref['type'] in ['retweeted', 'quoted']:
                # Fetch the referenced tweet
                ref_tweet_data = self._fetch_tweet_data(ref['id'])
                if ref_tweet_data:
                    chain.append(ref_tweet_data)
                    # Recursively follow the chain
                    deeper_chain = self._follow_retweet_chain(ref_tweet_data, max_depth, current_depth + 1)
                    chain.extend(deeper_chain)

        # Also check retweet_urls (embedded tweet links)
        for url in tweet_data.get('retweet_urls', []):
            # Extract tweet ID from URL (e.g., https://x.com/user/status/1234567890)
            import re
            match = re.search(r'/status/(\d+)', url)
            if match and current_depth < max_depth:
                tweet_id = match.group(1)
                ref_tweet_data = self._fetch_tweet_data(tweet_id)
                if ref_tweet_data:
                    chain.append(ref_tweet_data)
                    # Recursively follow the chain
                    deeper_chain = self._follow_retweet_chain(ref_tweet_data, max_depth, current_depth + 1)
                    chain.extend(deeper_chain)

        return chain

    def _fetch_tweet_data(self, tweet_id: str) -> Optional[Dict[str, Any]]:
        """Fetch complete tweet data including text, media, and referenced tweets."""
        try:
            tweet = self.client_v2.get_tweet(
                id=tweet_id,
                tweet_fields=['text', 'author_id', 'created_at', 'entities', 'attachments', 'referenced_tweets'],
                expansions=['author_id', 'attachments.media_keys', 'referenced_tweets.id'],
                user_fields=['username', 'name'],
                media_fields=['url', 'type', 'preview_image_url', 'variants', 'duration_ms']
            )

            if tweet.data:
                # Extract embedded URLs (for retweet chains and external links)
                embedded_urls = []
                external_links = []
                retweet_urls = []

                if tweet.data.entities and tweet.data.entities.get('urls'):
                    for url in tweet.data.entities['urls']:
                        expanded_url = url.get('expanded_url', '')
                        if 'twitter.com' in expanded_url or 'x.com' in expanded_url:
                            embedded_urls.append(expanded_url)
                            retweet_urls.append(expanded_url)
                        else:
                            external_links.append({
                                'url': url.get('url', ''),
                                'expanded_url': expanded_url,
                                'display_url': url.get('display_url', ''),
                                'title': url.get('title', ''),
                                'description': url.get('description', '')
                            })

                # Get author username
                author_username = None
                if tweet.includes and tweet.includes.get('users'):
                    for user in tweet.includes['users']:
                        if str(user.id) == str(tweet.data.author_id):
                            author_username = user.username
                            break

                # Process media attachments
                media_data = []
                if tweet.data.attachments and hasattr(tweet.data.attachments, 'media_keys'):
                    if tweet.includes and tweet.includes.get('media'):
                        for media in tweet.includes['media']:
                            media_info = {
                                'media_key': media.media_key,
                                'type': media.type,  # photo, video, animated_gif
                            }

                            if media.type == 'photo':
                                media_info['url'] = getattr(media, 'url', None)
                                media_info['preview_image_url'] = getattr(media, 'preview_image_url', None)
                            elif media.type in ['video', 'animated_gif']:
                                media_info['preview_image_url'] = getattr(media, 'preview_image_url', None)
                                media_info['duration_ms'] = getattr(media, 'duration_ms', None)
                                # Video variants (different quality versions)
                                if hasattr(media, 'variants'):
                                    media_info['variants'] = [
                                        {
                                            'url': v.get('url'),
                                            'content_type': v.get('content_type'),
                                            'bit_rate': v.get('bit_rate')
                                        } for v in media.variants
                                    ]

                            media_data.append(media_info)

                # Process referenced tweets (for retweets, quotes, replies)
                referenced_tweets = []
                if hasattr(tweet.data, 'referenced_tweets') and tweet.data.referenced_tweets:
                    for ref in tweet.data.referenced_tweets:
                        referenced_tweets.append({
                            'type': ref.type,  # retweeted, quoted, replied_to
                            'id': str(ref.id)
                        })

                return {
                    'id': str(tweet.data.id),
                    'text': tweet.data.text,
                    'author_id': str(tweet.data.author_id),
                    'author_username': author_username,
                    'created_at': tweet.data.created_at.isoformat() if tweet.data.created_at else None,
                    'embedded_urls': embedded_urls,
                    'retweet_urls': retweet_urls,
                    'external_links': external_links,
                    'entities': tweet.data.entities,
                    'attachments': tweet.data.attachments,
                    'media': media_data,
                    'referenced_tweets': referenced_tweets
                }

            return None

        except Exception as e:
            logger.error(f"Error fetching tweet {tweet_id}: {e}")
            return None

    def _create_fcg_document(
        self,
        mention_tweet: Any,
        original_tweet_id: Optional[str],
        original_tweet_data: Optional[Dict[str, Any]],
        users: List[Any],
        media_items: List[Any] = None
    ) -> Dict[str, Any]:
        """
        Create FCG document for MongoDB using batched API data.
        Uses data from expansions - NO additional API calls!
        """
        if media_items is None:
            media_items = []
        # Generate session ID
        session_id = f"{mention_tweet.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Get mention author username
        mention_author = None
        for user in users:
            if str(user.id) == str(mention_tweet.author_id):
                mention_author = user.username
                break

        # Fetch comprehensive mention tweet data
        mention_tweet_data = {
            'id': str(mention_tweet.id),
            'text': mention_tweet.text,
            'author_id': str(mention_tweet.author_id),
            'author_username': mention_author,
            'created_at': mention_tweet.created_at.isoformat() if hasattr(mention_tweet, 'created_at') and mention_tweet.created_at else None
        }

        # Collect all content for verification
        verification_content = {
            'mention_tweet': mention_tweet_data,
            'original_tweet': original_tweet_data,
            'retweet_chain': [],
            'all_media': [],
            'all_external_links': [],
            'content_summary': {
                'has_images': False,
                'has_videos': False,
                'has_audio': False,
                'has_external_links': False,
                'has_retweet_chain': False,
                'total_claims_sources': 0
            }
        }

        # Skip retweet chain fetching to avoid rate limits
        # Retweet chain can be fetched by Gemini service if needed
        verification_content['retweet_chain'] = []

        # Collect all media from all sources
        all_tweets = [mention_tweet_data] + ([original_tweet_data] if original_tweet_data else []) + verification_content['retweet_chain']

        for tweet in all_tweets:
            if tweet and isinstance(tweet, dict):
                # Collect media
                media = tweet.get('media', [])
                for m in media:
                    verification_content['all_media'].append({
                        'source_tweet_id': tweet.get('id'),
                        'source_author': tweet.get('author_username'),
                        'media_type': m.get('type'),
                        'media_key': m.get('media_key'),
                        'url': m.get('url'),
                        'preview_image_url': m.get('preview_image_url'),
                        'duration_ms': m.get('duration_ms'),
                        'variants': m.get('variants', [])
                    })

                    # Update content summary
                    if m.get('type') == 'photo':
                        verification_content['content_summary']['has_images'] = True
                    elif m.get('type') in ['video', 'animated_gif']:
                        verification_content['content_summary']['has_videos'] = True

                # Collect external links
                external_links = tweet.get('external_links', [])
                for link in external_links:
                    verification_content['all_external_links'].append({
                        'source_tweet_id': tweet.get('id'),
                        'source_author': tweet.get('author_username'),
                        **link
                    })

                if external_links:
                    verification_content['content_summary']['has_external_links'] = True

        # Count total claims sources
        verification_content['content_summary']['total_claims_sources'] = len([
            t for t in all_tweets if t and isinstance(t, dict)
        ])

        # Build comprehensive document
        document = {
            '_id': session_id,
            'session_id': session_id,
            'processing_status': ProcessingStatus.NEW.value,
            'created_at': datetime.now(timezone.utc),
            'updated_at': datetime.now(timezone.utc),

            # Tweet IDs
            'mention_tweet_id': str(mention_tweet.id),
            'original_tweet_id': str(original_tweet_id) if original_tweet_id else None,
            'tweet_id': str(original_tweet_id) if original_tweet_id else str(mention_tweet.id),

            # Author information
            'mention_author_username': mention_author,
            'original_author_username': original_tweet_data.get('author_username') if original_tweet_data else None,

            # Legacy field (for backward compatibility)
            'raw_tweet': original_tweet_data or mention_tweet_data,

            # NEW: Comprehensive verification content
            'verification_content': verification_content,

            # Placeholder for related tweets (backward compatibility)
            'related_tweets': [],

            # Tracking
            'locked': False,
            'locked_at': None,
            'locked_by': None,

            # Error tracking
            'error_tracking': {
                'has_errors': False,
                'error_count': 0,
                'errors': []
            }
        }

        logger.info(f"📦 Created FCG document with: "
                   f"{verification_content['content_summary']['total_claims_sources']} claim sources, "
                   f"{len(verification_content['all_media'])} media items, "
                   f"{len(verification_content['all_external_links'])} external links, "
                   f"retweet_chain: {len(verification_content['retweet_chain'])} levels")

        return document

    async def publish_responses(self):
        """
        Publish responses for completed documents.
        Only publishes to Twitter if PUBLISH_MODE=true.
        """
        try:
            # Find completed documents that haven't been published
            completed_docs = self.collection.find({
                'processing_status': ProcessingStatus.COMPLETED.value,
                'assessment.brief_summary': {'$exists': True}
            }).limit(self.batch_size)

            published_count = 0

            for doc in completed_docs:
                try:
                    # Get response text from assessment
                    response_text = doc.get('assessment', {}).get('brief_summary', '')

                    if not response_text:
                        logger.warning(f"No response text for session {doc['session_id']}")
                        continue

                    # Ensure response is within Twitter character limit (280 chars)
                    if len(response_text) > 280:
                        response_text = response_text[:277] + "..."

                    # Post reply to mention tweet
                    mention_tweet_id = doc.get('mention_tweet_id')

                    if mention_tweet_id:
                        # Check publish mode
                        if self.publish_mode:
                            # PUBLISH MODE: Actually post the reply to Twitter
                            try:
                                response = self.client_v2.create_tweet(
                                    text=response_text,
                                    in_reply_to_tweet_id=mention_tweet_id
                                )

                                if response.data:
                                    # Update document as published
                                    self.collection.update_one(
                                        {'_id': doc['_id']},
                                        {
                                            '$set': {
                                                'processing_status': ProcessingStatus.PUBLISHED.value,
                                                'published_at': datetime.now(timezone.utc),
                                                'published_tweet_id': response.data['id'],
                                                'updated_at': datetime.now(timezone.utc)
                                            }
                                        }
                                    )

                                    published_count += 1
                                    self.responses_published += 1
                                    logger.info(f"✅ Published response for session {doc['session_id']} to Twitter")

                            except Exception as e:
                                logger.error(f"Failed to post tweet for session {doc['session_id']}: {e}")
                                self._record_error(doc['_id'], f"Tweet posting failed: {e}")
                        else:
                            # PUBLISH MODE OFF: Skip Twitter posting, just mark as published
                            self.collection.update_one(
                                {'_id': doc['_id']},
                                {
                                    '$set': {
                                        'processing_status': ProcessingStatus.PUBLISHED.value,
                                        'published_at': datetime.now(timezone.utc),
                                        'published_tweet_id': None,  # No actual tweet posted
                                        'updated_at': datetime.now(timezone.utc),
                                        'publish_mode': False  # Flag to indicate it wasn't actually posted
                                    }
                                }
                            )

                            published_count += 1
                            self.responses_published += 1
                            logger.info(f"⚠️  PUBLISH MODE OFF: Marked session {doc['session_id']} as published (NOT posted to Twitter)")
                            logger.info(f"   Response would have been: {response_text[:100]}...")

                except Exception as e:
                    logger.error(f"Error publishing response for {doc['session_id']}: {e}")
                    self.errors_encountered += 1

            return published_count

        except Exception as e:
            logger.error(f"Error in publish_responses: {e}")
            self.errors_encountered += 1
            return 0

    def _record_error(self, doc_id: str, error_message: str):
        """Record error in document."""
        self.collection.update_one(
            {'_id': doc_id},
            {
                '$set': {
                    'error_tracking.has_errors': True,
                    'updated_at': datetime.now(timezone.utc)
                },
                '$inc': {'error_tracking.error_count': 1},
                '$push': {
                    'error_tracking.errors': {
                        'timestamp': datetime.now(timezone.utc),
                        'service': 'FCG_XBOT',
                        'error': error_message
                    }
                }
            }
        )

    async def run(self):
        """
        Main bot loop - collect mentions and publish responses.
        In test mode, runs once and exits without publishing.
        """
        if self.test_mode:
            logger.info("🧪 Starting FCG X Bot in TEST MODE...")
        else:
            logger.info("Starting FCG X Bot...")

        while True:
            try:
                # Collect new mentions
                new_mentions = await self.collect_mentions()
                if new_mentions > 0:
                    logger.info(f"Collected {new_mentions} new mentions")

                # In test mode, don't publish and exit after one cycle
                if self.test_mode:
                    logger.info("🧪 TEST MODE: Collection complete, exiting without publishing")
                    break

                # Publish completed responses (only in normal mode)
                published = await self.publish_responses()
                if published > 0:
                    logger.info(f"Published {published} responses")

                # Log statistics periodically
                if self.mentions_collected % 10 == 0 and self.mentions_collected > 0:
                    logger.info(
                        f"Stats - Mentions: {self.mentions_collected}, "
                        f"Published: {self.responses_published}, "
                        f"Errors: {self.errors_encountered}"
                    )

                # Wait before next iteration
                await asyncio.sleep(self.poll_interval)

            except KeyboardInterrupt:
                logger.info("Shutting down FCG X Bot...")
                break
            except Exception as e:
                logger.error(f"Unexpected error in main loop: {e}")
                self.errors_encountered += 1
                await asyncio.sleep(self.poll_interval * 2)  # Wait longer after error

    def cleanup(self):
        """Cleanup resources."""
        if hasattr(self, 'client'):
            self.client.close()
        logger.info("FCG X Bot shutdown complete")


async def main():
    """Main entry point."""
    bot = FCGXBot()
    try:
        await bot.run()
    finally:
        bot.cleanup()


if __name__ == "__main__":
    asyncio.run(main())