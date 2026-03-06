"""
Morningstar API endpoint definitions.

Each endpoint is defined as a dict with:
  - key:           Internal name matching the .env switch key
  - path_template: URL path with {secId} placeholder
  - params:        Default query parameters
  - sub_component: Value for the x-requested-with header's subComponent field
  - description:   Human-readable description
"""

from typing import Dict, Any
from config import settings as config

# Base params shared across most endpoints
_BASE_PARAMS = {
    "locale": config.MS_API_LOCALE,
    "clientId": config.MS_API_CLIENT_ID,
    "benchmarkId": config.MS_API_BENCHMARK_ID,
    "version": config.MS_API_VERSION,
}


def _params(**extra) -> Dict[str, str]:
    """Merge base params with endpoint-specific ones."""
    p = {**_BASE_PARAMS}
    p.update(extra)
    return p


# ---------------------------------------------------------------------------
# All 16 API Endpoints
# ---------------------------------------------------------------------------

ENDPOINTS: Dict[str, Dict[str, Any]] = {

    "fund_quote": {
        "path_template": "/fund/quote/v7/{secId}/data",
        "params": _params(
            fundServCode="",
            showAnalystRatingChinaFund="false",
            showAnalystRating="false",
            hideesg="true",
            region="",
        ),
        "sub_component": "sal-mip-investment-overview",
        "description": "NAV, ratings, expense ratio, basic fund info",
    },

    "morningstar_take": {
        "path_template": "/fund/morningstarTake/v3/{secId}",
        "params": _params(
            showSmartText="true",
            isNotes="true",
            hideesg="true",
        ),
        "sub_component": "sal-mip-analyst-content",
        "description": "Analyst commentary, pillar ratings, medalist rating",
    },

    "performance_graph": {
        "path_template": "/fund/performance/v5/{secId}",
        "params": _params(
            secExchangeList="",
            limitAge="",
            hideYTD="false",
        ),
        "sub_component": "sal-mip-growth-10k",
        "description": "Growth of 10K chart data",
    },

    "performance_table": {
        "path_template": "/fund/performance/table/{secId}",
        "params": _params(
            secExchangeList="",
            limitAge="",
            hideYTD="false",
        ),
        "sub_component": "sal-mip-performance-table",
        "description": "Trailing returns, calendar year returns",
    },

    "asset_allocation": {
        "path_template": "/fund/process/asset/v3/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-asset-allocation",
        "description": "Equity/bond/cash/other allocation breakdown",
    },

    "people": {
        "path_template": "/fund/people/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-management-team",
        "description": "Fund manager info, tenure, biography",
    },

    "portfolio_holdings": {
        "path_template": "/fund/portfolio/holding/v2/{secId}/data",
        "params": _params(
            premiumNum="100",
            freeNum="25",
            hideesg="true",
        ),
        "sub_component": "sal-mip-top-holding",
        "description": "Top holdings with weights and sectors",
    },

    "ownership_zone": {
        "path_template": "/fund/process/ownershipZone/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-ownership-zone",
        "description": "Style box ownership zone data",
    },

    "factor_profile": {
        "path_template": "/fund/factorProfile/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-factor-profile",
        "description": "Factor exposures (style, yield, momentum, quality, volatility, liquidity)",
    },

    "stock_style": {
        "path_template": "/fund/process/stockStyle/v2/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-stock-style",
        "description": "Equity style box breakdown",
    },

    "market_cap": {
        "path_template": "/fund/process/marketCap/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-market-cap",
        "description": "Giant/large/medium/small/micro cap breakdown",
    },

    "sector": {
        "path_template": "/fund/portfolio/v2/sector/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-sector-weighting",
        "description": "Cyclical/sensitive/defensive sector allocation",
    },

    "financial_metrics": {
        "path_template": "/fund/process/financialMetrics/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-financial-metrics",
        "description": "P/E, P/B, P/S, P/CF, dividend yield, earnings growth",
    },

    "risk_return_summary": {
        "path_template": "/fund/performance/riskReturnSummary/{secId}/data",
        "params": _params(),
        "sub_component": "sal-mip-risk-return-summary",
        "description": "Risk vs category, return vs category (3/5/10yr)",
    },

    "risk_volatility": {
        "path_template": "/fund/performance/riskVolatility/{secId}/data",
        "params": _params(longestTenure="false"),
        "sub_component": "sal-mip-risk-volatility",
        "description": "Alpha, beta, R-squared, std deviation, Sharpe ratio",
    },

    "market_volatility": {
        "path_template": "/fund/performance/marketVolatilityMeasure/{secId}/data",
        "params": _params(year="3", longestTenure="false"),
        "sub_component": "sal-mip-market-volatility",
        "description": "Upside/downside capture, batting avg, bear/bull beta",
    },
}


def get_url(api_name: str, sec_id: str) -> str:
    """Build full URL for given API and fund secId."""
    endpoint = ENDPOINTS[api_name]
    path = endpoint["path_template"].replace("{secId}", sec_id)
    return f"{config.MS_API_BASE_URL}{path}"


def get_params(api_name: str, sec_id: str, **overrides) -> Dict[str, Any]:
    """Get query params for given API, with secId injected."""
    params = {**ENDPOINTS[api_name]["params"], "secId": sec_id}
    params.update(overrides)
    return params


def get_x_requested_with(api_name: str) -> Dict[str, str]:
    """Build the x-requested-with header JSON for a given API."""
    return {
        "userId": "",
        "sessionId": "",
        "applicationArea": "",
        "requestId": "",
        "action": "",
        "component": "",
        "actionValue": "",
        "userType": "premium",
        "viewMode": "",
        "env": "prod",
        "subApplicationArea": "",
        "subComponent": ENDPOINTS[api_name]["sub_component"],
        "securityType": "FO",
    }
