from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
import json
import os
import pandas as pd
import numpy as np
from src.data_fetch import get_price_data

_CONFIG_PATH = "configs/stock_pools.json"

# 默认股票池配置
_DEFAULT_POOLS = {
    "沪深300": [
        {"symbol": "510300.SS", "name": "华泰柏瑞沪深300ETF"},
        {"symbol": "510330.SS", "name": "华夏沪深300ETF"},
        {"symbol": "159919.SZ", "name": "嘉实沪深300ETF"},
        {"symbol": "510360.SS", "name": "广发沪深300ETF"},
        {"symbol": "510310.SS", "name": "易方达沪深300ETF"},
        {"symbol": "515180.SS", "name": "易方达中证红利ETF"},
        {"symbol": "159915.SZ", "name": "易方达创业板ETF"},
        {"symbol": "512100.SS", "name": "华夏中证1000ETF"},
        {"symbol": "512480.SS", "name": "国联安中证半导体ETF"}
    ],
    "中证500": [
        {"symbol": "510500.SS", "name": "南方中证500ETF"},
        {"symbol": "510510.SS", "name": "广发中证500ETF"},
        {"symbol": "159922.SZ", "name": "嘉实中证500ETF"},
        {"symbol": "510580.SS", "name": "平安中证500ETF"},
        {"symbol": "512500.SS", "name": "华夏中证500ETF"},
        {"symbol": "159935.SZ", "name": "南方中证500ETF"},
        {"symbol": "510590.SS", "name": "天弘中证500ETF"},
        {"symbol": "159937.SZ", "name": "华夏中证500ETF"}
    ],
    "创业板": [
        {"symbol": "159915.SZ", "name": "易方达创业板ETF"},
        {"symbol": "159952.SZ", "name": "易方达创业板ETF"},
        {"symbol": "159956.SZ", "name": "平安创业板ETF"},
        {"symbol": "159977.SZ", "name": "天弘创业板ETF"},
        {"symbol": "512900.SS", "name": "华安中证500ETF"}
    ],
    "热门ETF": [
        {"symbol": "512690.SS", "name": "国泰中证全指证券公司ETF"},
        {"symbol": "510300.SS", "name": "华泰柏瑞沪深300ETF"},
        {"symbol": "515180.SS", "name": "易方达中证红利ETF"},
        {"symbol": "512480.SS", "name": "国联安中证半导体ETF"},
        {"symbol": "513050.SS", "name": "易方达中证海外中国互联网50ETF"},
        {"symbol": "159915.SZ", "name": "易方达创业板ETF"},
        {"symbol": "512100.SS", "name": "华夏中证1000ETF"},
        {"symbol": "510500.SS", "name": "南方中证500ETF"},
        {"symbol": "518880.SS", "name": "国泰黄金ETF"},
        {"symbol": "513100.SS", "name": "博时标普500ETF"}
    ],
    "用户自选": [
        {"symbol": "000783.SZ", "name": "长江电力"},
        {"symbol": "600221.SS", "name": "海南航空"},
        {"symbol": "605299.SS", "name": "重庆银行"},
        {"symbol": "002805.SZ", "name": "丰元股份"},
        {"symbol": "600400.SS", "name": "红豆股份"},
        {"symbol": "688598.SS", "name": "金博股份"},
        {"symbol": "000710.SZ", "name": "贝达药业"},
        {"symbol": "000901.SZ", "name": "航天科技"},
        {"symbol": "600276.SS", "name": "恒瑞医药"},
        {"symbol": "600203.SS", "name": "福日电子"},
        {"symbol": "600192.SS", "name": "长城电工"},
        {"symbol": "002664.SZ", "name": "信质电机"},
        {"symbol": "300153.SZ", "name": "科泰电源"},
        {"symbol": "600726.SS", "name": "华电能源"},
        {"symbol": "002361.SZ", "name": "神剑股份"},
        {"symbol": "600396.SS", "name": "金山股份"},
        {"symbol": "300821.SZ", "name": "东岳硅材"},
        {"symbol": "600519.SS", "name": "贵州茅台"}
    ]
}


