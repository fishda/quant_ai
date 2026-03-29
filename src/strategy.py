from __future__ import annotations

import pandas as pd


def sma_crossover_signals(close: pd.Series, short_window: int, long_window: int) -> pd.DataFrame:
    """双均线做多信号（long-only）：短期均线在上则持仓为 1，否则为 0。"""
    if short_window >= long_window:
        raise ValueError("short_window must be smaller than long_window")

    out = pd.DataFrame(index=close.index)
    out["close"] = close
    out["sma_short"] = close.rolling(short_window).mean()
    out["sma_long"] = close.rolling(long_window).mean()

    raw_signal = (out["sma_short"] > out["sma_long"]).astype(int)
    out["position"] = raw_signal.shift(1).fillna(0).astype(int)
    return out


def sma_crossover_with_sentiment_signals(
    close: pd.Series,
    short_window: int,
    long_window: int,
    sentiment_score: pd.Series,
    sentiment_window: int = 5,
    sentiment_threshold: float = 0.0,
) -> pd.DataFrame:
    """情绪增强版信号：双均线信号 * 情绪过滤器。

    - base position: SMA_short > SMA_long (shifted by 1 bar)
    - sentiment_filter: rolling(mean(sentiment_score)) > threshold (shifted by 1 bar)
    - final position: base_position * sentiment_filter
    """
    # 1）先计算纯 SMA 仓位（并整体 shift 1 根K，避免未来函数）
    base = sma_crossover_signals(close, short_window, long_window)

    # 2）把情绪序列对齐到价格交易日，并用 rolling 平滑情绪（同样 shift 1 根K）
    sent = sentiment_score.reindex(close.index, fill_value=0.0)
    sent_avg = sent.rolling(sentiment_window).mean()

    raw_filter = (sent_avg > sentiment_threshold).astype(int)
    filter_pos = raw_filter.shift(1).fillna(0).astype(int)

    base["sentiment_avg"] = sent_avg
    base["sentiment_filter"] = filter_pos
    base["position"] = (base["position"] * filter_pos).astype(int)
    return base
