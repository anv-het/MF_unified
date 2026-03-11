"""
Unified Fund Data Merger
Merges data from multiple sources (Dhan + Morningstar) into single comprehensive record
"""

import json
from typing import Dict, Any, List, Optional
from datetime import datetime
from pathlib import Path


class UnifiedFundMerger:
    """Merges fund data from multiple sources with intelligent conflict resolution"""
    
    def __init__(self):
        self.merge_strategies = {
            'prefer_higher': ['morningstar_rating', 'completeness_score'],
            'prefer_longer': ['fund_name', 'objective'],
            'prefer_populated': ['default'],
            'combine_lists': ['holdings', 'nav_history', 'keywords', 'tags'],
            'take_both': ['data_sources']
        }
    
    def merge_funds(self, dhan_file: str, morningstar_file: str, output_file: str):
        """Main merge function"""
        print(f"Loading data files...")
        
        # Load both files
        with open(dhan_file, 'r', encoding='utf-8') as f:
            dhan_data = json.load(f)
        
        with open(morningstar_file, 'r', encoding='utf-8') as f:
            morningstar_data = json.load(f)
        
        print(f"Merging data from both sources...")
        
        # Start with Dhan data as base (higher completeness)
        merged = self._deep_merge(dhan_data, morningstar_data)
        
        # Update metadata
        merged['metadata']['data_sources'] = {
            'primary': 'dhan_and_morningstar_merged',
            'secondary': None,
            'nav_source': 'dhan',
            'portfolio_source': 'both',
            'dhan_completeness': dhan_data['metadata']['data_quality']['completeness_score'],
            'morningstar_completeness': morningstar_data['metadata']['data_quality']['completeness_score']
        }
        
        merged['metadata']['last_updated'] = datetime.now().isoformat()
        merged['metadata']['processing_notes'] = [
            f"Merged from Dhan (completeness: {dhan_data['metadata']['data_quality']['completeness_score']}%)",
            f"Merged from Morningstar (completeness: {morningstar_data['metadata']['data_quality']['completeness_score']}%)",
            "Combined holdings from both sources with deduplication",
            "Retained highest ratings and most complete field values"
        ]
        
        # Recalculate completeness for merged data
        merged['metadata']['data_quality']['completeness_score'] = self._calculate_completeness(merged)
        merged['metadata']['data_quality']['last_validated'] = datetime.now().strftime("%Y-%m-%d")
        
        # Write output
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
        
        print(f"\n✓ Merge complete!")
        print(f"Output: {output_file}")
        print(f"Merged Completeness: {merged['metadata']['data_quality']['completeness_score']:.2f}%")
        print(f"Dhan Completeness: {dhan_data['metadata']['data_quality']['completeness_score']:.2f}%")
        print(f"Morningstar Completeness: {morningstar_data['metadata']['data_quality']['completeness_score']:.2f}%")
        
        return merged
    
    def _deep_merge(self, base: Any, overlay: Any, path: str = "") -> Any:
        """Recursively merge two data structures with intelligent conflict resolution"""
        
        # If overlay is None or empty, return base
        if overlay is None or overlay == "" or overlay == {} or overlay == []:
            return base
        
        # If base is None or empty, return overlay
        if base is None or base == "" or base == {} or base == []:
            return overlay
        
        # Both are dictionaries - merge recursively
        if isinstance(base, dict) and isinstance(overlay, dict):
            merged = base.copy()
            
            for key, overlay_value in overlay.items():
                if key not in merged:
                    merged[key] = overlay_value
                else:
                    base_value = merged[key]
                    current_path = f"{path}.{key}" if path else key
                    
                    # Special handling for specific fields
                    if key == 'holdings':
                        merged[key] = self._merge_holdings(base_value, overlay_value)
                    elif key == 'nav_history':
                        merged[key] = self._merge_nav_history(base_value, overlay_value)
                    elif key == 'fund_management':
                        merged[key] = self._merge_fund_management(base_value, overlay_value)
                    elif key == 'fund_manager' or key == 'managers_team':
                        merged[key] = self._merge_managers(base_value, overlay_value)
                    elif key == 'morningstar_rating':
                        # Take higher rating
                        merged[key] = self._prefer_higher_rating(base_value, overlay_value)
                    elif key == 'fund_name':
                        # Prefer longer, more descriptive name
                        merged[key] = overlay_value if len(str(overlay_value)) > len(str(base_value)) else base_value
                    elif key == 'objective':
                        # Prefer longer description
                        merged[key] = overlay_value if len(str(overlay_value)) > len(str(base_value)) else base_value
                    elif key == 'expense_ratio':
                        # Average if both present
                        if base_value and overlay_value:
                            merged[key] = round((float(base_value) + float(overlay_value)) / 2, 2)
                    elif key == 'aum_crores':
                        # Take latest (Dhan usually more current for Indian funds)
                        merged[key] = base_value if base_value else overlay_value
                    elif key in ['morningstar_analysis', 'financial_metrics', 'risk_metrics']:
                        # Take Morningstar's detailed analysis
                        if overlay_value and (not base_value or base_value == {}):
                            merged[key] = overlay_value
                    else:
                        # Default recursive merge
                        merged[key] = self._deep_merge(base_value, overlay_value, current_path)
            
            return merged
        
        # Both are lists - combine and deduplicate
        elif isinstance(base, list) and isinstance(overlay, list):
            if path.endswith('holdings'):
                return self._merge_holdings(base, overlay)
            elif path.endswith('history'):
                return self._merge_nav_history({'history': base}, {'history': overlay}).get('history', base)
            else:
                # Combine lists, remove duplicates
                combined = base + [item for item in overlay if item not in base]
                return combined
        
        # Primitive values - prefer non-null/non-empty overlay if base is null/empty
        else:
            # If overlay has value and base doesn't, use overlay
            if overlay and not base:
                return overlay
            # If base has value and overlay doesn't, use base
            elif base and not overlay:
                return base
            # Both have values - prefer base (Dhan) for most fields
            else:
                return base
    
    def _merge_holdings(self, dhan_holdings: List[Dict], morningstar_holdings: List[Dict]) -> List[Dict]:
        """Merge holdings from both sources, deduplicating by ISIN/name"""
        holdings_map = {}
        
        # Add Dhan holdings
        for holding in dhan_holdings:
            key = holding.get('isin') or holding.get('security_name') or holding.get('name')
            if key:
                holdings_map[key] = holding.copy()
                holdings_map[key]['source'] = 'dhan'
        
        # Merge Morningstar holdings
        for holding in morningstar_holdings:
            key = holding.get('isin') or holding.get('security_name') or holding.get('name')
            if key:
                if key in holdings_map:
                    # Holding exists, merge additional fields
                    existing = holdings_map[key]
                    for field, value in holding.items():
                        if field not in existing or not existing[field]:
                            existing[field] = value
                    existing['source'] = 'both'
                else:
                    # New holding from Morningstar
                    holdings_map[key] = holding.copy()
                    holdings_map[key]['source'] = 'morningstar'
        
        # Convert back to list and sort by weighting
        merged_holdings = list(holdings_map.values())
        merged_holdings.sort(key=lambda x: float(x.get('weighting', 0) or 0), reverse=True)
        
        return merged_holdings
    
    def _merge_nav_history(self, dhan_nav: Dict, morningstar_nav: Dict) -> Dict:
        """Merge NAV history from both sources"""
        # Dhan usually has more complete history, use as base
        if not dhan_nav.get('history'):
            return morningstar_nav
        
        if not morningstar_nav.get('history'):
            return dhan_nav
        
        # Combine and deduplicate by date
        nav_map = {}
        
        for entry in dhan_nav.get('history', []):
            date = entry.get('date')
            if date:
                nav_map[date] = entry
        
        for entry in morningstar_nav.get('history', []):
            date = entry.get('date')
            if date and date not in nav_map:
                nav_map[date] = entry
        
        # Sort by date
        sorted_history = sorted(nav_map.values(), key=lambda x: x.get('date', ''))
        
        return {
            'data_source': 'dhan_and_morningstar',
            'total_records': len(sorted_history),
            'history': sorted_history
        }

    def _merge_fund_management(self, dhan_fm: Dict, ms_fm: Dict) -> Dict:
        """
        Merge fund_management section.
        Priority: Morningstar managers_team (detailed), Dhan for qualification/experience.
        """
        dhan_mgr = dhan_fm.get("fund_manager", {}) if isinstance(dhan_fm, dict) else {}
        ms_mgr = ms_fm.get("fund_manager", {}) if isinstance(ms_fm, dict) else {}
        dhan_team = dhan_fm.get("managers_team", {}) if isinstance(dhan_fm, dict) else {}
        ms_team = ms_fm.get("managers_team", {}) if isinstance(ms_fm, dict) else {}

        # Prefer Morningstar's managers_team (detailed with person IDs, dates, gender, tenures)
        if ms_team and ms_team != {}:
            merged_team = ms_team.copy() if isinstance(ms_team, dict) else ms_team
        elif dhan_team and dhan_team != {}:
            merged_team = dhan_team
        else:
            merged_team = {}

        # fund_manager: prefer Morningstar name; fill qual/experience from Dhan
        merged_mgr = {}
        ms_name = ms_mgr.get("name") if isinstance(ms_mgr, dict) else None
        dhan_name = dhan_mgr.get("name") if isinstance(dhan_mgr, dict) else None

        if ms_name:
            merged_mgr = ms_mgr.copy() if isinstance(ms_mgr, dict) else {"name": ms_name}
            if isinstance(dhan_mgr, dict):
                if not merged_mgr.get("qualification") and dhan_mgr.get("qualification"):
                    merged_mgr["qualification"] = dhan_mgr["qualification"]
                if not merged_mgr.get("experience") and dhan_mgr.get("experience"):
                    merged_mgr["experience"] = dhan_mgr["experience"]
        elif dhan_name:
            merged_mgr = dhan_mgr.copy() if isinstance(dhan_mgr, dict) else {"name": dhan_name}
        else:
            merged_mgr = {"name": None, "qualification": None, "experience": None, "start_date": None}

        return {
            "fund_manager": merged_mgr,
            "managers_team": merged_team,
        }
    
    def _merge_managers(self, base_managers: Dict, overlay_managers: Dict) -> Dict:
        """Merge fund manager information"""
        if not base_managers or base_managers == {}:
            return overlay_managers
        
        if not overlay_managers or overlay_managers == {}:
            return base_managers
        
        # Merge manager details
        merged = base_managers.copy()
        
        # Add any additional fields from overlay
        for key, value in overlay_managers.items():
            if key not in merged or not merged[key]:
                merged[key] = value
        
        return merged
    
    def _prefer_higher_rating(self, base_rating: Any, overlay_rating: Any) -> Any:
        """Choose higher rating value"""
        try:
            base_val = float(base_rating) if base_rating else 0
            overlay_val = float(overlay_rating) if overlay_rating else 0
            return str(int(max(base_val, overlay_val)))
        except (ValueError, TypeError):
            return overlay_rating if overlay_rating else base_rating
    
    def _calculate_completeness(self, data: Dict[str, Any], path: str = "") -> float:
        """Calculate completeness score for merged data"""
        total_fields = 0
        filled_fields = 0
        
        for key, value in data.items():
            if key in ['_id', 'metadata', 'search_metadata']:
                continue
            
            if isinstance(value, dict):
                if value:  # Non-empty dict
                    sub_total, sub_filled = self._count_fields(value)
                    total_fields += sub_total
                    filled_fields += sub_filled
                else:
                    total_fields += 1
            elif isinstance(value, list):
                if value:  # Non-empty list
                    filled_fields += 1
                total_fields += 1
            else:
                total_fields += 1
                if value not in [None, "", 0, 0.0]:
                    filled_fields += 1
        
        return round((filled_fields / total_fields * 100), 2) if total_fields > 0 else 0.0
    
    def _count_fields(self, obj: Any) -> tuple:
        """Recursively count total and filled fields"""
        total = 0
        filled = 0
        
        if isinstance(obj, dict):
            for key, value in obj.items():
                if isinstance(value, dict):
                    if value:
                        sub_total, sub_filled = self._count_fields(value)
                        total += sub_total
                        filled += sub_filled
                    else:
                        total += 1
                elif isinstance(value, list):
                    if value:
                        filled += 1
                    total += 1
                else:
                    total += 1
                    if value not in [None, "", 0, 0.0]:
                        filled += 1
        
        return total, filled


def main():
    """Main execution"""
    merger = UnifiedFundMerger()
    
    # File paths
    dhan_file = "unified_hsbc_dhan.json"
    morningstar_file = "unified_hsbc_morningstar.json"
    output_file = "unified_hsbc_merged.json"
    
    print("=" * 60)
    print("UNIFIED FUND DATA MERGER")
    print("=" * 60)
    
    # Merge the funds
    merged_data = merger.merge_funds(dhan_file, morningstar_file, output_file)
    
    print(f"\n✓ Merge Summary:")
    print(f"  - Total Holdings: {len(merged_data['portfolio']['holdings'])}")
    print(f"  - NAV History Records: {merged_data['nav_history'].get('total_records', 0)}")
    print(f"  - AUM History Records: {len(merged_data.get('aum_history', {}).get('data', []))}")
    print(f"  - Morningstar Rating: {merged_data['ratings'].get('morningstar_rating', 'N/A')}")
    print(f"  - Expense Ratio: {merged_data['fund_metrics']['fees_and_charges'].get('expense_ratio', 'N/A')}")
    print(f"  - Latest NAV: {merged_data['nav_info'].get('latest_nav', 'N/A')}")
    print("\n" + "=" * 60)


if __name__ == "__main__":
    main()
