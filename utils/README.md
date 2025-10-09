# FCG Database Management Utilities

Comprehensive tools for managing the SignifyFCG MongoDB database.

## Available Tools

### 1. Bash Reset Scripts

#### `reset_pipeline.sh`
Local/AWS script for clearing the pipeline and restarting services.

**Basic Usage:**
```bash
./reset_pipeline.sh                # Clear pipeline only
./reset_pipeline.sh --all          # Clear all collections (pipeline, cache, errors)
./reset_pipeline.sh --cache        # Clear pipeline + cache
./reset_pipeline.sh --errors       # Clear pipeline + error logs
./reset_pipeline.sh --status error # Clear only error documents
./reset_pipeline.sh --help         # Show help
```

**Options:**
- `--all`: Clear all collections (pipeline, cache, error logs)
- `--cache`: Also clear Gemini cache collection
- `--errors`: Also clear error logs collection
- `--status STATUS`: Only clear documents with specific status (new|processing|completed|error|published)
- `--help`: Show usage information

**Features:**
- ✅ Selective clearing by status
- ✅ Optional cache and error log clearing
- ✅ Automatic service restart on AWS
- ✅ Index verification
- ✅ Before/after statistics

#### `reset_pipeline_remote.sh`
Remote execution script - run locally to reset AWS server.

**Basic Usage:**
```bash
./reset_pipeline_remote.sh                # Clear pipeline on AWS
./reset_pipeline_remote.sh --all          # Clear all collections on AWS
./reset_pipeline_remote.sh --status error # Clear only errors on AWS
```

**Options:** Same as `reset_pipeline.sh`

**Features:**
- ✅ SSH into AWS server
- ✅ Same options as local script
- ✅ Service status verification
- ✅ Automatic reconnection

**Requirements:**
- SSH key `SignifyFCG.pem` in same directory
- AWS server accessible at `ubuntu@3.16.173.92`

---

### 2. Python Database Manager

#### `db_management.py`
Advanced Python utility for complex database operations.

**Installation:**
```bash
cd /path/to/Signify_FCG
python3 utils/db_management.py <command> [options]
```

**Available Commands:**

#### `stats` - Database Statistics
```bash
python3 utils/db_management.py stats
```
Shows comprehensive database statistics:
- Document counts per collection
- Pipeline status breakdown
- Recent activity (24h)
- Locked document count

**Example Output:**
```
============================================================
   FCG Database Statistics
============================================================

Database: signify_fcg
Total Documents: 127
Recent Activity (24h): 45

Collections:
  • Pipeline: 120 documents
  • Cache: 5 documents
  • Errors: 2 documents

Pipeline Status Breakdown:
  • New: 15
  • Processing: 3
  • Completed: 85
  • Error: 12
  • Published: 5
  • Locked: 2
```

#### `clear-all` - Clear All Collections
```bash
python3 utils/db_management.py clear-all
```
Clears pipeline, cache, and error log collections completely.

#### `clear-status` - Clear by Status
```bash
python3 utils/db_management.py clear-status --status error
python3 utils/db_management.py clear-status --status completed
```
Clears only documents with specified status.

#### `clear-stuck` - Clear Stuck Documents
```bash
python3 utils/db_management.py clear-stuck --timeout 5
```
Clears documents locked longer than specified timeout (default: 5 minutes).

#### `clear-old` - Archive Old Documents
```bash
python3 utils/db_management.py clear-old --days 30
```
Clears published documents older than specified days (default: 30).

#### `verify-indexes` - Verify Database Indexes
```bash
python3 utils/db_management.py verify-indexes
```
Verifies all required indexes exist and creates missing ones.

#### `reset-locked` - Reset Locked Documents
```bash
python3 utils/db_management.py reset-locked
```
Resets all locked documents back to 'new' status for reprocessing.

#### `reprocess-errors` - Reprocess Error Documents
```bash
python3 utils/db_management.py reprocess-errors
```
Resets error documents to 'new' status for retry.

#### `export-errors` - Export Error Documents
```bash
python3 utils/db_management.py export-errors
```
Exports all error documents to `fcg_errors.json` for analysis.

---

## Common Workflows

