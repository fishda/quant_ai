from __future__ import annotations

import pandas as pd
import numpy as np
from src.strategy.base import BaseStrategy, StrategyParameter, StrategyResult, calculate_basic_metrics


class EMAStrategy(BaseStrategy):
    """EMA 双均线策略"""
    name = "EMA 双均线"
    description = "短期 EMA 上穿长期 EMA 买入，下穿卖出"
    category = "趋势"
    parameters = [
        StrategyParameter("ema_short", "int", 10, 1, 100, "短期均线周期"),
        StrategyParameter("ema_long", "int", 40, 1, 200, "长期均线周期")
    ]
    
    def generate_signals(self, df: pd.DataFrame, params: dict[str, int]) -> StrategyResult:
        df_out = df.copy()
        df_out["ema_short"] = df_out["Close"].ewm(span=params["ema_short"], adjust=False).mean()
        df_out["ema_long"] = df_out["Close"].ewm(span=params["ema_long"], adjust=False).mean()
        
        # 信号生成
        df_out["signal"] = 0
        df_out.loc[df_out["ema_short"] > df_out["ema_long"], "signal"] = 1
        df_out.loc[df_out["ema_short"] <= df_out["ema_long"], "signal"] = 0
        
        # 仓位（延迟1天执行，避免未来函数）
        df_out["position"] = df_out["signal"].shift(1).fillna(0).astype(int)
        
        metrics = calculate_basic_metrics(df, df_out["position"])
        
        return StrategyResult(
            signals=df_out,
            metrics=metrics,
            trades=[]  # calculate_basic_metrics 已经返回了交易
        )


class MACDStrategy(BaseStrategy):
    """MACD 策略"""
    name = "MACD 策略"
    description = "MACD 金叉买入，死叉卖出"
    category = "趋势"
    parameters = [
        StrategyParameter("macd_fast", "int", 12, 1, 50, "快线周期"),
        StrategyParameter("macd_slow", "int", 26, 1, 100, "慢线周期"),
        StrategyParameter("macd_signal", "int", 9, 1, 50, "信号线周期")
    ]
    
    def generate_signals(self, df: pd.DataFrame, params: dict[str, int]) -> StrategyResult:
        df_out = df.copy()
        
        ema_fast = df_out["Close"].ewm(span=params["macd_fast"], adjust=False).mean()
        ema_slow = df_out["Close"].ewm(span=params["macd_slow"], adjust=False).mean()
        df_out["macd_line"] = ema_fast - ema_slow
        df_out["signal_line"] = df_out["macd_line"].ewm(span=params["macd_signal"], adjust=False).mean()
        df_out["macd_hist"] = df_out["macd_line"] - df_out["signal_line"]
        
        # 信号
        df_out["signal"] = 0
        df_out.loc[df_out["macd_line"] > df_out["signal_line"], "signal"] = 1
        df_out.loc[df_out["macd_line"] <= df_out["signal_line"], "signal"] = 0
        
        df_out["position"] = df_out["signal"].shift(1).fillna(0).astype(int)
        
        metrics = calculate_basic_metrics(df, df_out["position"])
        
        return StrategyResult(df_out, metrics, [])


class BollingerBandsStrategy(BaseStrategy):
    """布林带策略"""
    name = "布林带策略"
    description = "价格跌破下轨买入，突破上轨卖出（均值回归）"
    category = "震荡"
    parameters = [
        StrategyParameter("bb_period", "int", 20, 1, 100, "布林带周期"),
        StrategyParameter("bb_std", "float", 2.0, 0.5, 5.0, "标准差倍数")
    ]
    
    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()
        
        df_out["sma_mid"] = df_out["Close"].rolling(window=params["bb_period"]).mean()
        std = df_out["Close"].rolling(window=params["bb_period"]).std()
        df_out["bb_upper"] = df_out["sma_mid"] + std * params["bb_std"]
        df_out["bb_lower"] = df_out["sma_mid"] - std * params["bb_std"]
        
        # 信号
        df_out["signal"] = 0
        df_out.loc[df_out["Close"] <= df_out["bb_lower"], "signal"] = 1  # 跌破下轨买入
        df_out.loc[df_out["Close"] >= df_out["bb_upper"], "signal"] = 0  # 突破上轨卖出
        
        # 持仓直到卖出信号
        df_out["position"] = 0
        in_position = False
        for i in range(1, len(df_out)):
            if not in_position and df_out["signal"].iloc[i] == 1:
                in_position = True
            if in_position and df_out["Close"].iloc[i] >= df_out["bb_upper"].iloc[i]:
                in_position = False
            df_out["position"].iloc[i] = 1 if in_position else 0
        
        df_out["position"] = df_out["position"].shift(1).fillna(0).astype(int)
        
        metrics = calculate_basic_metrics(df, df_out["position"])
        
        return StrategyResult(df_out, metrics, [])


