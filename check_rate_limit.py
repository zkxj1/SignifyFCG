#!/usr/bin/env python3
"""
Check X API rate limit status
"""

import os
import tweepy
from dotenv import load_dotenv

load_dotenv()

def check_rate_limits():
    """Check current rate limit status for key endpoints"""

    bearer_token = os.getenv('X_BEARER_TOKEN')
    api_key = os.getenv('X_API_KEY')
    api_secret = os.getenv('X_API_KEY_SECRET')
    access_token = os.getenv('X_ACCESS_TOKEN')
    access_token_secret = os.getenv('X_ACCESS_TOKEN_SECRET')

    client = tweepy.Client(
        bearer_token=bearer_token,
        consumer_key=api_key,
        consumer_secret=api_secret,
        access_token=access_token,
        access_token_secret=access_token_secret,
        wait_on_rate_limit=False  # Don't wait, just check
    )

    print("="*70)
    print("X API RATE LIMIT STATUS")
    print("="*70)

    try:
        # Get bot user ID
        me = client.get_me()
        bot_user_id = str(me.data.id) if me and me.data else None
        print(f"\n✅ Authenticated as @{me.data.username} (ID: {bot_user_id})")

        # Try to get rate limit status
        print("\n📊 Checking rate limits...")

        # Try a test call to get_users_mentions
        try:
            response = client.get_users_mentions(
                id=bot_user_id,
                max_results=5
            )
            print("\n✅ get_users_mentions: OK (not rate limited)")
            if response.data:
                print(f"   Found {len(response.data)} recent mentions")
            else:
                print("   No mentions found")

        except tweepy.TooManyRequests as e:
            print("\n❌ get_users_mentions: RATE LIMITED")
            print(f"   Error: {e}")

        except Exception as e:
            print(f"\n⚠️ get_users_mentions: Error - {e}")

    except Exception as e:
        print(f"\n❌ Authentication failed: {e}")

if __name__ == "__main__":
    check_rate_limits()
