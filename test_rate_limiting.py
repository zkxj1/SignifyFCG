#!/usr/bin/env python3
"""
Test script for rate limiting functionality.
Simulates multiple mentions from the same user to test the 10 per day limit.
"""

import os
import sys
from datetime import datetime
from pymongo import MongoClient
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
env_path = Path(__file__).parent / 'config' / '.env'
load_dotenv(env_path)

def test_rate_limiting():
    """Test the rate limiting functionality"""

    # Connect to MongoDB
    mongodb_uri = os.getenv('MONGODB_URI')
    client = MongoClient(mongodb_uri)
    db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]

    rate_limit_collection = db['user_rate_limits']
    pipeline_collection = db['signify_fcg_pipeline']

    # Test user
    test_user_id = "123456789"
    test_username = "test_user"
    today = datetime.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)

    print("=" * 60)
    print("RATE LIMITING TEST")
    print("=" * 60)

    # Check current rate limit status
    rate_doc = rate_limit_collection.find_one({
        'user_id': test_user_id,
        'date': today
    })

    if rate_doc:
        print(f"Current status for @{test_username}:")
        print(f"  Mentions today: {rate_doc.get('mention_count', 0)}/10")
        print(f"  Date: {rate_doc.get('date')}")
    else:
        print(f"No rate limit record for @{test_username} today")

    print("\n" + "-" * 60)

    # Simulate mentions
    print("\nSimulating mentions:")
    from services.x_mention_bot import XMentionBot

    # Create a mock bot instance
    bot = XMentionBot()

    # Test rate limit checking
    for i in range(1, 13):  # Try 12 mentions (should stop at 10)
        is_within_limit, current_count = bot._check_and_update_rate_limit(
            test_user_id, test_username
        )

        if is_within_limit:
            print(f"  Mention #{i}: ✅ Allowed (count: {current_count}/10)")
        else:
            print(f"  Mention #{i}: 🚫 RATE LIMITED (count: {current_count}/10)")

    print("\n" + "-" * 60)

    # Show final status
    final_doc = rate_limit_collection.find_one({
        'user_id': test_user_id,
        'date': today
    })

    print("\nFinal rate limit status:")
    if final_doc:
        print(f"  User: @{final_doc.get('username')}")
        print(f"  Mentions: {final_doc.get('mention_count')}/10")
        print(f"  Date: {final_doc.get('date')}")
        print(f"  Created: {final_doc.get('created_at')}")
        print(f"  Updated: {final_doc.get('updated_at')}")

    # Check for rate limited documents
    rate_limited_docs = pipeline_collection.count_documents({
        'processing_status': 'rate_limited',
        'mention_author_id': test_user_id
    })

    print(f"\nRate limited documents in pipeline: {rate_limited_docs}")

    print("\n" + "=" * 60)
    print("TEST COMPLETE")
    print("=" * 60)

    # Cleanup option
    response = input("\nClean up test data? (y/n): ")
    if response.lower() == 'y':
        # Remove test rate limit
        rate_limit_collection.delete_one({
            'user_id': test_user_id,
            'date': today
        })
        print("✅ Test rate limit data cleaned up")


if __name__ == "__main__":
    test_rate_limiting()