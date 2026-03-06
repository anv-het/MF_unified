"""
Quick test script to verify auto-refresh authentication works.
"""

import sys
import logging
from utils.logger import setup_logging
from utils.auth import get_token_manager

setup_logging()
logger = logging.getLogger(__name__)

logger.info("="*70)
logger.info("TOKEN AUTO-REFRESH TEST")
logger.info("="*70)

# Get token manager and extract tokens
token_mgr = get_token_manager()

logger.info("\nExtracting tokens from browser...")
if token_mgr.extract_tokens_from_browser(headless=True):
    logger.info("\n✓ SUCCESS!")
    logger.info(f"  Bearer Token: {token_mgr.get_bearer_token()[:60]}...")
    logger.info(f"  Realtime-E:   {token_mgr.get_realtime_e()[:60] if token_mgr.get_realtime_e() else 'Not found'}")
    logger.info(f"  Expires in:   ~{int(token_mgr.token_lifetime/60)} minutes")
    logger.info("\n✓ Ready to use! Run main.py to fetch fund data.")
else:
    logger.error("\n✗ FAILED to extract tokens")
    logger.error("  - Check your internet connection")
    logger.error("  - Try with headless=False to see browser")
    sys.exit(1)