class KDJStrategy(BaseStrategy):
    """KDJ 策略"""
    name = "KDJ 策略"
    description = "K 上穿 D 金叉买入，下穿死叉卖出"
    category = "反转"
    parameters = [
        StrategyParameter("k_period", "int", 9, 1, 30, "K 值周期"),
        StrategyParameter("k_smooth", "int", 3, 1, 10, "K 值平滑"),
        StrategyParameter("d_smooth", "int", 3, 1, 10, "D 值平滑")
    ]
    
    def generate_signals(self, df: pd.DataFrame, params: dict[str, int]) -> StrategyResult:
        df_out = df.copy()
        
        low_min = df_out["Low"].rolling(window=params["k_period"]).min()
        high_max = df_out["High"].rolling(window=params["k_period"]).max()
        
        rsv = (df_out["Close"] - low_min) / (high_max - low_min + 1e-10) * 100
        df_out["k"] = rsv.ewm(com=params["k_smooth"] - 1, adjust=False).mean()
        df_out["d"] = df_out["k"].ewm(com=params["d_smooth"] - 1, adjust=False).mean()
        df_out["j"] = 3 * df_out["k"] - 2 * df_out["d"]
        
        # 信号
        df_out["signal"] = 0
        df_out.loc[df_out["k"] > df_out["d"], "signal"] = 1
        df_out.loc[df_out["k"] <= df_out["d"], "signal"] = 0
        
        df_out["position"] = df_out["signal"].shift(1).fillna(0).astype(int)
        
        metrics = calculate_basic_metrics(df, df_out["position"])
        
        return StrategyResult(df_out, metrics, [])


class WilliamsStrategy(BaseStrategy):
    """威廉指标策略"""
    name = "威廉指标策略"
    description = "W&R 超卖区买入，超买区卖出"
    category = "反转"
    parameters = [
        StrategyParameter("wr_period", "int", 14, 1, 50, "威廉指标周期"),
        StrategyParameter("wr_oversold", "float", -80.0, -100.0, -50.0, "超卖线"),
        StrategyParameter("wr_overbought", "float", -20.0, -50.0, 0.0, "超买线")
    ]
    
    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()
        
        high_max = df_out["High"].rolling(window=params["wr_period"]).max()
        low_min = df_out["Low"].rolling(window=params["wr_period"]).min()
        df_out["wr"] = (high_max - df_out["Close"]) / (high_max - low_min + 1e-10) * -100
        
        # 信号
        df_out["signal"] = 0
        df_out["position"] = 0
        
        in_position = False
        for i in range(len(df_out)):
            if not in_position and df_out["wr"].iloc[i] <= params["wr_oversold"]:
                in_position = True
            elif in_position and df_out["wr"].iloc[i] >= params["wr_overbought"]:
                in_position = False
            df_out["position"].iloc[i] = 1 if in_position else 0
        
        df_out["position"] = df_out["position"].shift(1).fillna(0).astype(int)
        
        metrics = calculate_basic_metrics(df, df_out["position"])
        
        return StrategyResult(df_out, metrics, [])


class RSIStrategy(BaseStrategy):
    """RSI 策略"""
    name = "RSI 策略"
    description = "RSI 超卖买入，超买卖出"
    category = "反转"
    parameters = [
        StrategyParameter("rsi_period", "int", 14, 1, 50, "RSI 周期"),
        StrategyParameter("rsi_oversold", "float", 30.0, 0.0, 50.0, "超卖线"),
        StrategyParameter("rsi_overbought", "float", 70.0, 50.0, 100.0, "超买线")
    ]
    
    def generate_signals(self, df: pd.DataFrame, params: dict[str, int | float]) -> StrategyResult:
        df_out = df.copy()
        
        delta = df_out["Close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=params["rsi_period"]).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=params["rsi_period"]).mean()
        rs = gain / (loss + 1e-10)
        df_out["rsi"] = 100 - (100 / (1 + rs))
        
        # 信号
        df_out["signal"] = 0
        df_out["position"] = 0
        
        in_position = False
        for i in range(len(df_out)):
            if not in_position and df_out["rsi"].iloc[i] <= params["rsi_oversold"]:
                in_position = True
            elif in_position and df_out["rsi"].iloc[i] >= params["rsi_overbought"]:
                in_position = False
            df_out["position"].iloc[i] = 1 if in_position else 0
        
        df_out["position"] = df_out["position"].shift(1).fillna(0).astype(int)
        
        metrics = calculate_basic_metrics(df, df_out["position"])
        
        return StrategyResult(df_out, metrics, [])


# 策略注册表
STRATEGY_REGISTRY = {
    "ema": EMAStrategy,
    "macd": MACDStrategy,
    "bollinger": BollingerBandsStrategy,
    "kdj": KDJStrategy,
    "williams": WilliamsStrategy,
    "rsi": RSIStrategy
}


def get_all_strategies() -> list[BaseStrategy]:
    """获取所有策略"""
    return list(STRATEGY_REGISTRY.values())


def get_strategy_by_name(name: str) -> BaseStrategy | None:
    """通过名称获取策略"""
    return STRATEGY_REGISTRY.get(name.lower())