def _load_pools() -> dict:
    """从配置文件加载股票池"""
    if os.path.exists(_CONFIG_PATH):
        try:
            with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data.get("pools", _DEFAULT_POOLS)
        except Exception:
            return _DEFAULT_POOLS
    return _DEFAULT_POOLS


def _save_pools(pools: dict) -> None:
    """保存股票池到配置文件"""
    os.makedirs(os.path.dirname(_CONFIG_PATH), exist_ok=True)
    with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"pools": pools}, f, ensure_ascii=False, indent=2)


def _get_price_data_with_fallback(symbol: str, start: str, end: str) -> pd.DataFrame | None:
    """获取价格数据，支持多数据源降级"""
    sources = ["finshare", "yfinance"]

    for source in sources:
        try:
            df = get_price_data(
                symbol=symbol,
                start=start,
                end=end,
                source=source,
                use_cache=True
            )
            if not df.empty:
                return df
        except Exception:
            continue

    return None


def get_stock_name(symbol: str) -> str:
    """获取股票名称"""
    pools = _load_pools()
    for pool_name, stocks in pools.items():
        for stock in stocks:
            if stock["symbol"] == symbol:
                return stock["name"]
    return symbol


def get_stock_name_with_code(symbol: str) -> str:
    """获取股票名称（带代码）"""
    name = get_stock_name(symbol)
    return f"{name} ({symbol})"


def get_available_pools() -> list[str]:
    """获取可用股票池列表"""
    pools = _load_pools()
    return list(pools.keys())


def get_pool_symbols(pool_name: str, custom_symbols: str = "") -> list[str]:
    """获取股票池标的列表"""
    if pool_name == "自定义":
        symbols = [s.strip() for s in custom_symbols.split(",") if s.strip()]
        return symbols
    pools = _load_pools()
    if pool_name in pools:
        return [stock["symbol"] for stock in pools[pool_name]]
    return []


def get_pool_stocks(pool_name: str) -> list[dict]:
    """获取股票池的完整股票信息（包含名称）"""
    pools = _load_pools()
    return pools.get(pool_name, [])


def add_stock_to_pool(pool_name: str, symbol: str, name: str = "") -> bool:
    """
    向股票池添加股票
    
    Args:
        pool_name: 股票池名称
        symbol: 股票代码（如 000001.SZ）
        name: 股票名称（可选）
    
    Returns:
        是否添加成功
    """
    pools = _load_pools()
    
    if pool_name not in pools:
        return False
    
    # 检查是否已存在
    for stock in pools[pool_name]:
        if stock["symbol"] == symbol:
            return False
    
    pools[pool_name].append({"symbol": symbol, "name": name if name else symbol})
    _save_pools(pools)
    return True


def remove_stock_from_pool(pool_name: str, symbol: str) -> bool:
    """
    从股票池删除股票
    
    Args:
        pool_name: 股票池名称
        symbol: 股票代码
    
    Returns:
        是否删除成功
    """
    pools = _load_pools()
    
    if pool_name not in pools:
        return False
    
    original_count = len(pools[pool_name])
    pools[pool_name] = [stock for stock in pools[pool_name] if stock["symbol"] != symbol]
    
    if len(pools[pool_name]) < original_count:
        _save_pools(pools)
        return True
    
    return False


def update_stock_name(pool_name: str, symbol: str, new_name: str) -> bool:
    """
    更新股票名称
    
    Args:
        pool_name: 股票池名称
        symbol: 股票代码
        new_name: 新名称
    
    Returns:
        是否更新成功
    """
    pools = _load_pools()
    
    if pool_name not in pools:
        return False
    
    for stock in pools[pool_name]:
        if stock["symbol"] == symbol:
            stock["name"] = new_name
            _save_pools(pools)
            return True
    
    return False


def create_new_pool(pool_name: str) -> bool:
    """
    创建新股票池
    
    Args:
        pool_name: 新股票池名称
    
    Returns:
        是否创建成功
    """
    pools = _load_pools()
    
    if pool_name in pools:
        return False
    
    pools[pool_name] = []
    _save_pools(pools)
    return True


