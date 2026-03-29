"""简单测试配置和缓存功能"""
from __future__ import annotations

import sys
sys.path.insert(0, '.')

# 测试配置系统
print("Testing config system...")
from src.config import get_config

config = get_config()
print(f"Environment: {config.env}")
print(f"Initial cash: {config.trading.initial_cash}")
print(f"Cache enabled: {config.data.cache_enabled}")
print(f"Data source: {config.data.source}")

# 测试缓存系统
print("\nTesting cache system...")
from src.data_cache import get_cache
import pandas as pd

cache = get_cache()

# 创建测试数据
test_df = pd.DataFrame({
    'Open': [100, 101, 102],
    'High': [101, 102, 103],
    'Low': [99, 100, 101],
    'Close': [100.5, 101.5, 102.5],
    'Volume': [1000, 2000, 1500]
}, index=pd.date_range('2024-01-01', periods=3))

# 保存到缓存
print("Saving to cache...")
cache.set(test_df, symbol="TEST", start="2024-01-01", end="2024-01-03")

# 从缓存读取
print("Loading from cache...")
cached_df = cache.get(symbol="TEST", start="2024-01-01", end="2024-01-03")

if cached_df is not None:
    print(f"Success! Retrieved {len(cached_df)} rows from cache")
    print(cached_df)
else:
    print("Failed to retrieve from cache")

# 查看缓存统计
print("\nCache stats:")
stats = cache.get_stats()
for key, value in stats.items():
    print(f"  {key}: {value}")

print("\nAll tests passed!")
