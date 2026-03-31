from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.backtest import run_backtest, summarize_metrics
from src.data_fetch import get_price_data
from src.sentiment import load_sentiment_series
from src.strategy.sma import sma_crossover_signals, sma_crossover_with_sentiment_signals


def parse_int_list(text: str) -> list[int]:
    return [int(x.strip()) for x in text.split(",") if x.strip()]


def parse_args() -> argparse.Namespace:
    # 网格搜索：在参数组合上跑回测，按选定目标函数排序
    parser = argparse.ArgumentParser(description="Grid search for SMA parameters")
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
    parser.add_argument("--short-list", type=str, default="10,20,30")
    parser.add_argument("--long-list", type=str, default="50,100,150")
    parser.add_argument("--initial-cash", type=float, default=100000.0)
    parser.add_argument("--fee-rate", type=float, default=0.0005)
    parser.add_argument("--max-drawdown-stop", type=float, default=None)
    parser.add_argument(
        "--train-objective",
        type=str,
        choices=("sharpe", "sharpe_minus_turnover"),
        default="sharpe_minus_turnover",
    )
    parser.add_argument("--turnover-penalty", type=float, default=0.5)
    parser.add_argument("--sentiment-csv", type=str, default=None)
    parser.add_argument("--sentiment-date-col", type=str, default="date")
    parser.add_argument("--sentiment-score-col", type=str, default="sentiment_score")
    parser.add_argument("--sentiment-window", type=int, default=5)
    parser.add_argument("--sentiment-threshold", type=float, default=0.0)
    parser.add_argument("--output", type=str, default="outputs/grid_results.csv")
    return parser.parse_args()


def main() -> None:
    # 读取行情（在线容灾/离线 CSV 任选其一），再把参数组合逐一回测
    args = parse_args()
    short_list = parse_int_list(args.short_list)
    long_list = parse_int_list(args.long_list)

    price_df = get_price_data(
        args.symbol,
        args.start,
        args.end,
        csv_path=args.price_csv,
        source=args.price_source,
    )
    close = price_df["Close"]

    sentiment = None
    if args.sentiment_csv is not None:
        # 若提供情绪因子，则策略使用 SMA 信号 * 情绪过滤器
        sentiment = load_sentiment_series(
            args.sentiment_csv,
            date_col=args.sentiment_date_col,
            score_col=args.sentiment_score_col,
        )

    rows: list[dict[str, float | int]] = []
    for short_w in short_list:
        for long_w in long_list:
            if short_w >= long_w:
                continue
            if sentiment is not None:
                signal_df = sma_crossover_with_sentiment_signals(
                    close,
                    short_w,
                    long_w,
                    sentiment,
                    sentiment_window=args.sentiment_window,
                    sentiment_threshold=args.sentiment_threshold,
                )
            else:
                signal_df = sma_crossover_signals(close, short_w, long_w)
            bt = run_backtest(
                close=signal_df["close"],
                position=signal_df["position"],
                initial_cash=args.initial_cash,
                fee_rate=args.fee_rate,
                max_drawdown_stop=args.max_drawdown_stop,
            )
            metrics = summarize_metrics(bt)
            if args.train_objective == "sharpe":
                # 训练目标：纯 Sharpe
                score = metrics["sharpe"]
            else:
                # 训练目标：Sharpe - λ * mean_turnover，用于抑制高换手过拟合
                score = metrics["sharpe"] - args.turnover_penalty * metrics["mean_turnover"]
            rows.append(
                {
                    "short_window": short_w,
                    "long_window": long_w,
                    "score": score,
                    **metrics,
                }
            )

    result_df = pd.DataFrame(rows)
    result_df = result_df.sort_values(
        by=["score", "sharpe", "calmar"], ascending=[False, False, False]
    ).reset_index(drop=True)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    result_df.to_csv(out, index=False)

    print(f"Saved grid search results to: {out}")
    print("-" * 72)
    print(result_df.head(10).to_string(index=False))


if __name__ == "__main__":
    main()
