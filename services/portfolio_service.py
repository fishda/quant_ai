from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import numpy as np
import yaml

from src.realtime_data import get_realtime_quote

from services.market_service import get_source_status_rows
from services.risk_service import get_risk_snapshot


DEFAULT_POSITIONS: dict[str, float] = {
    "512690.SS": 1000,
    "510300.SS": 500,
    "515180.SS": 800,
}

_NAME_MAP = {
    "512690.SS": "酒ETF",
    "510300.SS": "沪深300ETF",
    "515180.SS": "红利ETF",
}


def _load_positions() -> dict[str, float]:
    cfg_path = Path("config.yaml")
    if not cfg_path.exists():
        return DEFAULT_POSITIONS
    try:
        cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
        raw = cfg.get("ui", {}).get("default_positions", {})
        if not isinstance(raw, dict):
            return DEFAULT_POSITIONS
        out: dict[str, float] = {}
        for symbol, qty in raw.items():
            try:
                out[str(symbol)] = float(qty)
            except (TypeError, ValueError):
                continue
        return out or DEFAULT_POSITIONS
    except Exception:
        return DEFAULT_POSITIONS


def _fetch_quote(symbol: str) -> tuple[str, dict | None, int]:
    """Fetch single quote with latency tracking."""
    fetch_start = time.perf_counter()
    quote = get_realtime_quote(symbol)
    latency = int((time.perf_counter() - fetch_start) * 1000)
    return symbol, quote, latency


def get_dashboard_snapshot() -> dict[str, Any]:
    """Build dashboard metrics from realtime quotes and current positions."""
    positions = _load_positions()
    rows: list[dict[str, Any]] = []
    latencies: list[int] = []
    total_value = 0.0
    total_day_pnl = 0.0
    stale_count = 0

    # Parallel fetch all quotes
    symbols = list(positions.keys())
    with ThreadPoolExecutor(max_workers=len(symbols)) as executor:
        futures = {executor.submit(_fetch_quote, sym): sym for sym in symbols}
        for future in as_completed(futures):
            symbol, quote, latency = future.result()
            latencies.append(latency)
            if not quote or "close" not in quote:
                stale_count += 1
                continue
            price = float(quote["close"])
            change_pct = float(quote.get("change_pct", 0.0)) / 100.0
            qty = positions[symbol]
            market_value = qty * price
            day_pnl = market_value * change_pct
            total_value += market_value
            total_day_pnl += day_pnl
            rows.append(
                {
                    "标的": symbol,
                    "名称": _NAME_MAP.get(symbol, symbol),
                    "持仓": int(qty),
                    "现价": round(price, 4),
                    "市值": round(market_value, 2),
                    "盈亏": f"{change_pct:+.2%}",
                    "日内PnL": round(day_pnl, 2),
                }
            )

    for row in rows:
        if total_value > 0:
            row["权重"] = f"{row['市值'] / total_value:.2%}"
        else:
            row["权重"] = "0.00%"
    holdings_df = pd.DataFrame(rows)

    risk_snapshot = get_risk_snapshot()
    metrics = risk_snapshot.get("metrics")
    sharpe_proxy = 0.0
    if metrics is not None:
        vol = max(float(metrics.volatility), 1e-6)
        sharpe_proxy = (total_day_pnl / max(total_value, 1.0)) / vol * (252**0.5)

    source_status = get_source_status_rows()
    healthy = sum(1 for r in source_status if r["可用"] == "是")
    avg_latency = int(sum(latencies) / max(len(latencies), 1))
    return {
        "total_value": total_value,
        "day_pnl": total_day_pnl,
        "drawdown": float(metrics.current_drawdown) if metrics else 0.0,
        "sharpe_proxy": sharpe_proxy,
        "holdings_df": holdings_df,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "source": "realtime_quote",
        "latency_ms": avg_latency,
        "stale": stale_count > 0,
        "source_health": f"{healthy}/{len(source_status)}",
    }


def calculate_correlation_matrix(returns_df: pd.DataFrame) -> pd.DataFrame:
    """计算策略收益相关性矩阵"""
    if returns_df.empty or returns_df.shape[1] < 2:
        return pd.DataFrame()

    return returns_df.corr()


def equal_weight_allocation(returns_df: pd.DataFrame) -> dict[str, float]:
    """等权重配置"""
    if returns_df.empty:
        return {}

    strategies = returns_df.columns.tolist()
    weight = 1.0 / len(strategies) if strategies else 0

    return {s: weight for s in strategies}


