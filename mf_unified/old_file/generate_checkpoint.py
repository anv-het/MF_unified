"""
Generate Checkpoint CSV from Already-Processed Funds

This script scans data/merged/ directory and creates a CSV file
listing all funds that have already been processed.

Usage:
    python generate_checkpoint.py                    # Generate checkpoint.csv locally
    python generate_checkpoint.py --from-network     # Read from network path
    python generate_checkpoint.py --output my_checkpoint.csv    # Custom output name
"""

import argparse
import json
import csv
from pathlib import Path
from datetime import datetime

def generate_checkpoint_from_local(merged_dir: str, output_file: str):
    """
    Scan local data/merged/ directory and create checkpoint CSV.
    
    CSV columns: isin, fund_code, fund_name, file_name, processed_date
    """
    merged_path = Path(merged_dir)
    
    if not merged_path.exists():
        print(f"❌ Directory not found: {merged_dir}")
        return
    
    processed_funds = []
    
    print(f"📁 Scanning: {merged_path}")
    json_files = list(merged_path.glob("*.json"))
    print(f"📊 Found {len(json_files)} fund files\n")
    
    for json_file in json_files:
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                
                fund_info = data.get("fund_basic_info", {})
                fund_id = data.get("fund_identifier", {})
                
                isin = fund_id.get("isin", "")
                fund_code = fund_id.get("fund_code", "")
                fund_name = fund_info.get("fund_name", "") or fund_id.get("isin", "")
                
                processed_funds.append({
                    "isin": isin,
                    "fund_code": fund_code,
                    "fund_name": fund_name,
                    "file_name": json_file.name,
                    "processed_date": datetime.now().strftime("%Y-%m-%d"),
                })
                
                print(f"✓ {fund_name[:60]}")
                
        except Exception as e:
            print(f"⚠ Error reading {json_file.name}: {e}")
    
    # Write CSV
    output_path = Path(output_file)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["isin", "fund_code", "fund_name", "file_name", "processed_date"]
        )
        writer.writeheader()
        writer.writerows(processed_funds)
    
    print(f"\n✅ Checkpoint saved: {output_path}")
    print(f"📈 Total funds: {len(processed_funds)}")
    print(f"\nExample rows:")
    for fund in processed_funds[:3]:
        print(f"  {fund['isin']:20} | {fund['fund_code']:15} | {fund['fund_name'][:40]}")


def generate_checkpoint_from_network(network_path: str, output_file: str):
    """
    Scan network path (e.g., \\192.168.102.233\PrivateShare\...\data\merged)
    and create checkpoint CSV.
    """
    net_path = Path(network_path)
    
    if not net_path.exists():
        print(f"❌ Network path not found: {network_path}")
        print("   Make sure network share is mounted and accessible")
        return
    
    print(f"🌐 Reading from network: {network_path}\n")
    generate_checkpoint_from_local(str(net_path), output_file)


def main():
    parser = argparse.ArgumentParser(
        description="Generate checkpoint CSV from already-processed funds",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python generate_checkpoint.py
    python generate_checkpoint.py --from-network
    python generate_checkpoint.py --output processed_funds.csv
    python generate_checkpoint.py --from-network --output checkpoint_network.csv
        """,
    )
    
    parser.add_argument(
        "--from-network",
        action="store_true",
        help="Read from network path instead of local data/merged/"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="checkpoint.csv",
        help="Output CSV file name (default: checkpoint.csv)"
    )
    parser.add_argument(
        "--network-path",
        type=str,
        default="\\\\192.168.102.233\\PrivateShare\\anv-project\\MF_unified\\mf_unified\\data\\merged",
        help="Network path to merged directory (if using --from-network)"
    )
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("  CHECKPOINT GENERATOR — Extract Processed Funds List")
    print("=" * 70)
    
    if args.from_network:
        generate_checkpoint_from_network(args.network_path, args.output)
    else:
        generate_checkpoint_from_local("data/merged", args.output)


if __name__ == "__main__":
    main()
