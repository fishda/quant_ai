"""Web界面实时行情功能测试"""
from __future__ import annotations

import time
from datetime import datetime
from src.realtime_data import RealtimeDataFeed


def test_web_realtime_quotes():
    """测试Web界面场景下的实时行情获取"""
    print("Web界面实时行情测试")
    print("="*60)
    
    # 模拟Web界面的5个监控标的
    symbols = ["510300.SS", "512690.SS", "515180.SS", "512480.SS", "512760.SS"]
    
    print(f"\n监控标的: {symbols}")
    print(f"刷新间隔: 5秒 (Web界面最小间隔)")
    
    # 创建数据流（但不启动后台线程，直接调用并发获取）
    feed = RealtimeDataFeed(symbols=symbols, interval=5)
    
    # 模拟Web界面的3次刷新
    print("\n模拟Web界面刷新:")
    for i in range(3):
        print(f"\n刷新 #{i+1}:")
        start = time.time()
        
        # 调用并发获取（模拟Web界面点击"启动监控"）
        results = feed.fetch_all_concurrent()
        elapsed = time.time() - start
        
        # 格式化输出（模拟Web界面的表格）
        print(f"耗时: {elapsed:.2f}s")
        print("-" * 60)
        print(f"{'标的':<12} {'最新价':<10} {'涨跌':<10} {'状态':<6}")
        print("-" * 60)
        
        for symbol, data in results.items():
            if data is not None:
                close = data.iloc[-1]['收盘']
                # 计算涨跌幅（如果有前一天数据）
                if len(data) > 1:
                    prev = data.iloc[-2]['收盘']
                    change = (close / prev - 1) * 100
                else:
                    change = 0.0
                status = "OK"
                print(f"{symbol:<12} {close:<10.3f} {change:+.2f}%    {status}")
            else:
                print(f"{symbol:<12} {'--':<10} {'--':<10} {'FAIL'}")
        
        print("-" * 60)
        
        if elapsed < 5.0:
            print(f"✓ 达标: {elapsed:.2f}s < 5s")
        else:
            print(f"✗ 未达标: {elapsed:.2f}s >= 5s")
        
        if i < 2:  # 最后一次不等待
            print(f"等待 5 秒...")
            time.sleep(5)
    
    print("\n测试完成!")
    return True


if __name__ == "__main__":
    test_web_realtime_quotes()
