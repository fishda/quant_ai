from __future__ import annotations

import numpy as np
import pandas as pd


def _max_drawdown_duration(drawdown: pd.Series) -> int:
    duration = 0
    max_duration = 0
    for value in drawdown.fillna(0.0):
        if value < 0:
            duration += 1
            max_duration = max(max_duration, duration)
        else:
            duration = 0
    return int(max_duration)


def buy_and_hold_equity(close: pd.Series, initial_cash: float = 100000.0) -> pd.Series:
    asset_ret = close.pct_change().fillna(0.0)
    return initial_cash * (1.0 + asset_ret).cumprod()


def run_backtest(
    close: pd.Series,
    position: pd.Series,
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0005,
    max_drawdown_stop: float | None = None,
) -> pd.DataFrame:
    """回测引擎（long-only）：
    - position 为 0/1 表示是否持有
    - 按比例手续费扣除交易换仓成本
    - 支持可选：当累计资金回撤超过阈值后停止交易（之后仓位归零）
    """
    # 空输入：直接返回空 DataFrame，避免 pct_change 在空序列上报错
    if close is None or len(close) == 0:
        # 约定返回的索引与 close 对齐（空即为空）
        empty_index = close.index if close is not None else pd.DatetimeIndex([])
        result = pd.DataFrame(index=empty_index)
        result["close"] = close
        result["position"] = position.reindex(empty_index) if position is not None else 0.0
        result["asset_ret"] = pd.Series(dtype=float, index=empty_index)
        result["strategy_ret"] = pd.Series(dtype=float, index=empty_index)
        result["trades"] = pd.Series(dtype=float, index=empty_index)
        result["equity"] = pd.Series(dtype=float, index=empty_index)
        result["rolling_max"] = pd.Series(dtype=float, index=empty_index)
        result["drawdown"] = pd.Series(dtype=float, index=empty_index)
        return result

    ret = close.pct_change().fillna(0.0)

    if max_drawdown_stop is None:
        effective_position = position.copy()
        trades = effective_position.diff().abs().fillna(0.0)
        strategy_ret = effective_position * ret - trades * fee_rate
        equity = initial_cash * (1.0 + strategy_ret).cumprod()
    else:
        if not (0.0 < max_drawdown_stop < 1.0):
            raise ValueError("max_drawdown_stop must be in (0, 1)")

        effective_position = pd.Series(0.0, index=position.index)
        strategy_ret = pd.Series(0.0, index=position.index)
        equity = pd.Series(0.0, index=position.index)
        trade_flag = pd.Series(0.0, index=position.index)

        peak_equity = initial_cash
        prev_pos = 0.0
        prev_equity = initial_cash
        stopped = False

        for i, idx in enumerate(position.index):
            if i == 0:
                curr_pos = 0.0
            else:
                desired = float(position.loc[idx])
                curr_pos = 0.0 if stopped else desired

            trade = abs(curr_pos - prev_pos)
            gross_ret = curr_pos * float(ret.loc[idx])
            net_ret = gross_ret - trade * fee_rate
            curr_equity = prev_equity * (1.0 + net_ret)

            peak_equity = max(peak_equity, curr_equity)
            curr_drawdown = curr_equity / peak_equity - 1.0
            if curr_drawdown <= -max_drawdown_stop:
                stopped = True

            effective_position.loc[idx] = curr_pos
            strategy_ret.loc[idx] = net_ret
            equity.loc[idx] = curr_equity
            trade_flag.loc[idx] = trade

            prev_pos = curr_pos
            prev_equity = curr_equity

        trades = trade_flag

    result = pd.DataFrame(index=close.index)
    result["close"] = close
    result["position"] = effective_position
    result["asset_ret"] = ret
    result["strategy_ret"] = strategy_ret
    result["trades"] = trades
    result["equity"] = equity
    result["rolling_max"] = result["equity"].cummax()
    result["drawdown"] = result["equity"] / result["rolling_max"] - 1.0
    return result


def mean_daily_turnover(bt: pd.DataFrame) -> float:
    """日均换手（用 |position_t - position_{t-1}| 近似），用于训练目标中的反过拟合惩罚。"""
    if "trades" not in bt.columns:
        return 0.0
    return float(bt["trades"].mean())


def apply_chained_drawdown_stop(
    strategy_ret: pd.Series,
    initial_cash: float,
    max_drawdown_stop: float,
) -> pd.Series:
    """
    Walk-forward OOS: compound returns day by day; if peak-to-trough drawdown
    exceeds max_drawdown_stop, flatten (zero returns) from the next bar onward.
    """
    if not (0.0 < max_drawdown_stop < 1.0):
        raise ValueError("max_drawdown_stop must be in (0, 1)")
    new_ret = strategy_ret.copy()
    equity = initial_cash
    peak = initial_cash
    stopped = False
    for idx in strategy_ret.index:
        if stopped:
            new_ret.loc[idx] = 0.0
            continue
        r = float(strategy_ret.loc[idx])
        equity *= 1.0 + r
        peak = max(peak, equity)
        if equity / peak - 1.0 <= -max_drawdown_stop:
            stopped = True
    return new_ret


def summarize_metrics(bt: pd.DataFrame, trading_days: int = 252) -> dict[str, float]:
    strategy_ret = bt["strategy_ret"].dropna()
    equity = bt["equity"].dropna()

    if len(equity) == 0:
        return {
            "total_return": 0.0,
            "annual_return": 0.0,
            "annual_vol": 0.0,
            "sharpe": 0.0,
            "calmar": 0.0,
            "max_drawdown": 0.0,
            "max_drawdown_duration": 0.0,
            "win_rate": 0.0,
            "mean_turnover": mean_daily_turnover(bt),
        }

    total_return = equity.iloc[-1] / equity.iloc[0] - 1.0
    years = max(len(strategy_ret) / trading_days, 1e-9)
    annual_return = (1.0 + total_return) ** (1.0 / years) - 1.0

    annual_vol = strategy_ret.std(ddof=0) * np.sqrt(trading_days)
    sharpe = annual_return / annual_vol if annual_vol > 0 else 0.0

    max_drawdown = float(bt["drawdown"].min())
    calmar = annual_return / abs(max_drawdown) if max_drawdown < 0 else 0.0
    max_drawdown_duration = _max_drawdown_duration(bt["drawdown"])

    win_rate = float((strategy_ret > 0).mean())
    turnover = mean_daily_turnover(bt)

    return {
        "total_return": float(total_return),
        "annual_return": float(annual_return),
        "annual_vol": float(annual_vol),
        "sharpe": float(sharpe),
        "calmar": float(calmar),
        "max_drawdown": max_drawdown,
        "max_drawdown_duration": float(max_drawdown_duration),
        "win_rate": win_rate,
        "mean_turnover": turnover,
    }