def delete_pool(pool_name: str) -> bool:
    """
    删除股票池
    
    Args:
        pool_name: 股票池名称
    
    Returns:
        是否删除成功
    """
    pools = _load_pools()
    
    if pool_name not in pools:
        return False
    
    del pools[pool_name]
    _save_pools(pools)
    return True


def calculate_technical_indicators(df: pd.DataFrame) -> dict[str, Any]:
    """计算技术指标"""
    if df.empty or len(df) < 60:
        return {}

    close = df["Close"]

    ma5 = close.rolling(5).mean().iloc[-1]
    ma10 = close.rolling(10).mean().iloc[-1]
    ma20 = close.rolling(20).mean().iloc[-1]
    ma60 = close.rolling(60).mean().iloc[-1]

    current_price = close.iloc[-1]

    delta = close.diff()
    gain = (delta.where(delta > 0, 0)).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    current_rsi = rsi.iloc[-1] if not rsi.empty else 50

    ema12 = close.ewm(span=12).mean()
    ema26 = close.ewm(span=26).mean()
    macd_line = ema12 - ema26
    signal_line = macd_line.ewm(span=9).mean()
    macd_hist = macd_line - signal_line
    current_macd_hist = macd_hist.iloc[-1] if not macd_hist.empty else 0

    sma20 = close.rolling(20).mean()
    std20 = close.rolling(20).std()
    upper_band = sma20 + 2 * std20
    lower_band = sma20 - 2 * std20
    bb_pos = (current_price - lower_band.iloc[-1]) / (upper_band.iloc[-1] - lower_band.iloc[-1]) if (upper_band.iloc[-1] - lower_band.iloc[-1]) != 0 else 0.5

    vol = df["Volume"]
    avg_vol = vol.rolling(20).mean().iloc[-1]
    current_vol = vol.iloc[-1]
    vol_ratio = current_vol / avg_vol if avg_vol > 0 else 1

    prev_close = close.iloc[-2] if len(close) > 1 else current_price
    change_pct = (current_price - prev_close) / prev_close * 100

    return {
        "current_price": current_price,
        "change_pct": change_pct,
        "ma5": ma5,
        "ma10": ma10,
        "ma20": ma20,
        "ma60": ma60,
        "rsi": current_rsi,
        "macd_hist": current_macd_hist,
        "bb_position": bb_pos,
        "volume_ratio": vol_ratio,
        "price_above_ma5": current_price > ma5,
        "price_above_ma20": current_price > ma20,
        "price_above_ma60": current_price > ma60,
    }


def calculate_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """计算RSI"""
    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))


def calculate_macd(close: pd.Series) -> tuple:
    """计算MACD，返回(DIF, DEA, MACD柱)"""
    ema12 = close.ewm(span=12).mean()
    ema26 = close.ewm(span=26).mean()
    dif = ema12 - ema26
    dea = dif.ewm(span=9).mean()
    macd_hist = (dif - dea) * 2
    return dif, dea, macd_hist


def calculate_momentum_indicators(df: pd.DataFrame) -> dict[str, Any]:
    """计算动量选股所需的技术指标"""
    if df.empty or len(df) < 60:
        return {}

    close = df["Close"]
    volume = df["Volume"]

    ma5 = close.rolling(5).mean()
    ma10 = close.rolling(10).mean()
    ma20 = close.rolling(20).mean()
    ma60 = close.rolling(60).mean()

    current_price = close.iloc[-1]

    ema12 = close.ewm(span=12).mean()
    ema26 = close.ewm(span=26).mean()
    dif = ema12 - ema26
    dea = dif.ewm(span=9).mean()
    macd_hist = (dif - dea) * 2

    delta = close.diff()
    gain = delta.where(delta > 0, 0).rolling(14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(14).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))

    avg_vol = volume.rolling(20).mean()
    vol_ratio = volume / avg_vol

    momentum_5d = close.pct_change(5)
    momentum_20d = close.pct_change(20)

    return {
        "current_price": current_price,
        "ma5": ma5.iloc[-1],
        "ma10": ma10.iloc[-1],
        "ma20": ma20.iloc[-1],
        "ma60": ma60.iloc[-1],
        "ma5_series": ma5,
        "ma10_series": ma10,
        "ma20_series": ma20,
        "dif": dif.iloc[-1],
        "dif_prev": dif.iloc[-3],
        "macd_hist": macd_hist.iloc[-1],
        "macd_hist_series": macd_hist,
        "rsi": rsi.iloc[-1],
        "rsi_series": rsi,
        "rsi_slope": rsi.diff().rolling(5).mean().iloc[-1],
        "vol_ratio": vol_ratio.iloc[-1],
        "momentum_5d": momentum_5d.iloc[-1],
        "momentum_20d": momentum_20d.iloc[-1],
        "price": close,
    }


