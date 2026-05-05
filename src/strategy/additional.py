from __future__ import annotations

import pandas as pd
import numpy as np
from src.strategy.base import BaseStrategy, StrategyParameter, StrategyResult, calculate_basic_metrics


class GridTradingStrategy(BaseStrategy):
    """网格交易策略"""
    name = "网格交易"
    description = "在固定价格区间内高抛低吸，适合震荡市场"
    category = "震荡"
    parameters = [
        StrategyParameter("grid_count", "int", 5, 2, 20, "网格数量"),
        StrategyParameter("grid_range", "float", 0.1, 0.02, 0.5, "网格范围（相对于基准价的百分比）"),
        StrategyParameter("position_per_grid", "float", 0.1, 0.01, 0.5, "每格仓位比例")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()
        base_price = df_out["Close"].iloc[0]
        grid_size = base_price * params["grid_range"] / params["grid_count"]

        df_out["position"] = 0.0
        current_grid = 0
        in_position = False

        for i in range(1, len(df_out)):
            price = df_out["Close"].iloc[i]

            if not in_position:
                grid_bottom = base_price - (current_grid + 1) * grid_size
                if price <= grid_bottom:
                    in_position = True
                    df_out.loc[df_out.index[i], "position"] = params["position_per_grid"]
            else:
                grid_top = base_price + current_grid * grid_size
                if price >= grid_top:
                    in_position = False
                    df_out.loc[df_out.index[i], "position"] = 0.0
                else:
                    df_out.loc[df_out.index[i], "position"] = params["position_per_grid"]

        df_out["position"] = df_out["position"].shift(1).fillna(0)
        df_out["position"] = df_out["position"].astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])

        return StrategyResult(df_out, metrics, [])


class MeanReversionStrategy(BaseStrategy):
    """均值回归策略"""
    name = "均值回归"
    description = "价格偏离均值过大时买入，回归时卖出"
    category = "震荡"
    parameters = [
        StrategyParameter("ma_period", "int", 20, 5, 100, "均值周期"),
        StrategyParameter("std_multiplier", "float", 2.0, 0.5, 5.0, "标准差倍数"),
        StrategyParameter("z_score_threshold", "float", 1.5, 0.5, 3.0, "Z-score阈值")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()

        df_out["ma"] = df_out["Close"].rolling(window=params["ma_period"]).mean()
        df_out["std"] = df_out["Close"].rolling(window=params["ma_period"]).std()
        df_out["upper_band"] = df_out["ma"] + params["std_multiplier"] * df_out["std"]
        df_out["lower_band"] = df_out["ma"] - params["std_multiplier"] * df_out["std"]
        df_out["z_score"] = (df_out["Close"] - df_out["ma"]) / (df_out["std"] + 1e-10)

        df_out["position"] = 0
        in_position = False

        for i in range(params["ma_period"], len(df_out)):
            z = df_out["z_score"].iloc[i]

            if not in_position and z < -params["z_score_threshold"]:
                in_position = True
                df_out.loc[df_out.index[i], "position"] = 1
            elif in_position and z >= 0:
                in_position = False
                df_out.loc[df_out.index[i], "position"] = 0
            elif in_position:
                df_out.loc[df_out.index[i], "position"] = 1

        df_out["position"] = df_out["position"].shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])

        return StrategyResult(df_out, metrics, [])


class PairsTradingStrategy(BaseStrategy):
    """配对交易策略（基础版）"""
    name = "配对交易"
    description = "做多一只股票同时做空另一只，配对交易回归"
    category = "套利"
    parameters = [
        StrategyParameter("lookback", "int", 60, 20, 200, "相关性计算回看周期"),
        StrategyParameter("entry_threshold", "float", 2.0, 0.5, 5.0, "入场阈值（标准差倍数）"),
        StrategyParameter("exit_threshold", "float", 0.5, 0.0, 2.0, "出场阈值（标准差倍数）")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()

        spread = df_out["Close"] - df_out["Close"].rolling(window=params["lookback"]).mean()
        spread_std = df_out["Close"].rolling(window=params["lookback"]).std()
        z_score = (df_out["Close"] - df_out["Close"].rolling(window=params["lookback"]).mean()) / (spread_std + 1e-10)

        df_out["spread"] = spread
        df_out["z_score"] = z_score

        df_out["position"] = 0
        in_pair = False

        for i in range(params["lookback"], len(df_out)):
            z = df_out["z_score"].iloc[i]

            if not in_pair and abs(z) > params["entry_threshold"]:
                in_pair = True
                if z > 0:
                    df_out.loc[df_out.index[i], "position"] = -1
                else:
                    df_out.loc[df_out.index[i], "position"] = 1
            elif in_pair and abs(z) < params["exit_threshold"]:
                in_pair = False
                df_out.loc[df_out.index[i], "position"] = 0
            elif in_pair:
                if z > 0:
                    df_out.loc[df_out.index[i], "position"] = -1
                else:
                    df_out.loc[df_out.index[i], "position"] = 1

        df_out["position"] = df_out["position"].shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])

        return StrategyResult(df_out, metrics, [])


class MomentumStrategy(BaseStrategy):
    """动量策略"""
    name = "动量策略"
    description = "追涨杀跌，基于近期动量"
    category = "趋势"
    parameters = [
        StrategyParameter("lookback", "int", 20, 5, 100, "动量回看周期"),
        StrategyParameter("threshold", "float", 0.02, 0.0, 0.2, "动量阈值")
    ]

    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()

        df_out["momentum"] = df_out["Close"].pct_change(params["lookback"])

        df_out["position"] = 0
        in_position = False

        for i in range(params["lookback"], len(df_out)):
            mom = df_out["momentum"].iloc[i]

            if not in_position and mom > params["threshold"]:
                in_position = True
                df_out.loc[df_out.index[i], "position"] = 1
            elif in_position and mom < 0:
                in_position = False
                df_out.loc[df_out.index[i], "position"] = 0
            elif in_position:
                df_out.loc[df_out.index[i], "position"] = 1

        df_out["position"] = df_out["position"].shift(1).fillna(0).astype(int)

        metrics = calculate_basic_metrics(df, df_out["position"])

        return StrategyResult(df_out, metrics, [])


STRATEGY_REGISTRY_THIRD = {
    "grid": GridTradingStrategy,
    "mean_reversion": MeanReversionStrategy,
    "pairs": PairsTradingStrategy,
    "momentum": MomentumStrategy
}
