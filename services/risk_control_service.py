from __future__ import annotations

from typing import Any
from dataclasses import dataclass
from datetime import datetime, timedelta
import pandas as pd
import numpy as np


@dataclass
class RiskRule:
    """风控规则"""
    name: str
    enabled: bool = True
    action: str = "stop"  # "stop", "alert", "reduce"


@dataclass
class StopLossRule(RiskRule):
    """止损规则"""
    threshold: float = 0.05  # 止损比例


@dataclass
class TakeProfitRule(RiskRule):
    """止盈规则"""
    threshold: float = 0.15  # 止盈比例


@dataclass
class TrailingStopRule(RiskRule):
    """追踪止损规则"""
    threshold: float = 0.10  # 回调比例
    activation: float = 0.05  # 激活条件（盈利达到此比例后启用）


@dataclass
class TimeStopRule(RiskRule):
    """时间止损规则"""
    max_hold_days: int = 20  # 最大持仓天数


@dataclass
class VolatilityStopRule(RiskRule):
    """波动率止损规则"""
    threshold_multiplier: float = 3.0  # ATR倍数


@dataclass
class PositionLimitRule(RiskRule):
    """仓位限制规则"""
    max_position_pct: float = 0.20  # 最大仓位比例


@dataclass
class DrawdownStopRule(RiskRule):
    """回撤止损规则"""
    threshold: float = 0.15  # 最大回撤比例


class RiskControlEngine:
    """智能风控引擎"""

    def __init__(
        self,
        stop_loss_pct: float = 0.05,
        take_profit_pct: float = 0.15,
        trailing_stop_pct: float = 0.10,
        trailing_activation_pct: float = 0.05,
        max_hold_days: int = 20,
        volatility_threshold: float = 3.0,
        max_position_pct: float = 0.20,
        max_drawdown_pct: float = 0.15
    ):
        self.stop_loss_pct = stop_loss_pct
        self.take_profit_pct = take_profit_pct
        self.trailing_stop_pct = trailing_stop_pct
        self.trailing_activation_pct = trailing_activation_pct
        self.max_hold_days = max_hold_days
        self.volatility_threshold = volatility_threshold
        self.max_position_pct = max_position_pct
        self.max_drawdown_pct = max_drawdown_pct

        self.highest_price = 0.0
        self.entry_date = None
        self.alerts = []

    def init_position(self, entry_price: float, entry_date: datetime) -> None:
        """初始化持仓信息"""
        self.highest_price = entry_price
        self.entry_date = entry_date
        self.alerts = []

    def update_highest_price(self, current_price: float) -> None:
        """更新最高价"""
        if current_price > self.highest_price:
            self.highest_price = current_price

    def check_stop_loss(self, current_price: float, entry_price: float) -> dict[str, Any]:
        """检查止损"""
        loss_pct = (entry_price - current_price) / entry_price

        if loss_pct >= self.stop_loss_pct:
            return {
                "triggered": True,
                "rule": "stop_loss",
                "action": "stop",
                "loss_pct": loss_pct,
                "message": f"触发止损！亏损 {loss_pct:.2%}"
            }

        return {"triggered": False}

    def check_take_profit(self, current_price: float, entry_price: float) -> dict[str, Any]:
        """检查止盈"""
        profit_pct = (current_price - entry_price) / entry_price

        if profit_pct >= self.take_profit_pct:
            return {
                "triggered": True,
                "rule": "take_profit",
                "action": "stop",
                "profit_pct": profit_pct,
                "message": f"触发止盈！盈利 {profit_pct:.2%}"
            }

        return {"triggered": False}

    def check_trailing_stop(self, current_price: float, entry_price: float) -> dict[str, Any]:
        """检查追踪止损"""
        profit_pct = (current_price - entry_price) / entry_price

        if profit_pct >= self.trailing_activation_pct:
            # 追踪止损：基于最高价的回撤计算
            pullback_pct = (self.highest_price - current_price) / self.highest_price if self.highest_price > 0 else 0

            if pullback_pct >= self.trailing_stop_pct:
                actual_profit = (current_price - entry_price) / entry_price
                return {
                    "triggered": True,
                    "rule": "trailing_stop",
                    "action": "stop",
                    "profit_pct": actual_profit,
                    "message": f"触发追踪止损！盈利 {actual_profit:.2%}"
                }

        return {"triggered": False}

    def check_time_stop(self, current_date: datetime) -> dict[str, Any]:
        """检查时间止损"""
        if self.entry_date is None:
            return {"triggered": False}

        hold_days = (current_date - self.entry_date).days

        if hold_days >= self.max_hold_days:
            return {
                "triggered": True,
                "rule": "time_stop",
                "action": "stop",
                "hold_days": hold_days,
                "message": f"触发时间止损！持仓 {hold_days} 天"
            }

        return {"triggered": False}

    def check_volatility_stop(self, current_price: float, atr: float, entry_price: float) -> dict[str, Any]:
        """检查波动率止损"""
        if atr <= 0:
            return {"triggered": False}

        price_range_pct = atr / current_price

        if price_range_pct >= self.volatility_threshold * 0.01:
            loss_pct = (entry_price - current_price) / entry_price
            if loss_pct >= self.volatility_threshold * price_range_pct:
                return {
                    "triggered": True,
                    "rule": "volatility_stop",
                    "action": "stop",
                    "loss_pct": loss_pct,
                    "message": f"触发波动率止损！亏损 {loss_pct:.2%}"
                }

        return {"triggered": False}

    def check_position_limit(self, current_position_pct: float) -> dict[str, Any]:
        """检查仓位限制"""
        if current_position_pct > self.max_position_pct:
            return {
                "triggered": True,
                "rule": "position_limit",
                "action": "reduce",
                "current_pct": current_position_pct,
                "message": f"仓位超限！当前 {current_position_pct:.2%}，限制 {self.max_position_pct:.2%}"
            }

        return {"triggered": False}

    def check_drawdown_limit(self, current_drawdown: float) -> dict[str, Any]:
        """检查回撤限制"""
        if current_drawdown >= self.max_drawdown_pct:
            return {
                "triggered": True,
                "rule": "drawdown_limit",
                "action": "stop",
                "drawdown": current_drawdown,
                "message": f"触发回撤限制！当前回撤 {current_drawdown:.2%}"
            }

        return {"triggered": False}

    def check_all(
        self,
        current_price: float,
        current_date: datetime,
        current_position_pct: float = 0.0,
        current_drawdown: float = 0.0,
        atr: float = 0.0
    ) -> list[dict[str, Any]]:
        """
        检查所有风控规则

        Returns:
            触发规则列表
        """
        if self.entry_date is None:
            return []

        self.update_highest_price(current_price)
        triggered_rules = []

        checks = [
            self.check_stop_loss(current_price, self.get_entry_price()),
            self.check_take_profit(current_price, self.get_entry_price()),
            self.check_trailing_stop(current_price, self.get_entry_price()),
            self.check_time_stop(current_date),
            self.check_volatility_stop(current_price, atr, self.get_entry_price()),
            self.check_position_limit(current_position_pct),
            self.check_drawdown_limit(current_drawdown)
        ]

        for result in checks:
            if result.get("triggered", False):
                triggered_rules.append(result)
                self.alerts.append(result)

        return triggered_rules

    def get_entry_price(self) -> float:
        """获取入场价格（需要在init_position时设置）"""
        return getattr(self, '_entry_price', 0.0)

    def set_entry_price(self, price: float) -> None:
        """设置入场价格"""
        self._entry_price = price