def calculate_momentum_score(indicators: dict[str, Any]) -> tuple[int, list[str]]:
    """
    计算动量评分（满分100分）

    返回: (总分, 入围原因列表)
    """
    score = 0
    reasons = []

    ma5 = indicators.get("ma5")
    ma10 = indicators.get("ma10")
    ma20 = indicators.get("ma20")
    if ma5 is not None and ma10 is not None and ma20 is not None:
        if not (pd.isna(ma5) or pd.isna(ma10) or pd.isna(ma20)):
            if ma5 > ma10 > ma20:
                score += 20
                reasons.append("均线多头排列(5>10>20)")

    momentum_20d = indicators.get("momentum_20d", 0)
    if momentum_20d is not None and not pd.isna(momentum_20d) and momentum_20d > 0:
        score += 20
        reasons.append("20日动量为正")

    macd_hist = indicators.get("macd_hist", 0)
    if macd_hist is not None and not pd.isna(macd_hist) and macd_hist > 0:
        score += 10
        reasons.append("MACD柱正值")

    dif_now = indicators.get("dif", 0)
    dif_prev = indicators.get("dif_prev", 0)
    if dif_now is not None and dif_prev is not None:
        if not (pd.isna(dif_now) or pd.isna(dif_prev)):
            if dif_now > 0 and dif_prev <= 0:
                score += 15
                reasons.append("MACD黄金交叉")

    rsi = indicators.get("rsi", 50)
    if rsi is not None and not pd.isna(rsi):
        if 40 <= rsi <= 70:
            score += 10
            reasons.append("RSI处于适中区间(40-70)")

    rsi_slope = indicators.get("rsi_slope", 0)
    if rsi_slope is not None and not pd.isna(rsi_slope) and rsi_slope > 0:
        score += 10
        reasons.append("RSI斜率为正(走强中)")

    vol_ratio = indicators.get("vol_ratio", 0)
    if vol_ratio is not None and not pd.isna(vol_ratio) and vol_ratio > 1.0:
        score += 15
        reasons.append("量比>1.0(资金关注)")

    return score, reasons


def calculate_5day_up_probability(df: pd.DataFrame, indicators: dict[str, Any]) -> tuple[float, float]:
    """
    基于历史统计计算未来5日上涨概率和预测收益率

    Args:
        df: 价格数据
        indicators: 技术指标

    Returns:
        (预测收益率, 上涨概率)
    """
    if df is None or len(df) < 120:
        return 0.0, 50.0

    rsi = indicators.get("rsi", 50)
    macd_hist = indicators.get("macd_hist", 0)
    ma5 = indicators.get("ma5", 0)
    ma20 = indicators.get("ma20", 0)
    
    ma5_above_ma20 = False
    if ma5 is not None and ma20 is not None:
        if not (pd.isna(ma5) or pd.isna(ma20)):
            ma5_above_ma20 = ma5 > ma20
    
    vol_ratio = indicators.get("vol_ratio", 1)
    rsi_slope = indicators.get("rsi_slope", 0)

    base_return = 0.0
    base_prob = 50.0

    if rsi is not None and not pd.isna(rsi):
        if rsi < 30:
            base_return += 0.5
            base_prob += 10
        elif 30 <= rsi < 50:
            base_return += 0.3
            base_prob += 5
        elif 50 <= rsi <= 70:
            base_return += 0.2
            base_prob += 5

    if macd_hist is not None and not pd.isna(macd_hist) and macd_hist > 0:
        base_return += 0.3
        base_prob += 10

    if ma5_above_ma20:
        base_return += 0.2
        base_prob += 5

    if vol_ratio is not None and not pd.isna(vol_ratio):
        if vol_ratio > 1.5:
            base_return += 0.4
            base_prob += 10
        elif vol_ratio > 1.0:
            base_return += 0.2
            base_prob += 5

    if rsi_slope is not None and not pd.isna(rsi_slope) and rsi_slope > 0:
        base_return += 0.2
        base_prob += 5

    return base_return, min(base_prob, 95.0)


