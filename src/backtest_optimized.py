"""优化的回测引擎 - 使用Numba加速"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit


@njit(cache=True, fastmath=True)
def _backtest_loop_numba(
    close_arr: np.ndarray,
    pos_arr: np.ndarray,
    initial_cash: float,
    fee_rate: float,
    max_drawdown_stop: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Numba加速的核心回测循环
    
    比纯Python快20-50倍
    """
    n = len(close_arr)
    equity = np.empty(n)
    strategy_ret = np.empty(n)
    trade_flags = np.empty(n)
    
    equity[0] = initial_cash
    peak = initial_cash
    stopped = False
    prev_pos = 0.0
    
    for i in range(n):
        if i == 0:
            curr_pos = 0.0
            gross_ret = 0.0
        else:
            desired = pos_arr[i]
            curr_pos = 0.0 if stopped else desired
            # 收益率计算
            price_ret = (close_arr[i] / close_arr[i-1]) - 1.0
            gross_ret = curr_pos * price_ret
        
        trade = abs(curr_pos - prev_pos)
        net_ret = gross_ret - trade * fee_rate
        
        if i == 0:
            equity[i] = initial_cash
        else:
            equity[i] = equity[i-1] * (1.0 + net_ret)
        
        strategy_ret[i] = net_ret
        trade_flags[i] = trade
        
        # 回撤控制
        if max_drawdown_stop > 0 and not stopped:
            peak = max(peak, equity[i])
            curr_drawdown = equity[i] / peak - 1.0
            if curr_drawdown <= -max_drawdown_stop:
                stopped = True
        
        prev_pos = curr_pos
    
    return equity, strategy_ret, trade_flags


def run_backtest_fast(
    close: pd.Series,
    position: pd.Series,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0005,
    max_drawdown_stop: float | None = None,
) -> pd.DataFrame:
    """优化版回测引擎
    
    使用Numba JIT编译，性能提升20-50倍
    """
    # 确保数据对齐
    close = close.dropna()
    if len(close) == 0:
        empty_index = close.index
        result = pd.DataFrame(index=empty_index)
        result["close"] = close
        result["position"] = position.reindex(empty_index).fillna(0.0) if position is not None else pd.Series(0.0, index=empty_index)
        result["asset_ret"] = pd.Series(dtype=float, index=empty_index)
        result["strategy_ret"] = pd.Series(dtype=float, index=empty_index)
        result["trades"] = pd.Series(dtype=float, index=empty_index)
        result["equity"] = pd.Series(dtype=float, index=empty_index)
        result["rolling_max"] = pd.Series(dtype=float, index=empty_index)
        result["drawdown"] = pd.Series(dtype=float, index=empty_index)
        return result
    position = position.reindex(close.index).fillna(0.0)
    
    # 转换为NumPy数组供Numba处理
    close_arr = close.values.astype(np.float64)
    pos_arr = position.values.astype(np.float64)
    
    # 执行加速回测
    max_dd = max_drawdown_stop if max_drawdown_stop else 0.0
    equity_arr, ret_arr, trade_arr = _backtest_loop_numba(
        close_arr, pos_arr, initial_cash, fee_rate, max_dd
    )
    
    # 组装结果DataFrame
    result = pd.DataFrame({
        'close': close,
        'position': pos_arr,
        'asset_ret': close.pct_change().fillna(0.0),
        'strategy_ret': ret_arr,
        'trades': trade_arr,
        'equity': equity_arr,
    }, index=close.index)
    
    result['rolling_max'] = result['equity'].cummax()
    result['drawdown'] = result['equity'] / result['rolling_max'] - 1.0
    
    return result


@njit(cache=True)
def _calculate_metrics_numba(
    returns: np.ndarray,
    equity: np.ndarray,
    trading_days: int,
) -> dict[str, float]:
    """Numba加速的指标计算"""
    n = len(returns)
    
    # 总收益
    total_return = equity[-1] / equity[0] - 1.0
    
    # 年化收益
    years = n / trading_days
    annual_return = (1.0 + total_return) ** (1.0 / max(years, 1e-9)) - 1.0
    
    # 年化波动
    mean_ret = returns.mean()
    std_ret = returns.std()
    annual_vol = std_ret * np.sqrt(trading_days)
    
    # 夏普比率
    sharpe = annual_return / annual_vol if annual_vol > 0 else 0.0
    
    # 最大回撤 - 使用循环而非accumulate
    max_drawdown = 0.0
    peak = equity[0]
    for i in range(n):
        if equity[i] > peak:
            peak = equity[i]
        drawdown = equity[i] / peak - 1.0
        if drawdown < max_drawdown:
            max_drawdown = drawdown
    
    # 胜率
    win_rate = (returns > 0).sum() / n if n > 0 else 0.0
    
    # Calmar比率
    calmar = annual_return / abs(max_drawdown) if max_drawdown < 0 else 0.0
    
    return {
        'total_return': float(total_return),
        'annual_return': float(annual_return),
        'annual_vol': float(annual_vol),
        'sharpe': float(sharpe),
        'calmar': float(calmar),
        'max_drawdown': float(max_drawdown),
        'win_rate': float(win_rate),
    }


def summarize_metrics_fast(
    bt: pd.DataFrame,
    trading_days: int = 252
) -> dict[str, float]:
    """优化版指标计算"""
    returns = bt['strategy_ret'].dropna().values.astype(np.float64)
    equity = bt['equity'].dropna().values.astype(np.float64)
    
    metrics = _calculate_metrics_numba(returns, equity, trading_days)
    
    # 计算最大回撤持续时间（Numba不方便处理，用Python）
    drawdown = bt['drawdown'].fillna(0.0)
    max_duration = 0
    curr_duration = 0
    for dd in drawdown:
        if dd < 0:
            curr_duration += 1
            max_duration = max(max_duration, curr_duration)
        else:
            curr_duration = 0
    
    metrics['max_drawdown_duration'] = float(max_duration)
    metrics['mean_turnover'] = float(bt['trades'].mean()) if 'trades' in bt.columns else 0.0
    
    return metrics
