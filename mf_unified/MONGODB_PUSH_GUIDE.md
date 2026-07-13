# MongoDB Push - Complete Setup Guide

## Overview
Your setup now supports pushing all JSON fund data to MongoDB in **parallel** with **per-ISIN truncation**. This means:
- Each ISIN's data is deleted and replaced individually (not the entire collection)
- Multiple ISINs are processed concurrently for faster execution
- ISIN and fund name are stored as the first fields in each document

## Configuration

### MongoDB Connection Details
```
MONGO_URI=mongodb://sa:963852@192.168.102.120/
Database:   WEB_SCRAPING
Collection: MF_DATA
```

These are already configured in `mf_unified/.env`

## Document Structure

Each document in the MF_DATA collection will have this structure:
```json
{
  "_id": "INF767K01GW5",
  "isin": "INF767K01GW5",
  "name": "HDFC Gold Fund Growth",
  "fund_basic_info": {...},
  "fund_identifiers": {...},
  ... (all other fields)
}
```

**Key Points:**
- `_id` is set to the ISIN (unique identifier)
- `isin` and `name` are the first fields in the document
- When re-running, the old document for that ISIN is deleted before inserting the new one
- This prevents data accumulation and ensures fresh data per ISIN

## Command Usage

### Basic Command - Push All JSON Files
```bash
cd mf_unified
python main.py --push-mongo
```

This will:
1. Read all JSON files from `data/merged/` directory
2. Extract ISIN and fund name from each file
3. Delete any existing document with that ISIN in MongoDB
4. Insert the fresh document with ISIN and name as first fields
5. Process multiple files in parallel (default: 4 workers)
6. Print summary of success/failure

### With Custom Number of Parallel Workers
```bash
python main.py --push-mongo --mongo-workers 8
```

Increase workers for faster processing if you have many files:
- Recommended: 4-8 workers for stable execution
- Max: 16-20 workers depending on system resources
- Default: 4 workers

### Example Workflows

**Push all files with monitoring:**
```bash
python main.py --push-mongo
```

**Push all files with 8 parallel workers for faster execution:**
```bash
python main.py --push-mongo --mongo-workers 8
```

**After scraping, push directly to MongoDB:**
```bash
python main.py --merged
python main.py --push-mongo --mongo-workers 6
```

## Data Flow

```
1. Scraping Phase (optional)
   python main.py --merged          --> Generates JSON files in data/merged/

2. Storage Phase
   python main.py --push-mongo      --> Pushes to MongoDB with per-ISIN upsert

3. Parallel Processing
   File 1 (ISIN: ABC123) ---|
   File 2 (ISIN: DEF456) ---| --> Thread Pool (4-8 workers)
   File 3 (ISIN: GHI789) ---|
   ... etc                   --> Each ISIN deleted & replaced individually
```

## Monitoring & Logs

The script will output:
- Total files found
- Success count
- Failed count with reasons
- Processing time

Example output:
```
============================================================
  MongoDB Push - data/merged/ -> WEB_SCRAPING.MF_DATA
============================================================
Found 150 merged JSON files in data/merged
Pushing to MongoDB with 4 parallel workers...
  [1/150] OK: INF767K01GW5 - HDFC_GOLD_FUND.json
  [2/150] OK: INF879X01AB2 - AXIS_SILVER_FUND.json
  [3/150] FAIL: SAMPLE_FUND.json - No ISIN found
...
MongoDB push complete - Success: 148/150, Failed: 2
============================================================
```

Logs are also saved to: `logs/YYYY-MM-DD_HH-MM-SS.log`

## Per-ISIN Truncation Behavior

### What Gets Deleted/Replaced?

When you run `python main.py --push-mongo`:

1. **For each ISIN found in a JSON file:**
   - Check if a document with `_id: ISIN` exists in MF_DATA
   - If found: **Delete it**
   - Insert the fresh document

2. **What is NOT deleted:**
   - Data for other ISINs in the collection
   - Unrelated documents
   - Only the specific ISIN that's being processed

### Example:

**Before Push:**
```
MF_DATA Collection:
- _id: "ABC123" (old data from previous run)
- _id: "DEF456" (old data from previous run)
- _id: "GHI789"  (old data from previous run)
```

**Running:** `python main.py --push-mongo` with files containing ABC123 and DEF456

**After Push:**
```
MF_DATA Collection:
- _id: "ABC123" (FRESH - newly inserted)
- _id: "DEF456" (FRESH - newly inserted)
- _id: "GHI789" (UNCHANGED - not in current push)
```

## Parallel Processing Details

### How Parallel Processing Works:

1. **ThreadPoolExecutor** with configurable workers
2. **Each worker** processes one file at a time
3. **ISIN isolation** - each ISIN operation is independent
4. **Thread-safe** - MongoDB driver handles concurrent writes

### Performance Tips:

- **4 workers (default)**: Good balance, ~150 files in ~2-3 minutes
- **8 workers**: Faster for >200 files, uses more system resources
- **16+ workers**: Only if system has high available memory

## Troubleshooting

### No JSON files found
```
ERROR: No JSON files found in data/merged/
```
**Solution:** Run scraping first
```bash
python main.py --merged
```

### MongoDB connection failed
```
ERROR: MongoDB connection failed
```
**Solution:** Verify connection details in `.env`
```bash
# Test connection
python -c "from pymongo import MongoClient; MongoClient('mongodb://sa:963852@192.168.102.120/').admin.command('ping'); print('OK')"
```

### ISIN extraction failed
```
WARN: Skipping XXXX.json - no ISIN found in document
```
**Solution:** Check JSON structure has required fields

## Database Queries

### View all funds in MongoDB:
```python
from pymongo import MongoClient
client = MongoClient('mongodb://sa:963852@192.168.102.120/WEB_SCRAPING')
db = client['WEB_SCRAPING']
col = db['MF_DATA']

# Count all funds
print(f"Total funds: {col.count_documents({})}")

# Find specific fund by ISIN
fund = col.find_one({"_id": "INF767K01GW5"})
print(fund)

# List first 5 funds
for fund in col.find().limit(5):
    print(f"{fund['_id']}: {fund['name']}")
```

## Command Reference

| Command | Purpose |
|---------|---------|
| `python main.py --push-mongo` | Push all JSONs with 4 workers |
| `python main.py --push-mongo --mongo-workers 8` | Push with 8 workers |
| `python main.py --merged` | Scrape and generate merged JSONs |
| `python main.py --push-sql` | Push to SQL Server instead |
| `python main.py --help` | Show all available options |

## Files Modified

- `mf_unified/main.py`: Added `--push-mongo` CLI option and handler
- `mf_unified/.env`: MongoDB configuration (already set)
- `mf_unified/services/mongo_service.py`: Contains parallel push logic (no changes needed)

## Key Functions

Located in `mf_unified/services/mongo_service.py`:

- `push_single_fund_to_mongo(file_path)` - Pushes one JSON file
- `push_all_merged_to_mongo(merged_dir, max_workers)` - Orchestrates parallel push
