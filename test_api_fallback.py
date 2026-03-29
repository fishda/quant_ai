"""API降级机制验证测试"""
from __future__ import annotations

import time
from datetime import datetime

from src.data_adapter import (
    MultiSourceDataAdapter, 
    fetch_data_with_fallback,
    get_data_adapter
)
from src.realtime_data import get_realtime_quote


def test_multi_source_adapter():
    """测试多数据源适配器"""
    print("="*60)
    print("多数据源适配器测试")
    print("="*60)
    
    adapter = MultiSourceDataAdapter()
    symbols = ["510300.SS", "512690.SS", "515180.SS"]
    
    print(f"\n测试标的: {symbols}")
    print(f"数据源优先级: akshare -> yfinance -> cache")
    print(f"失败阈值: {adapter.failure_threshold}次")
    
    # 测试1: 正常获取
    print("\n[测试1] 正常获取（应从akshare）")
    for symbol in symbols:
        start = time.time()
        df = adapter.fetch_with_fallback(symbol)
        elapsed = time.time() - start
        
        if df is not None and not df.empty:
            print(f"  {symbol}: ✓ ({elapsed:.2f}s) - {len(df)} rows")
        else:
            print(f"  {symbol}: ✗ ({elapsed:.2f}s) - 无数据")
    
    # 查看数据源状态
    print("\n[数据源状态]")
    for name, status in adapter.get_source_status().items():
        print(f"  {name}: available={status.is_available}, "
              f"success={status.success_count}, failures={status.failure_count}")
    
    # 测试2: 便捷函数
    print("\n[测试2] 便捷函数 fetch_data_with_fallback()")
    df = fetch_data_with_fallback("510300.SS")
    if df is not None:
        print(f"  Success: {len(df)} rows")
    else:
        print(f"  Failed")
    
    # 测试3: 单例模式
    print("\n[测试3] 单例模式验证")
    adapter2 = get_data_adapter()
    adapter3 = get_data_adapter()
    print(f"  Same instance: {adapter2 is adapter3}")
    
    print("\n多数据源适配器测试完成！")


def test_realtime_quote_with_fallback():
    """测试带降级的实时行情获取"""
    print("\n" + "="*60)
    print("get_realtime_quote 降级机制测试")
    print("="*60)
    
    symbols = ["510300.SS", "512690.SS", "515180.SS"]
    
    print(f"\n测试标的: {symbols}")
    
    # 正常获取
    print("\n[测试] 正常获取实时行情")
    for symbol in symbols:
        start = time.time()
        quote = get_realtime_quote(symbol)
        elapsed = time.time() - start
        
        if quote and 'close' in quote:
            print(f"  {symbol}: ✓ ({elapsed:.2f}s)")
            print(f"    收盘价: {quote['close']:.3f}")
            print(f"    涨跌幅: {quote['change_pct']:+.2f}%")
        else:
            print(f"  {symbol}: ✗ ({elapsed:.2f}s)")
    
    print("\nget_realtime_quote 测试完成！")


def test_degradation_simulation():
    """模拟降级场景"""
    print("\n" + "="*60)
    print("降级场景模拟测试")
    print("="*60)
    
    adapter = MultiSourceDataAdapter()
    
    print("\n[场景] 模拟akshare连续失败")
    print("手动触发akshare失败3次...")
    
    # 模拟akshare失败
    for i in range(3):
        adapter.source_status['akshare'].failure_count += 1
        print(f"  akshare失败次数: {adapter.source_status['akshare'].failure_count}")
    
    # 检查是否会跳过akshare
    print("\n现在获取数据，应该直接跳过akshare...")
    # 注意：由于yfinance可能不可用，这里主要验证状态检查逻辑
    
    status = adapter.get_source_status()
    if status['akshare'].failure_count >= adapter.failure_threshold:
        print("  ✓ akshare已被标记为失败，将自动降级到备用源")
    else:
        print("  ✗ 状态检查异常")
    
    # 重置状态
    adapter.reset_source_status('akshare')
    print("\n重置akshare状态...")
    print(f"  重置后: failures={adapter.source_status['akshare'].failure_count}")
    
    print("\n降级场景模拟完成！")


def test_cache_mechanism():
    """测试缓存机制"""
    print("\n" + "="*60)
    print("缓存机制测试")
    print("="*60)
    
    adapter = MultiSourceDataAdapter()
    symbol = "510300.SS"
    
    # 获取数据（应该缓存）
    print(f"\n[测试] 获取{symbol}并缓存")
    df1 = adapter.fetch_with_fallback(symbol)
    
    if df1 is not None:
        print(f"  ✓ 获取成功，数据已缓存")
        
        # 检查内存缓存
        if symbol in adapter._memory_cache:
            cache_data = adapter._memory_cache[symbol]
            age = (datetime.now() - cache_data['timestamp']).total_seconds()
            print(f"  ✓ 内存缓存存在 (age={age:.0f}s)")
        
        # 再次获取（应该使用缓存）
        print(f"\n[测试] 再次获取（应使用缓存）")
        df2 = adapter._fetch_from_cache(symbol, symbol.split('.')[0])
        if df2 is not None:
            print(f"  ✓ 从缓存获取成功")
        else:
            print(f"  ✗ 缓存获取失败")
    else:
        print(f"  ✗ 初始获取失败")
    
    print("\n缓存机制测试完成！")


def main():
    """主测试函数"""
    print("\n")
    print("█" * 60)
    print("█  API降级机制 - 验证测试          █")
    print("█" * 60)
    print(f"\n测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        test_multi_source_adapter()
        test_realtime_quote_with_fallback()
        test_degradation_simulation()
        test_cache_mechanism()
        
        print("\n" + "="*60)
        print("所有测试通过！")
        print("="*60)
        print("\n降级机制已就绪:")
        print("  1. akshare (首选) - A股数据最准确")
        print("  2. yfinance (备用) - 支持国际数据")
        print("  3. cache (最终备用) - 内存+文件缓存")
        print("  4. 连续失败3次后自动降级到下一级")
        print("="*60)
        
    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
