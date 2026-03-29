"""策略模块测试"""
from __future__ import annotations

import pandas as pd
import pytest

from src.strategy import (
    sma_crossover_signals,
    sma_crossover_with_sentiment_signals,
)


class TestSMAStrategy:
    """SMA策略测试"""
    
    @pytest.fixture
    def sample_prices(self):
        """生成价格数据"""
        dates = pd.date_range('2024-01-01', periods=20, freq='D')
        # 构造一个明显趋势：先下跌后上涨
        prices = [100, 99, 98, 97, 96,  # 下跌
                  97, 98, 99, 100, 101,  # 上涨
                  102, 103, 104, 105, 106,
                  107, 108, 109, 110, 111]
        return pd.Series(prices, index=dates)
    
    def test_sma_basic(self, sample_prices):
        """测试基本SMA信号生成"""
        result = sma_crossover_signals(sample_prices, short_window=5, long_window=10)
        
        assert 'close' in result.columns
        assert 'sma_short' in result.columns
        assert 'sma_long' in result.columns
        assert 'position' in result.columns
        
        # 检查position是0或1
        assert set(result['position'].unique()).issubset({0, 1})
    
    def test_sma_crossover_timing(self, sample_prices):
        """测试金叉/死叉时点"""
        # 短周期上穿长周期时应该产生买入信号
        result = sma_crossover_signals(sample_prices, short_window=3, long_window=5)
        
        # 检查信号是否有延迟（shift(1)）
        # 当短期SMA > 长期SMA时，position应为1（延迟一期）
        for i in range(6, len(result)):
            if result['sma_short'].iloc[i] > result['sma_long'].iloc[i]:
                assert result['position'].iloc[i+1 if i+1 < len(result) else i] == 1
    
    def test_invalid_windows(self, sample_prices):
        """测试无效窗口参数"""
        with pytest.raises(ValueError):
            sma_crossover_signals(sample_prices, short_window=10, long_window=5)
        
        with pytest.raises(ValueError):
            sma_crossover_signals(sample_prices, short_window=10, long_window=10)
    
    def test_equal_windows(self, sample_prices):
        """测试窗口相等的情况"""
        with pytest.raises(ValueError, match="must be smaller"):
            sma_crossover_signals(sample_prices, short_window=5, long_window=5)
    
    def test_signal_delay(self, sample_prices):
        """测试信号延迟（避免未来函数）"""
        result = sma_crossover_signals(sample_prices, short_window=5, long_window=10)
        
        # 第一天应该是0（没有历史数据）
        assert result['position'].iloc[0] == 0
        
        # 检查前几期（少于长周期）应该都是0
        assert all(result['position'].iloc[:10] == 0)
    
    def test_trend_following(self):
        """测试趋势跟踪特性"""
        # 构造明显趋势：持续上涨
        dates = pd.date_range('2024-01-01', periods=30)
        prices = pd.Series(range(100, 130), index=dates)
        
        result = sma_crossover_signals(prices, short_window=5, long_window=10)
        
        # 在强趋势后期，应该持有多头
        late_positions = result['position'].iloc[20:]
        assert late_positions.sum() > len(late_positions) * 0.5


class TestSentimentStrategy:
    """情绪增强策略测试"""
    
    @pytest.fixture
    def sample_data(self):
        """生成测试数据"""
        dates = pd.date_range('2024-01-01', periods=20, freq='D')
        prices = pd.Series([100 + i for i in range(20)], index=dates)
        sentiment = pd.Series([0.5] * 20, index=dates)  # 正面情绪
        return prices, sentiment
    
    def test_sentiment_filter(self, sample_data):
        """测试情绪过滤器"""
        prices, sentiment = sample_data
        result = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=sentiment, sentiment_window=3, sentiment_threshold=0.0
        )
        
        assert 'sentiment_avg' in result.columns
        assert 'sentiment_filter' in result.columns
        
        # 正面情绪应该允许交易
        assert result['sentiment_filter'].sum() > 0
    
    def test_negative_sentiment_blocks(self, sample_data):
        """测试负面情绪阻挡交易"""
        prices, _ = sample_data
        negative_sentiment = pd.Series([-0.5] * 20, index=prices.index)
        
        result = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=negative_sentiment, sentiment_window=3, sentiment_threshold=0.0
        )
        
        # 负面情绪应该过滤掉所有信号
        assert result['sentiment_filter'].sum() == 0
        assert result['position'].sum() == 0
    
    def test_sentiment_window(self, sample_data):
        """测试情绪平滑窗口"""
        prices, sentiment = sample_data
        
        result_short = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=sentiment, sentiment_window=1, sentiment_threshold=0.0
        )
        
        result_long = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=sentiment, sentiment_window=5, sentiment_threshold=0.0
        )
        
        # 长窗口应该更平滑（标准差更小）
        short_std = result_short['sentiment_avg'].std()
        long_std = result_long['sentiment_avg'].std()
        assert long_std <= short_std or pd.isna(long_std) or pd.isna(short_std)
    
    def test_sentiment_threshold(self, sample_data):
        """测试情绪阈值"""
        prices, sentiment = sample_data
        
        # 高阈值
        result_high = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=sentiment, sentiment_window=3, sentiment_threshold=0.8
        )
        
        # 低阈值
        result_low = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=sentiment, sentiment_window=3, sentiment_threshold=0.1
        )
        
        # 低阈值应该允许更多交易
        assert result_low['sentiment_filter'].sum() >= result_high['sentiment_filter'].sum()
    
    def test_mismatched_dates(self, sample_data):
        """测试日期不对齐的情况"""
        prices, _ = sample_data
        different_dates = pd.date_range('2024-01-05', periods=20)
        sentiment = pd.Series([0.5] * 20, index=different_dates)
        
        # 应该能够处理日期不对齐
        result = sma_crossover_with_sentiment_signals(
            prices, short_window=5, long_window=10,
            sentiment_score=sentiment, sentiment_threshold=0.0
        )
        
        assert len(result) == len(prices)


class TestEdgeCases:
    """边界情况测试"""
    
    def test_constant_prices(self):
        """测试价格不变的情况"""
        dates = pd.date_range('2024-01-01', periods=20)
        prices = pd.Series([100] * 20, index=dates)
        
        result = sma_crossover_signals(prices, short_window=5, long_window=10)
        
        # SMA应该相等（排除NaN值），无信号
        # 前9个是NaN（长周期需要10个数据），从第10个开始都是100
        valid_data = result.dropna(subset=['sma_short', 'sma_long'])
        assert (valid_data['sma_short'] == valid_data['sma_long']).all()
        assert (valid_data['sma_short'] == 100).all()
    
    def test_nan_prices(self):
        """测试包含NaN的价格"""
        dates = pd.date_range('2024-01-01', periods=20)
        prices = pd.Series([100.0] * 20, index=dates)
        prices.iloc[5:7] = float('nan')
        
        result = sma_crossover_signals(prices, short_window=5, long_window=10)
        
        # 应该能够处理NaN
        assert len(result) == 20
    
    def test_short_series(self):
        """测试短序列"""
        dates = pd.date_range('2024-01-01', periods=3)
        prices = pd.Series([100, 101, 102], index=dates)
        
        result = sma_crossover_signals(prices, short_window=2, long_window=3)
        
        # 应该返回结果，但可能全是NaN
        assert len(result) == 3
    
    def test_large_window(self):
        """测试大窗口"""
        dates = pd.date_range('2024-01-01', periods=100)
        prices = pd.Series(range(100), index=dates)
        
        result = sma_crossover_signals(prices, short_window=50, long_window=60)
        
        assert len(result) == 100


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
