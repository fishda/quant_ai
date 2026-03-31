"""并行网格搜索实现"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import partial
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from src.backtest import run_backtest, summarize_metrics
from src.data_fetch import get_price_data
from src.sentiment import load_sentiment_series
from src.strategy.sma import sma_crossover_signals, sma_crossover_with_sentiment_signals


def _evaluate_single_params(
    params: tuple[int, int],
    close_train: pd.Series,
    sentiment_series: pd.Series | None,
    sentiment_window: int,
    sentiment_threshold: float,
    initial_cash: float,
    fee_rate: float,
    max_drawdown_stop: float | None,
    train_objective: str,
    turnover_penalty: float,
) -> dict:
    """评估单个参数组合"""
    short_w, long_w = params
    
    try:
        if sentiment_series is not None:
            signal_df = sma_crossover_with_sentiment_signals(
                close_train, short_w, long_w, sentiment_series,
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
        
        metrics = summarize_metrics(bt)
        
        # 计算训练目标分数
        if train_objective == "sharpe":
            score = metrics["sharpe"]
        else:  # sharpe_minus_turnover
            score = metrics["sharpe"] - turnover_penalty * metrics["mean_turnover"]
        
        return {
            "short": short_w,
            "long": long_w,
            "score": score,
            "metrics": metrics,
            "success": True,
            "error": None,
        }
    except Exception as e:
        return {
            "short": short_w,
            "long": long_w,
            "score": -np.inf,
            "metrics": {},
            "success": False,
            "error": str(e),
        }


def parallel_grid_search(
    close_train: pd.Series,
    short_list: list[int],
    long_list: list[int],
    initial_cash: float = 100000.0,
    fee_rate: float = 0.0005,
    max_drawdown_stop: float | None = None,
    train_objective: str = "sharpe_minus_turnover",
    turnover_penalty: float = 0.5,
    sentiment_series: pd.Series | None = None,
    sentiment_window: int = 5,
    sentiment_threshold: float = 0.0,
    max_workers: int = 4,
    progress_callback: Callable | None = None,
) -> tuple[int, int, dict]:
    """并行网格搜索最优参数
    
    Args:
        max_workers: 并行进程数，建议设置为CPU核心数
        progress_callback: 可选的进度回调函数 (completed, total) -> None
    
    Returns:
        (best_short, best_long, best_metrics)
    """
    # 生成参数网格
    param_grid = [
        (s, l) for s in short_list for l in long_list if s < l
    ]
    
    if not param_grid:
        raise ValueError("No valid parameter combinations")
    
    total = len(param_grid)
    print(f"Starting parallel grid search: {total} combinations, {max_workers} workers")
    
    # 准备评估函数
    eval_func = partial(
        _evaluate_single_params,
        close_train=close_train,
        sentiment_series=sentiment_series,
        sentiment_window=sentiment_window,
        sentiment_threshold=sentiment_threshold,
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        max_drawdown_stop=max_drawdown_stop,
        train_objective=train_objective,
        turnover_penalty=turnover_penalty,
    )
    
    results = []
    completed = 0
    
    # 并行执行
    with ProcessPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(eval_func, params): params for params in param_grid}
        
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            completed += 1
            
            if progress_callback:
                progress_callback(completed, total)
            
            if completed % 10 == 0 or completed == total:
                print(f"Progress: {completed}/{total} ({completed/total*100:.1f}%)")
    
    # 找出最优结果
    valid_results = [r for r in results if r["success"]]
    if not valid_results:
        raise RuntimeError("All parameter combinations failed")
    
    best = max(valid_results, key=lambda x: x["score"])
    
    print(f"\nBest params: short={best['short']}, long={best['long']}, score={best['score']:.4f}")
    
    return best["short"], best["long"], best["metrics"]


if __name__ == "__main__":
    # 示例用法
    parser = argparse.ArgumentParser(description="Parallel Grid Search")
    parser.add_argument("--symbol", type=str, default="510300.SS")
    parser.add_argument("--workers", type=int, default=4, help="并行进程数")
    args = parser.parse_args()
    
    # 获取数据
    price_df = get_price_data(args.symbol, "2020-01-01", "2023-12-31", source="auto")
    
    # 执行并行网格搜索
    best_short, best_long, metrics = parallel_grid_search(
        close_train=price_df["Close"],
        short_list=[5, 10, 15, 20, 25, 30],
        long_list=[40, 60, 80, 100, 120, 150],
        max_workers=args.workers,
    )
    
    print(f"\nOptimal parameters: short={best_short}, long={best_long}")
    print(f"Sharpe ratio: {metrics.get('sharpe', 'N/A')}")