def calculate_atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    """计算 ATR（Average True Range）"""
    high_low = df["High"] - df["Low"]
    high_close = (df["High"] - df["Close"].shift()).abs()
    low_close = (df["Low"] - df["Close"].shift()).abs()
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    atr = true_range.rolling(window=period).mean()
    return atr


def simulate_risk_control(
    df: pd.DataFrame,
    entry_date_idx: int,
    entry_price: float,
    stop_loss_pct: float = 0.05,
    take_profit_pct: float = 0.15,
    trailing_stop_pct: float = 0.10,
    trailing_activation_pct: float = 0.05,
    max_hold_days: int = 20
) -> dict[str, Any]:
    """
    模拟风控效果

    Args:
        df: 价格数据
        entry_date_idx: 入场日期索引
        entry_price: 入场价格
        stop_loss_pct: 止损比例
        take_profit_pct: 止盈比例
        trailing_stop_pct: 追踪止损比例
        trailing_activation_pct: 追踪止损激活比例
        max_hold_days: 最大持仓天数

    Returns:
        风控结果
    """
    engine = RiskControlEngine(
        stop_loss_pct=stop_loss_pct,
        take_profit_pct=take_profit_pct,
        trailing_stop_pct=trailing_stop_pct,
        trailing_activation_pct=trailing_activation_pct,
        max_hold_days=max_hold_days
    )

    engine.init_position(entry_price, df.index[entry_date_idx])
    engine.set_entry_price(entry_price)

    highest_price = entry_price
    exit_reason = None
    exit_price = 0
    exit_date_idx = entry_date_idx

    for i in range(entry_date_idx, min(entry_date_idx + max_hold_days + 10, len(df))):
        current_price = df["Close"].iloc[i]
        current_date = df.index[i]

        if i > entry_date_idx:
            engine.update_highest_price(current_price)

        triggered = engine.check_all(
            current_price=current_price,
            current_date=current_date
        )

        if triggered:
            exit_reason = triggered[0]["rule"]
            exit_price = current_price
            exit_date_idx = i
            break

        if current_date > df.index[entry_date_idx] + timedelta(days=max_hold_days):
            exit_reason = "max_hold_days"
            exit_price = current_price
            exit_date_idx = i
            break

    holding_days = exit_date_idx - entry_date_idx
    profit_pct = (exit_price - entry_price) / entry_price if entry_price > 0 else 0

    return {
        "entry_date": df.index[entry_date_idx],
        "exit_date": df.index[exit_date_idx],
        "entry_price": entry_price,
        "exit_price": exit_price,
        "exit_reason": exit_reason,
        "holding_days": holding_days,
        "profit_pct": profit_pct,
        "highest_price": highest_price,
        "alerts": engine.alerts
    }
