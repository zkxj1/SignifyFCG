#!/usr/bin/env python3
"""
Clear the FCG database and caches
"""

from pymongo import MongoClient

MONGODB_URI = "mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority"

def clear_database():
    print("="*70)
    print("CLEARING FCG DATABASE")
    print("="*70)

    client = MongoClient(MONGODB_URI)
    db = client.signify_fcg
    collection = db.signify_fcg_pipeline

    # Count documents before deletion
    count_before = collection.count_documents({})
    print(f"\n📊 Documents before clearing: {count_before}")

    if count_before == 0:
        print("✅ Database already empty")
        client.close()
        return

    # Delete all documents
    result = collection.delete_many({})
    print(f"🗑️  Deleted {result.deleted_count} documents")

    # Verify deletion
    count_after = collection.count_documents({})
    print(f"📊 Documents after clearing: {count_after}")

    if count_after == 0:
        print("\n✅ Database successfully cleared!")
    else:
        print(f"\n⚠️ Warning: {count_after} documents remaining")

    client.close()
    print("\n" + "="*70)

if __name__ == "__main__":
    clear_database()
