from __future__ import annotations

import pandas as pd
import numpy as np
from src.strategy.base import BaseStrategy, StrategyParameter, StrategyResult, calculate_basic_metrics
from services.stock_picker_service import (
    calculate_momentum_indicators,
    calculate_momentum_score,
    calculate_5day_up_probability,
)


class MomentumStockPicker(BaseStrategy):
    """动量选股器 - 筛选未来5日上涨概率大的股票"""
    name = "动量选股器"
    description = "基于技术指标综合评分筛选未来5日上涨概率大的股票"
    category = "选股"

    parameters = [
        StrategyParameter("min_score", "float", 60, 0, 100, "最小动量评分"),
        StrategyParameter("use_volume", "bool", True, description="考虑成交量因子"),
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float | bool]) -> StrategyResult:
        df_out = df.copy()

        indicators = calculate_momentum_indicators(df_out)
        if not indicators:
            df_out["position"] = 0
            return StrategyResult(df_out, {"error": "数据不足"}, [])

        min_score = params.get("min_score", 60)
        score, reasons = calculate_momentum_score(indicators)

        predicted_return, up_prob = calculate_5day_up_probability(df_out, indicators)

        if score >= min_score:
            df_out["position"] = 1
        else:
            df_out["position"] = 0

        df_out["momentum_score"] = score
        df_out["up_probability"] = up_prob
        df_out["predicted_return"] = predicted_return
        df_out["reasons"] = "|".join(reasons) if reasons else ""

        metrics = {
            "momentum_score": score,
            "up_probability": up_prob,
            "predicted_return": predicted_return,
            "reasons": reasons,
            "rsi": indicators.get("rsi", 0),
            "macd_hist": indicators.get("macd_hist", 0),
            "vol_ratio": indicators.get("vol_ratio", 0),
            "momentum_20d": indicators.get("momentum_20d", 0),
        }

        return StrategyResult(df_out, metrics, [])


class MomentumScoreStrategy(BaseStrategy):
    """纯动量评分策略 - 根据动量评分生成持仓信号"""
    name = "动量评分"
    description = "基于动量评分生成交易信号"
    category = "趋势"

    parameters = [
        StrategyParameter("buy_threshold", "float", 70, 0, 100, "买入评分阈值"),
        StrategyParameter("sell_threshold", "float", 40, 0, 100, "卖出评分阈值"),
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()

        indicators = calculate_momentum_indicators(df_out)
        if not indicators:
            df_out["position"] = 0
            return StrategyResult(df_out, {"error": "数据不足"}, [])

        score, _ = calculate_momentum_score(indicators)

        buy_threshold = params.get("buy_threshold", 70)
        sell_threshold = params.get("sell_threshold", 40)

        df_out["momentum_score"] = score

        position = 0
        positions = []
        in_position = False

        for i in range(len(df_out)):
            current_score = df_out["momentum_score"].iloc[i] if i < len(df_out) else 0

            if not in_position and current_score >= buy_threshold:
                position = 1
                in_position = True
            elif in_position and current_score <= sell_threshold:
                position = 0
                in_position = False
            elif in_position:
                position = 1
            else:
                position = 0

            positions.append(position)

        df_out["position"] = pd.Series(positions, index=df_out.index).shift(1).fillna(0)

        metrics = calculate_basic_metrics(df, df_out["position"])
        metrics["momentum_score"] = score

        return StrategyResult(df_out, metrics, [])


STRATEGY_REGISTRY_MOMENTUM = {
    "momentum_stock_picker": MomentumStockPicker,
    "momentum_score": MomentumScoreStrategy,
}
