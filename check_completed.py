#!/usr/bin/env python3
from pymongo import MongoClient
import json

# Connect to MongoDB
client = MongoClient('mongodb+srv://kj_db_user:hv6KJWnsJ0tz3Wrp@signifynews.quaboim.mongodb.net/')
db = client['signify_fcg']

# Get completed documents with successful assessment
docs = list(db.pipeline.find(
    {'status': 'completed', 'assessment': {'$ne': None}},
    {'mention_id': 1, 'assessment': 1}
).limit(3))

print(f'\n📊 Found {len(docs)} completed documents with assessment\n')
print('=' * 80)

for i, doc in enumerate(docs, 1):
    print(f'\nDocument {i}: {doc["mention_id"]}')
    print('-' * 80)

    assessment = doc['assessment']
    fact_score = assessment.get('factuality_score', 'N/A')
    cred_score = assessment.get('credibility_score', 'N/A')
    red_flag_count = assessment.get('red_flag_count', 0)
    red_flags_array = assessment.get('red_flags', [])

    print(f'\n📊 Scores:')
    print(f'   Factuality: {fact_score}/100')
    print(f'   Credibility: {cred_score}/100', end='')

    # Check if credibility is 0-100 scale
    if isinstance(cred_score, int) and cred_score > 10:
        print(' ✅ (0-100 scale)')
    else:
        print(' ⚠️  (might be 0-10 scale)')

    # Check brief summary
    brief = assessment.get('brief_summary', '')
    print(f'\n💬 Brief Summary:')
    print(f'   "{brief}"')

    if 'Factuality:' in brief and 'Credibility:' in brief:
        print('   ✅ Has Factuality and Credibility labels')
    else:
        print('   ⚠️  Missing labels')

    # Check red flags
    print(f'\n🚩 Red Flags:')
    print(f'   Count: {red_flag_count}')
    print(f'   Array Length: {len(red_flags_array)}', end='')

    if red_flag_count > 0 and len(red_flags_array) > 0:
        print(' ✅')
        print(f'\n   Red Flag Details:')
        for j, rf in enumerate(red_flags_array[:3], 1):
            print(f'   {j}. Type: {rf.get("type", "N/A")}')
            print(f'      Category: {rf.get("category", "N/A")}')
            print(f'      Severity: {rf.get("severity", "N/A")}')
            pattern = rf.get("pattern", "N/A")
            if len(pattern) > 80:
                pattern = pattern[:80] + '...'
            print(f'      Pattern: {pattern}')
            print(f'      Location: {rf.get("location", "N/A")}')
            print()
    elif red_flag_count > 0 and len(red_flags_array) == 0:
        print(' ⚠️  Array empty but count > 0')
    else:
        print(' (None detected)')

print('\n' + '=' * 80)
print('\n📈 SUMMARY:')

# Count working features
cred_100_count = sum(1 for d in docs if isinstance(d['assessment'].get('credibility_score'), int) and d['assessment'].get('credibility_score', 0) > 10)
labels_count = sum(1 for d in docs if 'Factuality:' in d['assessment'].get('brief_summary', ''))
red_flags_working = sum(1 for d in docs if d['assessment'].get('red_flag_count', 0) > 0 and len(d['assessment'].get('red_flags', [])) > 0)
red_flags_with_count = sum(1 for d in docs if d['assessment'].get('red_flag_count', 0) > 0)

print(f'   ✅ Credibility 0-100 scale: {cred_100_count}/{len(docs)}')
print(f'   ✅ Labels in summary: {labels_count}/{len(docs)}')
print(f'   ✅ Red flags array populated: {red_flags_working}/{red_flags_with_count} (where count > 0)')
print('=' * 80)
