#!/usr/bin/env python3
"""
Backfill red_flags array for existing completed documents.

This script extracts red flags from individual claims and populates
the assessment.red_flags array for documents that were completed before
the aggregation fix was deployed.
"""

from pymongo import MongoClient
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Connect to MongoDB
client = MongoClient('mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/')
db = client['signify_fcg']
pipeline = db['signify_fcg_pipeline']

def aggregate_red_flags_for_document(doc):
    """Extract red flags from claims and return aggregated array."""
    try:
        stories = doc.get('stories', {})
        claims = stories.get('claims', [])

        aggregated_flags = []

        for i, claim in enumerate(claims, 1):
            claim_red_flags = claim.get('red_flags', [])

            for flag in claim_red_flags:
                # Add location if not present
                if 'location' not in flag or not flag['location']:
                    flag['location'] = f"Claim {i}"

                aggregated_flags.append(flag)

        return aggregated_flags

    except Exception as e:
        logger.error(f"Error aggregating flags for {doc.get('session_id')}: {e}")
        return []

def main():
    # Find completed documents with empty red_flags array but red_flag_count > 0
    query = {
        'processing_status': 'completed',
        'assessment': {'$ne': None},
        'assessment.red_flag_count': {'$gt': 0}
    }

    docs = list(pipeline.find(query))

    print(f"\n{'='*80}")
    print(f"Backfilling Red Flags Array")
    print(f"{'='*80}\n")
    print(f"Found {len(docs)} documents with red flags\n")

    updated_count = 0
    skipped_count = 0

    for doc in docs:
        session_id = doc['session_id']
        assessment = doc.get('assessment', {})
        red_flag_count = assessment.get('red_flag_count', 0)
        current_flags = assessment.get('red_flags', [])

        # Skip if already has flags
        if len(current_flags) > 0:
            print(f"⏭️  {session_id}: Already has {len(current_flags)} flags - skipping")
            skipped_count += 1
            continue

        # Aggregate from claims
        aggregated_flags = aggregate_red_flags_for_document(doc)

        if aggregated_flags:
            # Update document
            result = pipeline.update_one(
                {'_id': doc['_id']},
                {'$set': {'assessment.red_flags': aggregated_flags}}
            )

            if result.modified_count > 0:
                print(f"✅ {session_id}: Added {len(aggregated_flags)} red flags (count was {red_flag_count})")
                updated_count += 1
            else:
                print(f"⚠️  {session_id}: Update failed")
        else:
            print(f"❌ {session_id}: No red flags found in claims (count says {red_flag_count})")

    print(f"\n{'='*80}")
    print(f"Summary:")
    print(f"  Updated: {updated_count}")
    print(f"  Skipped: {skipped_count}")
    print(f"  Total Processed: {len(docs)}")
    print(f"{'='*80}\n")

if __name__ == '__main__':
    main()
