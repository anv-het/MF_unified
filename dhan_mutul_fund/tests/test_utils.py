"""
Tests for utility modules — helpers, delay, logger.
"""

import time
import pytest
from pathlib import Path
from unittest.mock import patch


class TestHelpers:

    def test_sanitize_filename_basic(self):
        from utils.helpers import sanitize_filename
        assert sanitize_filename("HDFC Fund - Growth") == "HDFC_Fund_Growth"

    def test_sanitize_filename_special_chars(self):
        from utils.helpers import sanitize_filename
        result = sanitize_filename("Fund/With:Bad*Chars?Yes!")
        assert "/" not in result
        assert ":" not in result
        assert "*" not in result
        assert "?" not in result

    def test_sanitize_filename_empty(self):
        from utils.helpers import sanitize_filename
        assert sanitize_filename("") == ""

    def test_save_and_load_json(self, tmp_path):
        from utils.helpers import save_json, load_json

        data = {"key": "value", "list": [1, 2, 3]}
        fp = tmp_path / "test.json"
        save_json(data, fp)
        loaded = load_json(fp)
        assert loaded == data

    def test_safe_get_nested(self):
        from utils.helpers import safe_get

        d = {"a": {"b": {"c": 42}}}
        assert safe_get(d, "a", "b", "c") == 42
        assert safe_get(d, "a", "x", default="nope") == "nope"
        assert safe_get(d, "z", default=None) is None


class TestDelay:

    @patch("utils.delay.time.sleep")
    def test_random_delay_calls_sleep(self, mock_sleep):
        from utils.delay import random_delay

        duration = random_delay(min_sec=1.0, max_sec=2.0)
        mock_sleep.assert_called_once()
        assert 1.0 <= duration <= 2.0

    @patch("utils.delay.time.sleep")
    def test_random_delay_respects_bounds(self, mock_sleep):
        from utils.delay import random_delay

        for _ in range(20):
            d = random_delay(min_sec=0.5, max_sec=1.5)
            assert 0.5 <= d <= 1.5


class TestLogger:

    def test_logger_returns_logger(self):
        from utils.logger import get_logger
        log = get_logger("test_logger_unique")
        assert log is not None
        assert log.name == "test_logger_unique"

    def test_logger_has_handlers(self):
        from utils.logger import get_logger
        log = get_logger("test_handlers_unique")
        assert len(log.handlers) >= 2  # console + file
