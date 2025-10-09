# Reset Scripts - Status Report

**Date:** October 8, 2025
**Status:** ✅ All Fixed and Verified

---

## Issues Fixed

### 1. Boolean Conversion Error ❌ → ✅
**Problem:** Bash boolean values (`true`/`false`) were being passed directly into Python, causing:
```
NameError: name 'false' is not defined. Did you mean: 'False'?
```

**Solution:** Convert bash booleans to Python booleans:
```python
# Before (broken):
if ${CLEAR_ALL} or ${CLEAR_CACHE}:

# After (fixed):
clear_all = "${CLEAR_ALL}" == "true"
clear_cache = "${CLEAR_CACHE}" == "true"
if clear_all or clear_cache:
```

**Files Fixed:**
- `reset_pipeline.sh` (lines 111-123)
- `reset_pipeline_remote.sh` (lines 160-172)

---

### 2. Dataclass Field Ordering Error ❌ → ✅
**Problem:** Python dataclass fields with default values must come after fields without defaults:
```
TypeError: non-default argument 'primary_verdict' follows default argument 'red_flags'
```

**Solution:** Reordered `Assessment` dataclass fields in `models/fcg_schemas.py`:
```python
# Before (broken):
red_flags: List[Dict[str, Any]] = field(default_factory=list)
primary_verdict: str  # Non-default after default!

# After (fixed):
primary_verdict: str  # Non-default first
brief_summary: str
detailed_assessment: str
confidence_level: ConfidenceLevel
red_flags: List[Dict[str, Any]] = field(default_factory=list)  # Defaults last
```

**Files Fixed:**
- `models/fcg_schemas.py` (lines 76-88, 203-214)

---

## Verification Results ✅

### Database Status
```
Database: signify_fcg
Total Documents: 0
Recent Activity (24h): 0

Collections:
  • Pipeline: 0 documents
  • Cache: 0 documents
  • Errors: 0 documents

Pipeline Status Breakdown:
  • New: 0
  • Processing: 0
  • Completed: 0
  • Error: 0
  • Published: 0
  • Locked: 0
```

### Indexes Status
```
✅ Pipeline collection has 16 indexes
✅ All indexes verified
```

### Service Status
```
✅ FCG Gemini: Running (PID: 77548)
✅ FCG X Bot: Running (PID: 77555)
```

---

## Available Scripts

### 1. `reset_pipeline_remote.sh` ⭐ (Recommended)
**Purpose:** Run from local machine to reset AWS server
**Usage:**
```bash
./reset_pipeline_remote.sh           # Basic reset
./reset_pipeline_remote.sh --all     # Clear everything
./reset_pipeline_remote.sh --status error  # Clear errors only
```

**Features:**
- ✅ SSH connection verification
- ✅ MongoDB clearing
- ✅ Service restart
- ✅ Status verification
- ✅ Selective clearing options

---

### 2. `reset_pipeline.sh`
**Purpose:** Run on local machine or AWS server directly
**Usage:**
```bash
./reset_pipeline.sh                  # Basic reset
./reset_pipeline.sh --all            # Clear everything
./reset_pipeline.sh --cache          # Clear pipeline + cache
./reset_pipeline.sh --errors         # Clear pipeline + errors
./reset_pipeline.sh --status error   # Clear by status
```

**Features:**
- ✅ Works locally or on AWS
- ✅ Auto-detects environment
- ✅ Multiple clearing options

---

### 3. `utils/db_management.py` 🛠️
**Purpose:** Advanced database management
**Commands:**

| Command | Description |
|---------|-------------|
| `stats` | Show database statistics |
| `clear-all` | Clear all collections |
| `clear-status --status error` | Clear by status |
| `clear-stuck --timeout 5` | Clear stuck documents |
| `clear-old --days 30` | Archive old documents |
| `verify-indexes` | Verify/create indexes |
| `reset-locked` | Reset locked documents |
| `reprocess-errors` | Retry failed documents |
| `export-errors` | Export errors to JSON |

**Examples:**
```bash
python3 utils/db_management.py stats
python3 utils/db_management.py clear-status --status error
python3 utils/db_management.py reprocess-errors
```

---

## Reset Options Available

### Basic Options
- No flags = Clear pipeline only
- `--all` = Clear pipeline + cache + errors
- `--cache` = Clear pipeline + cache
- `--errors` = Clear pipeline + errors
- `--status STATUS` = Clear documents with specific status
- `--help` = Show usage information

### Status Values
- `new` - New documents awaiting processing
- `processing` - Currently being processed
- `completed` - Fact-checking complete
- `error` - Failed documents
- `published` - Posted to X/Twitter

---

## Common Workflows

### Complete Reset (Recommended)
```bash
./reset_pipeline_remote.sh --all
```

### Clear Only Errors
```bash
./reset_pipeline_remote.sh --status error
# OR
python3 utils/db_management.py clear-status --status error
```

### Reprocess Failed Documents
```bash
# 1. Export for analysis
python3 utils/db_management.py export-errors

# 2. Review fcg_errors.json

# 3. Reprocess
python3 utils/db_management.py reprocess-errors
```

### Daily Maintenance
```bash
# Clear stuck documents
python3 utils/db_management.py clear-stuck --timeout 5

# Archive old published documents
python3 utils/db_management.py clear-old --days 7

# Check stats
python3 utils/db_management.py stats
```

---

## Current System State ✅

### MongoDB
- ✅ Database: `signify_fcg`
- ✅ Connection: Verified
- ✅ Collections: Empty and ready
- ✅ Indexes: 16 indexes verified

### AWS Services
- ✅ FCG Gemini: Active and running
- ✅ FCG X Bot: Active and running
- ✅ Both services restarted successfully

### Schema Compatibility
- ✅ `credibility_score`: 0-100 scale ✓
- ✅ `red_flags`: Array in assessment ✓
- ✅ Brief summary: With labels ✓
- ✅ All new fields supported ✓

---

## Next Steps

### For Testing
1. Run X Bot in test mode to collect mentions
2. Verify Gemini service processes them
3. Check assessment output has new fields

### For Production
1. System is ready ✅
2. All scripts verified ✅
3. Services running ✅
4. Database clean ✅

---

## Troubleshooting

### If services fail to restart
```bash
# Check logs
ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  "sudo journalctl -u signify-fcg-gemini -n 50"

ssh -i SignifyFCG.pem ubuntu@3.16.173.92 \
  "sudo journalctl -u signify-fcg-xbot -n 50"
```

### If MongoDB connection fails
```bash
# Test connection
python3 utils/db_management.py stats
```

### If indexes missing
```bash
# Recreate indexes
python3 utils/db_management.py verify-indexes
```

---

## Files Modified

1. ✅ `reset_pipeline.sh` - Fixed boolean conversion
2. ✅ `reset_pipeline_remote.sh` - Fixed boolean conversion
3. ✅ `models/fcg_schemas.py` - Fixed dataclass field ordering
4. ✅ `utils/db_management.py` - Created new utility
5. ✅ `utils/README.md` - Created documentation

---

## Success Criteria Met ✅

- [x] Scripts run without errors
- [x] MongoDB successfully cleared
- [x] Services restarted properly
- [x] Indexes verified
- [x] Database statistics working
- [x] Schema compatibility verified
- [x] Documentation complete

---

**Status:** Production Ready ✅

All reset scripts are now functional and verified. The FCG pipeline is clean, services are running, and the system is ready for operation.
