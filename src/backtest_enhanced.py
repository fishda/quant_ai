"""增强的回测引擎

提供更真实的交易成本模型和多标的组合回测支持。

特性：
- 滑点模型（基于波动率和流动性的估算）
- 冲击成本模型
- 多标的组合回测
- 自定义基准支持
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class CostModel:
    """交易成本模型配置"""
    fee_rate: float = 0.0005
    slippage_bps: float = 5.0
    market_impact_coeff: float = 0.1
    liquidity_discount: float = 0.0

    def calculate_slippage(
        self,
        price: float,
        volatility: float = 0.02,
        trade_ratio: float = 0.01,
    ) -> float:
        """计算滑点成本

        Args:
            price: 交易价格
            volatility: 日波动率
            trade_ratio: 交易量/市场量比例

        Returns:
            滑点金额
        """
        base_slippage_bps = self.slippage_bps
        vol_adjustment = volatility * 100 * 0.5
        impact_adjustment = self.market_impact_coeff * trade_ratio * 100 * 100
        total_bps = base_slippage_bps + vol_adjustment + impact_adjustment
        return price * total_bps / 10000

    def calculate_total_cost(
        self,
        price: float,
        quantity: float,
        volatility: float = 0.02,
        market_volume: float = 1e6,
    ) -> Tuple[float, float, float]:
        """计算总交易成本

        Args:
            price: 交易价格
            quantity: 交易数量
            volatility: 日波动率
            market_volume: 市场日均成交量

        Returns:
            (手续费, 滑点, 冲击成本)
        """
        trade_value = price * quantity
        fee = trade_value * self.fee_rate
        trade_ratio = trade_value / market_volume if market_volume > 0 else 0
        slippage = self.calculate_slippage(price, volatility, trade_ratio) * quantity
        market_impact = trade_value * self.market_impact_coeff * trade_ratio
        return fee, slippage, market_impact


def run_backtest_with_costs(
    close: pd.Series,
    position: pd.Series,
    initial_cash: float = 100000.0,
    cost_model: Optional[CostModel] = None,
    max_drawdown_stop: float | None = None,
) -> pd.DataFrame:
    """带交易成本的回测引擎

    Args:
        close: 价格序列
        position: 仓位序列 (0/1)
        initial_cash: 初始资金
        cost_model: 成本模型配置
        max_drawdown_stop: 最大回撤止损阈值

    Returns:
        包含完整回测结果的 DataFrame
    """
    if cost_model is None:
        cost_model = CostModel()

    if close is None or len(close) == 0:
        return _empty_backtest_result(close, position)

    ret = close.pct_change().fillna(0.0)
    volatility = ret.rolling(20).std().fillna(0.02)

    if max_drawdown_stop is None:
        return _run_simple_backtest(
            close, position, ret, volatility,
            initial_cash, cost_model
        )
    else:
        return _run_backtest_with_drawdown_stop(
            close, position, ret, volatility,
            initial_cash, cost_model, max_drawdown_stop
        )


def _run_simple_backtest(
    close: pd.Series,
    position: pd.Series,
    ret: pd.Series,
    volatility: pd.Series,
    initial_cash: float,
    cost_model: CostModel,
) -> pd.DataFrame:
    """简单回测（无回撤止损）"""
    effective_position = position.copy()
    trades = effective_position.diff().abs().fillna(0.0)
    trade_costs = trades * cost_model.slippage_bps / 10000 * close
    strategy_ret = effective_position * ret - trade_costs / initial_cash
    equity = initial_cash * (1.0 + strategy_ret).cumprod()

    result = pd.DataFrame(index=close.index)
    result["close"] = close
    result["position"] = effective_position
    result["asset_ret"] = ret
    result["strategy_ret"] = strategy_ret
    result["trades"] = trades
    result["trade_cost"] = trade_costs
    result["equity"] = equity
    result["rolling_max"] = result["equity"].cummax()
    result["drawdown"] = result["equity"] / result["rolling_max"] - 1.0
    return result


def _run_backtest_with_drawdown_stop(
    close: pd.Series,
    position: pd.Series,
    ret: pd.Series,
    volatility: pd.Series,
    initial_cash: float,
    cost_model: CostModel,
    max_drawdown_stop: float,
) -> pd.DataFrame:
    """带回撤止损的回测"""
    if not (0.0 < max_drawdown_stop < 1.0):
        raise ValueError("max_drawdown_stop must be in (0, 1)")

    effective_position = pd.Series(0.0, index=position.index)
    strategy_ret = pd.Series(0.0, index=position.index)
    equity = pd.Series(0.0, index=position.index)
    trade_flag = pd.Series(0.0, index=position.index)
    trade_cost = pd.Series(0.0, index=position.index)

    peak_equity = initial_cash
    prev_pos = 0.0
    prev_equity = initial_cash
    stopped = False

    for i, idx in enumerate(position.index):
        if i == 0:
            curr_pos = 0.0
        else:
            desired = float(position.loc[idx])
            curr_pos = 0.0 if stopped else desired

        trade = abs(curr_pos - prev_pos)
        trade_cost_i = trade * cost_model.slippage_bps / 10000 * float(close.loc[idx])
        gross_ret = curr_pos * float(ret.loc[idx])
        net_ret = gross_ret - trade_cost_i / prev_equity
        curr_equity = prev_equity * (1.0 + net_ret)

        peak_equity = max(peak_equity, curr_equity)
        curr_drawdown = curr_equity / peak_equity - 1.0
        if curr_drawdown <= -max_drawdown_stop:
            stopped = True

        effective_position.loc[idx] = curr_pos
        strategy_ret.loc[idx] = net_ret
        equity.loc[idx] = curr_equity
        trade_flag.loc[idx] = trade
        trade_cost.loc[idx] = trade_cost_i

        prev_pos = curr_pos
        prev_equity = curr_equity

    result = pd.DataFrame(index=close.index)
    result["close"] = close
    result["position"] = effective_position
    result["asset_ret"] = ret
    result["strategy_ret"] = strategy_ret
    result["trades"] = trade_flag
    result["trade_cost"] = trade_cost
    result["equity"] = equity
    result["rolling_max"] = result["equity"].cummax()
    result["drawdown"] = result["equity"] / result["rolling_max"] - 1.0
    return result


def _empty_backtest_result(close, position) -> pd.DataFrame:
    """返回空回测结果"""
    empty_index = close.index if close is not None else pd.DatetimeIndex([])
    result = pd.DataFrame(index=empty_index)
    result["close"] = close
    result["position"] = position.reindex(empty_index) if position is not None else pd.Series(0.0, index=empty_index)
    result["asset_ret"] = pd.Series(dtype=float, index=empty_index)
    result["strategy_ret"] = pd.Series(dtype=float, index=empty_index)
    result["trades"] = pd.Series(dtype=float, index=empty_index)
    result["trade_cost"] = pd.Series(dtype=float, index=empty_index)
    result["equity"] = pd.Series(dtype=float, index=empty_index)
    result["rolling_max"] = pd.Series(dtype=float, index=empty_index)
    result["drawdown"] = pd.Series(dtype=float, index=empty_index)
    return result


def run_multi_symbol_backtest(
    symbols: List[str],
    close_data: Dict[str, pd.Series],
    positions: Dict[str, pd.Series],
    initial_cash: float = 100000.0,
    cost_model: Optional[CostModel] = None,
    weights: Optional[Dict[str, float]] = None,
) -> Tuple[pd.DataFrame, Dict[str, pd.DataFrame]]:
    """多标的组合回测

    Args:
        symbols: 标的列表
        close_data: 各标的收盘价字典
        positions: 各标的仓位字典
        initial_cash: 初始资金
        cost_model: 成本模型
        weights: 资金权重分配

    Returns:
        (组合结果字典, 各标的独立结果字典)
    """
    if cost_model is None:
        cost_model = CostModel()
    if weights is None:
        weights = {s: 1.0 / len(symbols) for s in symbols}

    symbol_results = {}
    aligned_index = None

    for symbol in symbols:
        close = close_data.get(symbol)
        pos = positions.get(symbol)
        if close is None or pos is None:
            continue

        bt = run_backtest_with_costs(
            close, pos, initial_cash * weights.get(symbol, 0),
            cost_model=cost_model
        )
        symbol_results[symbol] = bt

        if aligned_index is None:
            aligned_index = bt.index
        else:
            aligned_index = aligned_index.union(bt.index)

    if not symbol_results:
        return pd.DataFrame(), {}

    combined_ret = pd.Series(0.0, index=aligned_index)
    combined_equity = pd.Series(initial_cash, index=aligned_index)
    combined_position = pd.Series(0.0, index=aligned_index)

    for symbol, bt in symbol_results.items():
        w = weights.get(symbol, 0)
        aligned_bt = bt.reindex(aligned_index)
        combined_ret += aligned_bt["strategy_ret"].fillna(0) * w
        aligned_pos = aligned_bt["position"].fillna(0)
        combined_position = combined_position.combine_first(aligned_pos)

    combined_equity = initial_cash * (1.0 + combined_ret).cumprod()

    combined_result = pd.DataFrame(index=aligned_index)
    combined_result["strategy_ret"] = combined_ret
    combined_result["equity"] = combined_equity
    combined_result["rolling_max"] = combined_equity.cummax()
    combined_result["drawdown"] = combined_equity / combined_result["rolling_max"] - 1.0
    combined_result["position"] = combined_position

    return combined_result, symbol_results


def calculate_portfolio_metrics(
    bt: pd.DataFrame,
    benchmark: Optional[pd.Series] = None,
    trading_days: int = 252,
) -> dict:
    """计算组合绩效指标

    Args:
        bt: 回测结果
        benchmark: 基准收益率序列
        trading_days: 年化交易日数

    Returns:
        绩效指标字典
    """
    from src.backtest import summarize_metrics

    base_metrics = summarize_metrics(bt, trading_days)

    if benchmark is not None:
        benchmark_ret = benchmark.pct_change().fillna(0)
        strategy_ret = bt["strategy_ret"]
        correlation = strategy_ret.corr(benchmark_ret)
        tracking_error = (strategy_ret - benchmark_ret).std() * np.sqrt(trading_days)
        info_ratio = (
            (strategy_ret.mean() - benchmark_ret.mean()) * trading_days / tracking_error
            if tracking_error > 0 else 0
        )
        base_metrics.update({
            "correlation": float(correlation),
            "tracking_error": float(tracking_error),
            "information_ratio": float(info_ratio),
        })

    return base_metrics