def find_5day_up_patterns(df: pd.DataFrame) -> list[dict[str, Any]]:
    """
    识别常见的5日上涨形态

    Returns:
        形态列表
    """
    if df is None or len(df) < 60:
        return []

    patterns = []
    close = df["Close"]
    volume = df["Volume"]

    ma5 = close.rolling(5).mean()
    ma20 = close.rolling(20).mean()

    rsi = calculate_rsi(close, 14)
    macd = calculate_macd(close)
    macd_hist = macd[2]

    avg_vol = volume.rolling(20).mean()

    for i in range(30, len(df) - 5):
        window_vol = volume.iloc[i-10:i]
        current_vol = volume.iloc[i]
        is_low_vol = current_vol < avg_vol.iloc[i] * 0.8

        rsi_before = rsi.iloc[i-5:i].mean()
        rsi_now = rsi.iloc[i]
        rsi_recovery = rsi_before < 40 and rsi_now > rsi_before + 10

        bb_std = close.rolling(20).std().iloc[i]
        bb_lower = ma20.iloc[i] - 2 * bb_std
        near_lower_band = bb_lower * 0.98 <= close.iloc[i] <= bb_lower * 1.02

        if is_low_vol and rsi_recovery:
            patterns.append({
                "形态": "缩量整固+RSI回升",
                "日期": df.index[i],
                "后续5日收益": f"{((close.iloc[i+5] / close.iloc[i]) - 1) * 100:.2f}%"
            })

        if near_lower_band and rsi_recovery:
            patterns.append({
                "形态": "布林下轨支撑+RSI回升",
                "日期": df.index[i],
                "后续5日收益": f"{((close.iloc[i+5] / close.iloc[i]) - 1) * 100:.2f}%"
            })

        if macd_hist.iloc[i-3] < 0 and macd_hist.iloc[i] > 0:
            patterns.append({
                "形态": "MACD金叉",
                "日期": df.index[i],
                "后续5日收益": f"{((close.iloc[i+5] / close.iloc[i]) - 1) * 100:.2f}%"
            })

    return patterns[:10]


