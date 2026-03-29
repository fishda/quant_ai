"""多因子组合策略 - SMA + 情绪 + 波动率"""
from __future__ import annotations

import pandas as pd
import numpy as np


def multi_factor_strategy(
    close: pd.Series,
    sentiment: pd.Series | None = None,
    short_window: int = 10,
    long_window: int = 40,
    sentiment_window: int = 5,
    sentiment_threshold: float = 0.1,
    volatility_window: int = 20,
    vol_threshold_low: float = 0.1,
    vol_threshold_high: float = 0.4,
    use_sma: bool = True,
    use_sentiment: bool = True,
    use_volatility: bool = True,
) -> pd.DataFrame:
    """多因子组合策略
    
    因子：
    1. SMA趋势因子：SMA_short > SMA_long
    2. 情绪因子：sentiment > threshold
    3. 波动率因子：volatility在合理区间 [low, high]
    
    信号逻辑：
    - 做多：SMA多头 AND 情绪正面 AND 波动率适中
    - 空仓：任一条件不满足
    
    参数：
        close: 价格序列
        sentiment: 情绪分数序列（可选）
        short_window: 短期均线周期
        long_window: 长期均线周期
        sentiment_window: 情绪平滑窗口
        sentiment_threshold: 情绪阈值
        volatility_window: 波动率计算窗口
        vol_threshold_low: 波动率下限（低于此值不交易）
        vol_threshold_high: 波动率上限（高于此值不交易）
    """
    # 1. SMA因子
    sma_short = close.rolling(window=short_window, min_periods=1).mean()
    sma_long = close.rolling(window=long_window, min_periods=1).mean()
    sma_signal = (sma_short > sma_long).astype(int) if use_sma else pd.Series(1, index=close.index)
    
    # 2. 情绪因子
    if use_sentiment and sentiment is not None:
        # 对齐情绪数据到交易日
        sentiment_aligned = sentiment.reindex(close.index, method='ffill').fillna(0)
        # 平滑情绪
        sentiment_smooth = sentiment_aligned.rolling(window=sentiment_window, min_periods=1).mean()
        sentiment_signal = (sentiment_smooth > sentiment_threshold).astype(int)
    else:
        sentiment_signal = pd.Series(1, index=close.index)
    
    # 3. 波动率因子
    if use_volatility:
        returns = close.pct_change()
        volatility = returns.rolling(window=volatility_window, min_periods=1).std() * np.sqrt(252)
        # 波动率适中才交易（太低没趋势，太高风险大）
        vol_signal = ((volatility >= vol_threshold_low) & (volatility <= vol_threshold_high)).astype(int)
    else:
        vol_signal = pd.Series(1, index=close.index)
    
    # 组合信号（所有因子都满足才做多）
    combined_signal = sma_signal & sentiment_signal & vol_signal
    position = combined_signal.astype(float)
    
    return pd.DataFrame({
        "close": close,
        "sma_short": sma_short,
        "sma_long": sma_long,
        "sma_signal": sma_signal,
        "sentiment": sentiment_smooth if use_sentiment and sentiment is not None else pd.Series(0, index=close.index),
        "sentiment_signal": sentiment_signal,
        "volatility": volatility if use_volatility else pd.Series(0, index=close.index),
        "vol_signal": vol_signal,
        "combined_signal": combined_signal,
        "position": position,
    })


def adaptive_multi_factor(
    close: pd.Series,
    sentiment: pd.Series | None = None,
    lookback: int = 60,
    short_window: int = 10,
    long_window: int = 40,
) -> pd.DataFrame:
    """自适应多因子策略 - 根据市场环境动态调整权重
    
    根据过去lookback天的表现动态调整各因子权重
    """
    # 基础因子计算
    sma_short = close.rolling(window=short_window, min_periods=1).mean()
    sma_long = close.rolling(window=long_window, min_periods=1).mean()
    sma_signal = (sma_short > sma_long).astype(int)
    
    if sentiment is not None:
        sentiment_aligned = sentiment.reindex(close.index, method='ffill').fillna(0)
        sentiment_smooth = sentiment_aligned.rolling(window=5, min_periods=1).mean()
    else:
        sentiment_smooth = pd.Series(0, index=close.index)
    
    returns = close.pct_change()
    volatility = returns.rolling(window=20, min_periods=1).std() * np.sqrt(252)
    
    # 自适应权重（基于动量）
    momentum = close.pct_change(lookback)
    
    # 权重计算
    w_sma = 0.4
    w_sentiment = 0.3
    w_vol = 0.3
    
    # 根据动量调整：强趋势时增加SMA权重，震荡时增加情绪权重
    sma_weight = w_sma * (1 + momentum.abs())
    sentiment_weight = w_sentiment * (1 + sentiment_smooth.abs())
    vol_weight = w_vol * np.exp(-volatility)  # 高波动时降低权重
    
    # 归一化权重
    total_weight = sma_weight + sentiment_weight + vol_weight
    sma_weight = sma_weight / total_weight
    sentiment_weight = sentiment_weight / total_weight
    vol_weight = vol_weight / total_weight
    
    # 组合得分
    score = (
        sma_signal * sma_weight +
        (sentiment_smooth > 0).astype(int) * sentiment_weight +
        (volatility < 0.3).astype(int) * vol_weight
    )
    
    # 生成信号（得分>0.6做多）
    position = (score > 0.6).astype(float)
    
    return pd.DataFrame({
        "close": close,
        "sma_short": sma_short,
        "sma_long": sma_long,
        "sentiment": sentiment_smooth,
        "volatility": volatility,
        "score": score,
        "position": position,
    })
