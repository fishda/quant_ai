from __future__ import annotations

from dataclasses import dataclass
from typing import Any, List
import pandas as pd
import numpy as np


@dataclass
class Trade:
    """单笔交易记录"""
    entry_date: pd.Timestamp
    exit_date: pd.Timestamp
    entry_price: float
    exit_price: float
    position_size: float
    profit_loss: float
    profit_loss_pct: float
    hold_days: int
    direction: str = "long"


@dataclass
class PerformanceMetrics:
    """绩效指标"""
    total_return: float = 0.0
    annual_return: float = 0.0
    annual_volatility: float = 0.0
    sharpe_ratio: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_duration: int = 0
    win_rate: float = 0.0
    avg_profit_per_trade: float = 0.0
    avg_loss_per_trade: float = 0.0
    profit_factor: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    avg_hold_days: float = 0.0
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    consecutive_wins: int = 0
    consecutive_losses: int = 0


def extract_trades_from_returns(returns: pd.Series) -> List[Trade]:
    """从收益序列提取交易记录"""
    trades = []
    in_position = False
    entry_idx = 0
    entry_price = 100.0

    for idx, ret in enumerate(returns):
        if not in_position and ret != 0:
            in_position = True
            entry_idx = idx
        elif in_position and ret == 0:
            in_position = False
            trade = Trade(
                entry_date=returns.index[entry_idx],
                exit_date=returns.index[idx],
                entry_price=100.0,
                exit_price=100.0 * (1 + returns.iloc[entry_idx:idx+1].sum()),
                position_size=1.0,
                profit_loss=returns.iloc[entry_idx:idx+1].sum(),
                profit_loss_pct=returns.iloc[entry_idx:idx+1].sum(),
                hold_days=idx - entry_idx
            )
            trades.append(trade)

    return trades


def calculate_performance_metrics(
    equity_curve: pd.Series,
    risk_free_rate: float = 0.0,
    annual_periods: int = 252
) -> PerformanceMetrics:
    """计算绩效指标"""
    returns = equity_curve.pct_change().dropna()

    if len(returns) == 0:
        return PerformanceMetrics()

    # 基础收益指标
    total_return = equity_curve.iloc[-1] / equity_curve.iloc[0] - 1.0
    n_days = len(returns)
    annual_return = (1 + total_return) ** (annual_periods / n_days) - 1.0
    annual_volatility = returns.std() * np.sqrt(annual_periods)

    # 夏普比率
    sharpe_ratio = (annual_return - risk_free_rate) / annual_volatility if annual_volatility > 0 else 0.0

    # 最大回撤
    rolling_max = equity_curve.cummax()
    drawdown = (rolling_max - equity_curve) / rolling_max
    max_drawdown = drawdown.max()

    # 最长回撤持续期
    drawdown_start = None
    max_drawdown_duration = 0
    current_duration = 0

    for i in range(len(equity_curve)):
        if drawdown.iloc[i] > 0:
            current_duration += 1
        else:
            current_duration = 0
        max_drawdown_duration = max(max_drawdown_duration, current_duration)

    # 交易分析（从权益曲线简化）
    trades = extract_trades_from_returns(returns)

    if trades:
        pnls = [t.profit_loss for t in trades]
        winning_pnls = [pnl for pnl in pnls if pnl > 0]
        losing_pnls = [pnl for pnl in pnls if pnl < 0]

        win_rate = len(winning_pnls) / len(trades)
        avg_profit_per_trade = np.mean(winning_pnls) if winning_pnls else 0.0
        avg_loss_per_trade = np.mean(losing_pnls) if losing_pnls else 0.0

        if len(losing_pnls) > 0 and len(winning_pnls) > 0:
            gross_profit = sum(winning_pnls)
            gross_loss = abs(sum(losing_pnls))
            profit_factor = gross_profit / gross_loss if gross_loss > 0 else float('inf')
        else:
            profit_factor = float('inf') if len(losing_pnls) == 0 else 0.0

        largest_win = max(pnls) if pnls else 0.0
        largest_loss = min(pnls) if pnls else 0.0
        avg_hold_days = np.mean([t.hold_days for t in trades])

        # 连续盈亏
        max_consec_wins = 0
        max_consec_losses = 0
        current_wins = 0
        current_losses = 0

        for pnl in pnls:
            if pnl > 0:
                current_wins += 1
                current_losses = 0
                max_consec_wins = max(max_consec_wins, current_wins)
            elif pnl < 0:
                current_losses += 1
                current_wins = 0
                max_consec_losses = max(max_consec_losses, current_losses)
            else:
                current_wins = 0
                current_losses = 0

        return PerformanceMetrics(
            total_return=total_return,
            annual_return=annual_return,
            annual_volatility=annual_volatility,
            sharpe_ratio=sharpe_ratio,
            max_drawdown=max_drawdown,
            max_drawdown_duration=max_drawdown_duration,
            win_rate=win_rate,
            avg_profit_per_trade=avg_profit_per_trade,
            avg_loss_per_trade=avg_loss_per_trade,
            profit_factor=profit_factor,
            largest_win=largest_win,
            largest_loss=largest_loss,
            avg_hold_days=avg_hold_days,
            total_trades=len(trades),
            winning_trades=len(winning_pnls),
            losing_trades=len(losing_pnls),
            consecutive_wins=max_consec_wins,
            consecutive_losses=max_consec_losses
        )

    return PerformanceMetrics(
        total_return=total_return,
        annual_return=annual_return,
        annual_volatility=annual_volatility,
        sharpe_ratio=sharpe_ratio,
        max_drawdown=max_drawdown,
        max_drawdown_duration=max_drawdown_duration
    )


