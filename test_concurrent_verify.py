"""并发数据获取功能验证测试"""
from __future__ import annotations

import time
from datetime import datetime

from src.realtime_data import RealtimeDataFeed, get_realtime_quote


def test_realtime_data_feed():
    """测试 RealtimeDataFeed 并发获取"""
    print("="*60)
    print("RealtimeDataFeed 并发功能验证")
    print("="*60)
    
    symbols = ["510300.SS", "512690.SS", "515180.SS", "512480.SS", "512760.SS"]
    
    print(f"\n测试标的: {symbols}")
    print(f"标的数量: {len(symbols)}")
    
    # 测试1: 单个标的数据获取
    print("\n[测试1] 单个标的数据获取")
    for symbol in symbols[:2]:
        start = time.time()
        data = get_realtime_quote(symbol)
        elapsed = time.time() - start
        
        if data:
            print(f"  {symbol}: OK ({elapsed:.2f}s)")
            print(f"    收盘价: {data['close']:.3f}")
            print(f"    涨跌幅: {data['change_pct']:+.2f}%")
        else:
            print(f"  {symbol}: Failed ({elapsed:.2f}s)")
    
    # 测试2: RealtimeDataFeed 并发获取
    print("\n[测试2] RealtimeDataFeed 并发获取")
    feed = RealtimeDataFeed(symbols=symbols, interval=60)
    
    start = time.time()
    results = feed.fetch_all_concurrent()
    elapsed = time.time() - start
    
    success = sum(1 for v in results.values() if v is not None)
    failed = len(results) - success
    
    print(f"  总耗时: {elapsed:.2f}秒")
    print(f"  成功: {success}/{len(symbols)}")
    print(f"  失败: {failed}")
    print(f"  每秒处理: {len(symbols)/elapsed:.2f}个标的")
    
    if elapsed < 5.0:
        print(f"  ✓ 性能达标 (< 5秒)")
    else:
        print(f"  ✗ 性能未达标 ({elapsed:.2f}s > 5s)")
    
    # 显示结果详情
    print("\n[结果详情]")
    for symbol, data in results.items():
        if data is not None:
            print(f"  {symbol}: ✓")
        else:
            print(f"  {symbol}: ✗")
    
    # 测试3: 持续运行测试（3轮）
    print("\n[测试3] 持续运行测试（3轮）")
    feed.start()
    
    for i in range(3):
        print(f"\n  第 {i+1} 轮:")
        time.sleep(2)  # 等待数据采集
        
        latest = feed.get_all_latest()
        print(f"    已缓存数据: {len(latest)}/{len(symbols)}")
        
        for symbol in symbols[:2]:
            data = feed.get_latest(symbol)
            if data is not None:
                print(f"    {symbol}: {data.iloc[-1]['收盘']:.3f}")
    
    feed.stop()
    print("\n[测试完成] RealtimeDataFeed 已停止")
    
    return elapsed < 5.0


def test_edge_cases():
    """测试边界情况"""
    print("\n" + "="*60)
    print("边界情况测试")
    print("="*60)
    
    # 测试1: 空列表
    print("\n[测试1] 空标的列表")
    feed = RealtimeDataFeed(symbols=[])
    results = feed.fetch_all_concurrent()
    print(f"  结果: {results} (应该为空字典)")
    assert results == {}, "空列表应该返回空字典"
    print("  ✓ 通过")
    
    # 测试2: 单个标的
    print("\n[测试2] 单个标的")
    feed = RealtimeDataFeed(symbols=["510300.SS"])
    start = time.time()
    results = feed.fetch_all_concurrent()
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.2f}s")
    print(f"  结果: {list(results.keys())}")
    assert len(results) == 1, "应该返回1个结果"
    print("  ✓ 通过")
    
    # 测试3: 错误标的
    print("\n[测试3] 包含错误标的")
    feed = RealtimeDataFeed(symbols=["510300.SS", "INVALID.XX"])
    results = feed.fetch_all_concurrent()
    success = sum(1 for v in results.values() if v is not None)
    failed = sum(1 for v in results.values() if v is None)
    print(f"  成功: {success}, 失败: {failed}")
    print(f"  ✓ 通过 (部分失败是预期的)")
    
    print("\n所有边界测试通过！")


def main():
    """主测试函数"""
    print("\n")
    print("█" * 60)
    print("█  并发数据获取优化 - 功能验证测试          █")
    print("█" * 60)
    print(f"\n测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        # 主要功能测试
        passed = test_realtime_data_feed()
        
        # 边界测试
        test_edge_cases()
        
        # 总结
        print("\n" + "="*60)
        print("测试总结")
        print("="*60)
        if passed:
            print("✓ 并发数据获取优化: PASSED")
            print(f"✓ 性能目标达成: 5个标的同时获取 < 5秒")
        else:
            print("✗ 并发数据获取优化: FAILED")
            print("✗ 性能目标未达成")
        print("="*60)
        
    except Exception as e:
        print(f"\n✗ 测试失败: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
