"""
Tests for API layer — session manager, fund list, fund detail.
"""

import pytest
from unittest.mock import patch, MagicMock
from api.session_manager import SessionManager, create_session


class TestSessionManager:

    def test_session_has_chrome_headers(self):
        sm = SessionManager()
        ua = sm.session.headers.get("User-Agent", "")
        assert "Chrome" in ua
        assert "Mozilla" in ua
        sm.close()

    def test_session_has_correct_content_type(self):
        sm = SessionManager()
        ct = sm.session.headers.get("Content-Type", "")
        assert "application/json" in ct
        sm.close()

    def test_session_has_origin_and_referer(self):
        sm = SessionManager()
        assert sm.session.headers.get("Origin") == "https://dhan.co"
        assert sm.session.headers.get("Referer") == "https://dhan.co/"
        sm.close()

    @patch("api.session_manager.SessionManager._warm_up")
    def test_create_session_calls_warmup(self, mock_warmup):
        sm = create_session(warm_up=True)
        mock_warmup.assert_called_once()
        sm.close()

    @patch("api.session_manager.SessionManager._warm_up")
    def test_create_session_skips_warmup(self, mock_warmup):
        sm = create_session(warm_up=False)
        mock_warmup.assert_not_called()
        sm.close()

    @patch("requests.Session.post")
    def test_post_returns_json_on_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"status": "success", "data": []}
        mock_resp.raise_for_status.return_value = None
        mock_post.return_value = mock_resp

        sm = SessionManager()
        result = sm.post("https://example.com/api", {"key": "val"})
        assert result == {"status": "success", "data": []}
        sm.close()

    @patch("requests.Session.post")
    def test_post_returns_none_on_all_retries_failed(self, mock_post):
        import requests as req
        mock_post.side_effect = req.exceptions.ConnectionError("connection error")

        sm = SessionManager()
        result = sm.post("https://example.com/api", {}, retries=2)
        assert result is None
        sm.close()


class TestFundListApi:

    @patch("api.fund_list_api.random_delay")
    @patch("api.session_manager.SessionManager.post")
    def test_fetch_all_funds_single_page(self, mock_post, mock_delay):
        """If first page returns fewer than page_size → single page."""
        mock_post.return_value = {
            "data": [
                {"dmfm_isin_code": "INF001", "dmfm_scheme_name": "Fund A"},
                {"dmfm_isin_code": "INF002", "dmfm_scheme_name": "Fund B"},
            ]
        }
        from api.fund_list_api import fetch_all_funds

        sm = SessionManager()
        funds = fetch_all_funds(sm, page_size=15)
        assert len(funds) == 2
        sm.close()

    def test_extract_fund_identifiers(self):
        from api.fund_list_api import extract_fund_identifiers

        funds = [
            {
                "dmfm_isin_code": "INF001",
                "dmfm_scheme_name": "Test Fund",
                "dmfm_bse_scheme_code": "BSE001",
                "dmfm_cmots_scheme_code": "12345",
                "dmfm_seo_symbol": "test-fund",
                "dmfm_scheme_plan": "DIRECT",
                "dmfm_subcategory_name": "Large Cap",
                "dmfm_category_name": "Equity",
            }
        ]
        ids = extract_fund_identifiers(funds)
        assert len(ids) == 1
        assert ids[0]["isin_code"] == "INF001"
        assert ids[0]["cmots_scheme_code"] == "12345"
        assert ids[0]["subcategory_name"] == "Large Cap"
        assert ids[0]["category_name"] == "Equity"