def risk_parity_allocation(returns_df: pd.DataFrame) -> dict[str, float]:
    """风险平价配置"""
    if returns_df.empty:
        return {}

    strategies = returns_df.columns.tolist()
    if len(strategies) < 2:
        return {s: 1.0 / len(strategies) for s in strategies}

    volatility = returns_df.std()
    inv_vol = 1.0 / (volatility + 1e-10)
    total_inv_vol = inv_vol.sum()
    weights = inv_vol / total_inv_vol

    return weights.to_dict()


def sharpe_weight_allocation(returns_df: pd.DataFrame, risk_free_rate: float = 0.0) -> dict[str, float]:
    """基于夏普比率的权重配置"""
    if returns_df.empty:
        return {}

    strategies = returns_df.columns.tolist()
    if len(strategies) < 2:
        return {s: 1.0 / len(strategies) for s in strategies}

    sharpe_ratios = {}
    for col in returns_df.columns:
        mean_ret = returns_df[col].mean() * 252
        std_ret = returns_df[col].std() * np.sqrt(252)
        if std_ret > 0:
            sharpe_ratios[col] = (mean_ret - risk_free_rate) / std_ret
        else:
            sharpe_ratios[col] = 0

    positive_sharpe = {k: v for k, v in sharpe_ratios.items() if v > 0}
    if not positive_sharpe:
        return equal_weight_allocation(returns_df)

    total_sharpe = sum(positive_sharpe.values())
    return {k: v / total_sharpe for k, v in sharpe_ratios.items()}


def optimize_weights_for_sharpe(returns_df: pd.DataFrame, risk_free_rate: float = 0.0) -> dict[str, float]:
    """优化权重以最大化组合夏普比率"""
    if returns_df.empty:
        return {}

    strategies = returns_df.columns.tolist()
    if len(strategies) < 2:
        return {s: 1.0 / len(strategies) for s in strategies}

    n = len(strategies)
    best_weights = None
    best_sharpe = -999

    for _ in range(100):
        weights = np.random.dirichlet(np.ones(n))

        portfolio_returns = (returns_df * weights).sum(axis=1)
        mean_ret = portfolio_returns.mean() * 252
        std_ret = portfolio_returns.std() * np.sqrt(252)

        if std_ret > 0:
            sharpe = (mean_ret - risk_free_rate) / std_ret
            if sharpe > best_sharpe:
                best_sharpe = sharpe
                best_weights = weights.copy()

    if best_weights is None:
        return equal_weight_allocation(returns_df)

    return {s: float(w) for s, w in zip(strategies, best_weights)}


def calculate_portfolio_metrics(
    returns_df: pd.DataFrame,
    weights: dict[str, float]
) -> dict[str, Any]:
    """计算组合绩效指标"""
    if returns_df.empty or not weights:
        return {}

    portfolio_returns = pd.Series(0.0, index=returns_df.index)
    for col, weight in weights.items():
        if col in returns_df.columns:
            portfolio_returns += returns_df[col] * weight

    cum_returns = (1 + portfolio_returns).cumprod()
    cum_max = cum_returns.cummax()
    drawdown = (cum_max - cum_returns) / cum_max

    total_return = cum_returns.iloc[-1] - 1 if len(cum_returns) > 0 else 0
    annual_return = portfolio_returns.mean() * 252
    annual_vol = portfolio_returns.std() * np.sqrt(252)
    sharpe_ratio = (annual_return / annual_vol) if annual_vol > 0 else 0
    max_drawdown = drawdown.max() if len(drawdown) > 0 else 0

    return {
        "total_return": total_return,
        "annual_return": annual_return,
        "annual_volatility": annual_vol,
        "sharpe_ratio": sharpe_ratio,
        "max_drawdown": max_drawdown,
        "weights": weights
    }


def compare_strategies(
    results: list[dict[str, Any]]
) -> pd.DataFrame:
    """比较多个策略的回测结果"""
    if not results:
        return pd.DataFrame()

    comparison = []
    for result in results:
        metrics = result.get("metrics", {})
        comparison.append({
            "策略名称": result.get("name", "Unknown"),
            "总收益率": metrics.get("total_return", 0),
            "夏普比率": metrics.get("sharpe_ratio", 0),
            "最大回撤": metrics.get("max_drawdown", 0),
            "胜率": metrics.get("win_rate", 0),
            "交易次数": metrics.get("total_trades", 0)
        })

    df = pd.DataFrame(comparison)
    df = df.sort_values("夏普比率", ascending=False)
    return df
