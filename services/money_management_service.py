from __future__ import annotations

from typing import Any
import pandas as pd
import numpy as np


def calculate_kelly_fraction(win_rate: float, avg_win: float, avg_loss: float) -> float:
    """
    凯利公式计算仓位比例
    
    Kelly % = W - (1-W)/R
    其中 W = 胜率, R = 盈亏比
    """
    if avg_loss == 0 or win_rate <= 0 or win_rate >= 1:
        return 0.0

    win_loss_ratio = avg_win / avg_loss
    kelly_pct = win_rate - (1 - win_rate) / win_loss_ratio

    kelly_pct = max(0.0, min(kelly_pct, 1.0))

    return kelly_pct * 0.5


def calculate_fixed_ratio_position(
    total_capital: float,
    position_size: float,
    risk_per_trade: float = 0.02
) -> float:
    """固定比例仓位"""
    return total_capital * risk_per_trade


def calculate_volatility_adjusted_position(
    total_capital: float,
    target_volatility: float,
    current_volatility: float,
    base_position: float = 1.0
) -> float:
    """波动性调整仓位"""
    if current_volatility <= 0:
        return base_position

    adjustment_factor = target_volatility / current_volatility
    adjustment_factor = max(0.25, min(adjustment_factor, 4.0))

    return base_position * adjustment_factor


def calculate_max_drawdown_protection(
    current_drawdown: float,
    max_drawdown_limit: float,
    base_position: float
) -> float:
    """最大回撤保护仓位"""
    if current_drawdown >= max_drawdown_limit:
        return 0.0

    if current_drawdown > max_drawdown_limit * 0.5:
        reduction = (current_drawdown - max_drawdown_limit * 0.5) / (max_drawdown_limit * 0.5)
        return base_position * (1 - reduction * 0.5)

    return base_position


def calculate_position_with_risk_management(
    total_capital: float,
    entry_price: float,
    stop_loss_pct: float,
    win_rate: float = 0.5,
    avg_win_pct: float = 0.05,
    avg_loss_pct: float = 0.03,
    current_volatility: float = 0.02,
    current_drawdown: float = 0.0,
    max_drawdown_limit: float = 0.2,
    method: str = "kelly"
) -> dict[str, Any]:
    """
    综合资金管理计算
    
    Args:
        total_capital: 总资金
        entry_price: 入场价格
        stop_loss_pct: 止损百分比
        win_rate: 胜率
        avg_win_pct: 平均盈利百分比
        avg_loss_pct: 平均亏损百分比
        current_volatility: 当前波动率
        current_drawdown: 当前回撤
        max_drawdown_limit: 最大回撤限制
        method: 仓位计算方法 ("kelly", "fixed", "volatility")
    
    Returns:
        包含仓位信息的字典
    """
    risk_per_share = entry_price * stop_loss_pct

    if method == "kelly":
        kelly_pct = calculate_kelly_fraction(win_rate, avg_win_pct, avg_loss_pct)
        raw_position_value = total_capital * kelly_pct

    elif method == "fixed":
        risk_amount = total_capital * 0.02
        raw_position_value = risk_amount / stop_loss_pct

    elif method == "volatility":
        target_vol = 0.15
        base_position = total_capital * 0.1
        volatility_adj = calculate_volatility_adjusted_position(
            total_capital, target_vol, current_volatility, base_position
        )
        raw_position_value = volatility_adj

    else:
        raw_position_value = total_capital * 0.1

    if current_drawdown > 0:
        drawdown_protection = calculate_max_drawdown_protection(
            current_drawdown, max_drawdown_limit, 1.0
        )
        raw_position_value *= drawdown_protection

    position_shares = int(raw_position_value / entry_price)
    position_value = position_shares * entry_price
    risk_amount = position_shares * risk_per_share
    risk_pct = risk_amount / total_capital if total_capital > 0 else 0

    return {
        "position_shares": position_shares,
        "position_value": position_value,
        "position_pct": position_value / total_capital if total_capital > 0 else 0,
        "risk_amount": risk_amount,
        "risk_pct": risk_pct,
        "kelly_pct": calculate_kelly_fraction(win_rate, avg_win_pct, avg_loss_pct) if method == "kelly" else 0,
        "method": method,
        "drawdown_protection": calculate_max_drawdown_protection(current_drawdown, max_drawdown_limit, 1.0)
    }


def split_position_among_signals(
    total_capital: float,
    signals: list[dict[str, Any]],
    method: str = "equal"
) -> list[dict[str, Any]]:
    """
    将仓位分配到多个信号
    
    Args:
        total_capital: 总资金
        signals: 信号列表，每个包含 symbol, confidence 等
        method: 分配方法 ("equal", "confidence")
    
    Returns:
        带仓位信息的信号列表
    """
    if not signals:
        return []

    if method == "equal":
        per_signal_capital = total_capital / len(signals)
        for signal in signals:
            signal["allocated_capital"] = per_signal_capital

    elif method == "confidence":
        total_confidence = sum(s.get("confidence", 1.0) for s in signals)
        if total_confidence > 0:
            for signal in signals:
                confidence = signal.get("confidence", 1.0)
                signal["allocated_capital"] = total_capital * (confidence / total_confidence)
        else:
            per_signal_capital = total_capital / len(signals)
            for signal in signals:
                signal["allocated_capital"] = per_signal_capital

    for signal in signals:
        entry_price = signal.get("entry_price", signal.get("current_price", 100))
        allocated = signal.get("allocated_capital", 0)
        signal["shares"] = int(allocated / entry_price) if entry_price > 0 else 0
        signal["position_value"] = signal["shares"] * entry_price

    return signals


def calculate_position_size_from_stop_loss(
    total_capital: float,
    entry_price: float,
    stop_loss_price: float,
    risk_pct: float = 0.02
) -> dict[str, Any]:
    """
    基于止损计算仓位
    
    Args:
        total_capital: 总资金
        entry_price: 入场价格
        stop_loss_price: 止损价格
        risk_pct: 风险百分比
    
    Returns:
        仓位信息
    """
    risk_per_share = abs(entry_price - stop_loss_price)
    risk_amount = total_capital * risk_pct

    max_shares = int(risk_amount / risk_per_share) if risk_per_share > 0 else 0
    position_value = max_shares * entry_price
    actual_risk_pct = (max_shares * risk_per_share) / total_capital if total_capital > 0 else 0

    return {
        "position_shares": max_shares,
        "position_value": position_value,
        "position_pct": position_value / total_capital if total_capital > 0 else 0,
        "risk_per_share": risk_per_share,
        "actual_risk_pct": actual_risk_pct,
        "entry_price": entry_price,
        "stop_loss_price": stop_loss_price
    }
