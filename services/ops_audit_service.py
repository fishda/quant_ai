"""Ops audit service - Analysis tools for the ops_audit page."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from functools import lru_cache
from typing import Optional

import numpy as np
import pandas as pd
from src.data_fetch import get_price_data

# Cache configuration
CACHE_DIR = Path("data_cache/ops_audit")
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_TTL_DAYS = 1  # Cache expires after 1 day


def _generate_cache_key(prefix: str, params: dict) -> str:
    """Generate cache key from prefix and parameters."""
    params_str = json.dumps(params, sort_keys=True)
    hash_val = hashlib.md5(params_str.encode()).hexdigest()[:8]
    return f"{prefix}_{hash_val}.json"


def _load_price_series(symbols: list[str], start: str, end: str) -> dict[str, pd.Series]:
    """Load closing prices for multiple symbols."""
    prices = {}
    for sym in symbols:
        try:
            df = get_price_data(sym, start, end, source="finshare")
            prices[sym] = df["Close"].dropna()
        except Exception:
            continue
    return prices


def _load_price_series_cached(symbols: list[str], start: str, end: str) -> dict[str, pd.Series]:
    """Load closing prices with caching."""
    cache_key = _generate_cache_key("prices", {"symbols": symbols, "start": start, "end": end})
    cache_file = CACHE_DIR / cache_key

    if cache_file.exists():
        try:
            import json
            with open(cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            prices = {}
            for sym, series_data in data.items():
                prices[sym] = pd.Series(series_data, dtype=float)
            return prices
        except Exception:
            pass  # Cache invalid, reload

    prices = _load_price_series(symbols, start, end)

    # Save to cache
    if prices:
        try:
            import json
            data = {sym: series.tolist() for sym, series in prices.items()}
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(data, f)
        except Exception:
            pass  # Cache write failed, continue with loaded data

    return prices


def correlation_analysis(symbol1: str, symbol2: str, days: int = 90) -> dict[str, Any]:
    """Calculate correlation between two symbols."""
    end = datetime.now().strftime("%Y-%m-%d")
    start_dates = pd.date_range(end=end, periods=2, freq=f"-{days}D")
    start = start_dates[0].strftime("%Y-%m-%d")

    prices = _load_price_series_cached([symbol1, symbol2], start, end)
    if len(prices) < 2:
        return {"error": "无法获取足够价格数据"}

    # Calculate returns
    returns = {}
    for sym, series in prices.items():
        returns[sym] = series.pct_change().dropna()

    # Get common index
    common_idx = returns[symbol1].index.intersection(returns[symbol2].index)
    if len(common_idx) < 20:
        return {"error": "有效数据点不足（至少需要20个）"}

    ret1 = returns[symbol1].loc[common_idx]
    ret2 = returns[symbol2].loc[common_idx]

    # Calculate correlation
    correlation = float(ret1.corr(ret2))

    # Create scatter data
    scatter_data = pd.DataFrame({
        symbol1: ret1,
        symbol2: ret2
    }).to_json(orient="records")

    # Bins for histogram
    bins = int(np.sqrt(len(common_idx)))

    return {
        "correlation": correlation,
        "data_points": len(common_idx),
        "symbol1": symbol1,
        "symbol2": symbol2,
        "days": days,
        "scatter_data": scatter_data,
        "bins": bins,
        "corr_interpretation": _interpret_correlation(correlation),
        "start": start
    }


def volatility_analysis(symbol: str, window: int = 20, days: int = 120) -> dict[str, Any]:
    """Calculate volatility metrics for a symbol."""
    end = datetime.now().strftime("%Y-%m-%d")
    start = pd.date_range(end=end, periods=2, freq=f"-{days}D")[0].strftime("%Y-%m-%d")

    # Use cached price loading
    prices = _load_price_series_cached([symbol], start, end)
    if symbol not in prices:
        return {"error": "无法获取价格数据"}

    close = prices[symbol].dropna()

    # Calculate returns
    returns = close.pct_change().dropna()

    # Rolling volatility
    rolling_vol = returns.rolling(window).std() * np.sqrt(252)

    # GARCH-like indicator (simplified)
    today_vol = float(returns.std() * np.sqrt(252))
    recent_vol = float(returns.tail(10).std() * np.sqrt(252)) if len(returns) >= 10 else today_vol

    # Volatility regime
    if recent_vol > today_vol * 1.2:
        regime = "波动上升"
    elif recent_vol < today_vol * 0.8:
        regime = "波动下降"
    else:
        regime = "波动稳定"

    # Calculate GVIDX-like index (simplified)
    gvidx = _calculate_gvidx(close, window)

    return {
        "symbol": symbol,
        "window": window,
        "days": days,
        "current_volatility": today_vol,
        "recent_volatility": recent_vol,
        "regime": regime,
        "gvidx_index": gvidx,
        "price_series": close.tail(60).to_json(orient="records"),
        "volatility_series": rolling_vol.tail(60).to_json(orient="records")
    }


def _calculate_gvidx(close: pd.Series, window: int = 20) -> float:
    """Calculate simplified GVIDX index."""
    returns = close.pct_change().dropna()
    if len(returns) < window + 1:
        return 0.0

    # Volatility of volatility
    rolling_std = returns.rolling(window).std()
    vol_of_vol = rolling_std.std()

    # Skewness of returns
    skew = returns.skew()

    # Simplified GVIDX
    gvidx = float(vol_of_vol * 100 + abs(skew) * 10)
    return round(gvidx, 2)


def returns_distribution(symbol: str, days: int = 252) -> dict[str, Any]:
    """Calculate returns distribution statistics."""
    end = datetime.now().strftime("%Y-%m-%d")
    start = pd.date_range(end=end, periods=2, freq=f"-{days}D")[0].strftime("%Y-%m-%d")

    # Use cached price loading
    prices = _load_price_series_cached([symbol], start, end)
    if symbol not in prices:
        return {"error": "无法获取价格数据"}

    close = prices[symbol].dropna()

    returns = close.pct_change().dropna()

    if len(returns) < 20:
        return {"error": "数据点不足"}

    # Distribution stats
    mean_ret = float(returns.mean())
    std_ret = float(returns.std())
    skew = float(returns.skew())
    kurtosis = float(returns.kurtosis())

    # VaR (simple historical)
    var_95 = float(returns.quantile(0.05))
    var_99 = float(returns.quantile(0.01))

    # Confidence intervals
    se = std_ret / np.sqrt(len(returns))
    ci_95_lower = mean_ret - 1.96 * se
    ci_95_upper = mean_ret + 1.96 * se

    # Histogram data
    hist_bins = int(min(50, len(returns) // 5))
    hist_range = (returns.min(), returns.max())

    return {
        "symbol": symbol,
        "days": days,
        "n_obs": len(returns),
        "mean_daily_return": mean_ret,
        "annualized_return": mean_ret * 252,
        "annualized_volatility": std_ret * np.sqrt(252),
        "skewness": skew,
        "kurtosis": kurtosis,
        "var_95_daily": var_95,
        "var_99_daily": var_99,
        "ci_95_lower": ci_95_lower,
        "ci_95_upper": ci_95_upper,
        "hist_bins": hist_bins,
        "hist_range_min": hist_range[0],
        "hist_range_max": hist_range[1],
        "returns_series": returns.to_json(orient="records")
    }


def drawdown_analysis(symbol: str, days: int = 365) -> dict[str, Any]:
    """Calculate drawdown metrics."""
    end = datetime.now().strftime("%Y-%m-%d")
    start = pd.date_range(end=end, periods=2, freq=f"-{days}D")[0].strftime("%Y-%m-%d")

    # Use cached price loading
    prices = _load_price_series_cached([symbol], start, end)
    if symbol not in prices:
        return {"error": "无法获取价格数据"}

    close = prices[symbol].dropna()

    if len(close) < 20:
        return {"error": "数据点不足"}

    # Calculate drawdown
    cummax = close.cummax()
    drawdown = (close - cummax) / cummax

    # Key metrics
    max_dd = float(drawdown.min())
    max_dd_date = str(drawdown.idxmin()) if drawdown.idxmin() else ""
    max_dd_depth = abs(max_dd)

    # Current drawdown
    current_dd = float(drawdown.iloc[-1])

    # Calculate recovery period
    drawdown_series = drawdown.reset_index(drop=True)
    recovery_info = _calculate_recovery(drawdown_series, close)

    # Peak to current duration
    current_peak_date = str(cummax.idxmax())

    return {
        "symbol": symbol,
        "days": days,
        "max_drawdown": abs(max_dd),
        "max_dd_date": max_dd_date,
        "current_drawdown": current_dd,
        "peak_date": current_peak_date,
        "recovery_days": recovery_info["recovery_days"],
        "recovery_status": recovery_info["status"],
        "avg_drawdown_duration": recovery_info["avg_duration"],
        "drawdown_series": drawdown.tail(120).to_json(orient="records")
    }


def _calculate_recovery(drawdown: pd.Series, price: pd.Series) -> dict[str, Any]:
    """Calculate drawdown recovery metrics."""
    if drawdown.empty:
        return {"recovery_days": 0, "status": "N/A", "avg_duration": 0}

    # Find drawdown periods
    in_drawdown = False
    start_idx = None
    recoveries = []
    durations = []

    for i, dd in enumerate(drawdown):
        if dd < 0 and not in_drawdown:
            in_drawdown = True
            start_idx = i
        elif dd >= 0 and in_drawdown:
            in_drawdown = False
            recoveries.append(i - start_idx)
            durations.append(i - start_idx)

    if in_drawdown and start_idx is not None:
        # Still in drawdown
        recovery_days = len(drawdown) - start_idx
    else:
        recovery_days = max(recoveries) if recoveries else 0

    avg_duration = sum(durations) / len(durations) if durations else 0

    if drawdown.iloc[-1] < 0:
        status = "仍在回撤中"
    elif recoveries:
        status = "已完全恢复"
    else:
        status = "无回撤"

    return {
        "recovery_days": recovery_days,
        "status": status,
        "avg_duration": round(avg_duration, 1)
    }


def Sharpe_ratio_analysis(symbol: str, days: int = 252, risk_free_rate: float = 0.02) -> dict[str, Any]:
    """Calculate Sharpe ratio and related metrics."""
    end = datetime.now().strftime("%Y-%m-%d")
    start = pd.date_range(end=end, periods=2, freq=f"-{days}D")[0].strftime("%Y-%m-%d")

    prices = _load_price_series_cached([symbol], start, end)
    if symbol not in prices:
        return {"error": "无法获取价格数据"}

    close = prices[symbol].dropna()
    returns = close.pct_change().dropna()

    # Calculate metrics
    mean_return = returns.mean()
    std_return = returns.std()
    sharpe = float((mean_return * 252 - risk_free_rate) / (std_return * np.sqrt(252))) if std_return > 0 else 0

    # Sortino ratio (downside deviation)
    negative_returns = returns[returns < 0]
    downside_std = negative_returns.std() * np.sqrt(252) if len(negative_returns) > 0 else std_return
    sortino = float((mean_return * 252 - risk_free_rate) / downside_std) if downside_std > 0 else 0

    # Win rate
    win_count = (returns > 0).sum()
    win_rate = float(win_count / len(returns)) if len(returns) > 0 else 0

    return {
        "symbol": symbol,
        "days": days,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "win_rate": win_rate,
        "mean_daily_return": float(mean_return),
        "annualized_return": float(mean_return * 252),
        "annualized_volatility": float(std_return * np.sqrt(252)),
        "risk_free_rate": risk_free_rate,
    }


def value_at_risk_analysis(symbol: str, days: int = 252, confidence_levels: list = None) -> dict[str, Any]:
    """Calculate VaR and Expected Shortfall at multiple confidence levels."""
    if confidence_levels is None:
        confidence_levels = [0.95, 0.99]

    end = datetime.now().strftime("%Y-%m-%d")
    start = pd.date_range(end=end, periods=2, freq=f"-{days}D")[0].strftime("%Y-%m-%d")

    prices = _load_price_series_cached([symbol], start, end)
    if symbol not in prices:
        return {"error": "无法获取价格数据"}

    close = prices[symbol].dropna()
    returns = close.pct_change().dropna()

    if len(returns) < 30:
        return {"error": "数据点不足（至少需要30个）"}

    results = {}
    for level in confidence_levels:
        var = float(returns.quantile(1 - level))
        # Expected Shortfall (CVaR)
        tail_returns = returns[returns <= var]
        es = float(tail_returns.mean()) if len(tail_returns) > 0 else var

        results[f"VaR_{int(level*100)}"] = {
            "value": var,
            "value_daily": var,
            "value_annualized": var * np.sqrt(252),
        }
        results[f"ES_{int(level*100)}"] = {
            "value": es,
            "value_daily": es,
            "value_annualized": es * np.sqrt(252),
        }

    return {
        "symbol": symbol,
        "days": days,
        "confidence_levels": confidence_levels,
        "results": results,
        "n_observations": len(returns),
        "mean_return": float(returns.mean()),
        "std_return": float(returns.std()),
    }


def beta_analysis(symbol: str, benchmark: str = "510300.SS", days: int = 252) -> dict[str, Any]:
    """Calculate beta coefficient against a benchmark."""
    end = datetime.now().strftime("%Y-%m-%d")
    start = pd.date_range(end=end, periods=2, freq=f"-{days}D")[0].strftime("%Y-%m-%d")

    prices = _load_price_series_cached([symbol, benchmark], start, end)
    if symbol not in prices or benchmark not in prices:
        return {"error": "无法获取足够价格数据"}

    ret_symbol = prices[symbol].pct_change().dropna()
    ret_benchmark = prices[benchmark].pct_change().dropna()

    # Align indices
    common_idx = ret_symbol.index.intersection(ret_benchmark.index)
    if len(common_idx) < 30:
        return {"error": "有效数据点不足"}

    ret_symbol = ret_symbol.loc[common_idx]
    ret_benchmark = ret_benchmark.loc[common_idx]

    # Calculate beta
    covariance = np.cov(ret_symbol, ret_benchmark)[0, 1]
    benchmark_variance = np.var(ret_benchmark)
    beta = float(covariance / benchmark_variance) if benchmark_variance > 0 else 0

    # Calculate R-squared
    correlation = float(ret_symbol.corr(ret_benchmark))
    r_squared = correlation ** 2

    # Alpha (Jensen's alpha)
    mean_symbol = ret_symbol.mean() * 252
    mean_benchmark = ret_benchmark.mean() * 252
    risk_free = 0.02
    alpha = float(mean_symbol - (risk_free + beta * (mean_benchmark - risk_free)))

    return {
        "symbol": symbol,
        "benchmark": benchmark,
        "days": days,
        "beta": beta,
        "r_squared": r_squared,
        "alpha": alpha,
        "correlation": correlation,
        "n_observations": len(common_idx),
    }
