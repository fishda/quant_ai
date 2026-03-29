"""反趋势策略 - 熊市做空"""
from __future__ import annotations

import pandas as pd
import numpy as np


def contrarian_sma_signals(
    close: pd.Series,
    short_window: int = 10,
    long_window: int = 40,
    volatility_filter: bool = True,
    vol_threshold: float = 0.15,
) -> pd.DataFrame:
    """反趋势SMA策略 - 做空趋势
    
    逻辑：
    - 当SMA_short < SMA_long（下跌趋势）→ 做空（position=-1）
    - 当SMA_short > SMA_long（上涨趋势）→ 空仓（position=0）
    - 可选波动率过滤：高波动时不开仓
    """
    sma_short = close.rolling(window=short_window, min_periods=1).mean()
    sma_long = close.rolling(window=long_window, min_periods=1).mean()
    
    # 基础做空信号：均线空头排列
    short_signal = (sma_short < sma_long).astype(int)
    
    # 波动率过滤
    if volatility_filter:
        returns = close.pct_change()
        volatility = returns.rolling(20).std() * np.sqrt(252)
        # 高波动时不做空（避免震荡假突破）
        vol_mask = volatility < vol_threshold
        short_signal = short_signal & vol_mask
    
    # 做空信号（-1表示做空，0表示空仓）
    position = -short_signal.astype(float)
    
    return pd.DataFrame({
        "close": close,
        "sma_short": sma_short,
        "sma_long": sma_long,
        "position": position,
        "signal": short_signal,
    })


def contrarian_rsi_signals(
    close: pd.Series,
    rsi_window: int = 14,
    overbought: float = 70,
    oversold: float = 30,
) -> pd.DataFrame:
    """RSI反趋势策略 - 超买做空，超卖平仓
    
    逻辑：
    - RSI > overbought（超买）→ 做空
    - RSI < oversold（超卖）→ 平仓或反向做多
    """
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=rsi_window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=rsi_window).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    
    # 信号生成
    short_signal = (rsi > overbought).astype(int)
    cover_signal = (rsi < oversold).astype(int)
    
    # 仓位状态
    position = pd.Series(0.0, index=close.index)
    in_short = False
    
    for i in range(len(close)):
        if short_signal.iloc[i] and not in_short:
            position.iloc[i] = -1.0
            in_short = True
        elif cover_signal.iloc[i] and in_short:
            position.iloc[i] = 0.0
            in_short = False
        elif in_short:
            position.iloc[i] = -1.0
    
    return pd.DataFrame({
        "close": close,
        "rsi": rsi,
        "position": position,
        "short_signal": short_signal,
        "cover_signal": cover_signal,
    })


def contrarian_bollinger_signals(
    close: pd.Series,
    window: int = 20,
    num_std: float = 2.0,
) -> pd.DataFrame:
    """布林带反趋势策略 - 触及上轨做空，触及下轨平仓
    
    逻辑：
    - 价格 > 上轨（超买）→ 做空
    - 价格 < 下轨（超卖）→ 平仓
    """
    sma = close.rolling(window=window).mean()
    std = close.rolling(window=window).std()
    upper_band = sma + num_std * std
    lower_band = sma - num_std * std
    
    # 信号
    short_signal = (close > upper_band).astype(int)
    cover_signal = (close < lower_band).astype(int)
    
    # 仓位状态
    position = pd.Series(0.0, index=close.index)
    in_short = False
    
    for i in range(len(close)):
        if short_signal.iloc[i] and not in_short:
            position.iloc[i] = -1.0
            in_short = True
        elif cover_signal.iloc[i] and in_short:
            position.iloc[i] = 0.0
            in_short = False
        elif in_short:
            position.iloc[i] = -1.0
    
    return pd.DataFrame({
        "close": close,
        "sma": sma,
        "upper_band": upper_band,
        "lower_band": lower_band,
        "position": position,
    })


def combined_contrarian_strategy(
    close: pd.Series,
    short_window: int = 10,
    long_window: int = 40,
    rsi_window: int = 14,
    rsi_threshold: float = 60,
) -> pd.DataFrame:
    """组合反趋势策略 - SMA + RSI
    
    需要同时满足：
    1. SMA空头排列（短期 < 长期）
    2. RSI > 阈值（市场超买）
    """
    sma_short = close.rolling(window=short_window, min_periods=1).mean()
    sma_long = close.rolling(window=long_window, min_periods=1).mean()
    
    # RSI计算
    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=rsi_window).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=rsi_window).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    
    # 组合信号
    sma_short_signal = (sma_short < sma_long)
    rsi_short_signal = (rsi > rsi_threshold)
    
    # 同时满足才做空
    short_signal = (sma_short_signal & rsi_short_signal).astype(int)
    
    position = -short_signal.astype(float)
    
    return pd.DataFrame({
        "close": close,
        "sma_short": sma_short,
        "sma_long": sma_long,
        "rsi": rsi,
        "position": position,
    })
