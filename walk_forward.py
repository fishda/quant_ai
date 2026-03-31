from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from src.backtest import apply_chained_drawdown_stop, buy_and_hold_equity, run_backtest, summarize_metrics
from src.data_fetch import get_price_data
from src.strategy.sma import sma_crossover_signals, sma_crossover_with_sentiment_signals


def parse_int_list(text: str) -> list[int]:
    return [int(x.strip()) for x in text.split(",") if x.strip()]


def _train_score(m: dict[str, float], objective: str, turnover_penalty: float) -> float:
    if objective == "sharpe":
        return float(m["sharpe"])
    if objective == "sharpe_minus_turnover":
        return float(m["sharpe"]) - turnover_penalty * float(m["mean_turnover"])
    raise ValueError(f"Unknown train objective: {objective}")


def _is_better_candidate(
    score: float,
    m: dict[str, float],
    best_score: float,
    bm: dict[str, float],
) -> bool:
    if score > best_score:
        return True
    if score < best_score:
        return False
    if m["calmar"] > bm["calmar"]:
        return True
    if m["calmar"] < bm["calmar"]:
        return False
    return m["total_return"] > bm["total_return"]


def _pick_best_params(
    close_train: pd.Series,
    short_list: list[int],
    long_list: list[int],
    initial_cash: float,
    fee_rate: float,
    max_drawdown_stop: float | None,
    train_objective: str,
    turnover_penalty: float,
    sentiment_series: pd.Series | None,
    sentiment_window: int,
    sentiment_threshold: float,
) -> tuple[int, int, dict[str, float], float]:
    best: tuple[int, int, dict[str, float], float] | None = None
    for short_w in short_list:
        for long_w in long_list:
            if short_w >= long_w:
                continue
            if sentiment_series is not None:
                signal_df = sma_crossover_with_sentiment_signals(
                    close_train,
                    short_w,
                    long_w,
                    sentiment_series,
                    sentiment_window=sentiment_window,
                    sentiment_threshold=sentiment_threshold,
                )
            else:
                signal_df = sma_crossover_signals(close_train, short_w, long_w)
            bt = run_backtest(
                close=signal_df["close"],
                position=signal_df["position"],
                initial_cash=initial_cash,
                fee_rate=fee_rate,
                max_drawdown_stop=max_drawdown_stop,
            )
            m = summarize_metrics(bt)
            score = _train_score(m, train_objective, turnover_penalty)
            if best is None:
                best = (short_w, long_w, m, score)
                continue
            _, _, bm, bscore = best
            if _is_better_candidate(score, m, bscore, bm):
                best = (short_w, long_w, m, score)
    if best is None:
        raise ValueError("No valid (short, long) pairs; check short-list and long-list")
    return best[0], best[1], best[2], best[3]


def parse_args() -> argparse.Namespace:
    # Walk-Forward：滚动训练区做参数选择，随后在 OOS 区间验证
    p = argparse.ArgumentParser(description="Walk-forward: train grid search, OOS backtest per fold")
    p.add_argument("--symbol", type=str, default="510300.SS")
    p.add_argument("--start", type=str, default="2018-01-01")
    p.add_argument("--end", type=str, default="2024-12-31")
    p.add_argument(
        "--price-source",
        type=str,
        default="auto",
        choices=("auto", "finshare"),
        help="Online price provider strategy.",
    )
    p.add_argument("--train-days", type=int, default=504, help="In-sample length (~2y if 252d/y)")
    p.add_argument("--test-days", type=int, default=63, help="OOS length per fold (~1 quarter)")
    p.add_argument("--step-days", type=int, default=None, help="Advance start each fold; default = test-days")
    p.add_argument("--short-list", type=str, default="10,20,30")
    p.add_argument("--long-list", type=str, default="50,100,150")
    p.add_argument("--initial-cash", type=float, default=100000.0)
    p.add_argument("--fee-rate", type=float, default=0.0005)
    p.add_argument(
        "--max-drawdown-stop",
        type=float,
        default=None,
        help="Per-fold backtest: stop trading when equity DD exceeds this (same as run_backtest)",
    )
    p.add_argument(
        "--chained-drawdown-stop",
        type=float,
        default=None,
        help="After stitching all OOS days: global stop — flatten once chained equity DD exceeds threshold",
    )
    p.add_argument(
        "--train-objective",
        type=str,
        choices=("sharpe", "sharpe_minus_turnover"),
        default="sharpe_minus_turnover",
        help="In-sample grid selection: penalize high turnover to reduce overfitting",
    )
    p.add_argument(
        "--turnover-penalty",
        type=float,
        default=0.5,
        help="Weight on mean daily turnover when train-objective is sharpe_minus_turnover",
    )
    p.add_argument("--sentiment-csv", type=str, default=None)
    p.add_argument("--sentiment-date-col", type=str, default="date")
    p.add_argument("--sentiment-score-col", type=str, default="sentiment_score")
    p.add_argument("--sentiment-window", type=int, default=3)
    p.add_argument("--sentiment-threshold", type=float, default=0.0)
    p.add_argument("--folds-output", type=str, default="outputs/walk_forward_folds.csv")
    p.add_argument("--oos-output", type=str, default="outputs/walk_forward_oos_curve.csv")
    p.add_argument("--summary-output", type=str, default="outputs/walk_forward_summary.md")
    return p.parse_args()


