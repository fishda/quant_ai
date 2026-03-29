"""运行多因子组合策略"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
from src.data_fetch import get_price_data
from src.sentiment import load_sentiment_series
from src.strategy_multifactor import multi_factor_strategy, adaptive_multi_factor


def parse_args():
    parser = argparse.ArgumentParser(description="Run multi-factor strategy backtest")
    parser.add_argument("--symbol", type=str, default="512690.SS")
    parser.add_argument("--start", type=str, default="2020-01-01")
    parser.add_argument("--end", type=str, default="2024-12-31")
    parser.add_argument("--price-source", type=str, default="akshare")
    parser.add_argument("--sentiment-csv", type=str, default=None)
    parser.add_argument("--strategy", type=str, default="multi", 
                       choices=["multi", "adaptive"])
    parser.add_argument("--short-window", type=int, default=10)
    parser.add_argument("--long-window", type=int, default=40)
    parser.add_argument("--sentiment-threshold", type=float, default=0.1)
    parser.add_argument("--output", type=str, default="outputs/multifactor_result.csv")
    parser.add_argument("--report-output", type=str, default="outputs/multifactor_report.md")
    return parser.parse_args()


def main():
    args = parse_args()
    
    # 获取价格数据
    price_df = get_price_data(
        args.symbol,
        args.start,
        args.end,
        source=args.price_source,
    )
    
    close = price_df["Close"]
    
    # 加载情绪数据（如果提供）
    sentiment = None
    if args.sentiment_csv:
        sentiment_series = load_sentiment_series(args.sentiment_csv)
        sentiment = sentiment_series
    
    # 运行策略
    if args.strategy == "multi":
        signal_df = multi_factor_strategy(
            close,
            sentiment=sentiment,
            short_window=args.short_window,
            long_window=args.long_window,
            sentiment_threshold=args.sentiment_threshold,
        )
    else:  # adaptive
        signal_df = adaptive_multi_factor(
            close,
            sentiment=sentiment,
            short_window=args.short_window,
            long_window=args.long_window,
        )
    
    # 运行回测
    bt = run_backtest_fast(
        close=signal_df["close"],
        position=signal_df["position"],
        initial_cash=100000.0,
        fee_rate=0.0005,
    )
    
    # 添加基准
    bt["benchmark_equity"] = close / close.iloc[0] * 100000
    bt["benchmark_ret"] = bt["benchmark_equity"].pct_change().fillna(0.0)
    bt["benchmark_rolling_max"] = bt["benchmark_equity"].cummax()
    bt["benchmark_drawdown"] = bt["benchmark_equity"] / bt["benchmark_rolling_max"] - 1.0
    
    metrics = summarize_metrics_fast(bt[["strategy_ret", "equity", "drawdown"]])
    benchmark_metrics = summarize_metrics_fast(
        pd.DataFrame({
            "strategy_ret": bt["benchmark_ret"],
            "equity": bt["benchmark_equity"],
            "drawdown": bt["benchmark_drawdown"],
        }, index=bt.index)
    )
    
    # 保存结果
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    bt.to_csv(output_path, index=True)
    
    # 生成报告
    report_lines = [
        f"# Multi-Factor Strategy Report",
        "",
        f"- Symbol: {args.symbol}",
        f"- Period: {args.start} to {args.end}",
        f"- Strategy: {args.strategy}",
        f"- Sentiment: {'Yes' if args.sentiment_csv else 'No'}",
        "",
        "## Strategy Metrics",
        "",
    ]
    
    for k, v in metrics.items():
        report_lines.append(f"- {k}: {v:.4f}")
    
    report_lines.extend(["", "## Benchmark Metrics", ""])
    
    for k, v in benchmark_metrics.items():
        report_lines.append(f"- {k}: {v:.4f}")
    
    with open(args.report_output, "w") as f:
        f.write("\n".join(report_lines))
    
    # 打印结果
    print(f"Multi-factor strategy complete: {args.symbol}")
    print(f"Strategy: {args.strategy}")
    print(f"Total return: {metrics['total_return']:.2%}")
    print(f"Sharpe: {metrics['sharpe']:.2f}")
    print(f"Max drawdown: {metrics['max_drawdown']:.2%}")
    print(f"Saved to: {output_path}")


if __name__ == "__main__":
    main()
