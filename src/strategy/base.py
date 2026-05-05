from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any
import pandas as pd
import numpy as np


@dataclass
class StrategyParameter:
    """策略参数"""
    name: str
    type: str  # "int", "float", "bool"
    default: Any
    min_value: Any | None = None
    max_value: Any | None = None
    description: str = ""


@dataclass
class StrategyResult:
    """策略结果"""
    signals: pd.DataFrame  # 包含 position 列的DataFrame
    metrics: dict[str, Any]  # 策略指标
    trades: list[dict[str, Any]]  # 交易记录


class BaseStrategy(ABC):
    """策略基类"""
    
    name: str = ""
    description: str = ""
    category: str = ""  # "趋势", "反转", "震荡", "组合"
    parameters: list[StrategyParameter] = []
    
    @abstractmethod
    def generate_signals(self, df: pd.DataFrame, params: dict[str, Any]) -> StrategyResult:
        """
        生成交易信号
        
        Args:
            df: 包含 OHLCV 的 DataFrame
            params: 策略参数字典
        
        Returns:
            StrategyResult 包含信号、指标和交易记录
        """
        pass
    
    @classmethod
    def get_default_params(cls) -> dict[str, Any]:
        """获取默认参数"""
        return {p.name: p.default for p in cls.parameters}
    
    @classmethod
    def get_parameter_info(cls) -> dict[str, StrategyParameter]:
        """获取参数信息"""
        return {p.name: p for p in cls.parameters}


def calculate_basic_metrics(price_df: pd.DataFrame, position: pd.Series) -> dict[str, Any]:
    """计算基本策略指标"""
    df = price_df.copy()
    df["position"] = position
    
    # 计算收益率
    df["benchmark_return"] = df["Close"].pct_change()
    df["strategy_return"] = df["position"].shift(1) * df["benchmark_return"]
    
    # 累计收益
    df["benchmark_cum"] = (1 + df["benchmark_return"]).cumprod()
    df["strategy_cum"] = (1 + df["strategy_return"]).cumprod()
    
    # 回撤
    df["cum_max"] = df["strategy_cum"].cummax()
    df["drawdown"] = (df["cum_max"] - df["strategy_cum"]) / df["cum_max"]
    
    # 计算胜率等指标
    trades = []
    current_pos = 0
    entry_price = 0
    
    for i in range(1, len(df)):
        if df["position"].iloc[i-1] == 0 and df["position"].iloc[i] != 0:
            # 开仓
            current_pos = df["position"].iloc[i]
            entry_price = df["Close"].iloc[i]
        elif df["position"].iloc[i-1] != 0 and df["position"].iloc[i] == 0:
            # 平仓
            exit_price = df["Close"].iloc[i]
            pct_return = (exit_price - entry_price) / entry_price * current_pos
            trades.append({
                "entry_date": df.index[i-1],
                "exit_date": df.index[i],
                "entry_price": entry_price,
                "exit_price": exit_price,
                "return": pct_return,
                "profit": pct_return > 0
            })
            current_pos = 0
    
    if current_pos != 0:
        # 当前持仓
        trades.append({
            "entry_date": df.index[np.where(df["position"] != 0)[0][0]],
            "exit_date": None,
            "entry_price": entry_price,
            "exit_price": df["Close"].iloc[-1],
            "return": (df["Close"].iloc[-1] - entry_price) / entry_price * current_pos,
            "profit": None
        })
    
    # 计算指标
    total_return = df["strategy_cum"].iloc[-1] - 1 if len(df) > 0 else 0
    benchmark_return = df["benchmark_cum"].iloc[-1] - 1 if len(df) > 0 else 0
    max_drawdown = df["drawdown"].max() if len(df) > 0 else 0
    
    winning_trades = [t for t in trades if t["profit"] is True]
    total_closed_trades = [t for t in trades if t["profit"] is not None]
    win_rate = len(winning_trades) / len(total_closed_trades) if total_closed_trades else 0
    
    # 夏普比率 (假设无风险利率为0)
    annual_factor = 252
    strategy_returns = df["strategy_return"].dropna()
    sharpe = 0
    if len(strategy_returns) > 0:
        annual_return = strategy_returns.mean() * annual_factor
        annual_vol = strategy_returns.std() * np.sqrt(annual_factor)
        if annual_vol > 0:
            sharpe = annual_return / annual_vol
    
    return {
        "total_return": total_return,
        "benchmark_return": benchmark_return,
        "excess_return": total_return - benchmark_return,
        "max_drawdown": max_drawdown,
        "win_rate": win_rate,
        "sharpe_ratio": sharpe,
        "total_trades": len(trades),
        "winning_trades": len(winning_trades),
        "losing_trades": len(total_closed_trades) - len(winning_trades)
    }
