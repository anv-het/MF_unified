"""
RESUME WORKFLOW — Complete Guide
==================================

This guide explains how to use checkpoint scripts to resume processing
from where you left off when running merged pipeline.

SCENARIO:
  Your run got interrupted mid-way through MS funds.
  Many funds are already saved in data/merged/
  You want to resume and process only the remaining funds.

SOLUTION: 3-Step Resume Workflow
"""

# ─────────────────────────────────────────────────────────────────────────
# STEP 1: Generate Checkpoint from Already-Processed Funds
# ─────────────────────────────────────────────────────────────────────────

"""
Run this to create a CSV list of all funds already in data/merged/:

    python generate_checkpoint.py

Output:
    ✓ checkpoint.csv  (local copy with all processed funds)

If you want to read from network path instead:

    python generate_checkpoint.py --from-network

This will scan: \\192.168.102.233\PrivateShare\anv-project\MF_unified\mf_unified\data\merged
And save checkpoint locally.

checkpoint.csv will contain:
    isin,fund_code,fund_name,file_name,processed_date
    INF767K01GW5,F00001ABC1,HDFC Growth Fund,hdfc_growth.json,2026-03-20
    ,F00001DEF2,Axis Equity Fund,axis_equity.json,2026-03-20
    ...
"""

# ─────────────────────────────────────────────────────────────────────────
# STEP 2: Find Which Funds Still Need Processing
# ─────────────────────────────────────────────────────────────────────────

"""
View which funds are STILL MISSING (not yet processed):

    python resume_helper.py --list-missing

Output:
    ════════════════════════════════════════
      MISSING FUNDS — Still Need to Process
    ════════════════════════════════════════
    Total missing: 1847
    
    1   . Aditya Birla Equity 123               | F00ID1      | ISIN: INF123456
    2   . Axis Fund Growth                      | F00ID2      | ISIN: INF234567
    ...

See how many are left, and which ones to prioritize.
"""

# ─────────────────────────────────────────────────────────────────────────
# STEP 3: Create Filtered List for Processing
# ─────────────────────────────────────────────────────────────────────────

"""
Generate a filtered JSON list of ONLY the remaining funds:

    python resume_helper.py --output remaining_funds.json

Output:
    ✓ Filtered list created: remaining_funds.json
    📊 Remaining funds to process: 1847

remaining_funds.json will contain:
    [
      {
        "fund_name": "Aditya Birla Equity 123",
        "fund_code": "F00ID1",
        "isin": "INF123456",
        ...
      },
      ...
    ]
"""

# ─────────────────────────────────────────────────────────────────────────
# Now you can resume processing in different ways:
# ─────────────────────────────────────────────────────────────────────────

"""
OPTION A: Use remaining_funds.json to continue merged pipeline manually
────────────────────────────────────────────────────────────────────

(Currently: Update your fund list in data/ and re-run main.py)

    # Copy the filtered list as your input
    cp remaining_funds.json data/ms_fund_list.json
    
    # Run merged pipeline again
    python main.py --merged

This will process MS funds - checkpoint logic will skip already-processed ones.


OPTION B: Use --resume flag (when implemented)
───────────────────────────────────────────────

    python main.py --merged --resume

This will:
  1. Scan data/merged/ for already-processed ISINs
  2. Skip any fund with matching ISIN
  3. Continue from where you left off


OPTION C: Process only remaining funds directly
────────────────────────────────────────────────

Edit remaining_funds.json if you want to:
  - Process only specific fund houses
  - Process only funds with ISIN
  - Skip certain funds

Then:
    cp remaining_funds.json data/ms_fund_list.json
    python main.py --merged --start 0 --end 100  # Process first 100
"""

# ─────────────────────────────────────────────────────────────────────────
# WORKFLOW EXAMPLE
# ─────────────────────────────────────────────────────────────────────────

"""
YOUR ACTUAL WORKFLOW:

1. Generate checkpoint from network:
   
   python generate_checkpoint.py --from-network \
       --output checkpoint.csv
   
   Output: checkpoint.csv

2. See what's missing:
   
   python resume_helper.py --checkpoint checkpoint.csv \
       --list-missing --limit 10
   
   Output: Shows first 10 missing funds

3. Create filtered list:
   
   python resume_helper.py --checkpoint checkpoint.csv \
       --output all_remaining.json
   
   Output: all_remaining.json (with ~2000 remaining funds)

4. Start processing remaining funds:
   
   cp all_remaining.json data/ms_fund_list.json
   python main.py --merged
   
   This will process ONLY the unprocessed funds!

5. If interrupted again, repeat steps 1-4:
   
   # Your data/merged/ will keep accumulating
   # Each run adds more processed funds
   # Resume always finds remaining ones
"""

# ─────────────────────────────────────────────────────────────────────────
# CHECKPOINT CSV STRUCTURE
# ─────────────────────────────────────────────────────────────────────────

"""
checkpoint.csv columns:

isin:               Fund's ISIN code (empty for MS-only funds without ISIN)
fund_code:          Fund code (always available)
fund_name:          Human-readable fund name
file_name:          The JSON file name in data/merged/
processed_date:     When it was marked as processed

Example row:
    INF767K01GW5,F00001ABC1,HDFC Equity Fund Direct,hdfc_equity.json,2026-03-20

Example row (MS fund without ISIN):
    ,F00MS001,Axis Balanced Fund,axis_balanced.json,2026-03-20
"""

# ─────────────────────────────────────────────────────────────────────────
# TROUBLESHOOTING
# ─────────────────────────────────────────────────────────────────────────

"""
Q: Checkpoint shows 5000 funds but data/merged/ has only 2000 files?
A: Some funds might have failed to save, or the CSV has duplicates.
   Run: python resume_helper.py --list-missing
   This shows the TRUE remaining count.

Q: Missing funds list is empty even though I know there are more?
A: Checkpoint might be outdated. Re-generate with:
   python generate_checkpoint.py --from-network

Q: How do I know if a fund is MS-only without ISIN?
A: Look at checkpoint.csv - if ISIN column is empty, it's MS-only.
   
Q: Can I process only specific fund houses?
A: Yes! Edit remaining_funds.json to keep only those funds,
   then copy to data/ms_fund_list.json and run main.py

Q: What happens when I run main.py with same list twice?
A: Second run will check data/merged/ and skip already-processed funds.
   No risk of duplicates - existing JSON files won't be overwritten.
"""

# ─────────────────────────────────────────────────────────────────────────
# QUICK COMMANDS
# ─────────────────────────────────────────────────────────────────────────

__commands__ = """
# Generate checkpoint from local data/merged/
python generate_checkpoint.py

# Generate checkpoint from network 
python generate_checkpoint.py --from-network

# View missing funds (first 20)
python resume_helper.py --list-missing

# View missing funds (first 100)
python resume_helper.py --list-missing --limit 100

# Create filtered list for processing
python resume_helper.py --output remaining_funds.json

# Use filtered list and continue
cp remaining_funds.json data/ms_fund_list.json
python main.py --merged

# Check status before running
python resume_helper.py --list-missing --limit 5
"""

print(__commands__)
