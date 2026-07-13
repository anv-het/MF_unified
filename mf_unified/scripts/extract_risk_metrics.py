#!/usr/bin/env python3
"""Scan merged fund JSON files and report presence of categoryRiskVolatility data.

Usage:
  python scripts/extract_risk_metrics.py --input \\\\path\\to\\merged_folder --output risk_summary.csv
"""
from pathlib import Path
import json
import csv
import argparse
import logging
from typing import Dict, Any


YEARS = ["for1Year", "for3Year", "for5Year", "for10Year", "for15Year"]


def year_has_data(d: Dict[str, Any]) -> bool:
    if not isinstance(d, dict):
        return False
    # if any value is not None -> consider data present
    for v in d.values():
        if v is not None:
            return True
    return False


def category_has_data(category: Dict[str, Any]) -> bool:
    if not isinstance(category, dict):
        return False
    for y in YEARS:
        val = category.get(y)
        if year_has_data(val):
            return True
    return False


def process_file(p: Path) -> Dict[str, Any]:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        return {"file": str(p), "fund_name": "", "has_data": False, "error": str(e)}

    fund_name = data.get("name") or data.get("fund_basic_info", {}).get("fund_name") or data.get("fund_basic_info", {}).get("fund_name_short") or ""
    isin = data.get("isin") or data.get("fund_identifier", {}).get("isin") or ""

    cat = data.get("risk_metrics", {}).get("categoryRiskVolatility")
    has = category_has_data(cat)

    return {"file": str(p), "fund_name": fund_name, "isin": isin, "has_data": has}


def main():
    parser = argparse.ArgumentParser(description="Scan merged JSON files for categoryRiskVolatility presence")
    parser.add_argument("--input", "-i", required=True, help="Input folder containing JSON files")
    parser.add_argument("--output", "-o", default="risk_metrics_summary.csv", help="Output CSV file")
    parser.add_argument("--verbose", "-v", action="store_true", help="Enable verbose logging")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s: %(message)s")

    inp = Path(args.input)
    if not inp.exists():
        raise SystemExit(f"Input path not found: {inp}")

    files = sorted(list(inp.rglob("*.json")))
    total = len(files)
    logging.info("Found %d JSON files under %s", total, inp)

    rows = []
    for idx, p in enumerate(files, start=1):
        logging.info("Processing %d/%d: %s", idx, total, p.name)
        res = process_file(p)
        if res.get("error"):
            logging.error("Error processing %s: %s", p.name, res.get("error"))
        rows.append(res)

    logging.info("Writing CSV to %s", args.output)
    with open(args.output, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file", "fund_name", "isin", "categoryRiskVolatility_has_data"])
        for r in rows:
            writer.writerow([r.get("file"), r.get("fund_name"), r.get("isin"), "yes" if r.get("has_data") else "no"])

    have = sum(1 for r in rows if r.get("has_data"))
    logging.info("Processed %d files — %d have categoryRiskVolatility data.", total, have)


if __name__ == "__main__":
    main()
