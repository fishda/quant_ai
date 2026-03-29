"""Redis缓存验证 - 简化版"""
from __future__ import annotations

import time
from datetime import datetime

import pandas as pd

from src.redis_cache import RedisCache, get_redis_cache, is_redis_available
from src.data_adapter import fetch_data_with_fallback


def main():
    """主函数"""
    print("="*60)
    print("Redis缓存层验证测试")
    print("="*60)
    print(f"\n测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Redis服务器: 1.95.11.163:6379")
    
    # 1. 连接测试
    print("\n" + "="*60)
    print("1. Redis连接测试")
    print("="*60)
    available = is_redis_available()
    print(f"Redis可用: {available}")
    if not available:
        print("FAIL: Redis连接失败")
        return
    print("OK: Redis连接成功")
    
    cache = get_redis_cache()
    info = cache.info()
    if info:
        print(f"版本: {info.get('redis_version')}")
        print(f"内存使用: {info.get('used_memory_human')}")
    
    # 2. 基本操作测试
    print("\n" + "="*60)
    print("2. 基本操作测试")
    print("="*60)
    
    # 字符串
    cache.set('test:string', 'hello world', ttl=10)
    value = cache.get('test:string')
    print(f"String: {value}")
    
    # 字典
    data = {'symbol': '510300.SS', 'close': 4.5}
    cache.set('test:dict', data, ttl=10)
    value = cache.get('test:dict')
    print(f"Dict: {value}")
    
    # 3. DataFrame缓存测试
    print("\n" + "="*60)
    print("3. DataFrame缓存测试")
    print("="*60)
    
    df = pd.DataFrame({
        '日期': ['2024-01-01', '2024-01-02', '2024-01-03'],
        '收盘': [4.6, 4.7, 4.8],
        '成交量': [1000, 2000, 1500]
    })
    
    print(f"原始DataFrame: {df.shape}")
    cache.set_dataframe('test:df', df, ttl=60)
    df_back = cache.get_dataframe('test:df')
    print(f"读取DataFrame: {df_back.shape if df_back is not None else None}")
    
    if df_back is not None and df_back.shape == df.shape:
        print("OK: DataFrame缓存成功")
    else:
        print("FAIL: DataFrame缓存失败")
    
    # 4. 行情数据缓存测试
    print("\n" + "="*60)
    print("4. 行情数据缓存测试")
    print("="*60)
    
    quote = {
        'symbol': '510300.SS',
        'close': 4.488,
        'change_pct': -1.23,
        'volume': 1234567
    }
    cache.set_quote('510300.SS', quote)
    quote_back = cache.get_quote('510300.SS')
    print(f"Quote: {quote_back}")
    
    if quote_back is not None:
        print("OK: 行情数据缓存成功")
    else:
        print("FAIL: 行情数据缓存失败")
    
    # 5. 与数据适配器集成测试
    print("\n" + "="*60)
    print("5. 与数据适配器集成测试")
    print("="*60)
    
    symbol = '510300.SS'
    
    print("\n首次获取（应写入Redis）:")
    start = time.time()
    df1 = fetch_data_with_fallback(symbol)
    elapsed1 = time.time() - start
    print(f"耗时: {elapsed1:.2f}s, 行数: {len(df1) if df1 is not None else 0}")
    
    if df1 is not None:
        print("OK: 首次获取成功")
        
        print("\n缓存获取（应从Redis）:")
        start = time.time()
        df2 = fetch_data_with_fallback(symbol)
        elapsed2 = time.time() - start
        print(f"耗时: {elapsed2:.2f}s, 行数: {len(df2) if df2 is not None else 0}")
        
        if df2 is not None:
            print("OK: 缓存获取成功")
            speedup = elapsed1 / elapsed2 if elapsed2 > 0 else 0
            print(f"性能提升: {speedup:.1f}x")
        else:
            print("FAIL: 缓存获取失败")
    else:
        print("FAIL: 首次获取失败")
    
    # 6. 性能测试
    print("\n" + "="*60)
    print("6. 性能测试")
    print("="*60)
    
    big_df = pd.DataFrame({
        'close': [4.5 + i*0.01 for i in range(1000)],
        'volume': [1000 + i*10 for i in range(1000)]
    })
    
    print(f"大数据: {len(big_df)}行")
    
    start = time.time()
    cache.set_dataframe('test:perf', big_df, ttl=60)
    write_time = time.time() - start
    
    start = time.time()
    df_back = cache.get_dataframe('test:perf')
    read_time = time.time() - start
    
    print(f"写入: {write_time:.3f}s")
    print(f"读取: {read_time:.3f}s")
    
    if read_time < 0.5:
        print("OK: 性能达标（< 500ms）")
    else:
        print("WARNING: 性能较慢（> 500ms）")
    
    # 总结
    print("\n" + "="*60)
    print("Redis缓存层验证完成！")
    print("="*60)
    print("\n已实现功能:")
    print("  - Redis连接池管理")
    print("  - 字符串/字典/DataFrame缓存")
    print("  - 行情数据专用缓存")
    print("  - TTL过期机制")
    print("  - 与数据适配器集成")
    print("  - 远程Redis连接")
    print("="*60)


if __name__ == "__main__":
    main()
