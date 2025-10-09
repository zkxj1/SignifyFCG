#!/usr/bin/env python3
"""
Check specific session for media processing
"""

from pymongo import MongoClient
import json

MONGODB_URI = "mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority"

def check_session(session_id):
    client = MongoClient(MONGODB_URI)
    db = client.signify_fcg
    collection = db.signify_fcg_pipeline

    doc = collection.find_one({"session_id": session_id})

    if not doc:
        print(f"Session {session_id} not found")
        return

    print("="*70)
    print(f"SESSION: {session_id}")
    print("="*70)

    # Basic info
    print(f"\nStatus: {doc.get('processing_status')}")
    print(f"Mention Tweet: {doc.get('mention_tweet_id')}")
    print(f"Original Tweet: {doc.get('original_tweet_id')}")

    # Raw tweet data
    raw_tweet = doc.get('raw_tweet', {})
    print(f"\n📝 Raw Tweet:")
    print(f"   Text: {raw_tweet.get('text', 'N/A')[:100]}...")
    print(f"   Author: {raw_tweet.get('author_username')}")

    # Media URLs
    media_urls = raw_tweet.get('media_urls', [])
    print(f"\n🖼️  Media URLs in raw_tweet: {len(media_urls)}")
    for i, url in enumerate(media_urls, 1):
        print(f"   {i}. {url}")

    # Embedded URLs
    embedded_urls = raw_tweet.get('embedded_urls', [])
    print(f"\n🔗 Embedded URLs: {len(embedded_urls)}")
    for i, url_obj in enumerate(embedded_urls, 1):
        url = url_obj.get('url') if isinstance(url_obj, dict) else url_obj
        print(f"   {i}. {url}")

    # Related tweets
    related_tweets = doc.get('related_tweets', [])
    print(f"\n📱 Related Tweets: {len(related_tweets)}")
    for i, rt in enumerate(related_tweets, 1):
        rt_media = rt.get('media_urls', [])
        print(f"   {i}. Tweet {rt.get('tweet_id')} - {len(rt_media)} media items")

    # Assessment
    assessment = doc.get('assessment', {})
    if assessment:
        print(f"\n✅ Assessment:")
        stories = doc.get('stories', {})
        claims = stories.get('claims', []) if stories else []
        print(f"   Claims extracted: {len(claims)}")
        for i, claim in enumerate(claims, 1):
            claim_text = claim.get('claim_text', 'N/A')[:80]
            print(f"   {i}. {claim_text}...")
    else:
        print(f"\n❌ No assessment yet")

    client.close()

if __name__ == "__main__":
    import sys
    session_id = sys.argv[1] if len(sys.argv) > 1 else "1975955364857499682_20251009_031647"
    check_session(session_id)