def screen_momentum_stocks(
    pool_name: str,
    custom_symbols: str = "",
    min_score: float = 60,
    pool_size: int = 50
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    动量选股：筛选未来5日上涨概率大的股票

    Args:
        pool_name: 股票池名称
        custom_symbols: 自定义标的代码
        min_score: 最小动量评分（默认60分）
        pool_size: 股票池大小

    Returns:
        (选股结果列表, 错误列表)
    """
    symbols = get_pool_symbols(pool_name, custom_symbols)
    if not symbols:
        return [], ["未选择任何标的"]

    end_date = datetime.now()
    start_date = end_date - timedelta(days=120)

    results = []
    errors = []

    for symbol in symbols:
        try:
            df = _get_price_data_with_fallback(
                symbol=symbol,
                start=start_date.strftime("%Y-%m-%d"),
                end=end_date.strftime("%Y-%m-%d")
            )

            if df is None or df.empty or len(df) < 60:
                errors.append(f"{symbol}: 数据不足")
                continue

            indicators = calculate_momentum_indicators(df)
            if not indicators:
                continue

            score, reasons = calculate_momentum_score(indicators)

            if score < min_score:
                continue

            predicted_return, up_prob = calculate_5day_up_probability(df, indicators)

            result = {
                "标的": symbol,
                "股票名称": get_stock_name(symbol),
                "动量评分": score,
                "5日预测涨幅": f"{predicted_return:.2f}%",
                "上涨概率": f"{up_prob:.0f}%",
                "当前RSI": f"{indicators['rsi']:.1f}",
                "MACD状态": "多头" if indicators["macd_hist"] > 0 else "空头",
                "量比": f"{indicators['vol_ratio']:.2f}",
                "20日动量": f"{indicators['momentum_20d']*100:.2f}%",
                "入选原因": " | ".join(reasons)
            }
            results.append(result)

        except Exception as e:
            errors.append(f"{symbol}: {str(e)}")

    results.sort(key=lambda x: x["动量评分"], reverse=True)
    return results[:pool_size], errors


def screen_stocks(
    pool_name: str,
    custom_symbols: str = "",
    min_price: float = 0,
    max_price: float = 1e6,
    min_rsi: float = 0,
    max_rsi: float = 100,
    require_ma5_above_ma20: bool = False,
    require_price_above_ma20: bool = False,
    require_macd_positive: bool = False,
    min_vol_ratio: float = 0,
    sort_by: str = "综合评分"
) -> tuple[list[dict[str, Any]], list[str]]:
    """
    筛选股票

    返回: (筛选结果列表, 错误列表)
    """
    symbols = get_pool_symbols(pool_name, custom_symbols)
    if not symbols:
        return [], ["未选择任何标的"]

    end_date = datetime.now()
    start_date = end_date - timedelta(days=120)

    results = []
    errors = []

    for symbol in symbols:
        try:
            df = _get_price_data_with_fallback(
                symbol=symbol,
                start=start_date.strftime("%Y-%m-%d"),
                end=end_date.strftime("%Y-%m-%d")
            )

            if df is None or df.empty:
                errors.append(f"{symbol}: 无数据")
                continue

            indicators = calculate_technical_indicators(df)
            if not indicators:
                continue

            if indicators["current_price"] < min_price or indicators["current_price"] > max_price:
                continue

            if indicators["rsi"] < min_rsi or indicators["rsi"] > max_rsi:
                continue

            if require_ma5_above_ma20 and not (indicators["ma5"] > indicators["ma20"]):
                continue

            if require_price_above_ma20 and not indicators["price_above_ma20"]:
                continue

            if require_macd_positive and not (indicators["macd_hist"] > 0):
                continue

            if indicators["volume_ratio"] < min_vol_ratio:
                continue

            score = 0

            if indicators["ma5"] > indicators["ma10"] > indicators["ma20"] > indicators["ma60"]:
                score += 30
            elif indicators["ma5"] > indicators["ma20"]:
                score += 20
            elif indicators["price_above_ma20"]:
                score += 10

            if 30 <= indicators["rsi"] <= 70:
                score += 20
            elif 20 <= indicators["rsi"] <= 80:
                score += 10

            if indicators["macd_hist"] > 0:
                score += 20

            if 0.3 <= indicators["bb_position"] <= 0.7:
                score += 15
            elif 0.1 <= indicators["bb_position"] <= 0.9:
                score += 5

            if indicators["volume_ratio"] > 1.2:
                score += 15

            result = {
                "标的": symbol,
                "股票名称": get_stock_name(symbol),
                "最新价": indicators["current_price"],
                "涨跌幅": indicators["change_pct"],
                "MA5": indicators["ma5"],
                "MA20": indicators["ma20"],
                "MA60": indicators["ma60"],
                "RSI": indicators["rsi"],
                "MACD柱": indicators["macd_hist"],
                "布林带位置": indicators["bb_position"],
                "量比": indicators["volume_ratio"],
                "综合评分": score,
                "技术面信号": "看多" if score >= 50 else "中性" if score >= 30 else "看空"
            }
            results.append(result)

        except Exception as e:
            errors.append(f"{symbol}: {str(e)}")

    if sort_by == "综合评分":
        results.sort(key=lambda x: x["综合评分"], reverse=True)
    elif sort_by == "涨跌幅":
        results.sort(key=lambda x: x["涨跌幅"], reverse=True)
    elif sort_by == "量比":
        results.sort(key=lambda x: x["量比"], reverse=True)
    elif sort_by == "RSI":
        results.sort(key=lambda x: x["RSI"])

    return results, errors