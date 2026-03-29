"""回测引擎测试"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.backtest import run_backtest, summarize_metrics, buy_and_hold_equity


class TestBacktest:
    """回测功能测试集"""
    
    @pytest.fixture
    def sample_data(self):
        """生成测试数据"""
        dates = pd.date_range('2024-01-01', periods=10, freq='D')
        close = pd.Series([100, 102, 101, 103, 105, 104, 106, 108, 107, 109], index=dates)
        return close
    
    def test_buy_and_hold(self, sample_data):
        """测试买入持有策略"""
        position = pd.Series([1] * len(sample_data), index=sample_data.index)
        result = run_backtest(sample_data, position, initial_cash=100000)
        
        assert len(result) == len(sample_data)
        assert 'equity' in result.columns
        assert 'drawdown' in result.columns
        
        # 验证最终权益
        expected_return = (109 / 100) - 1
        actual_return = result['equity'].iloc[-1] / 100000 - 1
        assert abs(actual_return - expected_return) < 0.01  # 考虑手续费
    
    def test_always_sell(self, sample_data):
        """测试空仓策略"""
        position = pd.Series([0] * len(sample_data), index=sample_data.index)
        result = run_backtest(sample_data, position, initial_cash=100000)
        
        # 空仓应该保持初始资金
        assert result['equity'].iloc[-1] == pytest.approx(100000, rel=0.001)
    
    def test_max_drawdown_stop(self, sample_data):
        """测试最大回撤止损"""
        # 创建一个会触发止损的场景
        dates = pd.date_range('2024-01-01', periods=5, freq='D')
        close = pd.Series([100, 110, 90, 85, 80], index=dates)
        position = pd.Series([1, 1, 1, 1, 1], index=dates)
        
        result = run_backtest(close, position, initial_cash=100000, max_drawdown_stop=0.15)
        
        # 检查是否触发止损（回撤超过15%后应停止交易）
        assert any(result['position'] == 0)
    
    def test_fee_calculation(self, sample_data):
        """测试手续费计算"""
        # 频繁交易
        position = pd.Series([0, 1, 0, 1, 0, 1, 0, 1, 0, 1], index=sample_data.index)
        result = run_backtest(sample_data, position, initial_cash=100000, fee_rate=0.01)
        
        # 验证有交易手续费产生
        total_trades = result['trades'].sum()
        assert total_trades > 0
    
    def test_metrics_calculation(self, sample_data):
        """测试指标计算"""
        position = pd.Series([1] * len(sample_data), index=sample_data.index)
        result = run_backtest(sample_data, position)
        metrics = summarize_metrics(result)
        
        assert 'total_return' in metrics
        assert 'sharpe' in metrics
        assert 'max_drawdown' in metrics
        assert 'win_rate' in metrics
        
        # 验证指标合理性
        assert -1 <= metrics['total_return'] <= 10  # 收益率在合理范围
        assert metrics['max_drawdown'] <= 0  # 最大回撤应为负值或0
        assert 0 <= metrics['win_rate'] <= 1  # 胜率在0-1之间


class TestBuyAndHold:
    """买入持有基准测试"""
    
    def test_buy_and_hold_equity(self):
        """测试买入持有权益计算"""
        close = pd.Series([100, 110, 99, 121], index=pd.date_range('2024-01-01', periods=4))
        equity = buy_and_hold_equity(close, initial_cash=10000)
        
        expected_final = 10000 * (121 / 100)
        assert equity.iloc[-1] == pytest.approx(expected_final)
    
    def test_buy_and_hold_zero_change(self):
        """测试价格不变的情况"""
        close = pd.Series([100, 100, 100, 100], index=pd.date_range('2024-01-01', periods=4))
        equity = buy_and_hold_equity(close, initial_cash=10000)
        
        assert equity.iloc[-1] == 10000


class TestEdgeCases:
    """边界情况测试"""
    
    def test_single_bar(self):
        """测试单根K线"""
        close = pd.Series([100], index=pd.to_datetime(['2024-01-01']))
        position = pd.Series([1], index=close.index)
        
        result = run_backtest(close, position)
        assert len(result) == 1
        assert result['equity'].iloc[0] == 100000
    
    def test_empty_series(self):
        """测试空序列 - 应该返回空结果或正确处理"""
        close = pd.Series(dtype=float)
        position = pd.Series(dtype=float)
        
        # 空序列应该返回空结果而不是报错
        result = run_backtest(close, position)
        assert len(result) == 0
    
    def test_mismatched_index(self):
        """测试索引不对齐"""
        dates1 = pd.date_range('2024-01-01', periods=5)
        dates2 = pd.date_range('2024-01-03', periods=5)
        close = pd.Series([100, 101, 102, 103, 104], index=dates1)
        position = pd.Series([1, 1, 1, 1, 1], index=dates2)
        
        # 应该能够处理（内部会reindex）
        result = run_backtest(close, position)
        assert len(result) == len(close)
    
    def test_invalid_drawdown_stop(self):
        """测试无效的回撤止损参数"""
        close = pd.Series([100, 101], index=pd.date_range('2024-01-01', periods=2))
        position = pd.Series([1, 1], index=close.index)
        
        with pytest.raises(ValueError):
            run_backtest(close, position, max_drawdown_stop=1.5)  # 超过1无效
        
        with pytest.raises(ValueError):
            run_backtest(close, position, max_drawdown_stop=-0.1)  # 负数无效


class TestDataQuality:
    """数据质量测试"""
    
    def test_with_nan_values(self):
        """测试包含NaN值的情况"""
        close = pd.Series([100, np.nan, 102, np.nan, 104], 
                         index=pd.date_range('2024-01-01', periods=5))
        position = pd.Series([1, 1, 1, 1, 1], index=close.index)
        
        result = run_backtest(close, position)
        # 应该能够处理NaN值
        assert not result['equity'].isna().any()
    
    def test_with_zero_prices(self):
        """测试价格为0的异常情况"""
        close = pd.Series([100, 0, 102], index=pd.date_range('2024-01-01', periods=3))
        position = pd.Series([1, 1, 1], index=close.index)
        
        # 价格为0可能导致除以0错误
        result = run_backtest(close, position)
        assert len(result) == 3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
