"""优化后的回测示例 - 展示新功能用法"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd

from src.backtest_optimized import run_backtest_fast, summarize_metrics_fast
from src.config import get_config
from src.data_cache import cached_data_fetch
from src.data_fetch import get_price_data
from src.logger import setup_logger, log_with_props, log_execution_time
from src.parallel_grid_search import parallel_grid_search
from src.strategy import sma_crossover_signals

# 配置日志
logger = setup_logger(__name__, json_format=False)


def parse_args():
    parser = argparse.ArgumentParser(description="优化版回测示例")
    parser.add_argument("--symbol", type=str, default="510300.SS")
    parser.add_argument("--start", type=str, default="2020-01-01")
    parser.add_argument("--end", type=str, default="2023-12-31")
    parser.add_argument("--use-cache", action="store_true", help="启用数据缓存")
    parser.add_argument("--parallel", action="store_true", help="启用并行网格搜索")
    parser.add_argument("--workers", type=int, default=4, help="并行进程数")
    return parser.parse_args()


@log_execution_time(__name__)
def fetch_data_with_cache(symbol: str, start: str, end: str) -> pd.DataFrame:
    """带缓存的数据获取"""
    config = get_config()
    
    if config.data.cache_enabled:
        from src.data_cache import get_cache
        cache = get_cache()
        
        # 尝试从缓存获取
        df = cache.get(symbol=symbol, start=start, end=end)
        if df is not None:
            log_with_props(logger, 'INFO', '从缓存获取数据', 
                          symbol=symbol, rows=len(df))
            return df
    
    # 从网络获取
    log_with_props(logger, 'INFO', '从网络获取数据', 
                  symbol=symbol, start=start, end=end)
    df = get_price_data(symbol, start, end, source=config.data.source)
    
    # 保存到缓存
    if config.data.cache_enabled and df is not None:
        cache = get_cache()
        cache.set(df, symbol=symbol, start=start, end=end)
    
    return df


@log_execution_time(__name__)
def run_optimized_backtest(close: pd.Series, short_window: int = 20, long_window: int = 60):
    """使用优化版回测引擎"""
    log_with_props(logger, 'INFO', '生成交易信号',
                  short_window=short_window, long_window=long_window)
    
    signal_df = sma_crossover_signals(close, short_window, long_window)
    
    log_with_props(logger, 'INFO', '执行优化回测',
                  use_numba=True, bars=len(close))
    
    result = run_backtest_fast(
        close=signal_df["close"],
        position=signal_df["position"],
        initial_cash=get_config().trading.initial_cash,
        fee_rate=get_config().trading.fee_rate,
    )
    
    metrics = summarize_metrics_fast(result)
    
    return result, metrics


@log_execution_time(__name__)
def run_parallel_optimization(close: pd.Series, workers: int = 4):
    """并行网格搜索"""
    log_with_props(logger, 'INFO', '开始并行网格搜索',
                  workers=workers, total_combinations=36)
    
    best_short, best_long, best_metrics = parallel_grid_search(
        close_train=close,
        short_list=[5, 10, 15, 20, 25, 30],
        long_list=[40, 60, 80, 100, 120, 150],
        max_workers=workers,
    )
    
    log_with_props(logger, 'INFO', '网格搜索完成',
                  best_short=best_short,
                  best_long=best_long,
                  best_sharpe=best_metrics.get('sharpe'))
    
    return best_short, best_long, best_metrics


def print_metrics(metrics: dict, title: str = "指标"):
    """打印格式化指标"""
    print(f"\n{'='*50}")
    print(f"{title:^50}")
    print(f"{'='*50}")
    
    key_metrics = [
        ('total_return', '总收益率', lambda x: f"{x*100:.2f}%"),
        ('annual_return', '年化收益', lambda x: f"{x*100:.2f}%"),
        ('annual_vol', '年化波动', lambda x: f"{x*100:.2f}%"),
        ('sharpe', '夏普比率', lambda x: f"{x:.4f}"),
        ('calmar', 'Calmar比率', lambda x: f"{x:.4f}"),
        ('max_drawdown', '最大回撤', lambda x: f"{x*100:.2f}%"),
        ('max_drawdown_duration', '回撤持续', lambda x: f"{int(x)}天"),
        ('win_rate', '胜率', lambda x: f"{x*100:.2f}%"),
        ('mean_turnover', '平均换手', lambda x: f"{x:.4f}"),
    ]
    
    for key, label, fmt in key_metrics:
        if key in metrics:
            print(f"{label:20s}: {fmt(metrics[key]):>15s}")
    
    print(f"{'='*50}\n")


def main():
    args = parse_args()
    
    # 打印配置信息
    config = get_config()
    log_with_props(logger, 'INFO', '启动优化回测',
                  symbol=args.symbol,
                  start=args.start,
                  end=args.end,
                  cache_enabled=config.data.cache_enabled,
                  parallel=args.parallel)
    
    # 获取数据
    price_df = fetch_data_with_cache(args.symbol, args.start, args.end)
    close = price_df["Close"]
    
    log_with_props(logger, 'INFO', '数据加载完成',
                  symbol=args.symbol,
                  bars=len(close),
                  date_range=f"{close.index[0]} to {close.index[-1]}")
    
    # 执行优化回测
    result, metrics = run_optimized_backtest(close)
    print_metrics(metrics, "优化回测结果")
    
    # 并行网格搜索（如果启用）
    if args.parallel:
        best_short, best_long, best_metrics = run_parallel_optimization(close, args.workers)
        print_metrics(best_metrics, "最优参数回测结果")
        
        # 使用最优参数再次回测
        log_with_props(logger, 'INFO', '使用最优参数执行回测',
                      short=best_short, long=best_long)
        result_opt, metrics_opt = run_optimized_backtest(close, best_short, best_long)
        print_metrics(metrics_opt, "最优参数最终回测")
    
    # 保存结果
    output_dir = Path("outputs")
    output_dir.mkdir(exist_ok=True)
    
    result_file = output_dir / "optimized_backtest.csv"
    result.to_csv(result_file)
    log_with_props(logger, 'INFO', '结果已保存', file=str(result_file))
    
    # 打印缓存统计
    if config.data.cache_enabled:
        from src.data_cache import get_cache
        cache_stats = get_cache().get_stats()
        log_with_props(logger, 'INFO', '缓存统计', **cache_stats)


if __name__ == "__main__":
    main()
