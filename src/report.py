from __future__ import annotations

from datetime import datetime
from pathlib import Path


def _fmt_pct(v: float) -> str:
    return f"{v * 100:.2f}%"


def _fmt_num(v: float) -> str:
    return f"{v:.4f}"


def write_markdown_report(
    output_path: str | Path,
    symbol: str,
    start: str,
    end: str,
    strategy_metrics: dict[str, float],
    benchmark_metrics: dict[str, float],
    equity_csv_path: str,
    plot_path: str | None = None,
) -> None:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Backtest Report",
        "",
        f"- Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- Symbol: {symbol}",
        f"- Period: {start} to {end}",
        f"- Equity CSV: {equity_csv_path}",
    ]
    if plot_path:
        lines.append(f"- Plot: {plot_path}")

    lines.extend(
        [
            "",
            "## Strategy Metrics",
            "",
            "| Metric | Value |",
            "|---|---:|",
            f"| total_return | {_fmt_pct(strategy_metrics['total_return'])} |",
            f"| annual_return | {_fmt_pct(strategy_metrics['annual_return'])} |",
            f"| annual_vol | {_fmt_pct(strategy_metrics['annual_vol'])} |",
            f"| sharpe | {_fmt_num(strategy_metrics['sharpe'])} |",
            f"| calmar | {_fmt_num(strategy_metrics['calmar'])} |",
            f"| max_drawdown | {_fmt_pct(strategy_metrics['max_drawdown'])} |",
            f"| max_drawdown_duration (bars) | {int(strategy_metrics['max_drawdown_duration'])} |",
            f"| win_rate | {_fmt_pct(strategy_metrics['win_rate'])} |",
            "",
            "## Buy-and-Hold Benchmark",
            "",
            "| Metric | Value |",
            "|---|---:|",
            f"| total_return | {_fmt_pct(benchmark_metrics['total_return'])} |",
            f"| annual_return | {_fmt_pct(benchmark_metrics['annual_return'])} |",
            f"| annual_vol | {_fmt_pct(benchmark_metrics['annual_vol'])} |",
            f"| sharpe | {_fmt_num(benchmark_metrics['sharpe'])} |",
            f"| calmar | {_fmt_num(benchmark_metrics['calmar'])} |",
            f"| max_drawdown | {_fmt_pct(benchmark_metrics['max_drawdown'])} |",
            f"| max_drawdown_duration (bars) | {int(benchmark_metrics['max_drawdown_duration'])} |",
            f"| win_rate | {_fmt_pct(benchmark_metrics['win_rate'])} |",
            "",
        ]
    )

    out.write_text("\n".join(lines), encoding="utf-8")
