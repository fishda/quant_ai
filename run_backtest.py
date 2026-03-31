from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.backtest import buy_and_hold_equity, run_backtest, summarize_metrics
from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
from src.data_fetch import get_price_data
from src.report import write_markdown_report
from src.sentiment import load_sentiment_series
from src.strategy.sma import sma_crossover_signals, sma_crossover_with_sentiment_signals


def parse_args() -> argparse.Namespace:
    # 单次回测入口：加载行情 -> 生成信号（可选情绪过滤器）-> 运行回测引擎 -> 导出报告
    parser = argparse.ArgumentParser(description="Run SMA crossover backtest")
    parser.add_argument("--symbol", type=str, default="510300.SS")
    parser.add_argument("--start", type=str, default="2018-01-01")
    parser.add_argument("--end", type=str, default="2024-12-31")
    parser.add_argument(
        "--price-csv",
        type=str,
        default=None,
        help="Optional local price CSV for offline mode (must contain date + OHLCV columns).",
    )
    parser.add_argument(
        "--price-source",
        type=str,
        default="auto",
        choices=("auto", "finshare"),
        help="Online price provider strategy when --price-csv is not provided.",
    )
    parser.add_argument("--short-window", type=int, default=20)
    parser.add_argument("--long-window", type=int, default=60)
    parser.add_argument("--initial-cash", type=float, default=100000.0)
    parser.add_argument("--fee-rate", type=float, default=0.0005)
    parser.add_argument(
        "--max-drawdown-stop",
        type=float,
        default=None,
        help="Stop trading after drawdown exceeds threshold, e.g. 0.15",
    )
    parser.add_argument("--output", type=str, default="outputs/equity_curve.csv")
    parser.add_argument("--report-output", type=str, default="outputs/backtest_report.md")

    parser.add_argument("--sentiment-csv", type=str, default=None)
    parser.add_argument("--sentiment-date-col", type=str, default="date")
    parser.add_argument("--sentiment-score-col", type=str, default="sentiment_score")
    parser.add_argument("--sentiment-window", type=int, default=5)
    parser.add_argument("--sentiment-threshold", type=float, default=0.0)
    
    # 新增：性能优化选项
    parser.add_argument(
        "--optimized",
        action="store_true",
        help="Use Numba-optimized backtest engine (faster)",
    )
    return parser.parse_args()


def main() -> None:
    # 1）获取价格数据（支持 CSV 离线，也支持在线容灾）
    args = parse_args()

    price_df = get_price_data(
        args.symbol,
        args.start,
        args.end,
        csv_path=args.price_csv,
        source=args.price_source,
    )

    # 2）可选：加载情绪因子并启用“情绪增强信号”
    if args.sentiment_csv is not None:
        sentiment = load_sentiment_series(
            args.sentiment_csv,
            date_col=args.sentiment_date_col,
            score_col=args.sentiment_score_col,
        )
        signal_df = sma_crossover_with_sentiment_signals(
            price_df["Close"],
            args.short_window,
            args.long_window,
            sentiment,
            sentiment_window=args.sentiment_window,
            sentiment_threshold=args.sentiment_threshold,
        )
    else:
        # 只用纯 SMA 双均线做多信号
        signal_df = sma_crossover_signals(
            price_df["Close"], args.short_window, args.long_window
        )
    # 3）运行回测（支持优化版本）
    if args.optimized:
        bt = run_backtest_fast(
            close=signal_df["close"],
            position=signal_df["position"],
            initial_cash=args.initial_cash,
            fee_rate=args.fee_rate,
            max_drawdown_stop=args.max_drawdown_stop,
        )
        summary_func = summarize_metrics_fast
    else:
        bt = run_backtest(
            close=signal_df["close"],
            position=signal_df["position"],
            initial_cash=args.initial_cash,
            fee_rate=args.fee_rate,
            max_drawdown_stop=args.max_drawdown_stop,
        )
        summary_func = summarize_metrics
    # 3）生成买入持有基准曲线，用于对比
    bt["benchmark_equity"] = buy_and_hold_equity(
        signal_df["close"], initial_cash=args.initial_cash
    )
    bt["benchmark_ret"] = bt["benchmark_equity"].pct_change().fillna(0.0)
    bt["benchmark_rolling_max"] = bt["benchmark_equity"].cummax()
    bt["benchmark_drawdown"] = bt["benchmark_equity"] / bt["benchmark_rolling_max"] - 1.0

    metrics = summary_func(bt[["strategy_ret", "equity", "drawdown"]])
    benchmark_metrics = summary_func(
        pd.DataFrame(
            {
                "strategy_ret": bt["benchmark_ret"],
                "equity": bt["benchmark_equity"],
                "drawdown": bt["benchmark_drawdown"],
            },
            index=bt.index,
        )
    )

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bt.to_csv(output_path, index=True)
    write_markdown_report(
        output_path=args.report_output,
        symbol=args.symbol,
        start=args.start,
        end=args.end,
        strategy_metrics=metrics,
        benchmark_metrics=benchmark_metrics,
        equity_csv_path=str(output_path),
    )

    print(f"Backtest complete: {args.symbol} [{args.start} -> {args.end}]")
    print(f"Engine: {'Numba-optimized' if args.optimized else 'Standard Python'}")
    print(f"Saved equity curve to: {output_path}")
    print(f"Saved markdown report to: {args.report_output}")
    print("-" * 48)
    print("Strategy metrics")
    for k, v in metrics.items():
        print(f"{k:>14}: {v:.4f}")
    print("-" * 48)
    print("Benchmark metrics")
    for k, v in benchmark_metrics.items():
        print(f"{k:>14}: {v:.4f}")
    print("-" * 48)


if __name__ == "__main__":
    main()
