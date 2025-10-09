#!/usr/bin/env python3
"""
Verify rate limiting implementation
"""

import os
from pymongo import MongoClient
from dotenv import load_dotenv
from datetime import datetime
from pathlib import Path

# Load environment variables
env_path = Path(__file__).parent / 'config' / '.env'
load_dotenv(env_path)

# Connect to MongoDB
mongodb_uri = os.getenv('MONGODB_URI')
client = MongoClient(mongodb_uri)
db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]

print("=" * 60)
print("RATE LIMITING VERIFICATION")
print("=" * 60)

# Check if collections exist
print("\n1. Checking collections:")
collections = db.list_collection_names()
print(f"   Available collections: {collections}")

if 'user_rate_limits' in collections:
    print("   ✅ user_rate_limits collection exists")
else:
    print("   ⚠️ user_rate_limits collection not found")

# Check indexes on user_rate_limits
if 'user_rate_limits' in collections:
    print("\n2. Checking indexes on user_rate_limits:")
    indexes = db.user_rate_limits.index_information()
    for name, spec in indexes.items():
        print(f"   - {name}: {spec.get('key')}")

# Check for rate limited documents
print("\n3. Checking for rate limited documents:")
rate_limited_count = db.signify_fcg_pipeline.count_documents({
    'processing_status': 'rate_limited'
})
print(f"   Rate limited documents: {rate_limited_count}")

# Show sample rate limit records
print("\n4. Sample rate limit records:")
sample_records = list(db.user_rate_limits.find().limit(3))
if sample_records:
    for record in sample_records:
        print(f"   - User: @{record.get('username')} | Count: {record.get('mention_count')}/10 | Date: {record.get('date')}")
else:
    print("   No rate limit records found yet")

print("\n" + "=" * 60)
print("VERIFICATION COMPLETE")
print("=" * 60)