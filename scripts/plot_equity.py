from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def parse_args() -> argparse.Namespace:
    # 画图脚本：输入回测输出 CSV，绘制资金曲线与回撤
    parser = argparse.ArgumentParser(description="Plot equity and drawdown")
    parser.add_argument("--input", type=str, default="outputs/equity_curve.csv")
    parser.add_argument("--output", type=str, default="outputs/equity_drawdown.png")
    parser.add_argument(
        "--equity-column",
        type=str,
        default="equity",
        help="Equity column name (e.g. chained_equity for walk_forward_oos_curve.csv)",
    )
    parser.add_argument(
        "--drawdown-column",
        type=str,
        default=None,
        help="Drawdown column; default: derive from equity column",
    )
    return parser.parse_args()


def main() -> None:
    # 从 CSV 读取曲线数据
    args = parse_args()
    df = pd.read_csv(args.input, index_col=0, parse_dates=True)
    eq_col = args.equity_column
    if eq_col not in df.columns:
        raise ValueError(f"Input csv must contain equity column '{eq_col}'")

    # 若用户没有显式传 drawdown 列，则根据 equity 自动推导回撤
    if args.drawdown_column and args.drawdown_column in df.columns:
        df["_plot_dd"] = df[args.drawdown_column]
    else:
        rolling_max = df[eq_col].cummax()
        df["_plot_dd"] = df[eq_col] / rolling_max - 1.0

    fig, axes = plt.subplots(2, 1, figsize=(12, 8), sharex=True)

    axes[0].plot(df.index, df[eq_col], label="Equity")
    if "benchmark_equity" in df.columns:
        axes[0].plot(df.index, df["benchmark_equity"], label="Benchmark (Buy & Hold)", alpha=0.8)
    axes[0].set_title("Equity Curve")
    axes[0].set_ylabel("Portfolio Value")
    axes[0].grid(alpha=0.3)
    axes[0].legend()

    axes[1].plot(df.index, df["_plot_dd"], color="tab:red", label="Drawdown")
    if "benchmark_drawdown" in df.columns:
        axes[1].plot(
            df.index, df["benchmark_drawdown"], color="tab:blue", alpha=0.7, label="Benchmark DD"
        )
    axes[1].fill_between(df.index, df["_plot_dd"], 0.0, color="tab:red", alpha=0.2)
    axes[1].set_title("Drawdown")
    axes[1].set_ylabel("Drawdown")
    axes[1].set_xlabel("Date")
    axes[1].grid(alpha=0.3)
    axes[1].legend()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    plt.tight_layout()
    fig.savefig(out, dpi=150)
    print(f"Saved plot to: {out}")


if __name__ == "__main__":
    main()