def generate_monthly_report(equity_curve: pd.Series) -> pd.DataFrame:
    """生成月度报告"""
    monthly_returns = equity_curve.resample('ME').last().pct_change().dropna()
    report = pd.DataFrame({
        'return': monthly_returns,
        'cumulative_return': (1 + monthly_returns).cumprod() - 1,
    })
    report.index = report.index.strftime('%Y-%m')
    return report


def analyze_drawdowns(equity_curve: pd.Series, top_n: int = 5) -> pd.DataFrame:
    """深度分析回撤"""
    rolling_max = equity_curve.cummax()
    drawdown = (rolling_max - equity_curve) / rolling_max

    drawdown_data = []
    in_drawdown = False
    start_idx = 0

    for idx in range(1, len(equity_curve)):
        if not in_drawdown and drawdown.iloc[idx] > 0:
            in_drawdown = True
            start_idx = idx
        elif in_drawdown and drawdown.iloc[idx] == 0:
            in_drawdown = False
            drawdown_data.append({
                'start_date': equity_curve.index[start_idx],
                'end_date': equity_curve.index[idx],
                'duration_days': idx - start_idx,
                'max_drawdown_pct': drawdown.iloc[start_idx:idx+1].max()
            })

    if in_drawdown:
        drawdown_data.append({
            'start_date': equity_curve.index[start_idx],
            'end_date': None,
            'duration_days': len(equity_curve) - start_idx,
            'max_drawdown_pct': drawdown.iloc[start_idx:].max()
        })

    drawdown_df = pd.DataFrame(drawdown_data)
    if not drawdown_df.empty:
        drawdown_df = drawdown_df.sort_values('max_drawdown_pct', ascending=False).head(top_n)

    return drawdown_df


def calculate_profit_loss_distribution(trades: List[Trade]) -> pd.DataFrame:
    """计算盈亏分布"""
    if not trades:
        return pd.DataFrame()

    pnls = [t.profit_loss_pct for t in trades]
    bins = [-float('inf'), -0.1, -0.05, -0.02, 0, 0.02, 0.05, 0.1, float('inf')]
    labels = ['<-10%', '-10%~-5%', '-5%~-2%', '-2%~0%', '0%~2%', '2%~5%', '5%~10%', '>10%']

    return pd.DataFrame({
        'range': pd.cut(pnls, bins=bins, labels=labels),
        'count': 1
    }).groupby('range').count()


def generate_summary_report(
    equity_curve: pd.Series,
    strategy_name: str = "Strategy"
) -> str:
    """生成文本摘要报告"""
    metrics = calculate_performance_metrics(equity_curve)
    monthly_report = generate_monthly_report(equity_curve)

    report = []
    report.append("# " + strategy_name + " 绩效分析报告")
    report.append("")
    report.append("## 核心指标")
    report.append("")
    report.append(f"- **总收益率**: {metrics.total_return:.2%}")
    report.append(f"- **年化收益率**: {metrics.annual_return:.2%}")
    report.append(f"- **年化波动率**: {metrics.annual_volatility:.2%}")
    report.append(f"- **夏普比率**: {metrics.sharpe_ratio:.2f}")
    report.append(f"- **最大回撤**: {metrics.max_drawdown:.2%}")
    report.append(f"- **最长回撤持续期**: {metrics.max_drawdown_duration}天")
    report.append("")

    if metrics.total_trades > 0:
        report.append("## 交易分析")
        report.append("")
        report.append(f"- **总交易次数**: {metrics.total_trades}")
        report.append(f"- **获胜交易**: {metrics.winning_trades}")
        report.append(f"- **亏损交易**: {metrics.losing_trades}")
        report.append(f"- **胜率**: {metrics.win_rate:.2%}")
        report.append(f"- **平均盈利**: {metrics.avg_profit_per_trade:.2%}")
        report.append(f"- **平均亏损**: {metrics.avg_loss_per_trade:.2%}")
        report.append(f"- **盈亏比**: {metrics.profit_factor:.2f}")
        report.append(f"- **最大盈利**: {metrics.largest_win:.2%}")
        report.append(f"- **最大亏损**: {metrics.largest_loss:.2%}")
        report.append(f"- **平均持仓天数**: {metrics.avg_hold_days:.1f}天")
        report.append(f"- **连续最大盈利次数**: {metrics.consecutive_wins}")
        report.append(f"- **连续最大亏损次数**: {metrics.consecutive_losses}")
        report.append("")

    if not monthly_report.empty:
        report.append("## 月度回报")
        report.append("")
        for month, row in monthly_report.iterrows():
            report.append(f"- **{month}**: {row['return']:.2%}")
        report.append("")

    return "\n".join(report)
