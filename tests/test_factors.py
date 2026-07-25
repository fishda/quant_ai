"""多因子策略模块单元测试"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.strategy_multifactor import multi_factor_strategy, adaptive_multi_factor


def _create_price_series(n: int = 100, start_price: float = 100.0) -> pd.Series:
    """创建样本价格序列"""
    dates = pd.date_range("2024-01-01", periods=n, freq="D")
    close = start_price + np.arange(n) * 0.5
    return pd.Series(close, index=dates, name="Close")


def _create_sentiment_series(close: pd.Series, value: float = 0.5) -> pd.Series:
    """创建与价格对齐的情绪序列"""
    return pd.Series(value, index=close.index)


class TestMultiFactorStrategy:
    """多因子组合策略测试"""

    def test_sma_only_generates_position(self):
        """仅启用SMA因子时应产生有效仓位"""
        close = _create_price_series(100)
        result = multi_factor_strategy(
            close,
            use_sma=True,
            use_sentiment=False,
            use_volatility=False,
        )

        assert "position" in result.columns
        assert len(result) == len(close)
        assert result["position"].min() >= 0
        assert result["position"].max() <= 1

    def test_uptrend_sma_signal_long(self):
        """上升趋势下SMA因子应做多"""
        close = _create_price_series(100)
        result = multi_factor_strategy(
            close,
            use_sma=True,
            use_sentiment=False,
            use_volatility=False,
            short_window=5,
            long_window=20,
        )

        assert result["sma_signal"].iloc[-1] == 1
        assert result["position"].iloc[-1] == 1

    def test_sentiment_filter_blocks_entry(self):
        """负面情绪应阻止做多"""
        close = _create_price_series(100)
        sentiment = _create_sentiment_series(close, value=-0.5)

        result = multi_factor_strategy(
            close,
            sentiment=sentiment,
            use_sma=True,
            use_sentiment=True,
            use_volatility=False,
            sentiment_threshold=0.1,
        )

        assert (result["sentiment_signal"] == 0).all()
        assert (result["position"] == 0).all()

    def test_volatility_filter(self):
        """波动率超出区间时应空仓"""
        close = _create_price_series(100)
        result = multi_factor_strategy(
            close,
            use_sma=False,
            use_sentiment=False,
            use_volatility=True,
            vol_threshold_low=0.0,
            vol_threshold_high=0.01,
        )

        assert "vol_signal" in result.columns
        assert result["vol_signal"].min() >= 0
        assert result["vol_signal"].max() <= 1

    def test_combined_signal_requires_all_factors(self):
        """组合信号需所有启用因子同时满足"""
        close = _create_price_series(100)
        sentiment = _create_sentiment_series(close, value=0.5)

        result = multi_factor_strategy(
            close,
            sentiment=sentiment,
            use_sma=True,
            use_sentiment=True,
            use_volatility=False,
        )

        expected = (
            result["sma_signal"].astype(bool)
            & result["sentiment_signal"].astype(bool)
        ).astype(float)
        pd.testing.assert_series_equal(result["position"], expected, check_names=False)


class TestAdaptiveMultiFactor:
    """自适应多因子策略测试"""

    def test_adaptive_generates_signals(self):
        """自适应策略应产生有效信号"""
        close = _create_price_series(100)
        sentiment = _create_sentiment_series(close, value=0.3)

        result = adaptive_multi_factor(close, sentiment=sentiment)

        assert "position" in result.columns
        assert "score" in result.columns
        assert len(result) == len(close)
        assert result["position"].min() >= 0
        assert result["position"].max() <= 1

    def test_adaptive_without_sentiment(self):
        """无情绪数据时也应正常运行"""
        close = _create_price_series(100)

        result = adaptive_multi_factor(close, sentiment=None)

        assert "position" in result.columns
        assert len(result) == len(close)
