import unittest
from unittest.mock import Mock, patch

import pytest

from tradingagents.dataflows.bingx_swap import get_swap_data, get_swap_indicator
from tradingagents.dataflows.interface import VENDOR_METHODS


@pytest.mark.unit
class BingXSwapDataflowTests(unittest.TestCase):
    def test_vendor_is_registered_for_market_data_and_indicators(self):
        self.assertIn("bingx_swap", VENDOR_METHODS["get_stock_data"])
        self.assertIn("bingx_swap", VENDOR_METHODS["get_indicators"])

    @patch("tradingagents.dataflows.bingx_swap.requests.get")
    def test_get_swap_data_returns_ohlcv_csv(self, mock_get):
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {
                "code": 0,
                "msg": "",
                "data": [
                    {"time": 1778929200000, "open": "10", "high": "12", "low": "9", "close": "11", "volume": "100"},
                    {"time": 1778932800000, "open": "11", "high": "13", "low": "10", "close": "12", "volume": "110"},
                ],
            },
        )

        result = get_swap_data("BTC-USDT", "2026-05-16", "2026-05-16")

        self.assertIn("BingX Swap OHLCV for BTC-USDT", result)
        self.assertIn("date,open,high,low,close,volume", result)
        self.assertIn("11", result)

    @patch("tradingagents.dataflows.bingx_swap.requests.get")
    def test_get_swap_indicator_returns_indicator_csv(self, mock_get):
        rows = []
        base_time = 1778846400000
        for i in range(40):
            rows.append(
                {
                    "time": base_time + i * 3600_000,
                    "open": str(100 + i),
                    "high": str(101 + i),
                    "low": str(99 + i),
                    "close": str(100.5 + i),
                    "volume": str(1000 + i),
                }
            )
        mock_get.return_value = Mock(
            status_code=200,
            raise_for_status=lambda: None,
            json=lambda: {"code": 0, "msg": "", "data": rows},
        )

        result = get_swap_indicator("BTC-USDT", "rsi", "2026-05-16", 3)

        self.assertIn("BingX Swap indicator rsi", result)
        self.assertIn("date,rsi", result)

    def test_rejects_non_swap_symbol(self):
        with self.assertRaises(ValueError):
            get_swap_data("AAPL", "2026-05-16", "2026-05-16")

@pytest.mark.unit
class HasnocoolCryptoSupportTests(unittest.TestCase):
    def test_crypto_and_macro_vendors_registered(self):
        self.assertIn("coingecko", VENDOR_METHODS["get_crypto_fundamentals"])
        self.assertIn("santiment", VENDOR_METHODS["get_crypto_onchain_metrics"])
        self.assertIn("santiment", VENDOR_METHODS["get_crypto_social_sentiment"])
        self.assertIn("santiment", VENDOR_METHODS["get_crypto_dev_activity"])
        self.assertIn("github", VENDOR_METHODS["get_github_repo_activity"])
        self.assertIn("fred", VENDOR_METHODS["get_macro_indicators"])
        self.assertIn("bls", VENDOR_METHODS["get_macro_indicators"])
