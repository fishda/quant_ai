"""策略模块"""

from src.strategy.sma import sma_crossover_signals, sma_crossover_with_sentiment_signals
from src.strategy.lstm import LSTMModel, FeatureEngine, SignalGenerator
from src.strategy.classic import get_all_strategies as _get_classic_strategies
from src.strategy.advanced import (
    TurtleTradingStrategy,
    DonchianChannelStrategy,
    ATRChannelBreakoutStrategy,
    RSIDivergenceStrategy,
)
from src.strategy.additional import (
    GridTradingStrategy,
    MeanReversionStrategy,
    PairsTradingStrategy,
    MomentumStrategy,
)
from src.strategy.momentum_selector import (
    MomentumStockPicker,
    MomentumScoreStrategy,
)

def get_all_strategies():
    """获取所有策略（包括经典策略和高级策略）"""
    classic = _get_classic_strategies()
    advanced = [
        TurtleTradingStrategy,
        DonchianChannelStrategy,
        ATRChannelBreakoutStrategy,
        RSIDivergenceStrategy,
    ]
    additional = [
        GridTradingStrategy,
        MeanReversionStrategy,
        PairsTradingStrategy,
        MomentumStrategy,
    ]
    momentum = [
        MomentumStockPicker,
        MomentumScoreStrategy,
    ]
    return classic + advanced + additional + momentum


def get_strategy_by_category(category: str):
    """按分类获取策略"""
    all_strategies = get_all_strategies()
    return [s for s in all_strategies if s.category == category]


def get_strategy_by_name(name: str):
    """按名称获取策略"""
    all_strategies = get_all_strategies()
    for s in all_strategies:
        if s.name == name:
            return s
    return None

__all__ = [
    "sma_crossover_signals",
    "sma_crossover_with_sentiment_signals",
    "LSTMModel",
    "FeatureEngine",
    "SignalGenerator",
    "get_all_strategies",
    "TurtleTradingStrategy",
    "DonchianChannelStrategy",
    "ATRChannelBreakoutStrategy",
    "RSIDivergenceStrategy",
    "GridTradingStrategy",
    "MeanReversionStrategy",
    "PairsTradingStrategy",
    "MomentumStrategy",
    "MomentumStockPicker",
    "MomentumScoreStrategy",
]
