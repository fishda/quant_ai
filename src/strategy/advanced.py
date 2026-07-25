from __future__ import annotations

import pandas as pd
import numpy as np
from src.strategy.base import BaseStrategy, StrategyParameter, StrategyResult, calculate_basic_metrics


def _compute_true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    """Compute True Range indicator."""
    high_low = high - low
    high_close = (high - close.shift()).abs()
    low_close = (low - close.shift()).abs()
    return pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)


def _vectorized_position_from_signals(
    entry_signal: pd.Series,
    exit_signal: pd.Series,
    index,
) -> pd.Series:
    """Convert entry/exit signals to position series.

    Args:
        entry_signal: Boolean series, True when should enter long
        exit_signal: Boolean series, True when should exit
        index: Index for output series

    Returns:
        Position series (0 or 1), aligned to index
    """
    target_index = pd.Index(index)
    n = len(target_index)

    if len(entry_signal) == n and not entry_signal.index.equals(target_index):
        entry = pd.Series(entry_signal.to_numpy(), index=target_index).astype(bool)
        exit_sig = pd.Series(exit_signal.to_numpy(), index=target_index).astype(bool)
    else:
        entry = entry_signal.reindex(target_index, fill_value=False).astype(bool)
        exit_sig = exit_signal.reindex(target_index, fill_value=False).astype(bool)

    position_values: list[int] = []
    in_position = 0
    prev_entry = False
    for enter, exit_now in zip(entry, exit_sig):
        if exit_now:
            in_position = 0
        elif enter and not prev_entry:
            in_position = 1
        prev_entry = bool(enter)
        position_values.append(in_position)

    return pd.Series(position_values, index=target_index, dtype=int)


class TurtleTradingStrategy(BaseStrategy):
    """海龟交易策略"""
    name = "海龟交易"
    description = "价格突破N日高低点时买入，跌破N日高低点时卖出"
    category = "趋势"
    parameters = [
        StrategyParameter("entry_period", "int", 20, 1, 100, "入场通道周期"),
        StrategyParameter("exit_period", "int", 10, 1, 50, "出场通道周期"),
        StrategyParameter("atr_period", "int", 20, 1, 50, "ATR周期")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int]) -> StrategyResult:
        entry_period = params["entry_period"]
        exit_period = params["exit_period"]
        atr_period = params["atr_period"]

        df_out = df.copy()
        high = df_out["High"]
        low = df_out["Low"]

        highest_high = high.rolling(window=entry_period).max()
        lowest_low = low.rolling(window=entry_period).min()
        exit_high = high.rolling(window=exit_period).max()
        exit_low = low.rolling(window=exit_period).min()

        df_out["atr"] = _compute_true_range(high, low, df_out["Close"]).rolling(window=atr_period).mean()

        entry_cond = high > highest_high.shift(1)
        exit_cond = low < exit_low.shift(1)

        raw_position = _vectorized_position_from_signals(entry_cond, exit_cond, df_out.index)
        df_out["position"] = raw_position.shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])
        return StrategyResult(df_out, metrics, [])


class DonchianChannelStrategy(BaseStrategy):
    """唐奇安通道策略"""
    name = "唐奇安通道"
    description = "价格突破唐奇安通道上轨买入，跌破下轨卖出"
    category = "趋势"
    parameters = [
        StrategyParameter("channel_period", "int", 20, 1, 100, "通道周期"),
        StrategyParameter("exit_period", "int", 10, 1, 50, "退出周期")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int]) -> StrategyResult:
        channel_period = params["channel_period"]
        exit_period = params["exit_period"]

        df_out = df.copy()
        close = df_out["Close"]
        high = df_out["High"]
        low = df_out["Low"]

        upper_channel = high.rolling(window=channel_period).max()
        lower_channel = low.rolling(window=channel_period).min()
        df_out["mid_line"] = (upper_channel + lower_channel) / 2

        entry_cond = close > upper_channel.shift(1)
        exit_cond = close < lower_channel.shift(1)

        raw_position = _vectorized_position_from_signals(entry_cond, exit_cond, df_out.index)
        df_out["position"] = raw_position.shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])
        return StrategyResult(df_out, metrics, [])


class ATRChannelBreakoutStrategy(BaseStrategy):
    """ATR通道突破策略"""
    name = "ATR通道突破"
    description = "价格突破ATR调整后的通道时买入"
    category = "趋势"
    parameters = [
        StrategyParameter("channel_period", "int", 20, 1, 100, "通道周期"),
        StrategyParameter("atr_multiplier", "float", 2.0, 0.5, 10.0, "ATR倍数"),
        StrategyParameter("atr_period", "int", 14, 1, 50, "ATR周期")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        channel_period = params["channel_period"]
        atr_multiplier = params["atr_multiplier"]
        atr_period = params["atr_period"]

        df_out = df.copy()
        high = df_out["High"]
        low = df_out["Low"]
        close = df_out["Close"]

        mid_line = close.rolling(window=channel_period).mean()
        atr = _compute_true_range(high, low, close).rolling(window=atr_period).mean()

        upper_channel = mid_line + atr_multiplier * atr
        lower_channel = mid_line - atr_multiplier * atr

        entry_cond = close > upper_channel.shift(1)
        exit_cond = close < lower_channel.shift(1)

        raw_position = _vectorized_position_from_signals(entry_cond, exit_cond, df_out.index)
        df_out["position"] = raw_position.shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])
        return StrategyResult(df_out, metrics, [])


class RSIDivergenceStrategy(BaseStrategy):
    """RSI背离策略"""
    name = "RSI背离"
    description = "价格创新低但RSI未创新低时买入（底背离）"
    category = "反转"
    parameters = [
        StrategyParameter("rsi_period", "int", 14, 1, 50, "RSI周期"),
        StrategyParameter("lookback", "int", 20, 5, 100, "背离检测回看周期"),
        StrategyParameter("rsi_oversold", "float", 30.0, 0.0, 50.0, "RSI超卖线"),
        StrategyParameter("rsi_overbought", "float", 70.0, 50.0, 100.0, "RSI超买线")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        rsi_period = params["rsi_period"]
        lookback = params["lookback"]
        rsi_oversold = params["rsi_oversold"]
        rsi_overbought = params["rsi_overbought"]

        df_out = df.copy()
        close = df_out["Close"]

        delta = close.diff()
        gain = delta.where(delta > 0, 0).rolling(window=rsi_period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=rsi_period).mean()
        rs = gain / (loss + 1e-10)
        df_out["rsi"] = 100 - (100 / (1 + rs))

        rolling_low = close.rolling(window=lookback, min_periods=lookback).min()
        rolling_rsi_low = df_out["rsi"].rolling(window=lookback, min_periods=lookback).min()

        price_making_new_low = close < rolling_low.shift(1)
        rsi_not_making_new_low = df_out["rsi"] > rolling_rsi_low.shift(1)
        rsi_oversold_condition = df_out["rsi"] < rsi_oversold

        bullish_divergence = price_making_new_low & rsi_not_making_new_low & rsi_oversold_condition

        exit_cond = df_out["rsi"] > rsi_overbought

        raw_position = _vectorized_position_from_signals(bullish_divergence, exit_cond, df_out.index)
        df_out["position"] = raw_position.shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])
        return StrategyResult(df_out, metrics, [])


STRATEGY_REGISTRY_EXT = {
    "turtle": TurtleTradingStrategy,
    "donchian": DonchianChannelStrategy,
    "atr_channel": ATRChannelBreakoutStrategy,
    "rsi_divergence": RSIDivergenceStrategy
}
