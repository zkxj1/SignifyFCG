#!/usr/bin/env python3
"""
Verify grounding metadata is being captured in MongoDB
"""

import os
import sys
from pymongo import MongoClient
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
import json

# Load environment variables
env_path = Path(__file__).parent / 'config' / '.env'
load_dotenv(env_path)

# MongoDB connection
MONGODB_URI = os.getenv('MONGODB_URI')

def verify_grounding():
    """Check if grounding metadata is being captured"""

    print("="*70)
    print("GROUNDING METADATA VERIFICATION")
    print("="*70)

    try:
        # Connect to MongoDB
        client = MongoClient(MONGODB_URI)
        db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]
        collection = db.signify_fcg_pipeline

        # Find most recent completed document
        doc = collection.find_one(
            {"processing_status": "completed"},
            sort=[("updated_at", -1)]
        )

        if not doc:
            print("❌ No completed documents found")
            return False

        print(f"\n📄 Most Recent Completed Document:")
        print(f"   Session ID: {doc.get('session_id')}")
        print(f"   Updated: {doc.get('updated_at')}")
        print(f"   Status: {doc.get('processing_status')}")

        # Check for grounding metadata
        assessment = doc.get('assessment')

        if assessment is None:
            print("\n❌ CRITICAL: 'assessment' field is NULL")

            # Check for error message
            error_msg = doc.get('error_message')
            if error_msg:
                print(f"\n⚠️ Error Message: {error_msg}")

            print("\n📋 Available fields in document:")
            for key in doc.keys():
                if key != '_id':
                    print(f"   - {key}: {type(doc[key]).__name__}")

            # Check if there are other completed documents with assessment
            print("\n🔍 Checking for other completed documents...")
            other_docs = collection.find(
                {"processing_status": "completed", "assessment": {"$ne": None}},
                sort=[("updated_at", -1)],
                limit=1
            )

            for other_doc in other_docs:
                print(f"\n✓ Found completed document with assessment:")
                print(f"   Session ID: {other_doc.get('session_id')}")
                print(f"   Updated: {other_doc.get('updated_at')}")

                # Check grounding in this document
                other_assessment = other_doc.get('assessment', {})
                other_grounding = other_assessment.get('grounding_metadata')

                if other_grounding:
                    print(f"   ✅ Has grounding_metadata!")
                    queries = other_grounding.get('search_queries', [])
                    results = other_grounding.get('web_results', [])
                    print(f"   Search queries: {len(queries)}")
                    print(f"   Web results: {len(results)}")

                    if queries:
                        print(f"\n   🔍 Sample queries:")
                        for q in queries[:3]:
                            print(f"      - {q}")
                    return True
                else:
                    print(f"   ❌ No grounding_metadata")

            return False

        grounding_meta = assessment.get('grounding_metadata')

        print(f"\n🔍 Grounding Metadata Status:")

        if grounding_meta is None:
            print("   ❌ MISSING - grounding_metadata is NULL")
            print("\n⚠️ ISSUE: Grounding metadata not being captured!")
            return False

        if not grounding_meta:
            print("   ⚠️ EMPTY - grounding_metadata exists but is empty")
            return False

        # Grounding metadata exists - analyze it
        print("   ✅ PRESENT - grounding_metadata exists")

        search_queries = grounding_meta.get('search_queries', [])
        web_results = grounding_meta.get('web_results', [])
        citations = grounding_meta.get('citations', [])

        print(f"\n📊 Grounding Details:")
        print(f"   Search Queries: {len(search_queries)}")
        print(f"   Web Results: {len(web_results)}")
        print(f"   Citations: {len(citations)}")

        if search_queries:
            print(f"\n🔍 Search Queries Performed:")
            for i, query in enumerate(search_queries[:5], 1):
                print(f"   {i}. {query}")

        if web_results:
            print(f"\n🌐 Web Results Retrieved:")
            for i, result in enumerate(web_results[:3], 1):
                print(f"   {i}. {result.get('title', 'No title')}")
                print(f"      URL: {result.get('url', 'No URL')}")

        # Check for errors
        error_tracking = doc.get('error_tracking', {})
        if error_tracking.get('has_errors'):
            print(f"\n⚠️ Document has errors:")
            errors = error_tracking.get('errors', [])
            for err in errors:
                if err.get('type') == 'grounding_failure':
                    print(f"   ❌ Grounding failure detected")
                    details = err.get('details', {})
                    print(f"   Attempts: {details.get('attempts', 'unknown')}")

        print("\n" + "="*70)

        if search_queries or web_results:
            print("✅ SUCCESS: Grounding is working!")
            return True
        else:
            print("⚠️ WARNING: Grounding metadata exists but contains no data")
            return False

    except Exception as e:
        print(f"❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False
    finally:
        client.close()

if __name__ == "__main__":
    success = verify_grounding()
    sys.exit(0 if success else 1)
