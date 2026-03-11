"""
Unified Fund Merger — intelligently merges Dhan + Morningstar unified
data for the *same* fund (matched by ISIN) into one comprehensive record.

When only one source is available, it returns that source's data with
missing fields set to null (schema-complete).
"""

from datetime import datetime
from typing import Dict, Any, List, Optional
from utils.logger import get_logger

logger = get_logger("unified_merger")


class UnifiedFundMerger:
    """Merge two unified-schema dicts into one comprehensive record."""

    def merge(
        self,
        dhan_unified: Optional[Dict[str, Any]],
        morningstar_unified: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Merge two unified records (or just return one if the other is None).

        Priority rules:
        - ISIN from Dhan (always present), sec_id from Morningstar
        - Dhan is base for Indian-specific fields (SIP, AMC, transaction features)
        - Morningstar is base for analysis, risk metrics, style box
        - Holdings are deduplicated by ISIN
        - Highest rating wins
        """
        if dhan_unified and not morningstar_unified:
            dhan_unified["metadata"]["data_sources"]["primary"] = "dhan_only"
            return dhan_unified

        if morningstar_unified and not dhan_unified:
            morningstar_unified["metadata"]["data_sources"]["primary"] = "morningstar_only"
            return morningstar_unified

        if not dhan_unified and not morningstar_unified:
            return {}

        # Both sources available — merge
        logger.info("Merging Dhan + Morningstar data...")
        merged = self._deep_merge(dhan_unified, morningstar_unified)

        # Fix _id to ISIN (from Dhan)
        merged["_id"] = dhan_unified.get("_id") or morningstar_unified.get("_id")

        # Update metadata
        dhan_score = dhan_unified.get("metadata", {}).get("data_quality", {}).get("completeness_score", 0)
        ms_score = morningstar_unified.get("metadata", {}).get("data_quality", {}).get("completeness_score", 0)

        merged["metadata"]["data_sources"] = {
            "primary": "dhan_and_morningstar_merged",
            "secondary": None,
            "nav_source": "dhan",
            "portfolio_source": "both",
            "dhan_completeness": dhan_score,
            "morningstar_completeness": ms_score,
        }
        merged["metadata"]["last_updated"] = datetime.now().isoformat()
        merged["metadata"]["processing_notes"] = [
            f"Merged from Dhan (completeness: {dhan_score}%)",
            f"Merged from Morningstar (completeness: {ms_score}%)",
            "Combined holdings deduplicated by ISIN",
        ]

        # Recalculate quality
        merged["metadata"]["data_quality"]["completeness_score"] = self._calc_completeness(merged)
        merged["metadata"]["data_quality"]["last_validated"] = datetime.now().strftime("%Y-%m-%d")

        return merged

    # ─────────────────────────────────────────────────
    # Deep merge
    # ─────────────────────────────────────────────────

    def _deep_merge(self, base: Any, overlay: Any, path: str = "") -> Any:
        """Recursively merge overlay into base, preferring non-empty values."""
        if overlay is None or overlay == "" or overlay == {} or overlay == []:
            return base
        if base is None or base == "" or base == {} or base == []:
            return overlay

        if isinstance(base, dict) and isinstance(overlay, dict):
            merged = base.copy()
            for key, ov in overlay.items():
                if key not in merged:
                    merged[key] = ov
                else:
                    bv = merged[key]
                    cp = f"{path}.{key}" if path else key

                    if key == "holdings":
                        merged[key] = self._merge_holdings(bv, ov)
                    elif key == "nav_history":
                        merged[key] = self._merge_nav_history(bv, ov)
                    elif key == "fund_management":
                        merged[key] = self._merge_fund_management(bv, ov)
                    elif key in ("fund_manager", "managers_team"):
                        merged[key] = self._prefer_populated(bv, ov)
                    elif key == "morningstar_rating":
                        merged[key] = self._higher_rating(bv, ov)
                    elif key in ("fund_name", "objective"):
                        merged[key] = ov if len(str(ov or "")) > len(str(bv or "")) else bv
                    elif key in ("morningstar_analysis", "financial_metrics",
                                 "stock_style", "market_cap_analysis",
                                 "ownership_zone"):
                        merged[key] = ov if ov and ov != {} else bv
                    elif key == "risk_metrics":
                        merged[key] = self._merge_risk_metrics(bv, ov)
                    elif key == "sector_allocation":
                        # Raw Dhan array preferred (has all pmd_* fields)
                        merged[key] = bv if bv and bv != [] else ov
                    elif key == "portfolio":
                        # Prefer Morningstar portfolio (overlay)
                        merged[key] = ov if self._has_holdings(ov) else bv
                    else:
                        merged[key] = self._deep_merge(bv, ov, cp)
            return merged

        if isinstance(base, list) and isinstance(overlay, list):
            if path.endswith("holdings"):
                return self._merge_holdings(base, overlay)
            combined = base + [i for i in overlay if i not in base]
            return combined

        # Scalars — prefer non-null
        if overlay and not base:
            return overlay
        return base

    # ─────────────────────────────────────────────────
    # Holdings merge (dedup by ISIN)
    # ─────────────────────────────────────────────────

    def _merge_holdings(self, dhan_h: List[Dict], ms_h: List[Dict]) -> List[Dict]:
        hmap: Dict[str, Dict] = {}
        for h in dhan_h:
            key = h.get("isin") or h.get("securityName") or h.get("name")
            if key:
                hmap[key] = h.copy()
                hmap[key]["source"] = "dhan"

        for h in ms_h:
            key = h.get("isin") or h.get("securityName") or h.get("name")
            if key:
                if key in hmap:
                    for f, v in h.items():
                        if f not in hmap[key] or not hmap[key][f]:
                            hmap[key][f] = v
                    hmap[key]["source"] = "both"
                else:
                    hmap[key] = h.copy()
                    hmap[key]["source"] = "morningstar"

        result = list(hmap.values())
        result.sort(key=lambda x: float(x.get("weighting", 0) or 0), reverse=True)
        return result

    # ─────────────────────────────────────────────────
    # NAV history merge (Dhan usually has more)
    # ─────────────────────────────────────────────────

    def _merge_nav_history(self, dhan_nav: Dict, ms_nav: Dict) -> Dict:
        d_hist = dhan_nav.get("history", []) if isinstance(dhan_nav, dict) else []
        m_hist = ms_nav.get("history", []) if isinstance(ms_nav, dict) else []

        if not d_hist:
            return ms_nav if isinstance(ms_nav, dict) else dhan_nav
        if not m_hist:
            return dhan_nav

        nav_map = {}
        for e in d_hist:
            d = e.get("date")
            if d:
                nav_map[d] = e
        for e in m_hist:
            d = e.get("date")
            if d and d not in nav_map:
                nav_map[d] = e

        sorted_hist = sorted(nav_map.values(), key=lambda x: x.get("date", ""))
        return {
            "data_source": "dhan_and_morningstar",
            "total_records": len(sorted_hist),
            "history": sorted_hist,
        }

    # ─────────────────────────────────────────────────
    # Helpers
    # ─────────────────────────────────────────────────

    def _merge_fund_management(self, dhan_fm: Dict, ms_fm: Dict) -> Dict:
        """
        Merge fund_management sections.
        - Prefer Morningstar managers_team (has detailed person data)
        - For fund_manager: only name + start_date (no qualification/experience)
        - Prefer MS name; fall back to Dhan name if MS is empty
        """
        dhan_mgr = dhan_fm.get("fund_manager", {}) if isinstance(dhan_fm, dict) else {}
        ms_mgr = ms_fm.get("fund_manager", {}) if isinstance(ms_fm, dict) else {}
        dhan_team = dhan_fm.get("managers_team", {}) if isinstance(dhan_fm, dict) else {}
        ms_team = ms_fm.get("managers_team", {}) if isinstance(ms_fm, dict) else {}

        # ── fund_manager (name + start_date only) ──
        merged_mgr = {}
        if ms_mgr.get("name"):
            merged_mgr = {"name": ms_mgr["name"], "start_date": ms_mgr.get("start_date")}
        elif dhan_mgr.get("name"):
            merged_mgr = {"name": dhan_mgr["name"], "start_date": dhan_mgr.get("start_date")}
        else:
            merged_mgr = {"name": None, "start_date": None}

        # ── managers_team ──
        # Prefer MS team (has personId, gender, tenure stats)
        if ms_team and ms_team != {}:
            # Check if it actually has manager data
            has_current = bool(ms_team.get("currentManagerList"))
            if has_current:
                merged_team = ms_team
            elif dhan_team and dhan_team != {}:
                merged_team = dhan_team
            else:
                merged_team = ms_team
        elif dhan_team and dhan_team != {}:
            merged_team = dhan_team
        else:
            merged_team = ms_team if ms_team else dhan_team

        return {
            "fund_manager": merged_mgr,
            "managers_team": merged_team,
        }

    @staticmethod
    def _merge_risk_metrics(dhan_risk: Dict, ms_risk: Dict) -> Dict:
        """Merge risk_metrics: MS has risk_volatility data, Dhan has risk_code/risk_value.
        Keep both — use MS as base, inject Dhan risk_code/risk_value."""
        if not dhan_risk and not ms_risk:
            return {}
        if not dhan_risk:
            return ms_risk
        if not ms_risk or ms_risk == {}:
            return dhan_risk

        # MS has rich volatility data, Dhan has risk_code/risk_value
        merged = ms_risk.copy() if isinstance(ms_risk, dict) else {}
        if isinstance(dhan_risk, dict):
            # Always inject risk_code/risk_value from Dhan (not in MS)
            if dhan_risk.get("risk_code"):
                merged["risk_code"] = dhan_risk["risk_code"]
            if dhan_risk.get("risk_value"):
                merged["risk_value"] = dhan_risk["risk_value"]
            # Fill any other Dhan fields not in MS
            for k, v in dhan_risk.items():
                if k not in merged or not merged[k]:
                    merged[k] = v
        return merged

    @staticmethod
    def _has_holdings(portfolio) -> bool:
        """Check if a portfolio dict actually contains holdings data."""
        if not portfolio or not isinstance(portfolio, dict):
            return False
        holdings = portfolio.get("holdings", [])
        return isinstance(holdings, list) and len(holdings) > 0

    @staticmethod
    def _prefer_populated(a, b):
        if not a or a == {}:
            return b
        if not b or b == {}:
            return a
        merged = a.copy() if isinstance(a, dict) else a
        if isinstance(b, dict) and isinstance(merged, dict):
            for k, v in b.items():
                if k not in merged or not merged[k]:
                    merged[k] = v
        return merged

    @staticmethod
    def _higher_rating(a, b):
        try:
            va = float(a) if a else 0
            vb = float(b) if b else 0
            return str(int(max(va, vb)))
        except (ValueError, TypeError):
            return b if b else a

    @staticmethod
    def _calc_completeness(data: Dict[str, Any]) -> float:
        total = 0
        filled = 0

        def _walk(obj):
            nonlocal total, filled
            if isinstance(obj, dict):
                for v in obj.values():
                    total += 1
                    if v not in (None, "", [], {}, 0, 0.0):
                        filled += 1
                    if isinstance(v, (dict, list)):
                        _walk(v)
            elif isinstance(obj, list):
                for item in obj:
                    _walk(item)

        _walk(data)
        return round((filled / total * 100), 2) if total > 0 else 0.0