class TestFundListApiSmartPagination:

    @patch("api.fund_list_api.random_delay")
    @patch("api.session_manager.SessionManager.post")
    def test_fetch_funds_range_single_page(self, mock_post, mock_delay):
        """start=5, end=10 with page_size=15 → only page 0 fetched."""
        mock_post.return_value = {
            "data": [{"dmfm_isin_code": f"INF{i:03d}"} for i in range(15)]
        }
        from api.fund_list_api import fetch_funds_range

        sm = SessionManager()
        funds = fetch_funds_range(sm, start_idx=5, end_idx=10, page_size=15)
        assert len(funds) == 5
        assert funds[0]["dmfm_isin_code"] == "INF005"
        assert funds[4]["dmfm_isin_code"] == "INF009"
        mock_post.assert_called_once()  # only 1 page needed
        sm.close()

    @patch("api.fund_list_api.random_delay")
    @patch("api.session_manager.SessionManager.post")
    def test_fetch_funds_range_cross_page(self, mock_post, mock_delay):
        """start=13, end=17 crosses page 0 and page 1 (page_size=15)."""
        page0 = [{"dmfm_isin_code": f"INF{i:03d}"} for i in range(15)]
        page1 = [{"dmfm_isin_code": f"INF{i:03d}"} for i in range(15, 30)]
        mock_post.side_effect = [{"data": page0}, {"data": page1}]

        from api.fund_list_api import fetch_funds_range

        sm = SessionManager()
        funds = fetch_funds_range(sm, start_idx=13, end_idx=17, page_size=15)
        assert len(funds) == 4
        assert funds[0]["dmfm_isin_code"] == "INF013"
        assert funds[3]["dmfm_isin_code"] == "INF016"
        assert mock_post.call_count == 2
        sm.close()

    @patch("api.fund_list_api.random_delay")
    @patch("api.session_manager.SessionManager.post")
    def test_fetch_funds_range_empty(self, mock_post, mock_delay):
        """Range beyond available data returns empty."""
        mock_post.return_value = {"data": []}

        from api.fund_list_api import fetch_funds_range

        sm = SessionManager()
        funds = fetch_funds_range(sm, start_idx=1000, end_idx=1005, page_size=15)
        assert len(funds) == 0
        sm.close()


class TestSearchFunds:

    @patch("api.fund_list_api.random_delay")
    @patch("api.session_manager.SessionManager.post")
    def test_search_funds_returns_matches(self, mock_post, mock_delay):
        mock_post.return_value = {
            "data": [
                {"dmfm_isin_code": "INF001", "dmfm_scheme_name": "HDFC Fund A"},
                {"dmfm_isin_code": "INF002", "dmfm_scheme_name": "HDFC Fund B"},
            ]
        }
        from api.fund_list_api import search_funds

        sm = SessionManager()
        funds = search_funds(sm, "HDFC", page_size=15)
        assert len(funds) == 2
        assert "HDFC" in funds[0]["dmfm_scheme_name"]
        sm.close()


class TestNfoAndPeer:

    @patch("api.session_manager.SessionManager.post")
    def test_fetch_nfo_list(self, mock_post):
        mock_post.return_value = {
            "status": "success",
            "data": [{"SCHEME_NAME": "Test NFO", "ISIN": "INF999"}]
        }
        from api.fund_list_api import fetch_nfo_list

        sm = SessionManager()
        nfo = fetch_nfo_list(sm)
        assert len(nfo) == 1
        assert nfo[0]["SCHEME_NAME"] == "Test NFO"
        sm.close()

    @patch("api.session_manager.SessionManager.post")
    def test_fetch_peer_comparison(self, mock_post):
        mock_post.return_value = {
            "status": "success",
            "data": [
                {"dmfm_scheme_name": "Fund X", "dmfm_scheme_aum": "5000"},
                {"dmfm_scheme_name": "Fund Y", "dmfm_scheme_aum": "3000"},
            ]
        }
        from api.fund_list_api import fetch_peer_comparison

        sm = SessionManager()
        peers = fetch_peer_comparison(sm, "Sectoral / Thematic")
        assert len(peers) == 2
        sm.close()

    @patch("api.session_manager.SessionManager.post")
    def test_fetch_nfo_list_failure(self, mock_post):
        mock_post.return_value = None
        from api.fund_list_api import fetch_nfo_list

        sm = SessionManager()
        nfo = fetch_nfo_list(sm)
        assert nfo == []
        sm.close()
