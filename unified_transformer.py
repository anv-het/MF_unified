"""
Unified Fund Data Transformer
Converts Morningstar and Dhan fund data into a centralized MongoDB-ready format
"""

import json
from datetime import datetime
from typing import Dict, Any, Optional, List


class UnifiedFundTransformer:
    """Transform fund data from different sources into unified format"""
    
    def __init__(self):
        self.version = "1.0"
    
    def transform_morningstar(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform Morningstar format to unified format"""
        
        # Extract API data
        api_data = data.get("api_data", {})
        fund_quote = api_data.get("fund_quote", {})
        portfolio = api_data.get("portfolio_holdings", {})
        people = api_data.get("people", {})
        
        unified = {
            "_id": data.get("sec_id") or fund_quote.get("secId"),
            
            "fund_identifier": {
                "isin": fund_quote.get("isin"),
                "fund_code": data.get("fund_code"),
                "sec_id": data.get("sec_id"),
                "bse_scheme_code": None,
                "cmots_scheme_code": None,
                "rta_code": None,
                "ticker": fund_quote.get("ticker"),
                "slug": data.get("slug"),
                "seo_symbol": None
            },
            
            "fund_basic_info": {
                "fund_name": data.get("fund_name") or fund_quote.get("investmentName"),
                "fund_name_short": None,
                "fund_house": data.get("fund_house"),
                "category": data.get("category"),
                "category_name": fund_quote.get("categoryName"),
                "subcategory": None,
                "scheme_type": None,
                "scheme_plan": "DIRECT" if "Direct" in data.get("fund_name", "") else "REGULAR",
                "fund_plan": "Growth" if "Growth" in data.get("fund_name", "") else None,
                "status": fund_quote.get("status"),
                "inception_date": fund_quote.get("inceptionDate"),
                "security_type": fund_quote.get("securityType"),
                "template": fund_quote.get("template"),
                "asset_type": fund_quote.get("assetType"),
                "domicile_country": fund_quote.get("domicileCountryId"),
                "base_currency": fund_quote.get("baseCurrencyId")
            },
            
            "nav_info": {
                "latest_nav": float(data.get("latest_nav", 0)) if data.get("latest_nav") else float(fund_quote.get("nav", 0)),
                "nav_date": data.get("nav_date"),
                "previous_nav": None,
                "current_nav": float(fund_quote.get("nav", 0)),
                "benchmark": fund_quote.get("prospectusBenchmarkName")
            },
            
            "fund_metrics": {
                "minimum_investment": {
                    "lumpsum": fund_quote.get("minimumInitialInvestment"),
                    "lumpsum_max": None,
                    "sip": None,
                    "sip_max": None
                },
                "purchase_rules": {
                    "multiplier": None,
                    "additional_purchase_multiple": None,
                    "cut_off_time": None,
                    "allowed": True
                },
                "redemption_rules": {
                    "min_amount": None,
                    "max_amount": None,
                    "cut_off_time": None
                },
                "fees_and_charges": {
                    "expense_ratio": fund_quote.get("expenseRatio"),
                    "expense_ratio_date": fund_quote.get("expenseRatioDate"),
                    "annual_report_expense_ratio": fund_quote.get("annualReportNetExpenseRatio"),
                    "monthly_expense_ratio": fund_quote.get("monthlyNetExpenseRatio"),
                    "exit_load": None,
                    "exit_load_percent": None,
                    "stamp_duty": None,
                    "load": fund_quote.get("load")
                },
                "other_metrics": {
                    "aum_crores": fund_quote.get("tNAInShareClassCurrency", 0) / 10000000 if fund_quote.get("tNAInShareClassCurrency") else 0,
                    "total_assets": fund_quote.get("tNAInShareClassCurrency"),
                    "lock_in_period": None,
                    "settlement_type": None,
                    "turnover_ratio": fund_quote.get("lastTurnoverRatio"),
                    "yield_12_month": fund_quote.get("yield12Month")
                }
            },
            
            "ratings": {
                "morningstar_rating": fund_quote.get("morningstarRating"),
                "morningstar_rating_date": fund_quote.get("morningstarRatingAsOfDate"),
                "value_research_rating": None,
                "analyst_rating": fund_quote.get("analystRating"),
                "analyst_rating_date": fund_quote.get("analystRatingDate"),
                "medalist_rating": fund_quote.get("medalistRating"),
                "medalist_rating_label": fund_quote.get("medalistRatingLabel"),
                "medalist_rating_date": fund_quote.get("medalistRatingDate"),
                "priority_index": None,
                "risk_code": None,
                "risk_value": None,
                "has_analyst_rating": fund_quote.get("hasAnalystRating"),
                "has_quant_rating": fund_quote.get("hasQuantRating"),
                "morningstar_fee_level": fund_quote.get("morningstarFeeLevel"),
                "morningstar_fee_level_broad": fund_quote.get("morningstarFeeLevelBroad")
            },
            
            "investment_details": {
                "objective": None,
                "style_box": api_data.get("stock_style", {}),
                "sustainability": {}
            },
            
            "transaction_features": {
                "sip": {
                    "allowed": None,
                    "frequency": None,
                    "dates": None,
                    "min_installments": None,
                    "max_installments": None,
                    "min_gap": None,
                    "max_gap": None,
                    "multiplier": None
                },
                "pause_sip": {
                    "allowed": None,
                    "min_installments": None,
                    "max_installments": None,
                    "modification_count": None
                },
                "other_transactions": {
                    "switch_allowed": None,
                    "stp_allowed": None,
                    "swp_allowed": None
                }
            },
            
            "fund_management": self._extract_morningstar_fund_management(people),
            
            "amc_details": {
                "name": data.get("fund_house"),
                "address": None,
                "email": None,
                "contact_number": None,
                "website": None,
                "twitter_handle": None,
                "incorporated_from": None
            },
            
            "performance": {
                "returns": {
                    "default_period": None,
                    "trailing_1_day_return": fund_quote.get("trailing1DayReturn"),
                    "trailing_1_day_return_date": fund_quote.get("trailing1DayReturnAsOfDate"),
                    "periods": {},
                    "annual_returns": {},
                    "percentile_rank": {},
                    "category_changes": {},
                    "comparison_benchmarks": {
                        "benchmark": fund_quote.get("prospectusBenchmarkName"),
                        "regular_fund_returns": None,
                        "fd_returns": None,
                        "saving_returns": None
                    }
                },
                "growth_of_investment": {
                    "as_of_date": api_data.get("performance_graph", {}).get("asOfDate"),
                    "start_date": api_data.get("performance_graph", {}).get("startDate"),
                    "initial_investment": 10000,
                    "current_value": None,
                    "currency": api_data.get("performance_graph", {}).get("baseCurrency"),
                    "data_points": []
                },
                "monthly_returns": [],
                "yearly_returns": []
            },
            
            "nav_history": {
                "data_source": "morningstar",
                "total_records": 0,
                "history": []
            },
            
            "portfolio": {
                "portfolio_date": portfolio.get("portfolioLastestDateFooter"),
                "last_updated": None,
                "master_portfolio_id": portfolio.get("masterPortfolioId"),
                "summary": {
                    "total_holdings": portfolio.get("numberOfHolding"),
                    "equity_holdings": portfolio.get("numberOfEquityHolding"),
                    "bond_holdings": portfolio.get("numberOfBondHolding"),
                    "other_holdings": portfolio.get("numberOfOtherHolding"),
                    "short_holdings": portfolio.get("numberOfHoldingShort"),
                    "top_10_weighting": None,
                    "women_directors": portfolio.get("holdingSummary", {}).get("womenDirectors"),
                    "women_executives": portfolio.get("holdingSummary", {}).get("womenExecutives")
                },
                "holdings": self._extract_morningstar_holdings(portfolio)
            },
            
            "asset_allocation": api_data.get("asset_allocation", {}),
            
            "sector_allocation": {
                "portfolio_date": api_data.get("sector", {}).get("EQUITY", {}).get("portfolioDate") if isinstance(api_data.get("sector"), dict) else None,
                "equity": api_data.get("sector", {}).get("EQUITY", {}) if isinstance(api_data.get("sector"), dict) else {},
                "fixed_income": api_data.get("sector", {}).get("FIXEDINCOME", {}) if isinstance(api_data.get("sector"), dict) else {}
            },
            
            "market_cap_analysis": api_data.get("market_cap", {}),
            
            "ownership_zone": api_data.get("ownership_zone", {}),
            
            "stock_style": api_data.get("stock_style", {}),
            
            "financial_metrics": api_data.get("financial_metrics", {}),
            
            "risk_metrics": api_data.get("risk_volatility", {}),
            
            "aum_history": {
                "currency": "INR",
                "unit": "crores",
                "data": []
            },
            
            "morningstar_analysis": api_data.get("morningstar_take", {}),
            
            "metadata": {
                "document_version": self.version,
                "created_at": datetime.now().isoformat(),
                "last_updated": None,
                "data_sources": {
                    "primary": "morningstar",
                    "secondary": None,
                    "nav_source": "morningstar",
                    "portfolio_source": "morningstar"
                },
                "data_quality": {
                    "completeness_score": 0.0,  # Will be calculated after
                    "last_validated": datetime.now().isoformat()[:10],
                    "validation_errors": []
                },
                "api_info": {
                    "cmots_company_code": None,
                    "cmots_class_code": None,
                    "cmots_scheme_code": None
                },
                "user_type": fund_quote.get("userType"),
                "processing_notes": []
            },
            
            "search_metadata": {
                "keywords": self._extract_keywords(data),
                "tags": self._extract_tags(data),
                "is_active": True,
                "is_featured": False,
                "display_priority": 1
            }
        }
        
        # Calculate completeness after dictionary is built
        unified["metadata"]["data_quality"]["completeness_score"] = self._calculate_completeness(unified)
        
        return unified
    
    def transform_dhan(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform Dhan format to unified format"""
        
        # Extract DIRECT plan data from search_data array
        direct_data = {}
        if isinstance(data.get("search_data"), list) and len(data.get("search_data", [])) > 0:
            for item in data.get("search_data", []):
                if "DIRECT" in item:
                    direct_data = item.get("DIRECT", {})
                    break
        
        # Get regular returns
        regular_returns = {}
        if isinstance(data.get("regular_returns"), list) and len(data.get("regular_returns", [])) > 0:
            regular_returns = data.get("regular_returns", [])[0]
        
        unified = {
            "_id": data.get("isin_code"),
            
            "fund_identifier": {
                "isin": data.get("isin_code"),
                "fund_code": direct_data.get("dmfm_fund_code"),
                "sec_id": None,
                "bse_scheme_code": data.get("bse_scheme_code"),
                "cmots_scheme_code": data.get("cmots_scheme_code"),
                "rta_code": direct_data.get("dmfm_rta_code"),
                "ticker": None,
                "slug": None,
                "seo_symbol": direct_data.get("dmfm_seo_symbol")
            },
            
            "fund_basic_info": {
                "fund_name": data.get("scheme_name"),
                "fund_name_short": direct_data.get("dmfm_custom_scheme_name"),
                "fund_house": direct_data.get("dmfm_amc_name"),
                "category": direct_data.get("dmfm_category_name"),
                "category_name": None,
                "subcategory": direct_data.get("dmfm_sub_category_name"),
                "scheme_type": direct_data.get("dmfm_scheme_type"),
                "scheme_plan": "DIRECT",
                "fund_plan": "Growth" if "Growth" in data.get("scheme_name", "") else None,
                "status": None,
                "inception_date": direct_data.get("dmfm_inception_date"),
                "security_type": None,
                "template": None,
                "asset_type": None,
                "domicile_country": "IND",
                "base_currency": "INR"
            },
            
            "nav_info": {
                "latest_nav": float(direct_data.get("dmfm_latest_nav_value", 0)),
                "nav_date": direct_data.get("dmfm_latest_nav_date"),
                "previous_nav": 0.0,
                "current_nav": float(direct_data.get("dmfm_latest_nav_value", 0)),
                "benchmark": direct_data.get("dmfm_benchmark")
            },
            
            "fund_metrics": {
                "minimum_investment": {
                    "lumpsum": float(direct_data.get("dmfm_lumsum_minimum_amt", 0)),
                    "lumpsum_max": float(direct_data.get("dmfm_lumsum_maximum_amt", 0)) if direct_data.get("dmfm_lumsum_maximum_amt") else None,
                    "sip": float(direct_data.get("dmfm_sip_min_amt_m", 0)),
                    "sip_max": float(direct_data.get("dmfm_sip_max_amt_m", 0)) if direct_data.get("dmfm_sip_max_amt_m") else None
                },
                "purchase_rules": {
                    "multiplier": float(direct_data.get("dmfm_sip_multiplier_m", 0)) if direct_data.get("dmfm_sip_multiplier_m") else None,
                    "additional_purchase_multiple": float(direct_data.get("dmfm_additional_purchase_amt_multiple", 0)) if direct_data.get("dmfm_additional_purchase_amt_multiple") else None,
                    "cut_off_time": direct_data.get("dmfm_purchase_cut_off_time"),
                    "allowed": True
                },
                "redemption_rules": {
                    "min_amount": float(direct_data.get("dmfm_min_redemption_amt", 0)) if direct_data.get("dmfm_min_redemption_amt") else None,
                    "max_amount": float(direct_data.get("dmfm_max_redemption_amt", 0)) if direct_data.get("dmfm_max_redemption_amt") else None,
                    "cut_off_time": direct_data.get("dmfm_redemption_cut_off_time")
                },
                "fees_and_charges": {
                    "expense_ratio": float(direct_data.get("dmfm_expense_ratio", 0)) if direct_data.get("dmfm_expense_ratio") else None,
                    "expense_ratio_date": None,
                    "annual_report_expense_ratio": None,
                    "monthly_expense_ratio": None,
                    "exit_load": direct_data.get("dmfm_exit_load"),
                    "exit_load_percent": float(direct_data.get("dmfm_exit_load_in_percent", 0)) if direct_data.get("dmfm_exit_load_in_percent") else None,
                    "stamp_duty": float(direct_data.get("dmfm_stamp_duty", 0)) if direct_data.get("dmfm_stamp_duty") else None,
                    "load": None
                },
                "other_metrics": {
                    "aum_crores": float(direct_data.get("dmfm_aum_value", 0)) if direct_data.get("dmfm_aum_value") else None,
                    "total_assets": float(direct_data.get("dmfm_aum_value", 0)) * 10000000 if direct_data.get("dmfm_aum_value") else 0,
                    "lock_in_period": float(direct_data.get("dmfm_lock_in_period", 0)) if direct_data.get("dmfm_lock_in_period") else None,
                    "settlement_type": direct_data.get("dmfm_settlement_type"),
                    "turnover_ratio": None,
                    "yield_12_month": None
                }
            },
            
            "ratings": {
                "morningstar_rating": direct_data.get("dmfm_ms_rating"),
                "morningstar_rating_date": None,
                "value_research_rating": direct_data.get("dmfm_vr_rating"),
                "analyst_rating": None,
                "analyst_rating_date": None,
                "medalist_rating": None,
                "medalist_rating_label": None,
                "medalist_rating_date": None,
                "priority_index": float(direct_data.get("dmfm_priority_index", 0)) if direct_data.get("dmfm_priority_index") else None,
                "risk_code": direct_data.get("dmfm_risk_code"),
                "risk_value": direct_data.get("dmfm_risk_value"),
                "has_analyst_rating": False,
                "has_quant_rating": False,
                "morningstar_fee_level": None,
                "morningstar_fee_level_broad": None
            },
            
            "investment_details": {
                "objective": direct_data.get("dmfm_investment_objective"),
                "style_box": {},
                "sustainability": {}
            },
            
            "transaction_features": {
                "sip": {
                    "allowed": direct_data.get("dmfm_sip_flag") == "Y",
                    "frequency": direct_data.get("dmfm_sip_frequency"),
                    "dates": direct_data.get("dmfm_sip_dates"),
                    "min_installments": int(direct_data.get("dmfm_sip_min_instlmnt_m", 0)) if direct_data.get("dmfm_sip_min_instlmnt_m") else None,
                    "max_installments": int(direct_data.get("dmfm_sip_max_instlmnt_m", 0)) if direct_data.get("dmfm_sip_max_instlmnt_m") else None,
                    "min_gap": int(direct_data.get("dmfm_sip_min_gap_m", 0)) if direct_data.get("dmfm_sip_min_gap_m") else None,
                    "max_gap": int(direct_data.get("dmfm_sip_max_gap_m", 0)) if direct_data.get("dmfm_sip_max_gap_m") else None,
                    "multiplier": float(direct_data.get("dmfm_sip_multiplier_m", 0)) if direct_data.get("dmfm_sip_multiplier_m") else None
                },
                "pause_sip": {
                    "allowed": direct_data.get("dmfm_pause_sip_m_flag") == "Y",
                    "min_installments": int(direct_data.get("dmfm_pause_min_instlmnt_m", 0)) if direct_data.get("dmfm_pause_min_instlmnt_m") else None,
                    "max_installments": int(direct_data.get("dmfm_pause_max_instlmnt_m", 0)) if direct_data.get("dmfm_pause_max_instlmnt_m") else None,
                    "modification_count": int(direct_data.get("dmfm_pause_modification_count", 0)) if direct_data.get("dmfm_pause_modification_count") else None
                },
                "other_transactions": {
                    "switch_allowed": direct_data.get("dmfm_switch_flag") == "Y",
                    "stp_allowed": direct_data.get("dmfm_stp_flag") == "Y",
                    "swp_allowed": direct_data.get("dmfm_swp_flag") == "Y"
                }
            },
            
            "fund_management": self._extract_dhan_fund_management(direct_data),
            
            "amc_details": {
                "name": direct_data.get("dmfm_amc_name"),
                "address": direct_data.get("dmfm_amc_address"),
                "email": direct_data.get("dmfm_amc_email"),
                "contact_number": direct_data.get("dmfm_amc_contact_number"),
                "website": direct_data.get("dmfm_amc_website"),
                "twitter_handle": direct_data.get("dmfm_amc_twitter_handle"),
                "incorporated_from": direct_data.get("dmfm_amc_incorporated_from")
            },
            
            "performance": {
                "returns": {
                    "default_period": None,
                    "trailing_1_day_return": None,
                    "trailing_1_day_return_date": None,
                    "periods": self._extract_dhan_returns(regular_returns),
                    "annual_returns": {},
                    "percentile_rank": {},
                    "category_changes": {},
                    "comparison_benchmarks": {
                        "benchmark": direct_data.get("dmfm_benchmark"),
                        "regular_fund_returns": direct_data.get("dmfm_regular_fund_returns"),
                        "fd_returns": direct_data.get("dmfm_fd_returns"),
                        "saving_returns": direct_data.get("dmfm_saving_returns")
                    }
                },
                "growth_of_investment": {
                    "as_of_date": None,
                    "start_date": None,
                    "initial_investment": 10000,
                    "current_value": None,
                    "currency": "INR",
                    "data_points": []
                },
                "monthly_returns": self._convert_monthly_returns(data.get("monthly_returns", [])),
                "yearly_returns": self._convert_yearly_returns(data.get("yearly_returns", []))
            },
            
            "nav_history": {
                "data_source": "dhan",
                "total_records": len(data.get("chart", [])),
                "history": self._convert_chart_to_nav_history(data.get("chart", []))
            },
            
            "portfolio": {
                "portfolio_date": None,
                "last_updated": None,
                "master_portfolio_id": None,
                "summary": {
                    "total_holdings": len(data.get("sector_allocation", [])) if isinstance(data.get("sector_allocation"), list) else 0,
                    "equity_holdings": len(data.get("sector_allocation", [])) if isinstance(data.get("sector_allocation"), list) else None,
                    "bond_holdings": 0,
                    "other_holdings": None,
                    "short_holdings": None,
                    "top_10_weighting": None,
                    "women_directors": None,
                    "women_executives": None
                },
                "holdings": self._convert_sector_allocation_to_holdings(data.get("sector_allocation", []))
            },
            
            "asset_allocation": self._extract_dhan_asset_allocation(data.get("asset_data", [])),
            
            "sector_allocation": {
                "portfolio_date": None,
                "equity": {
                    "total_holdings": len(data.get("sector_allocation", [])) if isinstance(data.get("sector_allocation"), list) else None,
                    "total_weighting": None,
                    "number_of_sectors": None,
                    "fund": {},
                    "category": {},
                    "sectors_detailed": []
                },
                "fixed_income": {
                    "fund": {},
                    "category": {}
                }
            },
            
            "market_cap_analysis": {},
            
            "ownership_zone": {},
            
            "stock_style": {},
            
            "financial_metrics": {},
            
            "risk_metrics": {},
            
            "aum_history": {
                "currency": "INR",
                "unit": "crores",
                "data": self._convert_aum_history(data.get("aum_details", []))
            },
            
            "morningstar_analysis": {},
            
            "metadata": {
                "document_version": self.version,
                "created_at": datetime.now().isoformat(),
                "last_updated": None,
                "data_sources": {
                    "primary": "dhan",
                    "secondary": None,
                    "nav_source": "dhan",
                    "portfolio_source": "dhan"
                },
                "data_quality": {
                    "completeness_score": 0.0,  # Will be calculated after
                    "last_validated": datetime.now().isoformat()[:10],
                    "validation_errors": []
                },
                "api_info": {
                    "cmots_company_code": direct_data.get("dmfm_cmots_company_code"),
                    "cmots_class_code": direct_data.get("dmfm_cmots_class_code"),
                    "cmots_scheme_code": data.get("cmots_scheme_code")
                },
                "user_type": None,
                "processing_notes": []
            },
            
            "search_metadata": {
                "keywords": self._extract_keywords(data),
                "tags": self._extract_tags(data),
                "is_active": True,
                "is_featured": False,
                "display_priority": 1
            }
        }
        
        # Calculate completeness after dictionary is built
        unified["metadata"]["data_quality"]["completeness_score"] = self._calculate_completeness(unified)
        
        return unified

    # ─────────────────────────────────────────────────
    # Fund management helpers
    # ─────────────────────────────────────────────────

    @staticmethod
    def _format_manager_name(given: str = None, middle: str = None, family: str = None) -> str:
        """Build full name from given + middle + family, skipping None parts."""
        parts = [p.strip() for p in (given, middle, family) if p and p.strip()]
        return " ".join(parts) if parts else None

    def _format_manager_list(self, manager_list: List[Dict]) -> List[Dict]:
        """Add a computed 'full_name' field to each manager dict."""
        if not isinstance(manager_list, list):
            return manager_list
        for mgr in manager_list:
            if isinstance(mgr, dict) and "full_name" not in mgr:
                mgr["full_name"] = self._format_manager_name(
                    mgr.get("givenName"),
                    mgr.get("middleName"),
                    mgr.get("familyName"),
                )
        return manager_list

    def _extract_morningstar_fund_management(self, people: Dict) -> Dict:
        """Build fund_management from Morningstar people API data."""
        if not people or not isinstance(people, dict):
            return {
                "fund_manager": {"name": None, "qualification": None,
                                 "experience": None, "start_date": None},
                "managers_team": {},
            }

        current_list = people.get("currentManagerList", [])
        past_list = people.get("pastManagerList", [])
        self._format_manager_list(current_list)
        self._format_manager_list(past_list)

        fm = {"name": None, "qualification": None, "experience": None, "start_date": None}
        if current_list and isinstance(current_list[0], dict):
            first = current_list[0]
            fm["name"] = first.get("full_name") or self._format_manager_name(
                first.get("givenName"), first.get("middleName"), first.get("familyName")
            )
            fm["start_date"] = first.get("startDate")

        return {
            "fund_manager": fm,
            "managers_team": people,
        }

    def _extract_dhan_fund_management(self, direct_data: Dict) -> Dict:
        """Build fund_management from Dhan's pipe-delimited manager fields."""
        fm = {"name": None, "qualification": None, "experience": None, "start_date": None}
        managers_team = {}

        raw_names = direct_data.get("dmfm_fund_manager", "") or ""
        raw_quals = direct_data.get("dmfm_fund_manager_qualification", "") or ""
        raw_exps = direct_data.get("dmfm_fund_manager_experience", "") or ""

        names = [n.strip() for n in raw_names.split("|") if n.strip() and n.strip() != "NA"]
        quals = [q.strip() for q in raw_quals.split("|") if q.strip()]
        exps = [e.strip() for e in raw_exps.split("|") if e.strip()]

        if names:
            fm["name"] = names[0]
            fm["qualification"] = quals[0] if quals else None
            fm["experience"] = exps[0] if exps else None

            current_list = []
            for i, name in enumerate(names):
                current_list.append({
                    "full_name": name,
                    "givenName": name.split()[0] if name else None,
                    "familyName": name.split()[-1] if name and len(name.split()) > 1 else None,
                    "qualification": quals[i] if i < len(quals) else None,
                    "experience": exps[i] if i < len(exps) else None,
                    "startDate": None,
                    "endDate": None,
                })
            managers_team = {
                "managerCount": len(names),
                "currentManagerList": current_list,
                "pastManagerList": [],
            }

        return {
            "fund_manager": fm,
            "managers_team": managers_team,
        }
    
    def _extract_morningstar_holdings(self, portfolio: Dict) -> List[Dict]:
        """Extract and format holdings from Morningstar portfolio"""
        holdings = []
        equity_page = portfolio.get("equityHoldingPage", {})
        
        if isinstance(equity_page.get("holdingList"), list):
            for holding in equity_page.get("holdingList", []):
                holdings.append({
"securityName": holding.get("securityName"),
                    "isin": holding.get("isin"),
                    "ticker": holding.get("ticker"),
                    "weighting": holding.get("weighting"),
                    "sector": holding.get("globalSector"),
                    "country": holding.get("country")
                })
        
        return holdings
    
    def _extract_dhan_returns(self, regular_returns: Dict) -> Dict:
        """Extract returns from Dhan regular_returns"""
        return {
            "1_day": regular_returns.get("dmfm_scheme_1_day_return"),
            "1_week": regular_returns.get("dmfm_scheme_1_week_return"),
            "1_month": regular_returns.get("dmfm_scheme_1_month_return"),
            "3_month": regular_returns.get("dmfm_scheme_3_month_return"),
            "6_month": regular_returns.get("dmfm_scheme_6_month_return"),
            "1_year": regular_returns.get("dmfm_scheme_1_year_return"),
            "3_year": regular_returns.get("dmfm_scheme_3_year_return"),
            "5_year": regular_returns.get("dmfm_scheme_5_year_return"),
            "max": regular_returns.get("dmfm_scheme_max_return")
        }
    
    def _convert_chart_to_nav_history(self, chart: List) -> List[Dict]:
        """Convert chart data to NAV history"""
        history = []
        if isinstance(chart, list) and len(chart) > 0:
            chart_data = chart[0] if len(chart) > 0 else {}
            # Dhan chart uses 'd' for dates and 'n' for NAV values
            dates = chart_data.get("d", []) or chart_data.get("open_navdate", [])
            nav_values = chart_data.get("n", []) or chart_data.get("nav", [])
            
            for i in range(min(len(dates), len(nav_values))):
                history.append({
                    "date": dates[i],
                    "nav": float(nav_values[i]) if nav_values[i] else 0.0
                })
        
        return history
    
    def _convert_sector_allocation_to_holdings(self, sector_allocation: List) -> List[Dict]:
        """Convert sector allocation array to holdings list"""
        holdings = []
        
        if isinstance(sector_allocation, list):
            for holding in sector_allocation:
                holdings.append({
                    "securityName": holding.get("pmd_name"),
                    "isin": holding.get("pmd_isin"),
                    "ticker": holding.get("pmd_ticker"),
                    "weighting": float(holding.get("pmd_weighting", 0)),
                    "sector": holding.get("pmd_sector") or holding.get("pmd_globalsector"),
                    "marketValue": float(holding.get("pmd_marketvalue", 0)),
                    "numberOfShares": float(holding.get("pmd_numberofshare", 0)),
                    "portfolioDate": holding.get("pmd_portfolio_date"),
                    "country": holding.get("pmd_country")
                })
        
        return holdings
    
    def _extract_dhan_asset_allocation(self, asset_data: List) -> Dict:
        """Extract asset allocation from Dhan asset_data array"""
        allocation = {
            "portfolio_date": None,
            "global": {
                "equity": {"net": 0.0, "long": 0.0, "short": 0.0},
                "fixed_income": {"net": 0.0, "long": 0.0, "short": 0.0},
                "bond": {"net": 0.0},
                "cash": {"net": 0.0, "long": 0.0, "short": 0.0},
                "convertible": {"net": 0.0, "long": 0.0, "short": 0.0},
                "preferred": {"net": 0.0, "long": 0.0, "short": 0.0},
                "other": {"net": 0.0, "long": 0.0, "short": 0.0}
            },
            "category_average": {}
        }
        
        if isinstance(asset_data, list) and len(asset_data) > 0:
            asset_item = asset_data[0]
            equity = float(asset_item.get("dmfm_scheme_equity_percent", 0))
            debt = float(asset_item.get("dmfm_scheme_debt_percent", 0))
            cash = float(asset_item.get("dmfm_scheme_cash_percent", 0))
            other = float(asset_item.get("dmfm_scheme_other_percent", 0))
            
            allocation["portfolio_date"] = asset_item.get("dmfm_asset_date")
            allocation["global"]["equity"]["net"] = equity
            allocation["global"]["equity"]["long"] = equity
            allocation["global"]["fixed_income"]["net"] = debt
            allocation["global"]["fixed_income"]["long"] = debt
            allocation["global"]["bond"]["net"] = debt
            allocation["global"]["cash"]["net"] = cash
            allocation["global"]["cash"]["long"] = cash
            allocation["global"]["other"]["net"] = other
            allocation["global"]["other"]["long"] = other
        
        return allocation
    
    def _convert_aum_history(self, aum_details: List) -> List[Dict]:
        """Convert AUM details to history format"""
        history = []
        
        if isinstance(aum_details, list):
            for item in aum_details:
                history.append({
                    "date": item.get("aum_date"),
                    "aum_crores": float(item.get("totnav", 0))
                })
        
        return history
    
    def _convert_performance_returns(self, perf_data: Dict) -> Dict:
        """Convert Morningstar performance returns format"""
        # Implementation for converting returns data
        return {}
    
    def _convert_monthly_returns(self, monthly_data: List) -> List:
        """Convert monthly returns format"""
        converted = []
        for item in monthly_data:
            for month, returns in item.items():
                converted.append({
                    "month": month,
                    "returns": returns
                })
        return converted
    
    def _convert_yearly_returns(self, yearly_data: List) -> List:
        """Convert yearly returns format"""
        converted = []
        for item in yearly_data:
            for year, returns in item.items():
                converted.append({
                    "year": year,
                    "returns": returns
                })
        return converted
    
    def _calculate_completeness(self, data: Dict) -> float:
        """Calculate data completeness score"""
        # Simple implementation - count non-null fields
        total_fields = 0
        filled_fields = 0
        
        def count_fields(obj):
            nonlocal total_fields, filled_fields
            if isinstance(obj, dict):
                for value in obj.values():
                    total_fields += 1
                    if value is not None and value != "" and value != []:
                        filled_fields += 1
                    if isinstance(value, (dict, list)):
                        count_fields(value)
            elif isinstance(obj, list):
                for item in obj:
                    count_fields(item)
        
        count_fields(data)
        return round((filled_fields / total_fields * 100), 2) if total_fields > 0 else 0.0
    
    def _extract_keywords(self, data: Dict) -> List[str]:
        """Extract keywords for search"""
        keywords = []
        
        # Extract from fund name
        fund_name = data.get("fund_basic_info", {}).get("fund_name", "")
        if fund_name:
            keywords.extend([word.lower() for word in fund_name.split() if len(word) > 3])
        
        # Extract category
        category = data.get("fund_basic_info", {}).get("category")
        if category:
            keywords.append(category.lower())
        
        subcategory = data.get("fund_basic_info", {}).get("subcategory")
        if subcategory:
            keywords.append(subcategory.lower())
        
        return list(set(keywords))
    
    def _extract_tags(self, data: Dict) -> List[str]:
        """Extract tags for classification"""
        tags = []
        
        # Add risk tag
        risk_value = data.get("ratings", {}).get("risk_value")
        if risk_value:
            tags.append(f"{risk_value.lower()}-risk")
        
        # Add category tag
        category = data.get("fund_basic_info", {}).get("category")
        if category:
            tags.append(f"{category.lower()}-fund")
        
        # Add plan type
        scheme_plan = data.get("fund_basic_info", {}).get("scheme_plan")
        if scheme_plan:
            tags.append(scheme_plan.lower())
        
        return tags


def transform_fund_file(input_file: str, output_file: str, source_type: str):
    """
    Transform a fund JSON file to unified format
    
    Args:
        input_file: Path to input JSON file
        output_file: Path to output JSON file
        source_type: 'morningstar' or 'dhan'
    """
    
    # Read input file
    with open(input_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    # Transform based on source type
    transformer = UnifiedFundTransformer()
    
    if source_type.lower() == 'morningstar':
        unified_data = transformer.transform_morningstar(data)
    elif source_type.lower() == 'dhan':
        unified_data = transformer.transform_dhan(data)
    else:
        raise ValueError(f"Unknown source type: {source_type}")
    
    # Write output file
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(unified_data, f, indent=2, ensure_ascii=False)
    
    print(f"✓ Transformation complete!")
    print(f"  Source: {source_type}")
    print(f"  Input: {input_file}")
    print(f"  Output: {output_file}")
    print(f"  Completeness: {unified_data['metadata']['data_quality']['completeness_score']}%")


if __name__ == "__main__":
    # Example usage
    
    # Transform Dhan file
    transform_fund_file(
        input_file=r"F:\Shubham\all_project_files\MF_PARSER\mf_api_site\dhan_mutul_fund\data\funds\HSBC_VALUE_FUND_DIRECT_PLAN_GROWTH.json",
        output_file=r"F:\Shubham\all_project_files\MF_PARSER\mf_api_site\unified_hsbc_dhan.json",
        source_type="dhan"
    )
    
    # Transform Morningstar file
    transform_fund_file(
        input_file=r"F:\Shubham\all_project_files\MF_PARSER\mf_api_site\morning star\output\funds\HSBC_Value_Fund_Direct_Plan_Growth_Option.json",
        output_file=r"F:\Shubham\all_project_files\MF_PARSER\mf_api_site\unified_hsbc_morningstar.json",
        source_type="morningstar"
    )
