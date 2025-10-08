#!/usr/bin/env python3
"""
Setup SignifyFCG Database
Creates database, collections, and indexes on MongoDB Atlas
"""

import os
import sys
from pymongo import MongoClient
from datetime import datetime

# Load environment variables
from pathlib import Path
sys.path.append(str(Path(__file__).parent))

# Import schemas
from models.fcg_schemas import COLLECTION_NAME, CACHE_COLLECTION, ERROR_LOG_COLLECTION, INDEXES

def setup_database():
    """Create SignifyFCG database and collections"""

    # MongoDB connection
    mongodb_uri = os.getenv(
        'MONGODB_URI',
        'mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority'
    )

    print("Connecting to MongoDB Atlas...")
    client = MongoClient(mongodb_uri, serverSelectionTimeoutMS=5000)

    # Get database
    db = client['signify_fcg']

    print(f"\n✅ Connected to database: signify_fcg")

    # Create collections
    collections = [
        COLLECTION_NAME,
        CACHE_COLLECTION,
        ERROR_LOG_COLLECTION
    ]

    existing_collections = db.list_collection_names()

    for collection_name in collections:
        if collection_name not in existing_collections:
            db.create_collection(collection_name)
            print(f"✅ Created collection: {collection_name}")
        else:
            print(f"ℹ️  Collection already exists: {collection_name}")

    # Create indexes for main pipeline collection
    print(f"\nCreating indexes for {COLLECTION_NAME}...")
    collection = db[COLLECTION_NAME]

    for index_spec in INDEXES:
        index_name = collection.create_index(**index_spec)
        print(f"✅ Created index: {index_name}")

    # Insert a test document to ensure database is visible
    print(f"\nInserting initialization document...")
    init_doc = {
        'type': 'initialization',
        'created_at': datetime.utcnow(),
        'status': 'database_initialized',
        'message': 'SignifyFCG database successfully created'
    }

    result = db['system_logs'].insert_one(init_doc)
    print(f"✅ Initialization document inserted: {result.inserted_id}")

    # List all collections
    print(f"\n📊 Collections in signify_fcg database:")
    for coll_name in db.list_collection_names():
        count = db[coll_name].count_documents({})
        print(f"   - {coll_name}: {count} documents")

    print("\n✅ Database setup complete!")
    print(f"Database 'signify_fcg' is now visible on MongoDB Atlas")

    client.close()

if __name__ == '__main__':
    try:
        setup_database()
    except Exception as e:
        print(f"\n❌ Error setting up database: {e}")
        sys.exit(1)
