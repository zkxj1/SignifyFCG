#!/bin/bash
# Clear FCG Pipeline and Caches (Remote AWS)
# Clears all MongoDB collections on AWS production server

set -e

# Configuration
SSH_KEY="SignifyFCG.pem"
AWS_HOST="ubuntu@3.16.173.92"
REMOTE_PATH="/home/ubuntu/signify_fcg"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}============================================${NC}"
echo -e "${BLUE}CLEAR FCG PIPELINE & CACHES (AWS)${NC}"
echo -e "${BLUE}============================================${NC}"

# Confirmation prompt
echo -e "\n${YELLOW}⚠️  WARNING: This will delete on AWS production server:${NC}"
echo -e "  ${RED}•${NC} All documents in signify_fcg_pipeline collection"
echo -e "  ${RED}•${NC} All rate limit records in user_rate_limits collection"
echo -e "\n${YELLOW}This action CANNOT be undone!${NC}\n"

read -p "Are you sure you want to continue? (yes/no): " -r
echo
if [[ ! $REPLY =~ ^[Yy][Ee][Ss]$ ]]; then
    echo -e "${GREEN}Operation cancelled.${NC}"
    exit 0
fi

# Check pipeline status before clearing
echo -e "\n${BLUE}Current Pipeline Status (AWS):${NC}"
ssh -i "$SSH_KEY" "$AWS_HOST" "cd $REMOTE_PATH && source venv/bin/activate && python3 << 'EOF'
from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv('config/.env')

client = MongoClient(os.getenv('MONGODB_URI'))
db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]

# Pipeline collection
pipeline = db['signify_fcg_pipeline']
total = pipeline.count_documents({})
new = pipeline.count_documents({'processing_status': 'new'})
processing = pipeline.count_documents({'processing_status': 'processing'})
completed = pipeline.count_documents({'processing_status': 'completed'})
published = pipeline.count_documents({'processing_status': 'published'})
rate_limited = pipeline.count_documents({'processing_status': 'rate_limited'})

print(f'  Pipeline Documents: {total}')
print(f'    - New: {new}')
print(f'    - Processing: {processing}')
print(f'    - Completed: {completed}')
print(f'    - Published: {published}')
print(f'    - Rate Limited: {rate_limited}')

# Rate limits collection
rate_limits = db['user_rate_limits']
rate_count = rate_limits.count_documents({})
print(f'\n  Rate Limit Records: {rate_count}')

client.close()
EOF
"

# Clear collections
echo -e "\n${BLUE}Clearing collections on AWS...${NC}"
ssh -i "$SSH_KEY" "$AWS_HOST" "cd $REMOTE_PATH && source venv/bin/activate && python3 << 'EOF'
from pymongo import MongoClient
from dotenv import load_dotenv
import os
from datetime import datetime

load_dotenv('config/.env')

client = MongoClient(os.getenv('MONGODB_URI'))
db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]

print('\n  Clearing signify_fcg_pipeline collection...')
pipeline_result = db['signify_fcg_pipeline'].delete_many({})
print(f'    ✅ Deleted {pipeline_result.deleted_count} documents')

print('\n  Clearing user_rate_limits collection...')
rate_limit_result = db['user_rate_limits'].delete_many({})
print(f'    ✅ Deleted {rate_limit_result.deleted_count} rate limit records')

# Log the clear operation
clear_log = {
    'operation': 'pipeline_clear_remote',
    'timestamp': datetime.now(),
    'documents_deleted': pipeline_result.deleted_count,
    'rate_limits_deleted': rate_limit_result.deleted_count,
    'cleared_from': 'remote_script'
}
db['system_logs'].insert_one(clear_log)
print(f'\n  📝 Clear operation logged to system_logs')

client.close()
EOF
"

# Verify cleared
echo -e "\n${BLUE}Verifying collections cleared...${NC}"
ssh -i "$SSH_KEY" "$AWS_HOST" "cd $REMOTE_PATH && source venv/bin/activate && python3 << 'EOF'
from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv('config/.env')

client = MongoClient(os.getenv('MONGODB_URI'))
db = client[os.getenv('MONGODB_DATABASE', 'signify_fcg')]

pipeline_count = db['signify_fcg_pipeline'].count_documents({})
rate_limit_count = db['user_rate_limits'].count_documents({})

if pipeline_count == 0 and rate_limit_count == 0:
    print(f'  ✅ Pipeline collection: {pipeline_count} documents (cleared)')
    print(f'  ✅ Rate limits collection: {rate_limit_count} records (cleared)')
else:
    print(f'  ⚠️  Pipeline collection: {pipeline_count} documents')
    print(f'  ⚠️  Rate limits collection: {rate_limit_count} records')

client.close()
EOF
"

echo -e "\n${GREEN}============================================${NC}"
echo -e "${GREEN}✅ AWS PIPELINE & CACHES CLEARED${NC}"
echo -e "${GREEN}============================================${NC}"
echo -e "\n${BLUE}Next steps:${NC}"
echo -e "  1. Restart services: ${YELLOW}./start_xbot.sh && ./start_gemini.sh${NC}"
echo -e "  2. Monitor logs: ${YELLOW}ssh -i $SSH_KEY $AWS_HOST 'tail -f $REMOTE_PATH/xbot.log $REMOTE_PATH/gemini_service.log'${NC}"
echo ""
