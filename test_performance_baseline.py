"""性能基准测试 - 对比串行vs并发数据获取"""
from __future__ import annotations

import time
import statistics
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from src.realtime_data import get_realtime_quote


def test_sequential_fetch(symbols: list[str], iterations: int = 3) -> dict:
    """测试串行获取性能"""
    print(f"\n[串行获取测试] 标的数: {len(symbols)}, 迭代次数: {iterations}")
    
    all_times = []
    
    for i in range(iterations):
        start = time.time()
        results = []
        
        for symbol in symbols:
            try:
                data = get_realtime_quote(symbol)
                results.append((symbol, data))
            except Exception as e:
                print(f"  [错误] {symbol}: {e}")
                results.append((symbol, None))
        
        elapsed = time.time() - start
        all_times.append(elapsed)
        print(f"  迭代 {i+1}: {elapsed:.2f}秒")
    
    return {
        'mode': 'sequential',
        'avg_time': statistics.mean(all_times),
        'min_time': min(all_times),
        'max_time': max(all_times),
        'symbols': len(symbols),
    }


def test_concurrent_fetch(symbols: list[str], max_workers: int, iterations: int = 3) -> dict:
    """测试并发获取性能"""
    print(f"\n[并发获取测试] 标的数: {len(symbols)}, 线程数: {max_workers}, 迭代次数: {iterations}")
    
    all_times = []
    
    for i in range(iterations):
        start = time.time()
        results = []
        
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_symbol = {
                executor.submit(get_realtime_quote, symbol): symbol 
                for symbol in symbols
            }
            
            for future in as_completed(future_to_symbol):
                symbol = future_to_symbol[future]
                try:
                    data = future.result()
                    results.append((symbol, data))
                except Exception as e:
                    print(f"  [错误] {symbol}: {e}")
                    results.append((symbol, None))
        
        elapsed = time.time() - start
        all_times.append(elapsed)
        print(f"  迭代 {i+1}: {elapsed:.2f}秒")
    
    return {
        'mode': 'concurrent',
        'avg_time': statistics.mean(all_times),
        'min_time': min(all_times),
        'max_time': max(all_times),
        'symbols': len(symbols),
        'max_workers': max_workers,
    }


def main():
    """主测试函数"""
    print("="*60)
    print("性能基准测试 - 数据获取优化")
    print("="*60)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 测试标的
    test_symbols = [
        "510300.SS",  # 沪深300ETF
        "512690.SS",  # 酒ETF
        "515180.SS",  # 红利ETF
        "512480.SS",  # 半导体ETF
        "512760.SS",  # 芯片ETF
    ]
    
    print(f"\n测试标的: {test_symbols}")
    
    # 测试串行性能
    seq_result = test_sequential_fetch(test_symbols, iterations=3)
    
    # 测试并发性能（不同线程数）
    concurrent_results = []
    for workers in [3, 5, 10]:
        if workers <= len(test_symbols):
            result = test_concurrent_fetch(test_symbols, workers, iterations=3)
            concurrent_results.append(result)
    
    # 打印对比结果
    print("\n" + "="*60)
    print("性能对比结果")
    print("="*60)
    print(f"\n串行获取:")
    print(f"  平均时间: {seq_result['avg_time']:.2f}秒")
    print(f"  最短时间: {seq_result['min_time']:.2f}秒")
    print(f"  最长时间: {seq_result['max_time']:.2f}秒")
    print(f"  每秒处理: {seq_result['symbols'] / seq_result['avg_time']:.2f}个标的")
    
    print(f"\n并发获取对比:")
    for result in concurrent_results:
        speedup = seq_result['avg_time'] / result['avg_time']
        print(f"\n  线程数 {result['max_workers']}:")
        print(f"    平均时间: {result['avg_time']:.2f}秒")
        print(f"    性能提升: {speedup:.1f}x")
        print(f"    每秒处理: {result['symbols'] / result['avg_time']:.2f}个标的")
    
    # 判断是否达标
    target_time = 5.0  # 目标: 5秒内完成
    best_concurrent = min(concurrent_results, key=lambda x: x['avg_time'])
    
    print("\n" + "="*60)
    print("达标检查")
    print("="*60)
    print(f"目标: {len(test_symbols)}个标的同时获取 < {target_time}秒")
    print(f"串行模式: {'✓ 达标' if seq_result['avg_time'] < target_time else '✗ 未达标'} ({seq_result['avg_time']:.2f}秒)")
    print(f"并发模式: {'✓ 达标' if best_concurrent['avg_time'] < target_time else '✗ 未达标'} ({best_concurrent['avg_time']:.2f}秒)")
    
    if best_concurrent['avg_time'] < target_time:
        print(f"\n✓ 并发优化成功！性能提升 {seq_result['avg_time'] / best_concurrent['avg_time']:.1f}倍")
    else:
        print(f"\n✗ 需要进一步优化")
    
    print("="*60)


if __name__ == "__main__":
    main()
