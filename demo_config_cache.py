"""配置管理与缓存演示脚本

演示如何使用新的配置系统和数据缓存功能
"""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

import pandas as pd

# 导入优化模块
from src.config import get_config, reload_config
from src.data_cache import get_cache
from src.data_fetch import get_price_data
from src.logger import setup_logger, log_with_props

# 设置日志
logger = setup_logger(__name__)


def demo_config_system():
    """演示配置管理系统"""
    print("\n" + "=" * 60)
    print("配置管理系统演示")
    print("=" * 60)
    
    # 获取配置
    config = get_config()
    
    print("\n📋 当前配置：")
    print(f"  环境: {config.env}")
    print(f"  日志级别: {config.log_level}")
    print(f"  调试模式: {config.debug}")
    
    print("\n💰 交易参数：")
    print(f"  初始资金: {config.trading.initial_cash:,.2f}")
    print(f"  手续费率: {config.trading.fee_rate:.4f}")
    print(f"  交易日/年: {config.trading.trading_days_per_year}")
    
    print("\n📊 策略参数：")
    print(f"  短周期: {config.strategy.short_window}")
    print(f"  长周期: {config.strategy.long_window}")
    
    print("\n💾 数据配置：")
    print(f"  数据源: {config.data.source}")
    print(f"  缓存启用: {config.data.cache_enabled}")
    print(f"  缓存目录: {config.data.cache_dir}")
    print(f"  缓存TTL: {config.data.cache_ttl_hours}小时")
    
    print("\n🤖 LLM配置：")
    print(f"  模型: {config.llm.model}")
    print(f"  Base URL: {config.llm.base_url}")
    print(f"  超时: {config.llm.timeout_sec}秒")
    print(f"  重试次数: {config.llm.max_retries}")
    
    print("\n⚡ 优化配置：")
    print(f"  并行进程: {config.optimization.parallel_workers}")
    print(f"  训练目标: {config.optimization.train_objective}")
    print(f"  换手惩罚: {config.optimization.turnover_penalty}")


def demo_data_fetching(symbol: str = "510300.SS", 
                       start: str = "2023-01-01", 
                       end: str = "2023-06-01"):
    """演示带缓存的数据获取"""
    print("\n" + "=" * 60)
    print("数据获取与缓存演示")
    print("=" * 60)
    
    config = get_config()
    
    if not config.data.cache_enabled:
        print("\n⚠️ 缓存未启用，请在config.yaml中设置 cache_enabled: true")
        return
    
    cache = get_cache()
    
    # 第一次获取（从网络）
    print(f"\n📡 第一次获取数据（从网络）...")
    print(f"   标的: {symbol}")
    print(f"   时间: {start} 至 {end}")
    
    start_time = time.time()
    df1 = get_price_data(symbol, start, end, source=config.data.source)
    fetch_time = time.time() - start_time
    
    print(f"   获取成功: {len(df1)} 条数据")
    print(f"   耗时: {fetch_time:.2f}秒")
    
    # 保存到缓存
    cache.set(df1, symbol=symbol, start=start, end=end)
    
    # 模拟第二次获取（从缓存）
    print(f"\n💾 第二次获取数据（从缓存）...")
    start_time = time.time()
    df2 = cache.get(symbol=symbol, start=start, end=end)
    cache_time = time.time() - start_time
    
    if df2 is not None:
        print(f"   缓存命中: {len(df2)} 条数据")
        print(f"   耗时: {cache_time:.3f}秒")
        print(f"   ⚡ 加速比: {fetch_time/cache_time:.1f}x")
    else:
        print("   ❌ 缓存未命中")
    
    # 显示缓存统计
    print(f"\n📊 缓存统计：")
    stats = cache.get_stats()
    for key, value in stats.items():
        print(f"   {key}: {value}")