### Complete Pipeline Reset
```bash
# Option 1: Bash script (local or AWS)
./reset_pipeline.sh --all

# Option 2: Python utility
python3 utils/db_management.py clear-all
```

### Clear Only Errors
```bash
# Option 1: Bash script
./reset_pipeline.sh --status error

# Option 2: Python utility
python3 utils/db_management.py clear-status --status error
```

### Reprocess Failed Documents
```bash
# Reset errors to new status
python3 utils/db_management.py reprocess-errors

# Or export for analysis first
python3 utils/db_management.py export-errors
python3 utils/db_management.py reprocess-errors
```

### Clear Cache Only
```bash
# Bash (clears pipeline + cache)
./reset_pipeline.sh --cache

# Python (cache only)
python3 -c "
from utils.db_management import FCGDatabaseManager
m = FCGDatabaseManager()
print(f'Cleared {m.clear_collection(\"fcg_gemini_cache\")} cache entries')
m.close()
"
```

### Maintenance - Clear Old Data
```bash
# Clear published documents older than 30 days
python3 utils/db_management.py clear-old --days 30

# Clear stuck locks
python3 utils/db_management.py clear-stuck --timeout 5
```

### Remote AWS Reset
```bash
# From local machine - resets AWS server
./reset_pipeline_remote.sh --all
```

---

## Safety Features

All scripts include:
- ✅ Before/after document counts
- ✅ Error handling with stack traces
- ✅ Connection verification
- ✅ Index verification after clearing
- ✅ Service status checks (AWS)
- ✅ Colored output for clarity

---

## Troubleshooting

### Script Won't Execute
```bash
chmod +x reset_pipeline.sh
chmod +x reset_pipeline_remote.sh
chmod +x utils/db_management.py
```

### MongoDB Connection Failed
Check environment variables:
```bash
source config/.env
echo $MONGODB_URI
echo $MONGODB_DATABASE
```

### Remote SSH Failed
Verify SSH key and connection:
```bash
ls -la SignifyFCG.pem
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 "echo test"
```

### Service Won't Restart
Check systemd services:
```bash
sudo systemctl status signify-fcg-gemini
sudo systemctl status signify-fcg-xbot
sudo journalctl -u signify-fcg-gemini -n 50
```

---

## Configuration

### Environment Variables Required
```bash
MONGODB_URI=mongodb+srv://...
MONGODB_DATABASE=signify_fcg
```

### Collections Managed
- `signify_fcg_pipeline` - Main processing pipeline
- `fcg_gemini_cache` - Gemini response cache
- `fcg_error_logs` - Error logging

### Indexes Maintained
1. `session_id` (unique)
2. `processing_status`
3. `mention_tweet_id`
4. `original_tweet_id`
5. `tweet_id`
6. `created_at` (descending)
7. `updated_at` (descending)
8. `locked + processing_status` (compound)
9. `published_tweet_id`

---

## Best Practices

### Before Production Deployment
```bash
# 1. Verify indexes
python3 utils/db_management.py verify-indexes

# 2. Clear test data
./reset_pipeline.sh --all

# 3. Check stats
python3 utils/db_management.py stats
```

### During Production
```bash
# Weekly: Clear old published documents
python3 utils/db_management.py clear-old --days 7

# Daily: Check for stuck documents
python3 utils/db_management.py clear-stuck --timeout 5

# As needed: Reprocess errors
python3 utils/db_management.py export-errors  # Analyze first
python3 utils/db_management.py reprocess-errors
```

### Emergency Reset
```bash
# Complete pipeline reset
./reset_pipeline_remote.sh --all

# Or if on server directly
./reset_pipeline.sh --all
```

---

## Schema Compatibility

✅ Compatible with FCG schema updates (October 2025):
- `credibility_score` changed from 0-10 to 0-100 scale
- `red_flags` array added to assessment
- Brief summary format updated with labels
- All new fields supported

---

## Support

For issues or questions:
1. Check this README
2. Review error logs: `python3 utils/db_management.py export-errors`
3. Check service logs: `sudo journalctl -u signify-fcg-gemini -f`
4. Verify database: `python3 utils/db_management.py stats`
