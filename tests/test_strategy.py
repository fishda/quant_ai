"""策略模块单元测试"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from datetime import datetime, timedelta

from src.strategy.sma import sma_crossover_signals
from src.strategy.advanced import (
    TurtleTradingStrategy,
    DonchianChannelStrategy,
    ATRChannelBreakoutStrategy,
    RSIDivergenceStrategy,
    _vectorized_position_from_signals,
    _compute_true_range,
)


def _create_sample_ohlcv(n: int = 100, base_price: float = 100.0) -> pd.DataFrame:
    """创建样本 OHLCV 数据"""
    dates = pd.date_range(start="2024-01-01", periods=n, freq="D")
    np.random.seed(42)

    returns = np.random.randn(n) * 0.02
    close = base_price * np.exp(np.cumsum(returns))
    high = close * (1 + np.random.rand(n) * 0.01)
    low = close * (1 - np.random.rand(n) * 0.01)
    open_prices = low + np.random.rand(n) * (high - low)
    volume = np.random.randint(1e6, 1e7, n)

    df = pd.DataFrame({
        "Open": open_prices,
        "High": high,
        "Low": low,
        "Close": close,
        "Volume": volume,
    }, index=dates)
    return df


class TestSMACrossover:
    """SMA 双均线策略测试"""

    def test_crossover_long_above_short(self):
        """短期均线在上时应持仓"""
        dates = pd.date_range("2024-01-01", periods=100, freq="D")
        close = pd.Series(100 + np.arange(100), index=dates)
        result = sma_crossover_signals(close, short_window=10, long_window=20)

        assert "position" in result.columns
        assert result["position"].iloc[-1] == 1

    def test_crossover_short_below_long(self):
        """短期均线在下时应空仓"""
        dates = pd.date_range("2024-01-01", periods=100, freq="D")
        close = pd.Series(100 - np.arange(100), index=dates)
        result = sma_crossover_signals(close, short_window=10, long_window=20)

        assert result["position"].iloc[-1] == 0

    def test_invalid_windows(self):
        """短期窗口 >= 长期窗口应报错"""
        close = pd.Series(100 + np.arange(100))
        with pytest.raises(ValueError):
            sma_crossover_signals(close, short_window=20, long_window=10)


class TestVectorizedPosition:
    """向量化仓位计算测试"""

    def test_entry_signal_generates_position(self):
        """入场信号应产生多头仓位"""
        dates = pd.date_range("2024-01-01", periods=50, freq="D")
        entry = pd.Series([False] * 20 + [True] + [False] * 29, index=dates)
        exit_signal = pd.Series([False] * 50, index=dates)

        position = _vectorized_position_from_signals(entry, exit_signal, dates)

        assert position.iloc[21] == 1
        assert position.iloc[-1] == 1

    def test_exit_signal_closes_position(self):
        """出场信号应平仓"""
        dates = pd.date_range("2024-01-01", periods=50, freq="D")
        entry = pd.Series([True] * 50, index=dates)
        exit_signal = pd.Series([False] * 30 + [True] + [False] * 19, index=dates)

        position = _vectorized_position_from_signals(entry, exit_signal, dates)

        assert position.iloc[31] == 0

    def test_multiple_entries_exits(self):
        """多次入场出场"""
        dates = pd.date_range("2024-01-01", periods=100, freq="D")
        entry = pd.Series([False] * 10 + [True] + [False] * 89)
        exit_signal = pd.Series([False] * 30 + [True] + [False] * 69)

        position = _vectorized_position_from_signals(entry, exit_signal, dates)

        assert position.iloc[11] == 1
        assert position.iloc[31] == 0


class TestTurtleStrategy:
    """海龟交易策略测试"""

    def test_turtle_generates_signals(self):
        """策略应产生有效信号"""
        df = _create_sample_ohlcv(100)
        strategy = TurtleTradingStrategy()
        params = {"entry_period": 20, "exit_period": 10, "atr_period": 14}

        result = strategy.generate_signals(df, params)
        signals = result.signals

        assert "position" in signals.columns
        assert len(signals) == len(df)
        assert signals["position"].dtype in [np.int32, np.int64, int]

    def test_turtle_position_bounds(self):
        """仓位应在 0-1 之间"""
        df = _create_sample_ohlcv(100)
        strategy = TurtleTradingStrategy()
        params = {"entry_period": 20, "exit_period": 10, "atr_period": 14}

        result = strategy.generate_signals(df, params)
        signals = result.signals

        assert signals["position"].min() >= 0
        assert signals["position"].max() <= 1


class TestDonchianStrategy:
    """唐奇安通道策略测试"""

    def test_donchian_generates_signals(self):
        """策略应产生有效信号"""
        df = _create_sample_ohlcv(100)
        strategy = DonchianChannelStrategy()
        params = {"channel_period": 20, "exit_period": 10}

        result = strategy.generate_signals(df, params)
        signals = result.signals

        assert "position" in signals.columns
        assert len(signals) == len(df)


class TestRSIDivergenceStrategy:
    """RSI 背离策略测试"""

    def test_rsi_divergence_signals(self):
        """策略应产生有效信号"""
        df = _create_sample_ohlcv(100)
        strategy = RSIDivergenceStrategy()
        params = {
            "rsi_period": 14,
            "lookback": 20,
            "rsi_oversold": 30.0,
            "rsi_overbought": 70.0,
        }

        result = strategy.generate_signals(df, params)
        signals = result.signals

        assert "position" in signals.columns
        assert "rsi" in signals.columns


class TestTrueRange:
    """True Range 计算测试"""

    def test_true_range_computation(self):
        """True Range 应正确计算"""
        high = pd.Series([105, 110, 108])
        low = pd.Series([95, 98, 100])
        close = pd.Series([100, 105, 103])

        tr = _compute_true_range(high, low, close)

        assert len(tr) == 3
        assert tr.iloc[0] == 10.0
        assert tr.iloc[1] == 12.0
