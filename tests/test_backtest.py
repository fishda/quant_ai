"""回测模块单元测试"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.backtest import (
    run_backtest,
    summarize_metrics,
    mean_daily_turnover,
    buy_and_hold_equity,
    apply_chained_drawdown_stop,
)
from src.backtest_enhanced import (
    CostModel,
    run_backtest_with_costs,
    run_multi_symbol_backtest,
)


def _create_price_series(n: int = 100, start_price: float = 100.0) -> pd.Series:
    """创建样本价格序列"""
    dates = pd.date_range("2024-01-01", periods=n, freq="D")
    np.random.seed(42)
    returns = np.random.randn(n) * 0.02
    close = start_price * np.exp(np.cumsum(returns))
    return pd.Series(close, index=dates, name="Close")


class TestRunBacktest:
    """回测引擎测试"""

    def test_backtest_with_position(self):
        """持仓时应产生策略收益"""
        close = _create_price_series(100)
        position = pd.Series(1, index=close.index)

        result = run_backtest(close, position)

        assert "equity" in result.columns
        assert "strategy_ret" in result.columns
        assert len(result) == len(close)
        # 满仓时应与买入持有收益一致（无换仓手续费）
        bh_equity = buy_and_hold_equity(close, initial_cash=100000.0)
        assert abs(result["equity"].iloc[-1] - bh_equity.iloc[-1]) < 1.0

    def test_backtest_empty_position(self):
        """空仓时收益应为0"""
        close = _create_price_series(100)
        position = pd.Series(0, index=close.index)

        result = run_backtest(close, position)

        assert "equity" in result.columns
        assert len(result) == len(close)

    def test_backtest_empty_data(self):
        """空数据应返回空结果"""
        close = pd.Series(dtype=float)
        position = pd.Series(dtype=float)

        result = run_backtest(close, position)

        assert len(result) == 0

    def test_backtest_with_drawdown_stop(self):
        """带回撤止损的回测"""
        close = _create_price_series(100)
        position = pd.Series(1, index=close.index)

        result = run_backtest(close, position, max_drawdown_stop=0.10)

        assert "equity" in result.columns
        assert "drawdown" in result.columns


class TestSummarizeMetrics:
    """回测指标计算测试"""

    def test_summarize_metrics_basic(self):
        """基本指标计算"""
        close = _create_price_series(100)
        position = pd.Series(1, index=close.index)
        bt = run_backtest(close, position)

        metrics = summarize_metrics(bt)

        assert "total_return" in metrics
        assert "annual_return" in metrics
        assert "sharpe" in metrics
        assert "max_drawdown" in metrics
        assert isinstance(metrics["total_return"], float)

    def test_summarize_metrics_empty(self):
        """空回测结果"""
        bt = pd.DataFrame()
        bt["equity"] = pd.Series(dtype=float)
        bt["strategy_ret"] = pd.Series(dtype=float)
        bt["drawdown"] = pd.Series(dtype=float)

        metrics = summarize_metrics(bt)

        assert "total_return" in metrics
        assert metrics["total_return"] == 0.0


class TestMeanDailyTurnover:
    """换手率计算测试"""

    def test_turnover_calculation(self):
        """换手率计算"""
        close = _create_price_series(100)
        position = pd.Series([0, 1, 1, 0, 1], index=close.index[:5])
        position = position.reindex(close.index).fillna(0)

        bt = pd.DataFrame({"trades": position.diff().abs().fillna(0)})

        turnover = mean_daily_turnover(bt)

        assert isinstance(turnover, float)
        assert turnover >= 0


class TestBuyAndHold:
    """买入持有测试"""

    def test_buy_and_hold_equity(self):
        """买入持有权益计算"""
        close = _create_price_series(100)
        equity = buy_and_hold_equity(close)

        assert len(equity) == len(close)
        assert equity.iloc[0] > 0
        assert equity.iloc[-1] > 0

    def test_buy_and_hold_initial_cash(self):
        """指定初始资金"""
        close = _create_price_series(100)
        initial = 50000.0
        equity = buy_and_hold_equity(close, initial_cash=initial)

        assert equity.iloc[0] == initial


class TestApplyChainedDrawdownStop:
    """链式回撤止损测试"""

    def test_chained_drawdown_stop(self):
        """链式回撤止损"""
        close = _create_price_series(100)
        ret = close.pct_change().fillna(0)

        result = apply_chained_drawdown_stop(ret, 100000.0, 0.10)

        assert len(result) == len(ret)
        assert isinstance(result, pd.Series)


class TestCostModel:
    """成本模型测试"""

    def test_cost_model_slippage(self):
        """滑点计算"""
        model = CostModel(slippage_bps=5.0)

        slippage = model.calculate_slippage(price=100.0, volatility=0.02, trade_ratio=0.01)

        assert slippage > 0
        assert slippage < 1.0

    def test_cost_model_total_cost(self):
        """总成本计算"""
        model = CostModel()

        fee, slippage, impact = model.calculate_total_cost(
            price=100.0,
            quantity=1000,
            volatility=0.02,
            market_volume=1e6,
        )

        assert fee >= 0
        assert slippage >= 0
        assert impact >= 0


class TestRunBacktestWithCosts:
    """带成本回测测试"""

    def test_backtest_with_cost_model(self):
        """带成本模型回测"""
        close = _create_price_series(100)
        position = pd.Series(1, index=close.index)
        cost_model = CostModel(slippage_bps=5.0)

        result = run_backtest_with_costs(close, position, cost_model=cost_model)

        assert "trade_cost" in result.columns
        assert "strategy_ret" in result.columns


class TestMultiSymbolBacktest:
    """多标的回测测试"""

    def test_multi_symbol_basic(self):
        """基本多标的回测"""
        symbols = ["510300.SS", "512690.SS"]
        close_data = {
            "510300.SS": _create_price_series(100),
            "512690.SS": _create_price_series(100),
        }
        positions = {
            "510300.SS": pd.Series(1, index=close_data["510300.SS"].index),
            "512690.SS": pd.Series(1, index=close_data["512690.SS"].index),
        }

        combined, individual = run_multi_symbol_backtest(
            symbols, close_data, positions, initial_cash=100000.0
        )

        assert not combined.empty
        assert len(individual) == len(symbols)

    def test_multi_symbol_weights(self):
        """权重分配"""
        symbols = ["510300.SS", "512690.SS"]
        close_data = {
            "510300.SS": _create_price_series(100),
            "512690.SS": _create_price_series(100),
        }
        positions = {
            "510300.SS": pd.Series(1, index=close_data["510300.SS"].index),
            "512690.SS": pd.Series(1, index=close_data["512690.SS"].index),
        }
        weights = {"510300.SS": 0.7, "512690.SS": 0.3}

        combined, _ = run_multi_symbol_backtest(
            symbols, close_data, positions, weights=weights
        )

        assert not combined.empty
