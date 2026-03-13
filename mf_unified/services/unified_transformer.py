"""
Unified Fund Data Transformer — converts raw Dhan and Morningstar API
responses into the centralized MongoDB-ready unified schema.

Used by the merged pipeline to transform raw data before merging.
"""

from datetime import datetime
from typing import Dict, Any, List


class UnifiedFundTransformer:
    """Transform fund data from different sources into unified format."""

    def __init__(self):
        self.version = "1.0"

    # ─────────────────────────────────────────────────
    # Morningstar → Unified
    # ─────────────────────────────────────────────────

    def transform_morningstar(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform raw Morningstar API data to unified schema."""
        api_data = data.get("api_data", {})
        fund_quote = api_data.get("fund_quote", {})
        portfolio = api_data.get("portfolio_holdings", {})
        people = api_data.get("people", {})
        isin = fund_quote.get("isin")
        fund_name = data.get("fund_name") or fund_quote.get("investmentName")

        unified = {
            "_id": isin or data.get("sec_id") or fund_quote.get("secId"),
            "isin": isin,
            "name": fund_name,

            "fund_identifier": {
                "isin": isin,
                "fund_code": data.get("fund_code"),
                "sec_id": data.get("sec_id"),
                "bse_scheme_code": None,
                "cmots_scheme_code": None,
                "rta_code": None,
                "ticker": fund_quote.get("ticker"),
                "slug": data.get("slug"),
                "seo_symbol": None,
            },

            "fund_basic_info": {
                "fund_name": fund_name,
                "fund_name_short": None,
                "fund_house": data.get("fund_house"),
                "category": data.get("category"),
                "category_name": fund_quote.get("categoryName"),
                "subcategory": None,
                "scheme_type": None,
                "scheme_plan": "DIRECT" if "Direct" in data.get("fund_name", "") else "REGULAR",
                "fund_plan": "Growth" if "growth" in data.get("fund_name", "").lower() else None,
                "status": fund_quote.get("status"),
                "inception_date": fund_quote.get("inceptionDate"),
                "security_type": fund_quote.get("securityType"),
                "template": fund_quote.get("template"),
                "asset_type": fund_quote.get("assetType"),
                "domicile_country": fund_quote.get("domicileCountryId"),
                "base_currency": fund_quote.get("baseCurrencyId"),
            },

            "nav_info": {
                "latest_nav": float(data.get("latest_nav") or fund_quote.get("nav", 0) or 0),
                "nav_date": data.get("nav_date"),
                "previous_nav": None,
                "current_nav": float(fund_quote.get("nav", 0) or 0),
                "benchmark": fund_quote.get("prospectusBenchmarkName"),
            },

            "fund_metrics": {
                "minimum_investment": {
                    "lumpsum": fund_quote.get("minimumInitialInvestment"),
                    "lumpsum_max": None,
                    "sip": None,
                    "sip_max": None,
                },
                "purchase_rules": {
                    "multiplier": None,
                    "additional_purchase_multiple": None,
                    "cut_off_time": None,
                    "allowed": True,
                },
                "redemption_rules": {
                    "min_amount": None,
                    "max_amount": None,
                    "cut_off_time": None,
                },
                "fees_and_charges": {
                    "expense_ratio": fund_quote.get("expenseRatio"),
                    "expense_ratio_date": fund_quote.get("expenseRatioDate"),
                    "annual_report_expense_ratio": fund_quote.get("annualReportNetExpenseRatio"),
                    "monthly_expense_ratio": fund_quote.get("monthlyNetExpenseRatio"),
                    "exit_load": None,
                    "exit_load_percent": None,
                    "stamp_duty": None,
                    "load": fund_quote.get("load"),
                },
                "other_metrics": {
                    "aum_crores": fund_quote.get("tNAInShareClassCurrency", 0) / 10000000 if fund_quote.get("tNAInShareClassCurrency") else 0,
                    "total_assets": fund_quote.get("tNAInShareClassCurrency"),
                    "lock_in_period": None,
                    "settlement_type": None,
                    "turnover_ratio": fund_quote.get("lastTurnoverRatio"),
                    "yield_12_month": fund_quote.get("yield12Month"),
                },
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
                "morningstar_fee_level_broad": fund_quote.get("morningstarFeeLevelBroad"),
            },

            "investment_details": {
                "objective": None,
                "style_box": api_data.get("stock_style", {}),
                "sustainability": {},
            },

            "transaction_features": {
                "sip": {"allowed": None, "frequency": None, "dates": None,
                        "min_installments": None, "max_installments": None,
                        "min_gap": None, "max_gap": None, "multiplier": None},
                "pause_sip": {"allowed": None, "min_installments": None,
                              "max_installments": None, "modification_count": None},
                "other_transactions": {"switch_allowed": None,
                                       "stp_allowed": None, "swp_allowed": None},
            },

            "fund_management": self._extract_morningstar_fund_management(people),

            "amc_details": {
                "name": data.get("fund_house"),
                "address": None, "email": None, "contact_number": None,
                "website": None, "twitter_handle": None, "incorporated_from": None,
            },

            "performance": self._extract_morningstar_performance(api_data, fund_quote),

            "nav_history": {
                "data_source": "morningstar",
                "total_records": 0,
                "history": [],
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
                    "women_executives": portfolio.get("holdingSummary", {}).get("womenExecutives"),
                },
                "holdings": self._extract_morningstar_holdings(portfolio),
            },

            "asset_allocation": api_data.get("asset_allocation", {}),

            "sector_allocation": {
                "portfolio_date": api_data.get("sector", {}).get("EQUITY", {}).get("portfolioDate") if isinstance(api_data.get("sector"), dict) else None,
                "equity": api_data.get("sector", {}).get("EQUITY", {}) if isinstance(api_data.get("sector"), dict) else {},
                "fixed_income": api_data.get("sector", {}).get("FIXEDINCOME", {}) if isinstance(api_data.get("sector"), dict) else {},
            },

            "market_cap_analysis": api_data.get("market_cap", {}),
            "ownership_zone": api_data.get("ownership_zone", {}),
            "stock_style": api_data.get("stock_style", {}),
            "financial_metrics": api_data.get("financial_metrics", {}),
            "risk_metrics": api_data.get("risk_volatility", {}),

            "aum_history": {"currency": "INR", "unit": "crores", "data": []},
            "morningstar_analysis": api_data.get("morningstar_take", {}),

            "metadata": {
                "document_version": self.version,
                "created_at": datetime.now().isoformat(),
                "last_updated": None,
                "data_sources": {
                    "primary": "morningstar",
                    "secondary": None,
                    "nav_source": "morningstar",
                    "portfolio_source": "morningstar",
                },
                "data_quality": {
                    "completeness_score": 0.0,
                    "last_validated": datetime.now().isoformat()[:10],
                    "validation_errors": [],
                },
                "api_info": {
                    "cmots_company_code": None,
                    "cmots_class_code": None,
                    "cmots_scheme_code": None,
                },
                "user_type": fund_quote.get("userType"),
                "processing_notes": [],
            },

            "search_metadata": {
                "keywords": [],
                "tags": [],
                "is_active": True,
                "is_featured": False,
                "display_priority": 1,
            },
        }

        unified["metadata"]["data_quality"]["completeness_score"] = self._calculate_completeness(unified)
        return unified

    # ─────────────────────────────────────────────────
    # Dhan → Unified
    # ─────────────────────────────────────────────────

    def transform_dhan(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Transform raw Dhan API data to unified schema."""
        # Extract DIRECT plan data
        direct_data = {}
        if isinstance(data.get("search_data"), list):
            for item in data.get("search_data", []):
                if isinstance(item, dict) and "DIRECT" in item:
                    direct_data = item.get("DIRECT", {})
                    break

        # Regular returns
        regular_returns = {}
        if isinstance(data.get("regular_returns"), list) and data.get("regular_returns"):
            regular_returns = data["regular_returns"][0]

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
                "seo_symbol": direct_data.get("dmfm_seo_symbol"),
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
                "fund_plan": "Growth" if "growth" in data.get("scheme_name", "").lower() else None,
                "status": None,
                "inception_date": direct_data.get("dmfm_inception_date"),
                "security_type": None,
                "template": None,
                "asset_type": None,
                "domicile_country": "IND",
                "base_currency": "INR",
            },

            "nav_info": {
                "latest_nav": float(direct_data.get("dmfm_latest_nav_value", 0) or 0),
                "nav_date": direct_data.get("dmfm_latest_nav_date"),
                "previous_nav": 0.0,
                "current_nav": float(direct_data.get("dmfm_latest_nav_value", 0) or 0),
                "benchmark": direct_data.get("dmfm_benchmark"),
            },

            "fund_metrics": {
                "minimum_investment": {
                    "lumpsum": float(direct_data.get("dmfm_lumsum_minimum_amt", 0) or 0),
                    "lumpsum_max": float(direct_data.get("dmfm_lumsum_maximum_amt", 0) or 0) or None,
                    "sip": float(direct_data.get("dmfm_sip_min_amt_m", 0) or 0),
                    "sip_max": float(direct_data.get("dmfm_sip_max_amt_m", 0) or 0) or None,
                },
                "purchase_rules": {
                    "multiplier": float(direct_data.get("dmfm_sip_multiplier_m", 0) or 0) or None,
                    "additional_purchase_multiple": float(direct_data.get("dmfm_additional_purchase_amt_multiple", 0) or 0) or None,
                    "cut_off_time": direct_data.get("dmfm_purchase_cut_off_time"),
                    "allowed": True,
                },
                "redemption_rules": {
                    "min_amount": float(direct_data.get("dmfm_min_redemption_amt", 0) or 0) or None,
                    "max_amount": float(direct_data.get("dmfm_max_redemption_amt", 0) or 0) or None,
                    "cut_off_time": direct_data.get("dmfm_redemption_cut_off_time"),
                },
                "fees_and_charges": {
                    "expense_ratio": float(direct_data.get("dmfm_expense_ratio", 0) or 0) or None,
                    "expense_ratio_date": None,
                    "annual_report_expense_ratio": None,
                    "monthly_expense_ratio": None,
                    "exit_load": direct_data.get("dmfm_exit_load"),
                    "exit_load_percent": float(direct_data.get("dmfm_exit_load_in_percent", 0) or 0) or None,
                    "stamp_duty": float(direct_data.get("dmfm_stamp_duty", 0) or 0) or None,
                    "load": None,
                },
                "other_metrics": {
                    "aum_crores": float(direct_data.get("dmfm_aum_value", 0) or 0) or None,
                    "total_assets": float(direct_data.get("dmfm_aum_value", 0) or 0) * 10000000 if direct_data.get("dmfm_aum_value") else 0,
                    "lock_in_period": float(direct_data.get("dmfm_lock_in_period", 0) or 0) or None,
                    "settlement_type": direct_data.get("dmfm_settlement_type"),
                    "turnover_ratio": None,
                    "yield_12_month": None,
                },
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
                "priority_index": float(direct_data.get("dmfm_priority_index", 0) or 0) or None,
                "risk_code": direct_data.get("dmfm_risk_code"),
                "risk_value": direct_data.get("dmfm_risk_value"),
                "has_analyst_rating": False,
                "has_quant_rating": False,
                "morningstar_fee_level": None,
                "morningstar_fee_level_broad": None,
            },

            "investment_details": {
                "objective": direct_data.get("dmfm_investment_objective"),
                "style_box": {},
                "sustainability": {},
            },

            "transaction_features": {
                "sip": {
                    "allowed": direct_data.get("dmfm_sip_flag") == "Y",
                    "frequency": direct_data.get("dmfm_sip_frequency"),
                    "dates": direct_data.get("dmfm_sip_dates"),
                    "min_installments": int(direct_data.get("dmfm_sip_min_instlmnt_m", 0) or 0) or None,
                    "max_installments": int(direct_data.get("dmfm_sip_max_instlmnt_m", 0) or 0) or None,
                    "min_gap": int(direct_data.get("dmfm_sip_min_gap_m", 0) or 0) or None,
                    "max_gap": int(direct_data.get("dmfm_sip_max_gap_m", 0) or 0) or None,
                    "multiplier": float(direct_data.get("dmfm_sip_multiplier_m", 0) or 0) or None,
                },
                "pause_sip": {
                    "allowed": direct_data.get("dmfm_pause_sip_m_flag") == "Y",
                    "min_installments": int(direct_data.get("dmfm_pause_min_instlmnt_m", 0) or 0) or None,
                    "max_installments": int(direct_data.get("dmfm_pause_max_instlmnt_m", 0) or 0) or None,
                    "modification_count": int(direct_data.get("dmfm_pause_modification_count", 0) or 0) or None,
                },
                "other_transactions": {
                    "switch_allowed": direct_data.get("dmfm_switch_flag") == "Y",
                    "stp_allowed": direct_data.get("dmfm_stp_flag") == "Y",
                    "swp_allowed": direct_data.get("dmfm_swp_flag") == "Y",
                },
            },

            "fund_management": self._extract_dhan_fund_management(direct_data),

            "amc_details": {
                "name": direct_data.get("dmfm_amc_name"),
                "address": direct_data.get("dmfm_amc_address"),
                "email": direct_data.get("dmfm_amc_email"),
                "contact_number": direct_data.get("dmfm_amc_contact_number"),
                "website": direct_data.get("dmfm_amc_website"),
                "twitter_handle": direct_data.get("dmfm_amc_twitter_handle"),
                "incorporated_from": direct_data.get("dmfm_amc_incorporated_from"),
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
                    "category_returns": {},
                    "index_returns": {},
                    "fund_number": {},
                    "comparison_benchmarks": {
                        "benchmark": direct_data.get("dmfm_benchmark"),
                        "index_name": None,
                        "category_name": None,
                        "regular_fund_returns": direct_data.get("dmfm_regular_fund_returns"),
                        "fd_returns": direct_data.get("dmfm_fd_returns"),
                        "saving_returns": direct_data.get("dmfm_saving_returns"),
                    },
                    "as_of_date": None,
                },
                "growth_of_investment": {
                    "as_of_date": None, "start_date": None,
                    "initial_investment": 10000, "current_value": None,
                    "currency": "INR", "data_points": [],
                },
                "monthly_returns": self._convert_monthly_returns(data.get("monthly_returns", [])),
                "yearly_returns": self._convert_yearly_returns(data.get("yearly_returns", [])),
            },

            "nav_history": self._build_dhan_nav_history(data.get("chart", [])),

            "portfolio": self._build_dhan_portfolio(data.get("sector_allocation", [])),

            "asset_allocation": self._extract_dhan_asset_allocation(data.get("asset_data", [])),

            "sector_allocation": data.get("sector_allocation", []),

            "market_cap_analysis": {},
            "ownership_zone": {},
            "stock_style": {},
            "financial_metrics": {},
            "risk_metrics": {
                "risk_code": direct_data.get("dmfm_risk_code"),
                "risk_value": direct_data.get("dmfm_risk_value"),
            },

            "aum_history": {
                "currency": "INR",
                "unit": "crores",
                "data": self._convert_aum_history(data.get("aum_details", [])),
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
                    "portfolio_source": "dhan",
                },
                "data_quality": {
                    "completeness_score": 0.0,
                    "last_validated": datetime.now().isoformat()[:10],
                    "validation_errors": [],
                },
                "api_info": {
                    "cmots_company_code": direct_data.get("dmfm_cmots_company_code"),
                    "cmots_class_code": direct_data.get("dmfm_cmots_class_code"),
                    "cmots_scheme_code": data.get("cmots_scheme_code"),
                },
                "user_type": None,
                "processing_notes": [],
            },

            "search_metadata": {
                "keywords": [],
                "tags": [],
                "is_active": True,
                "is_featured": False,
                "display_priority": 1,
            },
        }

        unified["metadata"]["data_quality"]["completeness_score"] = self._calculate_completeness(unified)
        return unified

    # ─────────────────────────────────────────────────
    # Helper methods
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
                "fund_manager": {"name": None, "start_date": None},
                "managers_team": {},
            }

        # Format names in current and past manager lists
        current_list = people.get("currentManagerList", [])
        past_list = people.get("pastManagerList", [])
        self._format_manager_list(current_list)
        self._format_manager_list(past_list)

        # Populate fund_manager from first current manager (name + start_date only)
        fm = {"name": None, "start_date": None}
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
        """Build fund_management from Dhan's pipe-delimited manager fields.
        fund_manager only has name + start_date (no qualification/experience)."""
        fm = {"name": None, "start_date": None}
        managers_team = {}

        raw_names = direct_data.get("dmfm_fund_manager", "") or ""

        names = [n.strip() for n in raw_names.split("|") if n.strip() and n.strip() != "NA"]

        if names:
            fm["name"] = names[0]

            # Build a simple manager list (Dhan doesn't provide start/end dates per manager)
            current_list = []
            for i, name in enumerate(names):
                current_list.append({
                    "full_name": name,
                    "givenName": name.split()[0] if name else None,
                    "familyName": name.split()[-1] if name and len(name.split()) > 1 else None,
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

    def _extract_morningstar_performance(self, api_data: Dict, fund_quote: Dict) -> Dict:
        """Extract full performance data from MS performance_table + performance_graph APIs."""
        perf_table = api_data.get("performance_table", {})
        perf_graph = api_data.get("performance_graph", {})

        # ── Extract annual_returns, percentile_rank, category_changes from performance_table ──
        annual_returns = {}
        percentile_rank = {}
        category_changes = {}
        category_returns = {}
        index_returns = {}
        fund_number = {}

        table = perf_table.get("table", {})
        column_defs = table.get("columnDefs", [])
        growth_data = table.get("growth10KReturnData", [])

        for entry in growth_data:
            label = entry.get("label", "")
            datum = entry.get("datum", [])
            mapped = {}
            for i, col in enumerate(column_defs):
                if i < len(datum) and datum[i] is not None:
                    mapped[col] = datum[i]

            if label == "fund":
                annual_returns = mapped
            elif label == "percentileRank":
                percentile_rank = mapped
            elif label == "categoryName":
                category_changes = mapped
            elif label == "category":
                category_returns = mapped
            elif label == "index":
                index_returns = mapped
            elif label == "fundNumber":
                fund_number = mapped

        # ── Extract growth_of_investment from performance_graph ──
        graph_data = perf_graph.get("graphData", {})
        fund_series = graph_data.get("fund", [])
        index_series = graph_data.get("index", [])
        category_series = graph_data.get("category", [])

        data_points = []
        for point in fund_series:
            dp = {"date": point.get("date"), "fund": point.get("value")}
            data_points.append(dp)

        # Merge index/category values into data_points by matching dates
        index_map = {p.get("date"): p.get("value") for p in index_series}
        category_map = {p.get("date"): p.get("value") for p in category_series}
        for dp in data_points:
            d = dp.get("date")
            if d in index_map:
                dp["index"] = index_map[d]
            if d in category_map:
                dp["category"] = category_map[d]

        # Extract current growth-of-10K values
        current_value = None
        current_values_list = perf_graph.get("currentValues", [])
        if not current_values_list:
            current_values_list = perf_table.get("currentValues", [])
        for cv in (current_values_list or []):
            if cv.get("type") == "fund":
                current_value = cv.get("currentValue")
                break

        return {
            "returns": {
                "default_period": None,
                "trailing_1_day_return": fund_quote.get("trailing1DayReturn"),
                "trailing_1_day_return_date": fund_quote.get("trailing1DayReturnAsOfDate"),
                "periods": {},
                "annual_returns": annual_returns,
                "percentile_rank": percentile_rank,
                "category_changes": category_changes,
                "category_returns": category_returns,
                "index_returns": index_returns,
                "fund_number": fund_number,
                "comparison_benchmarks": {
                    "benchmark": fund_quote.get("prospectusBenchmarkName"),
                    "index_name": perf_table.get("indexName") or perf_graph.get("indexName"),
                    "category_name": perf_table.get("categoryName") or perf_graph.get("categoryName"),
                    "regular_fund_returns": None,
                    "fd_returns": None,
                    "saving_returns": None,
                },
                "as_of_date": perf_table.get("asOfDate"),
            },
            "growth_of_investment": {
                "as_of_date": perf_graph.get("asOfDate"),
                "start_date": perf_graph.get("startDate"),
                "initial_investment": 10000,
                "current_value": current_value,
                "currency": perf_graph.get("baseCurrency"),
                "data_points": data_points,
            },
            "monthly_returns": [],
            "yearly_returns": [],
        }

    def _extract_morningstar_holdings(self, portfolio: Dict) -> List[Dict]:
        holdings = []

        # Morningstar payload may provide holdings in multiple pages.
        # For FOF / allocation funds, otherHoldingPage is typically populated.
        pages = [
            portfolio.get("equityHoldingPage", {}),
            portfolio.get("boldHoldingPage", {}),
            portfolio.get("otherHoldingPage", {}),
        ]

        for page in pages:
            holding_list = page.get("holdingList") if isinstance(page, dict) else None
            if not isinstance(holding_list, list):
                continue

            for h in holding_list:
                holdings.append({
                    "securityName": h.get("securityName"),
                    "isin": h.get("isin"),
                    "ticker": h.get("ticker"),
                    "weighting": h.get("weighting"),
                    "sector": h.get("sector") or h.get("primarySectorName") or h.get("secondarySectorName") or h.get("superSectorName"),
                    "country": h.get("country"),
                    "holdingType": h.get("holdingType"),
                    "marketValue": h.get("marketValue"),
                    "numberOfShares": h.get("numberOfShare") or h.get("numberOfShares"),
                    "coupon": h.get("coupon"),
                    "rating": h.get("morningstarRating"),
                    "equivRating": h.get("bestRatingType"),
                    "isin_security": h.get("isin"),
                    "as_on_date": portfolio.get("portfolioLastestDateFooter") or portfolio.get("holdingSummary", {}).get("portfolioDate"),
                })

        return holdings

    def _extract_dhan_returns(self, rr: Dict) -> Dict:
        return {
            "1_day": rr.get("dmfm_scheme_1_day_return"),
            "1_week": rr.get("dmfm_scheme_1_week_return"),
            "1_month": rr.get("dmfm_scheme_1_month_return"),
            "3_month": rr.get("dmfm_scheme_3_month_return"),
            "6_month": rr.get("dmfm_scheme_6_month_return"),
            "1_year": rr.get("dmfm_scheme_1_year_return"),
            "3_year": rr.get("dmfm_scheme_3_year_return"),
            "5_year": rr.get("dmfm_scheme_5_year_return"),
            "max": rr.get("dmfm_scheme_max_return"),
        }

    def _convert_chart_to_nav_history(self, chart: List) -> List[Dict]:
        history = []
        if isinstance(chart, list) and chart:
            chart_data = chart[0] if chart else {}
            # Dhan chart uses 'd' for dates and 'n' for NAV values
            dates = chart_data.get("d", []) or chart_data.get("open_navdate", [])
            navs = chart_data.get("n", []) or chart_data.get("nav", [])
            for i in range(min(len(dates), len(navs))):
                history.append({"date": dates[i], "nav": float(navs[i]) if navs[i] else 0.0})
        return history

    def _build_dhan_nav_history(self, chart: List) -> Dict:
        """Build nav_history dict with correct total_records count."""
        history = self._convert_chart_to_nav_history(chart)
        return {
            "data_source": "dhan",
            "total_records": len(history),
            "history": history,
        }

    def _convert_sector_allocation_to_holdings(self, sa: List) -> List[Dict]:
        holdings = []
        if isinstance(sa, list):
            for h in sa:
                holdings.append({
                    "securityName": h.get("pmd_name"),
                    "isin": h.get("pmd_isin"),
                    "ticker": h.get("pmd_ticker"),
                    "weighting": float(h.get("pmd_weighting", 0) or 0),
                    "sector": h.get("pmd_sector"),
                    "globalSector": h.get("pmd_globalsector"),
                    "globalIndustry": h.get("pmd_globalindustry"),
                    "holdingType": h.get("pmd_holdingtype"),
                    "marketValue": float(h.get("pmd_marketvalue", 0) or 0),
                    "numberOfShares": float(h.get("pmd_numberofshare", 0) or 0),
                    "shareChange": float(h.get("pmd_sharechange", 0) or 0),
                    "portfolioDate": h.get("pmd_portfolio_date"),
                    "firstBoughtDate": h.get("pmd_firstboughtdate"),
                    "holdingYtdReturn": float(h.get("pmd_holdingytdreturn", 0) or 0) if h.get("pmd_holdingytdreturn") else None,
                    "country": h.get("pmd_country"),
                    "seoSymbol": h.get("seo_symbol"),
                    "schemeIsin": h.get("pmd_scheme_isin"),
                })
        return holdings

    def _build_dhan_portfolio(self, sa: List) -> Dict:
        """Build complete portfolio section with holdingType-based counts."""
        holdings = self._convert_sector_allocation_to_holdings(sa)
        total = len(holdings)
        equity_count = sum(1 for h in holdings if h.get("holdingType") == "E")
        bond_count = sum(1 for h in holdings if h.get("holdingType") == "B")
        other_count = total - equity_count - bond_count

        # Top-10 weighting
        sorted_h = sorted(holdings, key=lambda x: float(x.get("weighting", 0) or 0), reverse=True)
        top_10_wt = sum(float(h.get("weighting", 0) or 0) for h in sorted_h[:10])

        # Portfolio date from first holding
        port_date = holdings[0].get("portfolioDate") if holdings else None

        return {
            "portfolio_date": port_date,
            "last_updated": None,
            "master_portfolio_id": None,
            "summary": {
                "total_holdings": total,
                "equity_holdings": equity_count,
                "bond_holdings": bond_count,
                "other_holdings": other_count if other_count > 0 else None,
                "short_holdings": None,
                "top_10_weighting": round(top_10_wt, 4) if top_10_wt > 0 else None,
                "women_directors": None,
                "women_executives": None,
            },
            "holdings": holdings,
        }

    def _build_dhan_sector_summary(self, sa: List) -> Dict:
        """Aggregate sector weightings from individual holdings."""
        if not isinstance(sa, list) or not sa:
            return {
                "portfolio_date": None,
                "equity": {"total_holdings": 0, "total_weighting": 0, "number_of_sectors": 0,
                           "fund": {}, "category": {}, "sectors_detailed": []},
                "fixed_income": {"fund": {}, "category": {}},
            }

        sector_map = {}  # sector_name -> {"weighting": total, "count": count, "holdings": []}
        total_weight = 0.0
        port_date = None

        for h in sa:
            sector = h.get("pmd_sector") or h.get("pmd_globalsector") or "Unknown"
            weight = float(h.get("pmd_weighting", 0) or 0)
            if not port_date:
                port_date = h.get("pmd_portfolio_date")

            if sector not in sector_map:
                sector_map[sector] = {"weighting": 0.0, "count": 0, "holdings": []}

            sector_map[sector]["weighting"] += weight
            sector_map[sector]["count"] += 1
            sector_map[sector]["holdings"].append(h.get("pmd_name"))
            total_weight += weight

        # Build fund dict (sector → total weight)
        fund_sectors = {}
        sectors_detailed = []
        for sector, info in sorted(sector_map.items(), key=lambda x: x[1]["weighting"], reverse=True):
            fund_sectors[sector] = round(info["weighting"], 4)
            sectors_detailed.append({
                "sector_name": sector,
                "total_weighting": round(info["weighting"], 4),
                "number_of_holdings": info["count"],
                "top_holdings": info["holdings"][:5],
            })

        return {
            "portfolio_date": port_date,
            "equity": {
                "total_holdings": len(sa),
                "total_weighting": round(total_weight, 4),
                "number_of_sectors": len(sector_map),
                "fund": fund_sectors,
                "category": {},
                "sectors_detailed": sectors_detailed,
            },
            "fixed_income": {"fund": {}, "category": {}},
        }

    def _extract_dhan_asset_allocation(self, asset_data: List) -> Dict:
        alloc = {
            "portfolio_date": None,
            "global": {
                "equity": {"net": 0.0, "long": 0.0, "short": 0.0},
                "fixed_income": {"net": 0.0, "long": 0.0, "short": 0.0},
                "bond": {"net": 0.0},
                "cash": {"net": 0.0, "long": 0.0, "short": 0.0},
                "convertible": {"net": 0.0, "long": 0.0, "short": 0.0},
                "preferred": {"net": 0.0, "long": 0.0, "short": 0.0},
                "other": {"net": 0.0, "long": 0.0, "short": 0.0},
            },
            "category_average": {},
        }
        if isinstance(asset_data, list) and asset_data:
            a = asset_data[0]
            eq = float(a.get("equitynet", 0) or 0)
            bond = float(a.get("bondnet", 0) or 0)
            cash = float(a.get("cashnet", 0) or 0)
            other = float(a.get("othernet", 0) or 0)
            convertible = float(a.get("convertiblenet", 0) or 0)
            preferred = float(a.get("preferredstocknet", 0) or 0)
            alloc["portfolio_date"] = a.get("portfoliodate")
            alloc["global"]["equity"]["net"] = eq
            alloc["global"]["equity"]["long"] = eq
            alloc["global"]["fixed_income"]["net"] = bond
            alloc["global"]["fixed_income"]["long"] = bond
            alloc["global"]["bond"]["net"] = bond
            alloc["global"]["cash"]["net"] = cash
            alloc["global"]["cash"]["long"] = cash
            alloc["global"]["convertible"]["net"] = convertible
            alloc["global"]["convertible"]["long"] = convertible
            alloc["global"]["preferred"]["net"] = preferred
            alloc["global"]["preferred"]["long"] = preferred
            alloc["global"]["other"]["net"] = other
            alloc["global"]["other"]["long"] = other
        return alloc

    def _convert_aum_history(self, aum_details: List) -> List[Dict]:
        history = []
        if isinstance(aum_details, list):
            for item in aum_details:
                history.append({
                    "date": item.get("invdate"),
                    "aum_crores": float(item.get("totnav", 0) or 0),
                    "aum_change": float(item.get("totnav_diff", 0) or 0),
                    "aum_change_pct": float(item.get("totnav_diff_pct", 0) or 0),
                })
        return history

    def _convert_monthly_returns(self, monthly_data: List) -> List:
        converted = []
        for item in monthly_data:
            if isinstance(item, dict):
                for month, returns in item.items():
                    converted.append({"month": month, "returns": returns})
        return converted

    def _convert_yearly_returns(self, yearly_data: List) -> List:
        converted = []
        for item in yearly_data:
            if isinstance(item, dict):
                for year, returns in item.items():
                    converted.append({"year": year, "returns": returns})
        return converted

    def _calculate_completeness(self, data: Dict) -> float:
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
