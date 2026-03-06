"""
Tests for services — JSON saver, Mongo service, fund processor.
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock


class TestJsonSaver:

    def test_save_master_list(self, tmp_path):
        with patch("services.json_saver.DATA_DIR", tmp_path), \
             patch("services.json_saver.SAVE_JSON", True):
            from services.json_saver import save_master_list

            funds = [{"name": "Fund A"}, {"name": "Fund B"}]
            path = save_master_list(funds)
            assert path is not None
            assert path.exists()

            data = json.loads(path.read_text(encoding="utf-8"))
            assert len(data) == 2

    def test_save_master_list_disabled(self, tmp_path):
        with patch("services.json_saver.DATA_DIR", tmp_path), \
             patch("services.json_saver.SAVE_JSON", False):
            from services.json_saver import save_master_list

            result = save_master_list([{"x": 1}])
            assert result is None

    def test_save_fund_detail(self, tmp_path):
        with patch("services.json_saver.DATA_DIR", tmp_path), \
             patch("services.json_saver.SAVE_JSON", True):
            from services.json_saver import save_fund_detail

            data = {"isin": "INF001", "nav": 50.0}
            path = save_fund_detail(data, "HDFC Balanced Advantage Fund - Growth")
            assert path is not None
            assert path.exists()
            assert "HDFC" in path.name

    def test_save_fund_detail_sanitizes_name(self, tmp_path):
        with patch("services.json_saver.DATA_DIR", tmp_path), \
             patch("services.json_saver.SAVE_JSON", True):
            from services.json_saver import save_fund_detail

            path = save_fund_detail(
                {"x": 1},
                "Fund/With:Bad*Chars?Yes!",
            )
            assert path is not None
            assert "/" not in path.name
            assert ":" not in path.name


class TestMongoService:

    @patch("services.mongo_service.SAVE_MONGO", False)
    def test_upsert_skipped_when_disabled(self):
        from services.mongo_service import upsert_fund
        result = upsert_fund({"isin_code": "INF001"})
        assert result is False

    @patch("services.mongo_service.SAVE_MONGO", False)
    def test_bulk_upsert_returns_zero_when_disabled(self):
        from services.mongo_service import bulk_upsert_funds
        result = bulk_upsert_funds([{"isin_code": "INF001"}])
        assert result == 0


class TestFundProcessor:

    @patch("services.fund_processor.random_delay")
    @patch("services.fund_processor.upsert_fund")
    @patch("services.fund_processor.save_fund_detail")
    @patch("services.fund_processor.fetch_fund_details")
    def test_process_funds_success(self, mock_fetch, mock_save, mock_mongo, mock_delay):
        mock_fetch.return_value = {"isin_code": "INF001", "data": "ok"}
        mock_save.return_value = Path("test.json")
        mock_mongo.return_value = True

        from services.fund_processor import process_funds

        sm = MagicMock()
        identifiers = [
            {
                "isin_code": "INF001",
                "scheme_name": "Test Fund",
                "bse_scheme_code": "BSE1",
                "cmots_scheme_code": "111",
            }
        ]
        stats = process_funds(sm, identifiers, start=0, end=1)
        assert stats["success"] == 1
        assert stats["failed"] == 0

    @patch("services.fund_processor.random_delay")
    @patch("services.fund_processor.upsert_fund")
    @patch("services.fund_processor.save_fund_detail")
    @patch("services.fund_processor.fetch_fund_details")
    def test_process_funds_skips_no_isin(self, mock_fetch, mock_save, mock_mongo, mock_delay):
        from services.fund_processor import process_funds

        sm = MagicMock()
        identifiers = [
            {"isin_code": "", "scheme_name": "No ISIN Fund", "bse_scheme_code": "", "cmots_scheme_code": ""},
        ]
        stats = process_funds(sm, identifiers, start=0, end=1)
        assert stats["failed"] == 1
        mock_fetch.assert_not_called()
