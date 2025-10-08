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
        """Initialize FCG X Bot with API credentials and MongoDB connection."""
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

        # Statistics
        self.mentions_collected = 0
        self.responses_published = 0
        self.errors_encountered = 0

        logger.info(f"FCG X Bot initialized for @{self.bot_username}")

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
        Collect new mentions of @SignifyNews and store in MongoDB.
        """
        try:
            # Get mentions from last hour (to avoid duplicates)
            start_time = datetime.now(timezone.utc) - timedelta(hours=1)

            # Search for mentions using v2 API
            query = f"@{self.bot_username} -from:{self.bot_username}"

            tweets = self.client_v2.search_recent_tweets(
                query=query,
                start_time=start_time.isoformat(),
                max_results=self.batch_size,
                tweet_fields=['id', 'text', 'author_id', 'created_at',
                             'conversation_id', 'referenced_tweets', 'entities'],
                expansions=['referenced_tweets.id', 'author_id'],
                user_fields=['username', 'name']
            )

            if not tweets.data:
                logger.debug("No new mentions found")
                return 0

            # Process each mention
            new_mentions = 0
            for tweet in tweets.data:
                try:
                    # Skip if already processed
                    if self._is_duplicate(tweet.id):
                        continue

                    # Get original tweet if this is a reply
                    original_tweet_id = None
                    original_tweet_data = None

                    if tweet.referenced_tweets:
                        for ref in tweet.referenced_tweets:
                            if ref.type == 'replied_to':
                                original_tweet_id = ref.id
                                # Fetch original tweet data
                                original_tweet_data = self._fetch_tweet_data(original_tweet_id)
                                break

                    # Create FCG document
                    document = self._create_fcg_document(
                        mention_tweet=tweet,
                        original_tweet_id=original_tweet_id,
                        original_tweet_data=original_tweet_data,
                        users=tweets.includes.get('users', [])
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

            return new_mentions

        except Exception as e:
            logger.error(f"Error collecting mentions: {e}")
            self.errors_encountered += 1
            return 0

    def _is_duplicate(self, tweet_id: str) -> bool:
        """Check if tweet has already been processed."""
        return self.collection.find_one({'mention_tweet_id': str(tweet_id)}) is not None

    def _fetch_tweet_data(self, tweet_id: str) -> Optional[Dict[str, Any]]:
        """Fetch complete tweet data including text and media."""
        try:
            tweet = self.client_v2.get_tweet(
                id=tweet_id,
                tweet_fields=['text', 'author_id', 'created_at', 'entities', 'attachments'],
                expansions=['author_id', 'attachments.media_keys'],
                user_fields=['username', 'name'],
                media_fields=['url', 'type']
            )

            if tweet.data:
                # Extract embedded URLs (for potential retweet chains)
                embedded_urls = []
                if tweet.data.entities and tweet.data.entities.get('urls'):
                    for url in tweet.data.entities['urls']:
                        expanded_url = url.get('expanded_url', '')
                        if 'twitter.com' in expanded_url or 'x.com' in expanded_url:
                            embedded_urls.append(expanded_url)

                # Get author username
                author_username = None
                if tweet.includes and tweet.includes.get('users'):
                    for user in tweet.includes['users']:
                        if str(user.id) == str(tweet.data.author_id):
                            author_username = user.username
                            break

                return {
                    'id': str(tweet.data.id),
                    'text': tweet.data.text,
                    'author_id': str(tweet.data.author_id),
                    'author_username': author_username,
                    'created_at': tweet.data.created_at.isoformat() if tweet.data.created_at else None,
                    'embedded_urls': embedded_urls,
                    'entities': tweet.data.entities,
                    'attachments': tweet.data.attachments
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
        users: List[Any]
    ) -> Dict[str, Any]:
        """Create FCG document for MongoDB."""
        # Generate session ID
        session_id = f"{mention_tweet.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        # Get mention author username
        mention_author = None
        for user in users:
            if str(user.id) == str(mention_tweet.author_id):
                mention_author = user.username
                break

        # Build document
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

            # Tweet data
            'raw_tweet': original_tweet_data or {
                'id': str(mention_tweet.id),
                'text': mention_tweet.text,
                'author_id': str(mention_tweet.author_id),
                'author_username': mention_author
            },

            # Placeholder for related tweets (can be fetched later if needed)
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

        return document

    async def publish_responses(self):
        """
        Publish responses for completed documents.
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
                        # Post the reply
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
                                logger.info(f"Published response for session {doc['session_id']}")

                        except Exception as e:
                            logger.error(f"Failed to post tweet for session {doc['session_id']}: {e}")
                            self._record_error(doc['_id'], f"Tweet posting failed: {e}")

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
        """
        logger.info("Starting FCG X Bot...")

        while True:
            try:
                # Collect new mentions
                new_mentions = await self.collect_mentions()
                if new_mentions > 0:
                    logger.info(f"Collected {new_mentions} new mentions")

                # Publish completed responses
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