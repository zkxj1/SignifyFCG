#!/usr/bin/env python3
"""
Check for documents processed after service restart
"""

from pymongo import MongoClient
from datetime import datetime

MONGODB_URI = "mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/signify_fcg?retryWrites=true&w=majority"

# Service was restarted at 02:57:01 UTC on 2025-10-09
SERVICE_RESTART_TIME = datetime(2025, 10, 9, 2, 57, 1)

def check_recent_processing():
    print("="*70)
    print("CHECKING FOR NEW FACT-CHECK REQUESTS")
    print("="*70)
    print(f"\nService restart time: {SERVICE_RESTART_TIME}")

    client = MongoClient(MONGODB_URI)
    db = client.signify_fcg
    collection = db.signify_fcg_pipeline

    # Find documents created after service restart
    recent_docs = collection.find(
        {"created_at": {"$gte": SERVICE_RESTART_TIME}},
        sort=[("created_at", -1)],
        limit=10
    )

    docs_found = 0
    for doc in recent_docs:
        docs_found += 1
        print(f"\n📄 Document {docs_found}:")
        print(f"   Session: {doc.get('session_id')}")
        print(f"   Created: {doc.get('created_at')}")
        print(f"   Status: {doc.get('processing_status')}")

        if doc.get('processing_status') == 'completed':
            assessment = doc.get('assessment')
            if assessment:
                grounding = assessment.get('grounding_metadata')
                if grounding:
                    print(f"   ✅ HAS GROUNDING METADATA!")
                    queries = grounding.get('search_queries', [])
                    results = grounding.get('web_results', [])
                    print(f"      Queries: {len(queries)}")
                    print(f"      Results: {len(results)}")
                    if queries:
                        print(f"      Sample: {queries[0]}")
                else:
                    print(f"   ❌ No grounding metadata")
            else:
                print(f"   ❌ No assessment")
        elif doc.get('processing_status') == 'failed':
            print(f"   ⚠️ Processing failed: {doc.get('error_message')}")

    if docs_found == 0:
        print(f"\n⚠️ No new documents found after {SERVICE_RESTART_TIME}")
        print("\n💡 This means no new fact-check requests have been received.")
        print("   The service is running but waiting for requests from X Bot.")
    else:
        print(f"\n📊 Total documents after restart: {docs_found}")

    # Check service status by looking at most recent activity
    print("\n" + "="*70)
    print("OVERALL SERVICE STATUS")
    print("="*70)

    total_docs = collection.count_documents({})
    new_status = collection.count_documents({"processing_status": "new"})
    processing = collection.count_documents({"processing_status": "processing"})
    completed = collection.count_documents({"processing_status": "completed"})
    failed = collection.count_documents({"processing_status": "failed"})

    print(f"\nTotal documents: {total_docs}")
    print(f"  New: {new_status}")
    print(f"  Processing: {processing}")
    print(f"  Completed: {completed}")
    print(f"  Failed: {failed}")

    client.close()

if __name__ == "__main__":
    check_recent_processing()