def main() -> None:
    # 主流程：按 (train-days + test-days) 滚动切片
    args = parse_args()
    step = args.step_days if args.step_days is not None else args.test_days
    short_list = parse_int_list(args.short_list)
    long_list = parse_int_list(args.long_list)
    max_long = max(long_list)
    if args.train_days < max_long + 5:
        raise ValueError(f"train-days ({args.train_days}) should exceed max long window ({max_long}) for stable SMAs")

    price_df = get_price_data(args.symbol, args.start, args.end, source=args.price_source)
    close = price_df["Close"]

    sentiment_series: pd.Series | None = None
    if args.sentiment_csv is not None:
        # 读取日度情绪因子，并对齐到交易日（缺失用 0 填充）
        sent_df = pd.read_csv(args.sentiment_csv)
        if args.sentiment_date_col not in sent_df.columns:
            raise ValueError(
                f"sentiment date col '{args.sentiment_date_col}' not in columns {list(sent_df.columns)}"
            )
        if args.sentiment_score_col not in sent_df.columns:
            raise ValueError(
                f"sentiment score col '{args.sentiment_score_col}' not in columns {list(sent_df.columns)}"
            )
        sent_df[args.sentiment_date_col] = pd.to_datetime(
            sent_df[args.sentiment_date_col], errors="coerce"
        )
        sent_df = sent_df.dropna(
            subset=[args.sentiment_date_col, args.sentiment_score_col]
        )
        sentiment_series = (
            sent_df.set_index(args.sentiment_date_col)[args.sentiment_score_col]
            .astype(float)
            .sort_index()
        )
    n = len(close)
    min_need = args.train_days + args.test_days
    if n < min_need:
        raise ValueError(f"Need at least {min_need} bars, got {n}")

    fold_rows: list[dict] = []
    oos_parts: list[pd.DataFrame] = []
    fold_id = 0
    start_idx = 0

    while start_idx + min_need <= n:
        window_close = close.iloc[start_idx : start_idx + args.train_days + args.test_days]
        train_close = window_close.iloc[: args.train_days]
        test_close = window_close.iloc[args.train_days :]

        best_short, best_long, train_metrics, train_score = _pick_best_params(
            train_close,
            short_list,
            long_list,
            args.initial_cash,
            args.fee_rate,
            args.max_drawdown_stop,
            args.train_objective,
            args.turnover_penalty,
            sentiment_series,
            args.sentiment_window,
            args.sentiment_threshold,
        )

        if sentiment_series is not None:
            # OOS 信号也使用情绪增强版（同一套情绪因子贯穿 train+test，避免 SMA 冷启动偏差）
            sig_full = sma_crossover_with_sentiment_signals(
                window_close,
                best_short,
                best_long,
                sentiment_series,
                sentiment_window=args.sentiment_window,
                sentiment_threshold=args.sentiment_threshold,
            )
        else:
            sig_full = sma_crossover_signals(window_close, best_short, best_long)
        bt_full = run_backtest(
            close=sig_full["close"],
            position=sig_full["position"],
            initial_cash=args.initial_cash,
            fee_rate=args.fee_rate,
            max_drawdown_stop=args.max_drawdown_stop,
        )
        oos = bt_full.iloc[args.train_days :].copy()
        oos["fold_id"] = fold_id
        oos["picked_short"] = best_short
        oos["picked_long"] = best_long
        oos_parts.append(oos)

        oos_metrics = summarize_metrics(oos[["strategy_ret", "equity", "drawdown"]])

        fold_rows.append(
            {
                "fold_id": fold_id,
                "train_start": str(train_close.index[0].date()),
                "train_end": str(train_close.index[-1].date()),
                "test_start": str(test_close.index[0].date()),
                "test_end": str(test_close.index[-1].date()),
                "picked_short": best_short,
                "picked_long": best_long,
                "train_score": train_score,
                "train_sharpe": train_metrics["sharpe"],
                "train_mean_turnover": train_metrics["mean_turnover"],
                "train_total_return": train_metrics["total_return"],
                "oos_sharpe": oos_metrics["sharpe"],
                "oos_total_return": oos_metrics["total_return"],
                "oos_max_drawdown": oos_metrics["max_drawdown"],
            }
        )

        fold_id += 1
        start_idx += step

    folds_df = pd.DataFrame(fold_rows)
    oos_all = pd.concat(oos_parts)
    oos_all["oos_strategy_ret"] = oos_all["strategy_ret"]
    oos_all["oos_equity_fold"] = oos_all["equity"]

    ret_for_chain = oos_all["strategy_ret"]
    if args.chained_drawdown_stop is not None:
        ret_for_chain = apply_chained_drawdown_stop(
            ret_for_chain, args.initial_cash, args.chained_drawdown_stop
        )
        oos_all["strategy_ret_after_chained_stop"] = ret_for_chain
    else:
        oos_all["strategy_ret_after_chained_stop"] = ret_for_chain

    chained_equity = args.initial_cash * (1.0 + ret_for_chain).cumprod()
    oos_all["chained_equity"] = chained_equity

    roll = chained_equity.cummax()
    oos_all["chained_drawdown"] = chained_equity / roll - 1.0

    bench_eq = buy_and_hold_equity(oos_all["close"], initial_cash=args.initial_cash)
    oos_all["benchmark_equity"] = bench_eq
    bench_roll = bench_eq.cummax()
    oos_all["benchmark_drawdown"] = bench_eq / bench_roll - 1.0

    combined_bt = pd.DataFrame(
        {
            "strategy_ret": ret_for_chain,
            "equity": oos_all["chained_equity"],
            "drawdown": oos_all["chained_drawdown"],
        },
        index=oos_all.index,
    )
    overall = summarize_metrics(combined_bt)
    bench_bt = pd.DataFrame(
        {
            "strategy_ret": bench_eq.pct_change().fillna(0.0),
            "equity": bench_eq,
            "drawdown": oos_all["benchmark_drawdown"],
        },
        index=oos_all.index,
    )
    bench_overall = summarize_metrics(bench_bt)

    Path(args.folds_output).parent.mkdir(parents=True, exist_ok=True)
    folds_df.to_csv(args.folds_output, index=False)
    oos_all.to_csv(args.oos_output, index=True)

    summary_lines = [
        "# Walk-Forward Summary (OOS chained)",
        "",
        f"- Symbol: {args.symbol}",
        f"- Period: {args.start} to {args.end}",
        f"- Train / test / step: {args.train_days} / {args.test_days} / {step} bars",
        f"- Train objective: {args.train_objective}" + (
            f" (penalty λ={args.turnover_penalty})" if args.train_objective == "sharpe_minus_turnover" else ""
        ),
        f"- Per-fold max drawdown stop: {args.max_drawdown_stop}",
        f"- Chained OOS drawdown stop: {args.chained_drawdown_stop}",
        f"- Folds: {len(folds_df)}",
        f"- Folds CSV: {args.folds_output}",
        f"- OOS curve CSV: {args.oos_output}",
        "",
        "## Chained OOS strategy",
        "",
        f"- total_return: {overall['total_return'] * 100:.2f}%",
        f"- annual_return: {overall['annual_return'] * 100:.2f}%",
        f"- sharpe: {overall['sharpe']:.4f}",
        f"- calmar: {overall['calmar']:.4f}",
        f"- max_drawdown: {overall['max_drawdown'] * 100:.2f}%",
        "",
        "## Buy & hold on same OOS dates",
        "",
        f"- total_return: {bench_overall['total_return'] * 100:.2f}%",
        f"- annual_return: {bench_overall['annual_return'] * 100:.2f}%",
        f"- sharpe: {bench_overall['sharpe']:.4f}",
        "",
    ]
    Path(args.summary_output).write_text("\n".join(summary_lines), encoding="utf-8")

    print(f"Walk-forward folds: {len(folds_df)}")
    print(f"Saved folds: {args.folds_output}")
    print(f"Saved OOS curve: {args.oos_output}")
    print(f"Saved summary: {args.summary_output}")
    print("-" * 48)
    print("Chained OOS (strategy vs benchmark on same dates)")
    print(f"{'metric':>20}  {'strategy':>12}  {'benchmark':>12}")
    for key in ("total_return", "annual_return", "sharpe", "max_drawdown"):
        print(f"{key:>20}  {overall[key]:12.4f}  {bench_overall[key]:12.4f}")


if __name__ == "__main__":
    main()