def demo_cache_management():
    """演示缓存管理功能"""
    print("\n" + "=" * 60)
    print("缓存管理演示")
    print("=" * 60)
    
    config = get_config()
    if not config.data.cache_enabled:
        print("\n⚠️ 缓存未启用")
        return
    
    cache = get_cache()
    
    # 显示当前缓存状态
    print("\n📁 当前缓存目录内容：")
    cache_dir = Path(config.data.cache_dir)
    if cache_dir.exists():
        files = list(cache_dir.glob("*.parquet"))
        if files:
            total_size = sum(f.stat().st_size for f in files)
            print(f"   文件数: {len(files)}")
            print(f"   总大小: {total_size / (1024*1024):.2f} MB")
            for f in files[:5]:  # 最多显示5个
                size_mb = f.stat().st_size / (1024*1024)
                print(f"   - {f.name}: {size_mb:.2f} MB")
        else:
            print("   缓存为空")
    else:
        print("   缓存目录不存在")
    
    # 清理过期缓存
    print(f"\n🧹 清理过期缓存...")
    cleared = cache.clear_expired()
    print(f"   清理文件数: {cleared}")
    
    # 再次显示统计
    stats = cache.get_stats()
    print(f"\n📊 更新后的缓存统计：")
    for key, value in stats.items():
        print(f"   {key}: {value}")


def demo_structured_logging():
    """演示结构化日志"""
    print("\n" + "=" * 60)
    print("结构化日志演示")
    print("=" * 60)
    
    print("\n📝 记录结构化日志...")
    
    # 模拟回测完成日志
    log_with_props(
        logger, 'INFO', '回测完成',
        symbol='510300.SS',
        start_date='2023-01-01',
        end_date='2023-12-31',
        total_return=0.25,
        sharpe_ratio=1.52,
        max_drawdown=-0.15,
        duration_sec=45.3
    )
    
    # 模拟警告日志
    log_with_props(
        logger, 'WARNING', '数据缺失',
        symbol='510300.SS',
        missing_dates=['2023-03-15', '2023-03-16'],
        filled_with='forward_fill'
    )
    
    # 模拟错误日志
    log_with_props(
        logger, 'ERROR', '网络请求失败',
        url='https://finance.yahoo.com/...',
        error='Connection timeout',
        retry_count=3,
        fallback_source='akshare'
    )
    
    print("\n✅ 日志已记录（查看上方输出）")
    print("💡 在生产环境中，这些日志可以发送到ELK或Datadog等系统进行分析")


def demo_config_reload():
    """演示配置热重载"""
    print("\n" + "=" * 60)
    print("配置热重载演示")
    print("=" * 60)
    
    config = get_config()
    print(f"\n🔄 当前数据源: {config.data.source}")
    
    # 提示：实际修改config.yaml后再运行
    print("\n💡 提示：修改config.yaml中的data.source后，")
    print("   可以调用 reload_config() 重新加载配置")
    
    print("\n示例代码：")
    print("  config = reload_config()")
    print("  print(f'新数据源: {config.data.source}')")


def main():
    """主函数"""
    print("🚀 Quant AI 配置管理与缓存演示")
    print(f"开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    try:
        # 1. 配置系统演示
        demo_config_system()
        
        # 2. 数据获取与缓存演示
        demo_data_fetching()
        
        # 3. 缓存管理演示
        demo_cache_management()
        
        # 4. 结构化日志演示
        demo_structured_logging()
        
        # 5. 配置重载演示
        demo_config_reload()
        
        print("\n" + "=" * 60)
        print("✅ 演示完成！")
        print("=" * 60)
        print("\n💡 使用建议：")
        print("   1. 根据需求修改 config.yaml 调整参数")
        print("   2. 敏感信息（如API密钥）放入 .env 文件")
        print("   3. 启用缓存可大幅提升数据获取速度")
        print("   4. 使用结构化日志便于生产环境监控")
        print("\n📝 下一步：")
        print("   - 运行 python example_optimized.py 体验性能优化")
        print("   - 运行 pytest tests/ -v 验证功能")
        
    except Exception as e:
        print(f"\n❌ 错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
